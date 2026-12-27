"""Input validation helpers."""

import re


def normalise_uk_phone(raw: str) -> str | None:
    """Return a UK mobile or landline number in +44 format, or None if it is not valid."""
    digits = re.sub(r"[^\d+]", "", raw)
    if digits.startswith("0"):
        digits = "+44" + digits[1:]
    if re.fullmatch(r"\+44\d{10}", digits):
        return digits
    return None


def normalise_time(raw: str) -> str | None:
    """Return a 24-hour time as HH:MM, for example "9:00" becomes "09:00", or None if it is not valid."""
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", raw)
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    if hours > 23 or minutes > 59:
        return None
    return f"{hours:02d}:{minutes:02d}"