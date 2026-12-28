"""Decides which accounts may trigger real phone calls and Telegram messages."""

import os
from pathlib import Path

from dotenv import load_dotenv

from backend.database.connection import SessionLocal
from backend.database.models import User

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# Comma-separated emails, for example "margaret@demo.careconnect".
# Empty means every account may use real alerts (the normal setting on your own computer).
REAL_ALERT_ACCOUNTS = {
    email.strip().lower()
    for email in os.getenv("REAL_ALERT_ACCOUNTS", "").split(",")
    if email.strip()
}


def real_alerts_allowed(user_id: int) -> bool:
    """True when this account may ring real phones and send real Telegram messages."""
    if not REAL_ALERT_ACCOUNTS:
        return True
    with SessionLocal() as session:
        user = session.get(User, user_id)
    return user is not None and (user.email or "").lower() in REAL_ALERT_ACCOUNTS