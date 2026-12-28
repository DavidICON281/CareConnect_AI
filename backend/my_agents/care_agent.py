from agents import ModelSettings
from openai.types.shared import Reasoning
"""The CareConnect agent: its instructions, model and tools."""

from datetime import datetime

from agents import Agent, RunContextWrapper

from backend.config import MODEL_NAME
from backend.database.connection import SessionLocal
from backend.memory.session import CareContext
from backend.prompts.instructions import CARE_AGENT_INSTRUCTIONS
from backend.services.notification_service import get_open_emergency
from backend.tools.appointment_tools import add_appointment, get_appointments
from backend.tools.call_tools import call_contact
from backend.tools.checkin_tools import confirm_user_is_safe
from backend.tools.reminder_tools import cancel_reminder, list_reminders, set_reminder
from backend.tools.contact_tools import find_contact, list_contacts
from backend.tools.medication_tools import confirm_medication, get_medication_schedule
from backend.tools.message_tools import cancel_message, prepare_message, send_prepared_message
from backend.tools.shopping_tools import add_shopping_item, get_shopping_list, remove_shopping_item


def emergency_note(user_id: int, name: str) -> str:
    """Return an urgent instruction if the user has an open emergency, otherwise an empty string."""
    with SessionLocal() as session:
        emergency = get_open_emergency(session, user_id)
    if emergency is None:
        return ""
    return (
        f"URGENT: An emergency alert was raised at {emergency.started_at:%H:%M} on "
        f"{emergency.started_at:%A %d %B}, and {name} has not yet said they are safe.\n"
        "Your FIRST sentence must gently ask whether they are safe now and whether help has arrived.\n"
        "If they say they are safe, use confirm_user_is_safe, then help with their request.\n"
        "If they are still hurt or unwell, tell them to call 999 straight away.\n\n"
    )


def build_instructions(ctx: RunContextWrapper[CareContext], agent: Agent[CareContext]) -> str:
    """Build the agent's instructions, with an urgent note first if there is an open emergency."""
    now = datetime.now()
    name = ctx.context.user_name
    return (
        emergency_note(ctx.context.user_id, name)
        + f"{CARE_AGENT_INSTRUCTIONS}\n\n"
        + f"You are helping {name}.\n"
        + f"Today is {now:%A %d %B %Y} ({now:%Y-%m-%d}) and the time is {now:%H:%M}."
    )


care_agent = Agent[CareContext](
    name="CareConnect",
    instructions=build_instructions,
    model=MODEL_NAME,
    model_settings=ModelSettings(reasoning=Reasoning(effort="low")),
    tools=[
        list_contacts,
        find_contact,
        call_contact,
        prepare_message,
        send_prepared_message,
        cancel_message,
        get_medication_schedule,
        confirm_medication,
        get_appointments,
        add_appointment,
        get_shopping_list,
        add_shopping_item,
        remove_shopping_item,
        confirm_user_is_safe,
        set_reminder,
        list_reminders,
        cancel_reminder,
    ],
)