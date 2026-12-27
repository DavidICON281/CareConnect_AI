"""Runs the CareConnect agent for one user request."""

from dataclasses import dataclass
from datetime import datetime

from agents import Runner, SQLiteSession

from backend.config import PROJECT_ROOT
from backend.memory.session import CareContext
from backend.my_agents.care_agent import care_agent

CONVERSATIONS_DB = str(PROJECT_ROOT / "conversations.db")


@dataclass
class AgentResult:
    """What the agent said, plus any actions the phone must carry out, such as a call."""

    reply: str
    actions: list[dict]


def conversation_for(user_id: int) -> SQLiteSession:
    """Return this user's saved conversation, so the agent remembers earlier messages."""
    return SQLiteSession(f"user-{user_id}", CONVERSATIONS_DB)


async def run_care_agent(context: CareContext, message: str) -> AgentResult:
    """Run the agent with the user's message and return its reply and actions."""
    context.actions.clear()
    context.run_started_at = datetime.now()
    result = await Runner.run(
        care_agent,
        message,
        context=context,
        session=conversation_for(context.user_id),
        max_turns=6,
    )
    return AgentResult(reply=result.final_output, actions=list(context.actions))