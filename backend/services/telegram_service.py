"""Family alerts through a Telegram bot: free, instant messages with any text."""

import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"


def telegram_is_enabled() -> bool:
    """True when both the bot token and the family chat id are present in .env."""
    return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)


def send_telegram(text: str, chat_id: str = "") -> bool:
    """Send a Telegram message to the family chat. Never raise, so an alert cannot crash the app."""
    if not TELEGRAM_BOT_TOKEN:
        return False
    try:
        response = requests.post(
            TELEGRAM_API.format(token=TELEGRAM_BOT_TOKEN, method="sendMessage"),
            data={"chat_id": chat_id or TELEGRAM_CHAT_ID, "text": text},
            timeout=10,
        )
        sent = response.ok and response.json().get("ok", False)
    except requests.RequestException:
        sent = False
    print(f"💬 [Telegram] {'Sent' if sent else 'Could not send'}: {text[:60]}")
    return sent


def find_chat_ids() -> set[tuple[int, str]]:
    """List the chats that have messaged the bot, to find the family member's chat id."""
    data = requests.get(
        TELEGRAM_API.format(token=TELEGRAM_BOT_TOKEN, method="getUpdates"), timeout=10
    ).json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Telegram refused the request"))
    return {
        (update["message"]["chat"]["id"], update["message"]["chat"].get("first_name", ""))
        for update in data["result"]
        if "message" in update
    }


if __name__ == "__main__":
    # Setup helper: shows the chat id first, then sends a test message once it is saved.
    if not TELEGRAM_BOT_TOKEN:
        print("TELEGRAM_BOT_TOKEN is missing from .env")
    elif not TELEGRAM_CHAT_ID:
        chats = find_chat_ids()
        if chats:
            print("Chats that messaged your bot:", chats)
            print("Add the number to .env as TELEGRAM_CHAT_ID=... then run this again.")
        else:
            print("No messages yet. Send 'hi' to your bot in Telegram, then run this again.")
    else:
        send_telegram("Hello from CareConnect. Telegram alerts are working.")