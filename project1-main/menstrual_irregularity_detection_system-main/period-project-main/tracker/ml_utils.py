import numpy as np  # type: ignore
import time
import logging

logger = logging.getLogger(__name__)

try:
    import joblib  # type: ignore
except ImportError:
    joblib = None  # type: ignore

from pathlib import Path

try:
    from django.conf import settings  # type: ignore
except ImportError:
    # Fallback settings for non-Django environment
    class _Settings:
        BASE_DIR = Path(__file__).resolve().parents[2]
    settings = _Settings()


# ---------- Safe TensorFlow import ----------
try:
    from tensorflow.keras.models import load_model  # type: ignore
except Exception as e:
    load_model = None
    print("⚠ TensorFlow not available:", e)

# ---------- PATHS ----------
BASE_DIR = Path(settings.BASE_DIR)
ML_DIR = BASE_DIR / "tracker" / "ml_models"

RF_MODEL_PATH = ML_DIR / "rf_model.pkl"
SCALER_PATH = ML_DIR / "scaler.pkl"
LIFE_STAGE_ENCODER_PATH = ML_DIR / "life_stage_encoder.pkl"
LSTM_MODEL_PATH = ML_DIR / "lstm_model.h5"
TS_SCALER_PATH = ML_DIR / "ts_scaler.pkl"

# ---------- GLOBAL MODEL CACHE ----------
_rf_model = None
_scaler = None
_life_stage_encoder = None
_lstm_model = None
_ts_scaler = None


# ---------- UTIL ----------
def _check_file(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"❌ Missing model file: {path}")


# ---------- LOAD MODELS ONCE ----------
def load_models_once():
    global _rf_model, _scaler, _life_stage_encoder, _lstm_model, _ts_scaler

    if _rf_model is not None:
        return

    start_time = time.time()
    logger.info("🚀 Loading AI models...")

    try:
        _check_file(RF_MODEL_PATH)
        _check_file(SCALER_PATH)
        _check_file(LIFE_STAGE_ENCODER_PATH)
        _check_file(TS_SCALER_PATH)

        if joblib is None:
            raise ImportError("joblib is required to load model files but is not installed.")

        _rf_model = joblib.load(RF_MODEL_PATH)
        _scaler = joblib.load(SCALER_PATH)
        _life_stage_encoder = joblib.load(LIFE_STAGE_ENCODER_PATH)
        _ts_scaler = joblib.load(TS_SCALER_PATH)

        if load_model:
            _check_file(LSTM_MODEL_PATH)
            _lstm_model = load_model(LSTM_MODEL_PATH, compile=False)
        else:
            _lstm_model = None  # TensorFlow not available
            logger.warning("⚠ TensorFlow (load_model) not available - LSTM fallback active.")

        end_time = time.time()
        logger.info(f"✅ AI models loaded successfully in {end_time - start_time:.2f}s")
    except Exception as e:
        logger.error(f"❌ Error loading AI models: {e}")
        # Ensure we don't try again immediately if it failed fatally
        _rf_model = False 



# ---------- FEATURE VECTOR ----------
def build_feature_vector(data: dict):
    load_models_once()
    assert _life_stage_encoder is not None
    assert _scaler is not None

    try:
        life_stage_clean = str(data["life_stage"]).strip().lower()
        life_stage_enc = _life_stage_encoder.transform([life_stage_clean])[0]
    except Exception:
        raise ValueError("Invalid life_stage value")

    values = [
        int(data["age"]),
        float(data["bmi"]),
        float(life_stage_enc),
        int(data["tracking_duration"]),
        int(data["pain_score"]),
        int(data["avg_cycle_length"]),
        int(data["cycle_length_variation"]),
        int(data["avg_bleeding_days"]),
        int(data["bleeding_volume_score"]),
        int(data["intermenstrual_episodes"]),
        float(data["cycle_variation_coefficient"]),
        int(data["pattern_disruption_score"]),
    ]

    if np is None:
        raise ImportError("numpy is required for feature vector creation but is not installed.")
    X = np.array(values, dtype=float).reshape(1, -1)
    return _scaler.transform(X)


