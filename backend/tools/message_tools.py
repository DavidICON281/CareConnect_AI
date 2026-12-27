"""Agent tools for preparing, approving and sending text messages to the user's contacts."""

from agents import RunContextWrapper, function_tool

from backend.database.connection import SessionLocal
from backend.database.queries import (
    create_message_draft,
    get_contact,
    get_message_draft,
    set_message_status,
)
from backend.memory.session import CareContext
from backend.services.sms_service import send_sms


@function_tool
def prepare_message(ctx: RunContextWrapper[CareContext], contact_id: int, text: str) -> str:
    """Write a text message to one of the user's contacts and save it as a draft. Nothing is sent yet.

    First use find_contact to get the contact id. After this, read the exact message back to
    the user and ask whether to send it.

    Args:
        contact_id: The contact id returned by find_contact.
        text: The full message, short and friendly, written in the user's voice.
    """
    with SessionLocal() as session:
        contact = get_contact(session, ctx.context.user_id, contact_id)
        if contact is None:
            return "That contact was not found. Use find_contact to look the person up first."
        if not contact.is_verified:
            return f"{contact.name}'s number has not been verified yet, so a message cannot be sent."
        draft = create_message_draft(session, ctx.context.user_id, contact.id, text.strip())

    return (
        f"Draft {draft.id} saved but NOT sent. Read this exact message to the user and ask "
        f'if they want to send it to {contact.name}: "{draft.body}"'
    )


@function_tool
def send_prepared_message(ctx: RunContextWrapper[CareContext], draft_id: int) -> str:
    """Send a draft message, but only after the user has clearly said yes in their latest reply.

    Args:
        draft_id: The draft number returned by prepare_message.
    """
    with SessionLocal() as session:
        draft = get_message_draft(session, ctx.context.user_id, draft_id)
        if draft is None:
            return "There is no unsent draft with that number."
        if draft.created_at >= ctx.context.run_started_at:
            return "The user has not approved this draft yet. Read it to them and wait for their answer."

        contact = get_contact(session, ctx.context.user_id, draft.contact_id)
        if contact is None or not contact.is_verified:
            set_message_status(session, draft, "failed")
            return "The message could not be sent because the contact is missing or not verified."

        sent = send_sms(contact.phone_number, draft.body)
        set_message_status(session, draft, "sent" if sent else "failed")

    if sent:
        return f"The message was sent to {contact.name}."
    return f"Sorry, the message to {contact.name} could not be sent. Please try again later."


@function_tool
def cancel_message(ctx: RunContextWrapper[CareContext], draft_id: int) -> str:
    """Cancel a draft message when the user says no or changes their mind.

    Args:
        draft_id: The draft number returned by prepare_message.
    """
    with SessionLocal() as session:
        draft = get_message_draft(session, ctx.context.user_id, draft_id)
        if draft is None:
            return "There is no unsent draft with that number."
        set_message_status(session, draft, "cancelled")
    return "The draft was cancelled. Nothing was sent."