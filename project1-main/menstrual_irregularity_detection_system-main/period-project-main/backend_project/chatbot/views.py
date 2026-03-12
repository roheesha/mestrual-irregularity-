# backend_project/chatbot/views.py

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

import os
import json
import numpy as np
import faiss
import pandas as pd
from sentence_transformers import SentenceTransformer


# -------------------------
# Paths
# -------------------------
BASE_DIR = os.path.dirname(__file__)
DATA_DIR = os.path.join(BASE_DIR, "data")

CSV_PATH = os.path.join(DATA_DIR, "train24K.csv")
EMB_PATH = os.path.join(DATA_DIR, "embeddings.npy")
INDEX_PATH = os.path.join(DATA_DIR, "faiss_index.idx")
META_PATH = os.path.join(DATA_DIR, "meta.json")


# -------------------------
# Load CSV
# -------------------------
df = pd.read_csv(CSV_PATH)
df = df[['Question', 'Answer']].dropna().reset_index(drop=True)


# -------------------------
# Load FAISS index
# -------------------------
if os.path.exists(EMB_PATH) and os.path.exists(INDEX_PATH):

    embeddings = np.load(EMB_PATH)
    index = faiss.read_index(INDEX_PATH)

    if os.path.exists(META_PATH):
        with open(META_PATH) as f:
            meta = json.load(f)
            EMBED_MODEL_NAME = meta["embedding_model"]
    else:
        EMBED_MODEL_NAME = "all-MiniLM-L6-v2"

else:
    # Create embeddings if not present
    EMBED_MODEL_NAME = "all-MiniLM-L6-v2"

    embedder = SentenceTransformer(EMBED_MODEL_NAME)

    questions = df["Question"].tolist()

    embeddings = embedder.encode(
        questions,
        show_progress_bar=True,
        convert_to_numpy=True
    ).astype("float32")

    faiss.normalize_L2(embeddings)

    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)

    os.makedirs(DATA_DIR, exist_ok=True)

    np.save(EMB_PATH, embeddings)
    faiss.write_index(index, INDEX_PATH)

    meta = {"embedding_model": EMBED_MODEL_NAME}

    with open(META_PATH, "w") as f:
        json.dump(meta, f, indent=2)


# Load embedding model
embedder = SentenceTransformer(EMBED_MODEL_NAME)


# -------------------------
# Chatbot API
# -------------------------
@api_view(["POST"])
@permission_classes([AllowAny])
def chatbot_response(request):

    user_message = request.data.get("message", "").strip()

    if not user_message:
        return Response({"reply": "Please send a question."})

    # Encode question
    q_emb = embedder.encode([user_message], convert_to_numpy=True).astype("float32")

    faiss.normalize_L2(q_emb)

    # 🔹 Search ONLY 1 best answer
    D, I = index.search(q_emb, 1)

    idx = I[0][0]

    if 0 <= idx < len(df):
        reply_text = df.iloc[idx]["Answer"]
    else:
        reply_text = "Sorry, I don't know the answer to that."

    return Response({"reply": reply_text})