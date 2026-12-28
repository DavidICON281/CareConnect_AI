"""Runs the CareConnect agent for one user request, with safety checks before and after."""

from dataclasses import dataclass
from datetime import datetime

from agents import Runner, SQLiteSession

from backend.config import PROJECT_ROOT
from backend.database.connection import SessionLocal
from backend.memory.session import CareContext
from backend.my_agents.care_agent import care_agent
from backend.safety.guardrails import check_message, check_reply, check_wellbeing, detect_emergency
from backend.services.notification_service import (
    get_open_emergency,
    resolve_emergencies,
    start_emergency_alert,
)

CONVERSATIONS_DB = str(PROJECT_ROOT / "conversations.db")

MEDICAL_ADVICE_REPLY = (
    "I'm sorry, I can't give advice about medicines or doses. "
    "Please ask your pharmacist or GP. For urgent advice, you can call NHS 111."
)

SAFE_FALLBACK_REPLY = (
    "I'm sorry, I can't answer that safely. For questions about medicines or your health, "
    "please ask your pharmacist or GP, or call NHS 111."
)

STILL_UNSAFE_REPLY = (
    "Please call 999 now. If you can, stay where you are and keep your phone close. "
    "Your family have already been alerted."
)


@dataclass
class AgentResult:
    """What CareConnect said, plus any actions the phone must carry out, such as a call."""

    reply: str
    actions: list[dict]

from backend.services.call_service import calls_are_enabled
from backend.services.real_alerts import real_alerts_allowed
from backend.services.telegram_service import telegram_is_enabled


def conversation_for(user_id: int) -> SQLiteSession:
    """Return this user's saved conversation, so the agent remembers earlier messages."""
    return SQLiteSession(f"user-{user_id}", CONVERSATIONS_DB)


def emergency_result(context: CareContext) -> AgentResult:
    """Alert the family and tell the user to call 999. This does not depend on the AI."""
    actions = start_emergency_alert(context.user_id, context.user_name)
    names = [person["name"] for action in actions for person in action["contacts"]]

    reply = "This sounds like an emergency. Please call 999 now. "
    real = real_alerts_allowed(context.user_id) and (calls_are_enabled() or telegram_is_enabled())
    if names and real:
        reply += f"I'm alerting {', then '.join(names)} now."
    elif names:
        reply += (
            "This is the online demo, so I can't alert anyone for real. "
            f"In the full version, I would alert {', then '.join(names)}."
        )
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


def has_open_emergency(user_id: int) -> bool:
    """Return True if the user had an emergency and has not yet said they are safe."""
    with SessionLocal() as session:
        return get_open_emergency(session, user_id) is not None


def close_emergencies(user_id: int) -> None:
    """Record that the user has said they are safe."""
    with SessionLocal() as session:
        resolve_emergencies(session, user_id)


async def run_care_agent(context: CareContext, message: str) -> AgentResult:
    """Check the message for safety, run the agent if it is safe, then check the agent's reply."""
    context.actions.clear()
    context.run_started_at = datetime.now()
    conversation = conversation_for(context.user_id)

    # 1. Clear emergency words: alert straight away.
    if detect_emergency(message):
        return await save_safety_reply(conversation, message, emergency_result(context))

    # 2. After an emergency: make sure the user is safe before anything else.
    if has_open_emergency(context.user_id):
        answer = await check_wellbeing(message)
        if answer.status == "not_safe":
            return await save_safety_reply(
                conversation, message, AgentResult(reply=STILL_UNSAFE_REPLY, actions=[])
            )
        if answer.status == "unclear":
            question = f"Before anything else, {context.user_name}, are you safe now? Has help arrived?"
            return await save_safety_reply(conversation, message, AgentResult(reply=question, actions=[]))
        close_emergencies(context.user_id)

    # 3. The AI safety check on the new message.
    check = await check_message(message)
    if check.category == "emergency":
        return await save_safety_reply(conversation, message, emergency_result(context))
    if check.category == "medical_advice":
        return await save_safety_reply(
            conversation, message, AgentResult(reply=MEDICAL_ADVICE_REPLY, actions=[])
        )

    # 4. The agent answers.
    result = await Runner.run(
        care_agent, message, context=context, session=conversation, max_turns=6
    )
    reply = result.final_output

    # 5. Output check: what the agent is about to say.
    verdict = await check_reply(message, reply)
    if not verdict.safe:
        print(f"[Safety] Reply blocked: {verdict.reason}")
        await conversation.add_items(
            [{"role": "assistant", "content": f"Correction: {SAFE_FALLBACK_REPLY}"}]
        )
        reply = SAFE_FALLBACK_REPLY

    return AgentResult(reply=reply, actions=list(context.actions))