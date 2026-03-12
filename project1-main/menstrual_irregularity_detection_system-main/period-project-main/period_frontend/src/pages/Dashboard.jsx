import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { API_BASE_URL } from "../config";
import Chatbot from "../components/Chatbot";

// base url constant is defined in multiple places; replicate here for simplicity
const API_BASE = API_BASE_URL;

const Dashboard = () => {
  const navigate = useNavigate();
  const { user, logout } = useAuth();

  const [cycleCount, setCycleCount] = useState(null);

  React.useEffect(() => {
    const token =
      localStorage.getItem("access") ||
      localStorage.getItem("access_token") ||
      localStorage.getItem("token");
    if (!token) return;

    fetch(`${API_BASE}/cycles/?include_history=true`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((r) => r.json())
      .then((data) => {
        if (Array.isArray(data)) setCycleCount(data.length);
      })
      .catch((e) => console.error("failed to load cycles", e));
  }, []);

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  return (
    <>
      <div className="min-h-screen bg-gradient-to-br from-pink-50 to-rose-100">

        {/* NAVBAR */}
        <nav className="bg-white shadow-sm">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="flex justify-between items-center h-16">
              {/* Logo */}
              <div className="flex items-center">
                <div className="w-10 h-10 rounded-full bg-gradient-to-br from-pink-500 to-rose-600 flex items-center justify-center">
                  <svg
                    className="w-6 h-6 text-white"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={2}
                      d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"
                    />
                  </svg>
                </div>
                <span className="ml-3 text-xl font-bold text-gray-900">MCIDS</span>
              </div>

              {/* User */}
              <div className="flex items-center space-x-4">
                <span className="text-sm text-gray-700">
                  Welcome, <span className="font-semibold">{user?.username}</span>
                </span>
                <button
                  onClick={handleLogout}
                  className="px-4 py-2 text-sm font-medium text-gray-700 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition"
                >
                  Logout
                </button>
              </div>
            </div>
          </div>
        </nav>

        {/* MAIN */}
        <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">

          {/* Header */}
          <div className="text-center mb-12">
            <h1 className="text-4xl font-bold text-gray-900 mb-4">
              Menstrual Cycle Irregularity Detection
            </h1>
            <p className="text-lg text-gray-600 max-w-2xl mx-auto">
              Advanced AI-powered analysis to help detect and understand menstrual cycle patterns
            </p>
          </div>

          {/* Cards */}
          <div className="grid md:grid-cols-3 gap-8 max-w-5xl mx-auto">

            {/* Predict */}
            <div className="bg-white rounded-2xl shadow-lg p-8 hover:shadow-xl transition">
              <div className="flex items-center justify-center w-16 h-16 rounded-full bg-gradient-to-br from-pink-500 to-rose-600 mb-6">
                <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                    d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2" />
                </svg>
              </div>
              <h2 className="text-2xl font-bold mb-3">Predict Irregularity</h2>
              <p className="text-gray-600 mb-6">
                Analyze your cycle data using AI to detect irregularities.
              </p>
              <button
                onClick={() => navigate("/predict")}
                className="w-full py-3 rounded-lg bg-gradient-to-r from-pink-500 to-rose-600 text-white font-semibold hover:opacity-90"
              >
                Start Prediction
              </button>
            </div>

            {/* Add history (only when there are fewer than two saved cycles) */}
            {cycleCount !== null && cycleCount < 2 && (
              <div className="bg-white rounded-2xl shadow-lg p-8 hover:shadow-xl transition">
                <div className="flex items-center justify-center w-16 h-16 rounded-full bg-gradient-to-br from-green-500 to-teal-600 mb-6">
                  <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                      d="M12 4v16m8-8H4" />
                  </svg>
                </div>
                <h2 className="text-2xl font-bold mb-3">Add Cycle History</h2>
                <p className="text-gray-600 mb-6">
                  Enter at least two past cycle lengths so the AI can make accurate predictions.
                </p>
                <button
                  onClick={() => navigate("/cycles/history")}
                  className="w-full py-3 rounded-lg bg-gradient-to-r from-green-500 to-teal-600 text-white font-semibold hover:opacity-90"
                >
                  Add History
                </button>
              </div>
            )}

            {/* Reports */}
            <div className="bg-white rounded-2xl shadow-lg p-8 hover:shadow-xl transition">
              <div className="flex items-center justify-center w-16 h-16 rounded-full bg-gradient-to-br from-blue-500 to-cyan-600 mb-6">
                <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                    d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5l5 5v12a2 2 0 01-2 2z" />
                </svg>
              </div>
              <h2 className="text-2xl font-bold mb-3">Previous Reports</h2>
              <p className="text-gray-600 mb-6">
                View and track your past cycle analysis reports.
              </p>
              <button
                onClick={() => navigate("/reports")}
                className="w-full py-3 rounded-lg bg-gradient-to-r from-blue-500 to-cyan-600 text-white font-semibold hover:opacity-90"
              >
                View Reports
              </button>
            </div>

            {/* Symptoms */}
            <div className="bg-white rounded-2xl shadow-lg p-8 hover:shadow-xl transition">
              <div className="flex items-center justify-center w-16 h-16 rounded-full bg-gradient-to-br from-purple-500 to-indigo-600 mb-6">
                <svg className="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                    d="M19.428 15.341A8 8 0 118.659 4.572M21 21l-4.35-4.35" />
                </svg>
              </div>
              <h2 className="text-2xl font-bold mb-3">Track Symptoms</h2>
              <p className="text-gray-600 mb-6">
                Log symptoms and relate them to menstrual health.
              </p>
              <button
                onClick={() => navigate("/symptoms")}
                className="w-full py-3 rounded-lg bg-gradient-to-r from-purple-500 to-indigo-600 text-white font-semibold hover:opacity-90"
              >
                Track Symptoms
              </button>
            </div>

          </div>

          {/* Footer */}
          <div className="mt-12 max-w-4xl mx-auto bg-white rounded-2xl shadow-lg p-8">
            <h3 className="text-xl font-bold mb-4">About This System</h3>
            <p className="text-gray-600">
              This system uses machine learning to analyze health indicators and
              detect menstrual cycle irregularities. It is designed for academic
              and informational purposes only.
            </p>
          </div>

        </main>
      </div>

      {/* Chatbot */}
      <div className="fixed bottom-5 right-5 z-50">
        <Chatbot />
      </div>
    </>
  );
};

export default Dashboard;