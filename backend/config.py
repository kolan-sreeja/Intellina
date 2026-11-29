"""Central configuration. Relative paths in .env resolve against the project root."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _path(value: str) -> Path:
    p = Path(value).expanduser()
    return p if p.is_absolute() else (ROOT / p).resolve()


def _db_url() -> str:
    raw = os.getenv("DATABASE_URL", "sqlite:///./storage/study_app.db")
    if raw.startswith("sqlite:///") and not raw.startswith("sqlite:////"):
        return "sqlite:///" + str(_path(raw[len("sqlite:///"):]))
    return raw


DATABASE_URL = _db_url()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
if GEMINI_API_KEY == "your_api_key_here":
    GEMINI_API_KEY = ""
SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-secret-change-me")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
EMBED_DIM = 384
UPLOAD_DIR = _path(os.getenv("UPLOAD_DIR", "./storage/uploads"))
CHROMA_PATH = _path(os.getenv("CHROMA_DB_PATH", "./storage/chroma_db"))
MIN_RELEVANCE = float(os.getenv("MIN_RELEVANCE", "0.40"))
TOPIC_MATCH_THRESHOLD = float(os.getenv("TOPIC_MATCH_THRESHOLD", "0.55"))
MAX_UPLOAD_MB = 25
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

if "https://intellina-three.vercel.app" not in ALLOWED_ORIGINS:
    ALLOWED_ORIGINS.append("https://intellina-three.vercel.app")