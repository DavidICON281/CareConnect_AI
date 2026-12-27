"""Runs the CareConnect agent for one user request."""

from agents import Runner

from backend.memory.session import CareContext
from backend.my_agents.care_agent import care_agent


async def run_care_agent(context: CareContext, message: str) -> str:
    """Run the agent with the user's message and return its reply."""
    result = await Runner.run(care_agent, message, context=context, max_turns=6)
    return result.final_output