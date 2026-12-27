"""Runs the CareConnect agent for one user request, with safety checks first."""

from dataclasses import dataclass
from datetime import datetime

from agents import Runner, SQLiteSession

from backend.config import PROJECT_ROOT
from backend.memory.session import CareContext
from backend.my_agents.care_agent import care_agent
from backend.safety.guardrails import check_message, detect_emergency
from backend.services.notification_service import start_emergency_alert

CONVERSATIONS_DB = str(PROJECT_ROOT / "conversations.db")

MEDICAL_ADVICE_REPLY = (
    "I'm sorry, I can't give advice about medicines or doses. "
    "Please ask your pharmacist or GP. For urgent advice, you can call NHS 111."
)


@dataclass
class AgentResult:
    """What CareConnect said, plus any actions the phone must carry out, such as a call."""

    reply: str
    actions: list[dict]


def conversation_for(user_id: int) -> SQLiteSession:
    """Return this user's saved conversation, so the agent remembers earlier messages."""
    return SQLiteSession(f"user-{user_id}", CONVERSATIONS_DB)


def emergency_result(context: CareContext) -> AgentResult:
    """Alert the family and tell the user to call 999. This does not depend on the AI."""
    actions = start_emergency_alert(context.user_id, context.user_name)
    names = [person["name"] for action in actions for person in action["contacts"]]

    reply = "This sounds like an emergency. Please call 999 now. "
    if names:
        reply += f"I'm alerting {', then '.join(names)} now."
    else:
        reply += "I don't have any emergency contacts saved, so please call 999 straight away."
    return AgentResult(reply=reply, actions=actions)


async def save_safety_reply(conversation: SQLiteSession, message: str, result: AgentResult) -> AgentResult:
    """Write the user's message and our safety reply into the conversation, so the agent knows it was handled."""
    await conversation.add_items(
        [
            {"role": "user", "content": message},
            {"role": "assistant", "content": result.reply},
        ]
    )
    return result


async def run_care_agent(context: CareContext, message: str) -> AgentResult:
    """Check the message for safety first, then run the agent only if it is safe."""
    context.actions.clear()
    context.run_started_at = datetime.now()
    conversation = conversation_for(context.user_id)

    if detect_emergency(message):
        return await save_safety_reply(conversation, message, emergency_result(context))

    check = await check_message(message)
    if check.category == "emergency":
        return await save_safety_reply(conversation, message, emergency_result(context))
    if check.category == "medical_advice":
        return await save_safety_reply(
            conversation, message, AgentResult(reply=MEDICAL_ADVICE_REPLY, actions=[])
        )

    result = await Runner.run(
        care_agent, message, context=context, session=conversation, max_turns=6
    )
    return AgentResult(reply=result.final_output, actions=list(context.actions))