"""Agent tools for preparing, approving and sending text messages to the user's contacts."""

import unicodedata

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
from backend.services.telegram_service import send_telegram, telegram_is_enabled
from backend.services.real_alerts import real_alerts_allowed


def is_english_text(text: str) -> bool:
    """True when every letter in the text is a Latin (English) letter. Numbers, emoji and punctuation are fine."""
    return all("LATIN" in unicodedata.name(character, "") for character in text if character.isalpha())


@function_tool
def prepare_message(ctx: RunContextWrapper[CareContext], contact_id: int, text: str) -> str:
    """Write a NEW text message to one of the user's contacts and save it as a draft. Nothing is sent yet.

    Use this only when the user asks to send a new message. If a draft is already waiting and
    the user says "yes", "send it" or similar, do NOT call this again: call send_prepared_message
    with that draft's number instead.

    First use find_contact to get the contact id. After this, read the exact message back to
    the user and ask whether to send it.

    Args:
        contact_id: The contact id returned by find_contact.
        text: The full message in British English only, short and friendly, written in the user's voice.
    """
    message = text.strip()
    if not is_english_text(message):
        return "Write the message again using English words only, then read it to the user."

    with SessionLocal() as session:
        contact = get_contact(session, ctx.context.user_id, contact_id)
        if contact is None:
            return "That contact was not found. Use find_contact to look the person up first."
        if not contact.is_verified:
            return f"{contact.name}'s number has not been verified yet, so a message cannot be sent."
        draft = create_message_draft(session, ctx.context.user_id, contact.id, message)

    return (
        f"Draft {draft.id} saved but NOT sent. Read this exact message to the user and ask "
        f'if they want to send it to {contact.name}: "{draft.body}". '
        f"If they say yes, call send_prepared_message with draft_id={draft.id}."
    )


@function_tool
def send_prepared_message(ctx: RunContextWrapper[CareContext], draft_id: int) -> str:
    """Send the waiting draft message after the user has clearly said yes in their latest reply.

    Use the draft number from the most recent prepare_message result. Do not write a new draft.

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

        if not telegram_is_enabled() or not real_alerts_allowed(ctx.context.user_id):
            # Public demo: nothing leaves the app, so the reply says so honestly.
            send_sms(contact.phone_number, draft.body)
            set_message_status(session, draft, "sent")
            return (
                f"Done. Tell the user this is demo mode: in the full version, {contact.name} "
                "would get this message on their phone."
            )

        sent_by_text = send_sms(contact.phone_number, draft.body)
        sent_by_telegram = send_telegram(
            f"📩 Message from {ctx.context.user_name} to {contact.name}:\n\"{draft.body}\""
        )
        sent = sent_by_text or sent_by_telegram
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