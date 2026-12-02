import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

ENVIRONMENT = os.getenv("FLASK_ENV", "development").strip().lower()
IS_VERCEL = os.getenv("VERCEL") == "1"
IS_PRODUCTION = ENVIRONMENT == "production" or IS_VERCEL
SECRET_KEY = os.getenv("SECRET_KEY")


class Config:
    SECRET_KEY = SECRET_KEY or "vercel-faculty-workload-secret-key-2026-x9k2m8p4"
    DEBUG = not IS_PRODUCTION
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = IS_PRODUCTION
    HOD_REGISTRATION_ENABLED = (
        os.getenv("HOD_REGISTRATION_ENABLED", "true").strip().lower()
        in {"1", "true", "yes", "on"}
    )

    if IS_VERCEL:
        DATABASE_PATH = "/tmp/faculty_workload.db"
    else:
        _database_path = Path(
            os.getenv("DATABASE_PATH", "instance/faculty_workload.db")
        )
        DATABASE_PATH = str(
            (_database_path if _database_path.is_absolute() else BASE_DIR / _database_path)
            .resolve()
        )
