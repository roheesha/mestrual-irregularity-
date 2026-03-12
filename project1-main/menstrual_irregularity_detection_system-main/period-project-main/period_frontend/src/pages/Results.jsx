import React, { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import axios from "axios";

const API_URL = "http://127.0.0.1:8000/api";

// ✅ Cycle status (rule-based, not AI)
const getCycleStatus = (avgCycleLength, variation) => {
  if (avgCycleLength === null || avgCycleLength === undefined)
    return "Insufficient Data";

  const inRange = avgCycleLength >= 21 && avgCycleLength <= 35;
  const stable = (variation ?? 999) <= 2;

  return inRange && stable ? "Regular Cycle" : "Irregular Cycle";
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
    if (cycleStatus === "Regular Cycle" && irregularity_prediction === "Irregular") {
      return "Your cycle timing is regular, but your reported symptoms (e.g., bleeding or pain) suggest a potential irregularity that the AI has flagged.";
    }
    if (cycleStatus === "Irregular Cycle" && irregularity_prediction === "Regular") {
      return "Your cycle timing is currently outside the normal range, although your specific symptoms don't strongly match common clinical irregularity patterns yet.";
    }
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
              title="Cycle Status is calculated from average cycle length (21–35 days) and cycle variation (≤ 2 days)."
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

        {/* Health Status */}
        <p className="mb-2">
          <strong>
            Health Status
            <span
              title="Health Status is predicted by the AI model (Random Forest) using symptoms and cycle features."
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
            <strong>Type of Irregularity:</strong> {irregularity_type}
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
            Next Cycle Length
            <span
              title="Next cycle length is predicted by the LSTM model based on past cycle history."
              className="ml-1 cursor-help text-gray-500"
            >
              ⓘ
            </span>
            :
          </strong>{" "}
          {roundedNextCycle === null ? "N/A" : `${roundedNextCycle} days`}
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
