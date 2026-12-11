"""Application configuration loaded from environment variables."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "development-only-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///sih_learning.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024
    AUTH_SESSION_DAYS = int(os.getenv("AUTH_SESSION_DAYS", "14"))
    DEFAULT_ASSESSMENT_DURATION_MINUTES = int(os.getenv("DEFAULT_ASSESSMENT_DURATION_MINUTES", "20"))
    ASSESSMENT_PROFICIENCY_THRESHOLDS = {
        "developing": float(os.getenv("ASSESSMENT_DEVELOPING_THRESHOLD", "40")),
        "intermediate": float(os.getenv("ASSESSMENT_INTERMEDIATE_THRESHOLD", "70")),
        "advanced": float(os.getenv("ASSESSMENT_ADVANCED_THRESHOLD", "85")),
    }
    SKILL_GAP_REASSESS_AFTER_DAYS = int(os.getenv("SKILL_GAP_REASSESS_AFTER_DAYS", "180"))
    RAG_PROVIDER = os.getenv("RAG_PROVIDER", "ollama").strip().lower()
    RAG_OLLAMA_BASE_URL = os.getenv("RAG_OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    RAG_OLLAMA_CHAT_MODEL = os.getenv("RAG_OLLAMA_CHAT_MODEL", "qwen3:4b")
    RAG_OLLAMA_EMBEDDING_MODEL = os.getenv("RAG_OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")
    RAG_API_BASE_URL = os.getenv("RAG_API_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    RAG_GEMINI_BASE_URL = os.getenv(
        "RAG_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
    ).rstrip("/")
    RAG_API_KEY = os.getenv("RAG_API_KEY", "")
    RAG_CHAT_MODEL = os.getenv("RAG_CHAT_MODEL", "")
    RAG_EMBEDDING_MODEL = os.getenv("RAG_EMBEDDING_MODEL", "")
    RAG_REQUEST_TIMEOUT_SECONDS = int(os.getenv("RAG_REQUEST_TIMEOUT_SECONDS", "300"))
    RAG_OLLAMA_CONTEXT_WINDOW = int(os.getenv("RAG_OLLAMA_CONTEXT_WINDOW", "8192"))
    RAG_MAX_QUESTION_LENGTH = 1000
    RAG_MAX_SOURCE_BYTES = 2 * 1024 * 1024
    YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "").strip()
    COURSE_STAGE_PASS_PERCENT = float(os.getenv("COURSE_STAGE_PASS_PERCENT", "70"))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ]

    @staticmethod
    def ensure_instance_folder(app) -> None:
        Path(app.instance_path).mkdir(parents=True, exist_ok=True)
