import logging
import os
import secrets

from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
# Tried in order when the main model is overloaded (503), rate-limited (429) or retired (404).
GEMINI_FALLBACK_MODELS = [
    m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash,gemini-3.8-flash").split(",") if m.strip()
]
GEMINI_TIMEOUT_MS = int(os.getenv("GEMINI_TIMEOUT_MS", "30000"))
GEMINI_EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")

# PostgreSQL in normal use, e.g. postgresql+psycopg://user:password@localhost:5432/resume_matcher
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///resume_matcher.db")

# JWT settings. Without a fixed secret, a random one is used and everyone is
# logged out whenever the server restarts.
JWT_SECRET = os.getenv("JWT_SECRET", "").strip()
if not JWT_SECRET:
    JWT_SECRET = secrets.token_urlsafe(32)
    logging.getLogger(__name__).warning("JWT_SECRET not set; using a temporary random secret")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
