"""The CareConnect agent definition."""

from agents import Agent, RunContextWrapper

from backend.config import MODEL_NAME
from backend.memory.session import CareContext
from backend.prompts.instructions import CARE_AGENT_INSTRUCTIONS
from backend.tools.contact_tools import find_contact, list_contacts


def build_instructions(ctx: RunContextWrapper[CareContext], agent: Agent[CareContext]) -> str:
    """Add the user's name to the base instructions for each run."""
    return f"{CARE_AGENT_INSTRUCTIONS}\nYou are helping {ctx.context.user_name}."


care_agent = Agent[CareContext](
    name="CareConnect",
    instructions=build_instructions,
    model=MODEL_NAME,
    tools=[list_contacts, find_contact],
)