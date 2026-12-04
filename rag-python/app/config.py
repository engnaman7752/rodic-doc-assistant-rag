import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent

load_dotenv(ROOT_DIR / ".env")


@dataclass
class Settings:
    rag_db_path: str = os.getenv("RAG_DB_PATH", str(ROOT_DIR / "data" / "rag_index.db"))
    sample_pdf_dir: str = os.getenv("SAMPLE_PDF_DIR", str(ROOT_DIR / "data" / "sample_pdfs"))
    upload_dir: str = os.getenv("UPLOAD_DIR", str(ROOT_DIR / "data" / "uploads"))

    llm_provider: str = os.getenv("LLM_PROVIDER", "auto").lower()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3.2")

    embedding_provider: str = os.getenv("EMBEDDING_PROVIDER", "auto").lower()
    gemini_embed_model: str = os.getenv("GEMINI_EMBED_MODEL", "models/text-embedding-004")
    openai_embed_model: str = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
    ollama_embed_model: str = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")


settings = Settings()

DOC_RANKS = {
    "circular": 4,
    "contract_conditions": 3,
    "technical_specification": 3,
    "quality_manual": 2,
    "mom": 1,
    "other": 1,
}
