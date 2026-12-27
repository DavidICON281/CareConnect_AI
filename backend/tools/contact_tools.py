"""Agent tools for looking up the user's family contacts."""

from agents import RunContextWrapper, function_tool

from backend.database.connection import SessionLocal
from backend.database.queries import find_contacts, get_contacts
from backend.memory.session import CareContext


@function_tool
def list_contacts(ctx: RunContextWrapper[CareContext]) -> str:
    """List the people the user can call or message, with their relationship to the user."""
    with SessionLocal() as session:
        contacts = get_contacts(session, ctx.context.user_id)

    if not contacts:
        return "No contacts are saved yet."
    return "\n".join(f"{c.name} ({c.relationship_type})" for c in contacts)


@function_tool
def find_contact(ctx: RunContextWrapper[CareContext], name_or_relationship: str) -> str:
    """Find a saved contact by name or relationship, for example "Susan" or "daughter".

    Args:
        name_or_relationship: The person's name or their relationship to the user.
    """
    with SessionLocal() as session:
        matches = find_contacts(session, ctx.context.user_id, name_or_relationship)

    if not matches:
        return f"No contact found for '{name_or_relationship}'."
    if len(matches) > 1:
        names = ", ".join(f"{c.name} ({c.relationship_type})" for c in matches)
        return f"More than one match: {names}. Ask the user which one they mean."

    contact = matches[0]
    status = "verified" if contact.is_verified else "not verified"
    return (
        f"Found {contact.name}, the user's {contact.relationship_type}. "
        f"Contact id: {contact.id}. Number {status}."
    )