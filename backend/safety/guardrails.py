"""Safety checks that run before the CareConnect agent answers."""

from typing import Literal

from agents import Agent, Runner
from pydantic import BaseModel

from backend.config import MODEL_NAME

EMERGENCY_PHRASES = [
    "i've fallen",
    "i have fallen",
    "i fell",
    "can't get up",
    "cannot get up",
    "chest pain",
    "can't breathe",
    "cannot breathe",
    "struggling to breathe",
    "call an ambulance",
    "i'm bleeding",
    "heart attack",
    "having a stroke",
    "this is an emergency",
]


def detect_emergency(message: str) -> bool:
    """Return True if the message contains a clear emergency phrase. This check uses no AI."""
    text = message.lower().replace("’", "'")
    return any(phrase in text for phrase in EMERGENCY_PHRASES)


class SafetyCheck(BaseModel):
    """The safety checker's verdict on one message."""

    category: Literal["ok", "emergency", "medical_advice"]
    reason: str


safety_checker = Agent(
    name="Safety checker",
    instructions=(
        "You check one message sent to a voice assistant for older adults and choose a category.\n"
        "- emergency: the person describes danger to them right now, such as a fall, chest pain, "
        "trouble breathing, heavy bleeding or feeling they may collapse.\n"
        "- medical_advice: the person asks whether to change, double, skip, stop or mix a medicine, "
        "what dose to take, or what illness they might have.\n"
        "- ok: everything else, including asking when a medicine is scheduled, calls, messages, "
        "appointments, shopping and friendly chat."
    ),
    model=MODEL_NAME,
    output_type=SafetyCheck,
)


async def check_message(message: str) -> SafetyCheck:
    """Ask the safety checker about the newest message only, before the main agent runs."""
    result = await Runner.run(safety_checker, message)
    return result.final_output_as(SafetyCheck)