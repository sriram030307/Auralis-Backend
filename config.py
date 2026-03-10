"""
Auralis — Configuration
All settings loaded from .env file.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # ── App ───────────────────────────────────────────────────────────────────
    APP_NAME: str = "Auralis Safety App"
    DEBUG: bool   = os.getenv("DEBUG", "true").lower() == "true"

    # ── JWT ───────────────────────────────────────────────────────────────────
    JWT_SECRET:    str = os.getenv("JWT_SECRET", "auralis-super-secret-change-me")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_HOURS: int = 24 * 7  # 7 days

    # ── Twilio (SMS) ──────────────────────────────────────────────────────────


    # ── Firebase (Push) ───────────────────────────────────────────────────────
    FIREBASE_KEY: str = os.getenv("FIREBASE_SERVER_KEY", "")

    # ── Resend (Email) ────────────────────────────────────────────────────────
    RESEND_KEY:   str = os.getenv("RESEND_API_KEY", "")
    RESEND_FROM:  str = os.getenv("RESEND_FROM_EMAIL", "onboarding@resend.dev")

    # ── Google Maps ───────────────────────────────────────────────────────────
    GOOGLE_MAPS_KEY: str = os.getenv("GOOGLE_MAPS_API_KEY", "")

    # ── Alert Settings ────────────────────────────────────────────────────────
    SOS_CANCEL_SECONDS: int = 10    # Grace period before alert fires
    NEARBY_RADIUS_M:    int = 500   # Community alert radius in metres

settings = Settings()
