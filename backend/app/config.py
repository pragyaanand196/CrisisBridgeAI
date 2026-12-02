import os
import secrets
from typing import List
from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings

_BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_ENV_FILE = os.path.join(_BASE_DIR, ".env")
_ROOT_ENV_FILE = os.path.abspath(os.path.join(_BASE_DIR, "..", ".env"))

# Explicitly load .env into os.environ before Settings class initialization
if os.path.exists(_ENV_FILE):
    load_dotenv(_ENV_FILE, override=True)
elif os.path.exists(_ROOT_ENV_FILE):
    load_dotenv(_ROOT_ENV_FILE, override=True)
else:
    load_dotenv(override=True)

_DEFAULT_DB_FILE = os.path.join(_BASE_DIR, "crisisbridge.db").replace("\\", "/")
_DEFAULT_DB_URL = f"sqlite:///{_DEFAULT_DB_FILE}"

def _clean_key(key: str) -> str:
    """Returns stripped key if valid, or empty string if unset or placeholder."""
    if not key:
        return ""
    val = key.strip().strip("'\"")
    if (
        not val
        or val.startswith("PASTE_")
        or "<" in val
        or val.startswith("your-")
        or val == '""'
        or val == "''"
    ):
        return ""
    return val

class Settings(BaseSettings):
    PROJECT_NAME: str = "CrisisBridge AI"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    # Database Configuration: PostgreSQL (production) or SQLite (fallback)
    DATABASE_URL: str = os.getenv("DATABASE_URL") or _DEFAULT_DB_URL
    
    # JWT Authentication
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY") or secrets.token_urlsafe(32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    @field_validator("JWT_SECRET_KEY", mode="before")
    @classmethod
    def provide_ephemeral_jwt_secret_when_unset(cls, value: str) -> str:
        return value.strip() if value and value.strip() else secrets.token_urlsafe(32)
    
    # AI Provider Configuration (Emergency Assistance uses Google Gemini exclusively)
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "gemini").lower()

    # Gemini Configuration
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "") or os.getenv("GEMINI_EXTRACTION_MODEL", "gemini-2.5-flash")
    GEMINI_EXTRACTION_MODEL: str = os.getenv("GEMINI_EXTRACTION_MODEL", "") or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    # Passive attribute preserved only for unrelated legacy warning/embedding modules
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")

    # AI Processing Configuration
    AI_REQUEST_TIMEOUT: int = int(os.getenv("AI_REQUEST_TIMEOUT", "45"))
    AI_MAX_RETRIES: int = int(os.getenv("AI_MAX_RETRIES", "2"))

    @property
    def clean_gemini_api_key(self) -> str:
        return _clean_key(self.GEMINI_API_KEY)

    @property
    def effective_gemini_model(self) -> str:
        model = (self.GEMINI_MODEL or self.GEMINI_EXTRACTION_MODEL or "gemini-2.5-flash").strip()
        return model or "gemini-2.5-flash"

    @property
    def has_configured_ai_key(self) -> bool:
        return bool(self.clean_gemini_api_key)

    @property
    def active_ai_provider(self) -> str:
        return "gemini" if self.clean_gemini_api_key else "none"
    
    # CORS Origins
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
        "*"
    ]
    
    # Deterministic Analytics Default Thresholds
    DEFAULT_COMMUNICATION_GAP_THRESHOLD: float = 40.0  # Alert if >40% no-response / failure
    DEFAULT_UNDERSTANDING_GAP_THRESHOLD: float = 25.0  # Alert if >25% 'dont_understand'
    DEFAULT_ASSISTANCE_SURGE_THRESHOLD: int = 5        # Alert if >=5 active help requests in a zone
    DEFAULT_INSUFFICIENT_DATA_THRESHOLD: int = 3       # Flag if total responses < 3
    
    @property
    def loaded_env_file(self) -> str:
        if os.path.exists(_ENV_FILE):
            return _ENV_FILE
        if os.path.exists(_ROOT_ENV_FILE):
            return _ROOT_ENV_FILE
        return ""

    class Config:
        env_file = () if os.getenv("PYTHON_DOTENV_DISABLED") == "1" else (
            os.path.join(_BASE_DIR, ".env"),
            os.path.join(_BASE_DIR, "..", ".env"),
            ".env"
        )
        extra = "ignore"

settings = Settings()