# ---------- RF PREDICTION (MEDICALLY-SOUND LOGIC) ----------
def predict_irregularity(data: dict) -> dict:
    load_models_once()

    avg_cycle = int(data.get("avg_cycle_length", 0))
    variation = int(data.get("cycle_length_variation", 0))

    # ✅ PRIMARY RULE: Cycle timing is the DEFINITIVE factor
    # Menstrual health is primarily determined by cycle regularity, not symptoms
    # 21-35 days = REGULAR (medical standard)
    # Variation ≤7 days = STABLE (matches updated backend rules)
    if 21 <= avg_cycle <= 35 and variation <= 7:
        # Cycle objectively regular → ALWAYS "Regular" 
        # regardless of model output or symptoms
        return {
            "prediction_status": "Regular",
            "chance_of_irregularity": 0.15,  # Very low risk
            "confidence": 0.95,  # High confidence in regularity
        }

    # ✅ SECONDARY RULE: Model-based prediction for OUT-OF-RANGE cycles
    X = build_feature_vector(data)
    assert _rf_model is not None
    prob = float(_rf_model.predict_proba(X)[0][1])

    # Threshold for irregular cycles
    THRESHOLD = 0.60

    label = "Irregular" if prob >= THRESHOLD else "Regular"
    winning_conf = prob if label == "Irregular" else (1.0 - prob)

    return {
        "prediction_status": label,
        "chance_of_irregularity": float(round(prob, 4)),  # type: ignore
        "confidence": float(round(winning_conf, 4)),  # type: ignore
    }


# ---------- LSTM NEXT CYCLE ----------
def predict_next_cycle_length(avg_cycle_length: float, cycle_history: list = None):
    load_models_once()

    avg_cycle_length = float(avg_cycle_length)
    history = cycle_history if cycle_history is not None else []

    # Use actual history if provided, otherwise fallback to a steady sequence around the average
    if len(history) >= 2:
        # Take the most recent 5 cycles, or pad if fewer
        last_5 = (history[-5:] if len(history) >= 5 
                  else [avg_cycle_length] * (5 - len(history)) + history)
        seq = np.array(last_5).reshape(-1, 1)
    else:
        seq = np.array([
            avg_cycle_length,
            avg_cycle_length,
            avg_cycle_length,
            avg_cycle_length,
            avg_cycle_length,
        ]).reshape(-1, 1)

    # Fallback to average length if AI model is not available
    if _lstm_model is None:
        # Basic heuristic: if history exists, use the weighted average leaning towards recent
        if cycle_history:
            return float(seq[-1][0] * 0.6 + avg_cycle_length * 0.4)
        return float(avg_cycle_length)

    assert _ts_scaler is not None
    if np is None:
        raise ImportError("numpy is not installed.")

    seq_scaled = _ts_scaler.transform(seq)
    seq_scaled = seq_scaled.reshape(1, 5, 1)

    pred_scaled = _lstm_model.predict(seq_scaled, verbose=0)
    return float(_ts_scaler.inverse_transform(pred_scaled)[0][0])


# ---------- COMBINED OUTPUT ----------
def predict_both(data: dict) -> dict:
    start_time = time.time()
    
    rf_result = predict_irregularity(data)
    # Pass history to LSTM for better accuracy
    cycle_history = data.get("history_used", [])
    next_cycle = predict_next_cycle_length(data["avg_cycle_length"], cycle_history)

    end_time = time.time()
    logger.info(f"⏱ Prediction completed in {end_time - start_time:.4f}s")

    return {
        "prediction_status": rf_result["prediction_status"],
        "chance_of_irregularity": rf_result["chance_of_irregularity"],
        "confidence": rf_result["confidence"],
        "next_cycle_prediction": float(round(next_cycle, 2)) if next_cycle else None,  # type: ignore
    }

# ✅ Pre-load models at module import to avoid lag on first request
try:
    load_models_once()
except:
    pass

