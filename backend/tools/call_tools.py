"""Agent tools for starting phone calls to the user's contacts."""

from agents import RunContextWrapper, function_tool

from backend.database.connection import SessionLocal
from backend.database.queries import get_contact
from backend.memory.session import CareContext


@function_tool
def call_contact(ctx: RunContextWrapper[CareContext], contact_id: int) -> str:
    """Ask the user's phone to start a call to one of their saved contacts.

    First use find_contact to get the contact id. If the user clearly asked to call a known
    person, start the call without asking again. The AI does not take part in the call.

    Args:
        contact_id: The contact id returned by find_contact.
    """
    with SessionLocal() as session:
        contact = get_contact(session, ctx.context.user_id, contact_id)

    if contact is None:
        return "That contact was not found. Use find_contact to look the person up first."
    if not contact.is_verified:
        return (
            f"{contact.name}'s number has not been verified yet, so I cannot call it. "
            "A family member can verify it in My details."
        )

    ctx.context.actions.append(
        {"type": "call", "contact_id": contact.id, "name": contact.name, "phone": contact.phone_number}
    )
    return f"Calling {contact.name} now on the user's phone."