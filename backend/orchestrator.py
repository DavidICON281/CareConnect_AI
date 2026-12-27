"""Runs the CareConnect agent for one user request."""

from dataclasses import dataclass

from agents import Runner

from backend.memory.session import CareContext
from backend.my_agents.care_agent import care_agent


@dataclass
class AgentResult:
    """What the agent said, plus any actions the phone must carry out, such as a call."""

    reply: str
    actions: list[dict]


async def run_care_agent(context: CareContext, message: str) -> AgentResult:
    """Run the agent with the user's message and return its reply and actions."""
    context.actions.clear()
    result = await Runner.run(care_agent, message, context=context, max_turns=6)
    return AgentResult(reply=result.final_output, actions=list(context.actions))