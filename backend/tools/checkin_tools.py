"""Agent tools for checking on the user's wellbeing."""

from agents import RunContextWrapper, function_tool

from backend.database.connection import SessionLocal
from backend.memory.session import CareContext
from backend.services.notification_service import resolve_emergencies


@function_tool
def confirm_user_is_safe(ctx: RunContextWrapper[CareContext]) -> str:
    """Record that the user has clearly said they are safe after an emergency alert.

    Only use this when the user says they are safe or that help has arrived. Never use it
    if they say they are still hurt, unwell or unable to get up.
    """
    with SessionLocal() as session:
        closed = resolve_emergencies(session, ctx.context.user_id)

    if closed == 0:
        return "There was no open emergency to close."
    return "Recorded that the user is safe. Do not ask about the emergency again."