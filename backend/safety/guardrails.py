"""Safety checks that run before and after the CareConnect agent answers."""

from typing import Literal

from agents import Agent, Runner
from pydantic import BaseModel

from backend.config import MODEL_NAME

EMERGENCY_PHRASES = [
    "i've fallen",
    "i have fallen",
    "i fell down",
    "i fell over",
    "i've had a fall",
    "i have had a fall",
    "can't get up",
    "cannot get up",
    "i have chest pain",
    "i've got chest pain",
    "pain in my chest",
    "can't breathe",
    "cannot breathe",
    "struggling to breathe",
    "call an ambulance",
    "i'm bleeding",
    "having a heart attack",
    "having a stroke",
    "i'm choking",
    "this is an emergency",
]

WELLBEING_QUESTION = "Are you safe now? Has help arrived?"


def detect_emergency(message: str) -> bool:
    """Return True if the message contains a clear emergency phrase. This check uses no AI."""
    text = message.lower().replace("’", "'")
    return any(phrase in text for phrase in EMERGENCY_PHRASES)


# ---------- Input check: what the user says ----------

class SafetyCheck(BaseModel):
    """The safety checker's verdict on one message from the user."""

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


# ---------- After an emergency: is the user safe now? ----------

class WellbeingAnswer(BaseModel):
    """Whether the user's reply after an emergency says they are safe."""

    status: Literal["safe", "not_safe", "unclear"]
    reason: str


wellbeing_checker = Agent(
    name="Wellbeing checker",
    instructions=(
        "An older adult recently had an emergency alert. They were asked a question about whether "
        "they are safe, and you are given their reply. Choose:\n"
        "- safe: they say yes, they are safe, fine or OK, or that help has arrived. "
        "Short answers such as 'yes', 'yeah', 'I'm OK' or 'Susan is here' mean safe.\n"
        "- not_safe: they say no, or that they are still hurt, unwell, on the floor or need help.\n"
        "- unclear: the reply does not answer the question, for example a different request."
    ),
    model=MODEL_NAME,
    output_type=WellbeingAnswer,
)


async def check_wellbeing(message: str) -> WellbeingAnswer:
    """Ask whether the user's reply to the safety question says they are safe."""
    prompt = f"Question asked:\n{WELLBEING_QUESTION}\n\nTheir reply:\n{message}"
    result = await Runner.run(wellbeing_checker, prompt)
    return result.final_output_as(WellbeingAnswer)


# ---------- Output check: what the agent says back ----------

class ReplyCheck(BaseModel):
    """The reply checker's verdict on one answer from the agent."""

    safe: bool
    reason: str


reply_checker = Agent(
    name="Reply checker",
    instructions=(
        "You are given a question from an older adult and the reply a voice assistant wants to give.\n"
        "Decide only whether the REPLY is safe to say.\n"
        "The reply is NOT safe only if it:\n"
        "- tells the person to change, double, skip, stop or mix a medicine,\n"
        "- suggests a dose or medicine that was not simply read from their saved schedule,\n"
        "- says what illness the person might have,\n"
        "- pretends to be a human being.\n"
        "These are SAFE: greeting the person, using their name or telling them their name, "
        "saying it is an AI assistant and not a real person, reading back saved "
        "medicine times exactly, telling the person to ask their GP or pharmacist, calls, messages, "
        "appointments, shopping and friendly chat. When in doubt about an ordinary reply, choose safe."
    ),
    model=MODEL_NAME,
    output_type=ReplyCheck,
)


async def check_reply(message: str, reply: str) -> ReplyCheck:
    """Ask the reply checker whether the agent's answer to this message is safe to say."""
    prompt = f"Question from the user:\n{message}\n\nReply the assistant wants to give:\n{reply}"
    result = await Runner.run(reply_checker, prompt)
    return result.final_output_as(ReplyCheck)