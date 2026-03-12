# backend_project/chatbot/views.py

from rest_framework.decorators import api_view, permission_classes # type: ignore
from rest_framework.permissions import AllowAny # type: ignore
from rest_framework.response import Response # type: ignore
import os
import csv
import re

# -------------------------
# Paths
# -------------------------
BASE_DIR = os.path.dirname(__file__)
DATA_DIR = os.path.join(BASE_DIR, "data")
CSV_PATH = os.path.join(DATA_DIR, "train24K.csv")

# -------------------------
# Load Dataset manually (No Pandas)
# -------------------------
faq_data = []
if os.path.exists(CSV_PATH):
    try:
        with open(CSV_PATH, mode='r', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            for row in reader:
                if row.get('Question') and row.get('Answer'):
                    faq_data.append({
                        "question": row['Question'].lower(),
                        "answer": row['Answer']
                    })
    except Exception as e:
        print(f"Error loading chatbot CSV: {e}")

def get_best_match(user_text):
    if not faq_data:
        return "I'm currently unable to access my knowledge base. Please try again later."
        
    user_text = user_text.lower()
    
    # 1. Exact match
    for item in faq_data:
        if user_text == item['question']:
            return item['answer']
            
    # 2. Token overlap (Jaccard similarity approximation)
    user_words = set(re.findall(r'\w+', user_text))
    
    best_match = None
    highest_score = 0
    
    for item in faq_data:
        q_words = set(re.findall(r'\w+', item['question']))
        if not q_words:
            continue
            
        intersection = user_words.intersection(q_words)
        score = len(intersection) / float(len(user_words.union(q_words)))
        
        # Give bonus points if important keywords match exactly
        if score > highest_score and score > 0.15: # Minimum threshold
            highest_score = score
            best_match = item['answer']
            
    if best_match:
        return best_match
        
    return "I'm sorry, I don't have information on that topic. Try asking about PCOS, irregular periods, or menstrual symptoms!"


# -------------------------
# Chatbot API
# -------------------------
@api_view(["POST"])
@permission_classes([AllowAny])
def chatbot_response(request):
    user_message = request.data.get("message", "").strip()

    if not user_message:
        return Response({"reply": "Please send a question."})

    reply_text = get_best_match(user_message)
    
    return Response({"reply": reply_text})