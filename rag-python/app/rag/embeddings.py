import math
import re
import numpy as np
from ..config import settings

LOCAL_DIM = 192


def normalize_vector(vec: list[float]) -> list[float]:
    arr = np.array(vec, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    if norm == 0.0:
        return [0.0] * len(vec)
    return [round(float(x / norm), 6) for x in arr]


def compute_local_embedding(text: str) -> list[float]:
    """Deterministic 192-dim word + character-trigram hash embedding for zero-network fallback."""
    vec = np.zeros(LOCAL_DIM, dtype=np.float32)
    norm_text = re.sub(r"[^\w.+\-\s]", " ", (text or "").lower(), flags=re.UNICODE)
    tokens = [t for t in norm_text.split() if t]

    for tok in tokens:
        h1 = 2166136261
        for ch in tok:
            h1 ^= ord(ch)
            h1 = (h1 * 16777619) & 0xFFFFFFFF
        vec[h1 % LOCAL_DIM] += 2.0

        padded = f"_{tok}_"
        for i in range(max(0, len(padded) - 2)):
            tri = padded[i : i + 3]
            h2 = 5381
            for ch in tri:
                h2 = ((h2 * 33) ^ ord(ch)) & 0xFFFFFFFF
            vec[h2 % LOCAL_DIM] += 0.6

    return normalize_vector(vec.tolist())


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.array(a, dtype=np.float32)
    vb = np.array(b, dtype=np.float32)
    return float(np.dot(va, vb))


def resolve_embedding_provider() -> str:
    if settings.embedding_provider != "auto":
        return settings.embedding_provider
    if settings.gemini_api_key:
        return "gemini"
    if settings.openai_api_key:
        return "openai"
    return "local"


def embed_text(text: str) -> list[float]:
    provider = resolve_embedding_provider()
    snippet = (text or "")[:6000]
    try:
        if provider == "gemini" and settings.gemini_api_key:
            from langchain_google_genai import GoogleGenerativeAIEmbeddings

            emb = GoogleGenerativeAIEmbeddings(
                model=settings.gemini_embed_model,
                google_api_key=settings.gemini_api_key,
            )
            return normalize_vector(emb.embed_query(snippet))
        if provider == "openai" and settings.openai_api_key:
            from langchain_openai import OpenAIEmbeddings

            emb = OpenAIEmbeddings(
                model=settings.openai_embed_model,
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
            )
            return normalize_vector(emb.embed_query(snippet))
        if provider == "ollama":
            from langchain_ollama import OllamaEmbeddings

            emb = OllamaEmbeddings(
                model=settings.ollama_embed_model,
                base_url=settings.ollama_url,
            )
            return normalize_vector(emb.embed_query(snippet))
    except Exception:
        pass
    return compute_local_embedding(snippet)
