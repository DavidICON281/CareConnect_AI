"""Sends text messages. Runs in demo mode until a real SMS provider is set up."""


def send_sms(phone_number: str, body: str) -> bool:
    """Send a text message and return True if it was accepted.

    Demo mode: nothing is really sent. The message is printed so the whole flow can be
    tested end to end. A provider such as Twilio will replace this later.
    """
    hidden_number = phone_number[:-4] + "****"
    print(f"📩 [Demo SMS] To {hidden_number}: {body}")
    return True