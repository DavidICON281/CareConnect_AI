"""The CareConnect agent: its instructions, model and tools."""

from datetime import datetime

from agents import Agent, RunContextWrapper

from backend.config import MODEL_NAME
from backend.memory.session import CareContext
from backend.prompts.instructions import CARE_AGENT_INSTRUCTIONS
from backend.tools.appointment_tools import add_appointment, get_appointments
from backend.tools.call_tools import call_contact
from backend.tools.contact_tools import find_contact, list_contacts
from backend.tools.medication_tools import get_medication_schedule
from backend.tools.message_tools import cancel_message, prepare_message, send_prepared_message
from backend.tools.shopping_tools import add_shopping_item, get_shopping_list, remove_shopping_item


def build_instructions(ctx: RunContextWrapper[CareContext], agent: Agent[CareContext]) -> str:
    """Add the user's name and the current date and time to the agent's instructions."""
    now = datetime.now()
    return (
        f"{CARE_AGENT_INSTRUCTIONS}\n\n"
        f"You are helping {ctx.context.user_name}.\n"
        f"Today is {now:%A %d %B %Y} ({now:%Y-%m-%d}) and the time is {now:%H:%M}."
    )


care_agent = Agent[CareContext](
    name="CareConnect",
    instructions=build_instructions,
    model=MODEL_NAME,
    tools=[
        list_contacts,
        find_contact,
        call_contact,
        prepare_message,
        send_prepared_message,
        cancel_message,
        get_medication_schedule,
        get_appointments,
        add_appointment,
        get_shopping_list,
        add_shopping_item,
        remove_shopping_item,
    ],
)