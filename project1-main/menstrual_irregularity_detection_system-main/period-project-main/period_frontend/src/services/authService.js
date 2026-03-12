import axios from "axios";

const API_URL = "http://127.0.0.1:8000/api";

export const signup = async (username, email, password) => {
    try {
        await axios.post(`${API_URL}/signup/`, {
            username,
            email,
            password,
        });
        return true;
    } catch (error) {
        console.error("Signup error:", error.response?.data || error.message);
        return false;
    }
};
