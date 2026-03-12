import React, { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import axios from "axios";
import { API_BASE_URL } from "../config";

const API_URL = API_BASE_URL;

// ✅ Cycle status (rule-based, not AI)
const getCycleStatus = (avgCycleLength, variation) => {
  if (avgCycleLength === null || avgCycleLength === undefined)
    return "Insufficient Data";

  const inRange = avgCycleLength >= 21 && avgCycleLength <= 35;
  // Updated threshold to 7 days for clinical regularity
  const stable = (variation ?? 999) <= 7;

  return inRange && stable ? "Regular Cycle" : "Irregular Cycle";
};

const MEDICAL_DEFINITIONS = {
  Amenorrhea: "Missed periods for 3 or more months. This can be caused by stress, significant weight changes, or underlying conditions like PCOS.",
  Polymenorrhea: "Menstrual cycles that occur more frequently than every 21 days.",
  Oligomenorrhea: "Infrequent periods where the cycle length is longer than 35 days (fewer than 9 periods a year).",
  Menorrhagia: "Heavy or prolonged menstrual bleeding, typically lasting more than 7 days or requiring very frequent pad/tampon changes.",
  "Intermenstrual Bleeding": "Bleeding or spotting that occurs between your regular menstrual periods.",
};

const Results = () => {
  const { state } = useLocation();
  const navigate = useNavigate();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  /* ===============================
     Safety Check
  =============================== */
  if (!state?.result || !state?.inputData) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <p className="text-lg text-red-600">No results found</p>
      </div>
    );
  }

  /* ===============================
     Extract backend results
  =============================== */
  const {
    prediction_status: irregularity_prediction,
    chance_of_irregularity,
    irregularity_type = null,
    avg_cycle_length,
    cycle_length_variation,
    cycle_variation_coefficient,
    pattern_disruption_score,
    next_cycle_prediction,
    // ✅ if backend sends it later, we can use it
    cycle_status: backendCycleStatus,
  } = state.result;

  // ✅ Use backend cycle_status if present, else compute
  const cycleStatus =
    backendCycleStatus || getCycleStatus(avg_cycle_length, cycle_length_variation);

  // ✅ Safer handling for next cycle
  const roundedNextCycle =
    next_cycle_prediction === null || next_cycle_prediction === undefined
      ? null
      : Math.round(
        Array.isArray(next_cycle_prediction)
          ? next_cycle_prediction[0]
          : next_cycle_prediction
      );

  const inputData = state.inputData;

  const token =
    localStorage.getItem("access") ||
    localStorage.getItem("access_token") ||
    localStorage.getItem("token");

  /* ===============================
     Save Cycle
  =============================== */
  const handleSaveCycle = async () => {
    setSaving(true);
    setError("");

    if (!token) {
      setError("Authentication token missing. Please login again.");
      setSaving(false);
      return;
    }

    const savePayload = {
      // 👤 User inputs
      age: inputData.age,
      height: inputData.height || state.result.height,
      weight: inputData.weight || state.result.weight,
      bmi: inputData.bmi || state.result.bmi,
      life_stage: inputData.life_stage,
      tracking_duration: inputData.tracking_duration,
      pain_score: inputData.pain_score,

      // 🔢 Calculated metrics
      avg_cycle_length,
      cycle_length_variation,
      cycle_variation_coefficient,
      pattern_disruption_score,

      // 🩸 Bleeding data
      avg_bleeding_days: inputData.avg_bleeding_days,
      bleeding_volume_score: inputData.bleeding_volume_score,
      missed_periods: inputData.missed_periods || 0,
      // intermenstrual_episodes is not stored on the server model

      // 🤖 AI outputs (Health Status)
      irregularity_prediction,
      irregularity_probability: chance_of_irregularity,
      irregularity_type,
      next_cycle_prediction: roundedNextCycle,

      // ✅ Optional: store cycle status too (only if backend serializer/model supports it)
      // cycle_status: cycleStatus,
    };

    try {
      await axios.post(`${API_URL}/cycles/save/`, savePayload, {
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
      });

      navigate("/symptoms");
    } catch (err) {
      console.error(err.response?.data || err.message);
      if (err.response && err.response.data) {
        // try to extract a useful message
        const data = err.response.data;
        if (data.error) setError(data.error);
        else if (data.detail) setError(data.detail);
        else setError(JSON.stringify(data));
      } else {
        setError("Failed to save cycle");
      }
    } finally {
      setSaving(false);
    }
  };

  /* ===============================
     Insights Logic
  =============================== */
  const getInsight = () => {
    // Only show health insights if the AI prediction (Health Status) is Irregular
    if (irregularity_prediction !== "Irregular") return null;

    if (cycleStatus === "Regular Cycle") {
      return "Your cycle timing is regular, but your reported symptoms (e.g., bleeding or pain) suggest a potential irregularity that the AI has flagged.";
    }
    // (If both are irregular, the specific 'Type' handles the explanation)
    return null;
  };

  const insight = getInsight();

  /* ===============================
     UI
  =============================== */
  return (
    <div className="min-h-screen bg-pink-100 p-6">
      <div className="max-w-xl mx-auto bg-white p-8 rounded shadow">
        <h1 className="text-2xl font-bold mb-6 text-center">
          Prediction Result
        </h1>

        {/* Cycle Status */}
        <p className="mb-2">
          <strong>
            Cycle Status
            <span
              title="This is based on your PAST data history. 'Irregular' means your past cycles had high variation or were outside the 21-35 day range."
              className="ml-1 cursor-help text-gray-500"
            >
              ⓘ
            </span>
            :
          </strong>{" "}
          <span
            className={
              cycleStatus === "Regular Cycle"
                ? "text-green-600 font-semibold"
                : "text-red-600 font-semibold"
            }
          >
            {cycleStatus}
          </span>
        </p>

        {/* Health Status (Prediction Status) */}
        <p className="mb-2">
          <strong>
            Health Status
            <span
              title="AI Prediction: This tells you if your CURRENT symptoms and data match clinical patterns of menstrual health issues."
              className="ml-1 cursor-help text-gray-500"
            >
              ⓘ
            </span>
            :
          </strong>{" "}
          <span
            className={
              irregularity_prediction === "Irregular"
                ? "text-red-600 font-semibold"
                : "text-green-600 font-semibold"
            }
          >
            {irregularity_prediction}
          </span>
        </p>

        {/* Irregularity Type */}
        {irregularity_prediction === "Irregular" && irregularity_type && (
          <p className="mb-2 text-red-700">
            <strong>
              Type of Irregularity
              {MEDICAL_DEFINITIONS[irregularity_type] && (
                <span
                  title={MEDICAL_DEFINITIONS[irregularity_type]}
                  className="ml-1 cursor-help text-red-400"
                >
                  ⓘ
                </span>
              )}
              :
            </strong>{" "}
            {irregularity_type}
          </p>
        )}

        {/* Insight Box */}
        {insight && (
          <div className="mb-4 p-4 bg-blue-50 border-l-4 border-blue-400 text-blue-800 text-sm italic rounded shadow-sm">
            <strong>Health Insight:</strong> {insight}
          </div>
        )}

        {/* Next Cycle */}
        <p className="mb-4">
          <strong>
            Predicted Next Cycle
            <span
              title="This is an AI estimate for your upcoming cycle. For irregular patterns, we provide an expected range based on your variation history."
              className="ml-1 cursor-help text-gray-500"
            >
              ⓘ
            </span>
            :
          </strong>{" "}
          {roundedNextCycle === null ? (
            "N/A"
          ) : (
            <span className="font-semibold text-gray-800">
              {roundedNextCycle} days
              {cycle_length_variation > 5 && (
                <div className="mt-1 text-sm text-gray-500 font-normal">
                  Expected variation: {roundedNextCycle - Math.floor(cycle_length_variation/2)} to {roundedNextCycle + Math.ceil(cycle_length_variation/2)} days 
                  {cycle_length_variation > 10 && (
                    <span className="block text-amber-600">
                      ⚠ High variation detected in your history.
                    </span>
                  )}
                </div>
              )}
            </span>
          )}
        </p>

        {error && <p className="text-red-600 text-center my-3">{error}</p>}

        <button
          onClick={handleSaveCycle}
          disabled={saving}
          className="w-full bg-green-600 text-white py-2 rounded mb-3 hover:bg-green-700 disabled:opacity-50"
        >
          {saving ? "Saving..." : "Save Cycle"}
        </button>

        <button
          onClick={() => navigate("/predict")}
          className="w-full bg-pink-600 text-white py-2 rounded hover:bg-pink-700"
        >
          Predict Again
        </button>
      </div>
    </div>
  );
};

export default Results;
