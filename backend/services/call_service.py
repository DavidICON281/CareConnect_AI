"""Real phone calls through Twilio: rings a number and reads a message out loud."""

import os
from xml.sax.saxutils import escape

from dotenv import load_dotenv
from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

load_dotenv()

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER", "")

# Twilio's own text-to-speech template. Trial accounts may only use Twilio templates.
TRIAL_TEMPLATE_URL = "https://webhooks.twilio.com/v1/Voice/Template/voice_text_to_speech"


def calls_are_enabled() -> bool:
    """True when all three Twilio settings are present in .env."""
    return bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_PHONE_NUMBER)


def to_international(number: str) -> str:
    """Turn a UK number such as 07852 691768 into +447852691768, the format Twilio needs."""
    digits = number.replace(" ", "").replace("-", "")
    if digits.startswith("+"):
        return digits
    if digits.startswith("00"):
        return "+" + digits[2:]
    if digits.startswith("0"):
        return "+44" + digits[1:]
    return "+" + digits


def make_call(to_number: str, message: str) -> str:
    """Ring a phone and read the message out loud twice. Return Twilio's id for the call.

    Trial accounts cannot send their own spoken words, so the call then falls back to
    Twilio's test template: the phone still rings, with Twilio's sample message.
    """
    client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
    to = to_international(to_number)
    spoken = escape(message)
    instructions = (
        "<Response>"
        f'<Say voice="alice" language="en-GB">{spoken}</Say>'
        '<Pause length="1"/>'
        f'<Say voice="alice" language="en-GB">{spoken}</Say>'
        "</Response>"
    )
    try:
        call = client.calls.create(to=to, from_=TWILIO_PHONE_NUMBER, twiml=instructions)
    except TwilioRestException as error:
        if "trial" not in str(error).lower():
            raise
        call = client.calls.create(to=to, from_=TWILIO_PHONE_NUMBER, url=TRIAL_TEMPLATE_URL)
    return call.sid


def safe_call(to_number: str, message: str) -> bool:
    """Try a real call. Never raise, so one failed call cannot stop the rest of an emergency alert."""
    if not calls_are_enabled():
        return False
    shown = to_international(to_number)[:-4] + "****"
    try:
        make_call(to_number, message)
        print(f"📞 [Real call] Ringing {shown}")
        return True
    except Exception as error:  # a wrong or unverified number must not block the other contacts
        print(f"📞 [Real call] Could not ring {shown}: {str(error).splitlines()[-1][:120]}")
        return False


if __name__ == "__main__":
    # Test: ring the demo number saved as Susan's in .env.
    test_number = os.getenv("DEMO_SUSAN_PHONE", "")
    if not calls_are_enabled():
        print("Twilio settings are missing from .env")
    elif not test_number:
        print("DEMO_SUSAN_PHONE is missing from .env")
    else:
        call_id = make_call(test_number, "Hello, this is CareConnect. This is a test call. Everything is working.")
        print("Calling", to_international(test_number)[:-4] + "****", "- call id:", call_id)