"""Agent tools for personal reminders (alarms) that CareConnect says out loud at the chosen time."""

from datetime import datetime

from agents import RunContextWrapper, function_tool

from backend.database.connection import SessionLocal
from backend.memory.session import CareContext
from backend.services.personal_reminders import add_reminder, cancel_reminder as cancel_saved_reminder, upcoming_reminders


@function_tool
def set_reminder(ctx: RunContextWrapper[CareContext], when: str, text: str) -> str:
    """Set a reminder (an alarm) that CareConnect will say out loud at a date and time.

    Use this when the user asks to be reminded about something or asks for an alarm.
    Work out the date from today's date. If the user has not said a time, ask them what time first.

    Args:
        when: The date and time of the reminder, in the format YYYY-MM-DD HH:MM, for example 2026-12-29 10:00.
        text: What to remind them about, in a few words, for example "buy bread".
    """
    try:
        due_at = datetime.strptime(when.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        return "The date or time was not understood. Ask the user again for the day and time."
    if due_at <= datetime.now():
        return "That time has already passed. Ask the user for a time in the future."
    if not text.strip():
        return "Ask the user what the reminder is for."

    with SessionLocal() as session:
        add_reminder(session, ctx.context.user_id, text, due_at)
    return f"Reminder set for {due_at:%A %d %B at %H:%M}: {text.strip()}. Tell the user the day and time."


@function_tool
def list_reminders(ctx: RunContextWrapper[CareContext]) -> str:
    """List the user's upcoming reminders, with their numbers, so one can be cancelled if asked."""
    with SessionLocal() as session:
        reminders = upcoming_reminders(session, ctx.context.user_id, datetime.now())
    if not reminders:
        return "There are no reminders set."
    return "\n".join(f"Reminder {r.id}: {r.text}, on {r.due_at:%A %d %B at %H:%M}" for r in reminders)


@function_tool
def cancel_reminder(ctx: RunContextWrapper[CareContext], reminder_id: int) -> str:
    """Cancel one of the user's reminders. Use list_reminders first to find its number.

    Args:
        reminder_id: The number of the reminder to cancel.
    """
    with SessionLocal() as session:
        cancelled = cancel_saved_reminder(session, ctx.context.user_id, reminder_id)
    if not cancelled:
        return "That reminder was not found."
    return "The reminder has been cancelled."