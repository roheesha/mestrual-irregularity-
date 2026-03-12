import React, { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import axios from "axios";
import "../style.css";

export default function VerifyEmail() {
    const { token } = useParams();
    const navigate = useNavigate();
    const [status, setStatus] = useState("verifying"); // verifying, success, error
    const [message, setMessage] = useState("Verifying your email...");

    useEffect(() => {
        const verifyEmail = async () => {
            try {
                const response = await axios.get(
                    `http://localhost:8000/api/verify-email/${token}/`
                );

                setStatus("success");
                setMessage(response.data.message || "Email verified successfully! Redirecting to login...");

                // Redirect to login after 2 seconds
                setTimeout(() => {
                    navigate("/login");
                }, 2000);
            } catch (error) {
                setStatus("error");
                const errorMsg = error.response?.data?.error ||
                    "Failed to verify email. The link may have expired. Please sign up again.";
                setMessage(errorMsg);
            }
        };

        if (token) {
            verifyEmail();
        } else {
            setStatus("error");
            setMessage("No verification token provided.");
        }
    }, [token, navigate]);

    return (
        <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-pink-50 to-purple-50">
            <div className="bg-white rounded-lg shadow-lg p-8 max-w-md w-full mx-4">
                <h1 className="text-3xl font-bold text-center text-pink-600 mb-6">
                    {status === "verifying" && "Verifying Email"}
                    {status === "success" && "✅ Verified!"}
                    {status === "error" && "❌ Verification Failed"}
                </h1>

                <div className="text-center mb-6">
                    {status === "verifying" && (
                        <div className="flex justify-center">
                            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-pink-600"></div>
                        </div>
                    )}

                    <p className={`text-lg mt-4 ${status === "success" ? "text-green-600" :
                        status === "error" ? "text-red-600" :
                            "text-gray-700"
                        }`}>
                        {message}
                    </p>
                </div>

                {status === "error" && (
                    <div className="mt-6">
                        <button
                            onClick={() => navigate("/signup")}
                            className="w-full bg-pink-600 hover:bg-pink-700 text-white font-bold py-2 px-4 rounded-lg transition"
                        >
                            Back to Signup
                        </button>
                    </div>
                )}

                {status === "success" && (
                    <p className="text-center text-gray-600 text-sm">
                        Redirecting to login in 2 seconds...
                    </p>
                )}
            </div>
        </div>
    );
}
