"""Configuration loader for the Certification Exam Assistant.

Loads environment variables from a `.env` file (if present) and provides
centralized settings for the LLM, SQLite database, and demonstration notices.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory of the project (certification-exam-assistant/)
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables from .env in the project root
load_dotenv(dotenv_path=BASE_DIR / ".env")

OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

try:
    OPENAI_TEMPERATURE: float = float(os.getenv("OPENAI_TEMPERATURE", "0.2"))
except ValueError:
    OPENAI_TEMPERATURE = 0.2

_raw_db_path = os.getenv("DB_PATH", "certification_assistant.db").strip()
DB_PATH: Path = (
    Path(_raw_db_path)
    if Path(_raw_db_path).is_absolute()
    else BASE_DIR / _raw_db_path
)

DEMO_NOTICE: str = (
    "Demonstration Mode: Fees, vouchers, schedules, and bookings shown here use "
    "sample demonstration data only. Always verify live fees, slot availability, "
    "and official bookings on the authorized certification provider's portal."
)


def has_valid_api_key(api_key: str | None = None) -> bool:
    """Return True if an OpenAI API key is configured and not a placeholder."""
    key = (api_key if api_key is not None else OPENAI_API_KEY).strip()
    if not key:
        return False
    placeholder_prefixes = ("your_", "sk-your", "replace_", "placeholder")
    return not key.lower().startswith(placeholder_prefixes)
