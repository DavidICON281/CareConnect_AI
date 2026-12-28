"""Saves, lists and delivers the personal reminders a user asks for."""

from datetime import datetime, timedelta

from sqlalchemy import select

from backend.database.models import User
from backend.database.reminder_models import PersonalReminder
from backend.services.notification_service import notify_user


def add_reminder(session, user_id: int, text: str, due_at: datetime) -> PersonalReminder:
    """Save a new reminder for this user."""
    reminder = PersonalReminder(user_id=user_id, text=text.strip(), due_at=due_at)
    session.add(reminder)
    session.commit()
    return reminder


def upcoming_reminders(session, user_id: int, now: datetime) -> list[PersonalReminder]:
    """Return this user's reminders that have not happened yet, soonest first."""
    statement = (
        select(PersonalReminder)
        .where(
            PersonalReminder.user_id == user_id,
            PersonalReminder.cancelled_at.is_(None),
            PersonalReminder.delivered_at.is_(None),
            PersonalReminder.due_at > now,
        )
        .order_by(PersonalReminder.due_at)
    )
    return list(session.scalars(statement))


def todays_reminders(session, user_id: int, now: datetime) -> list[PersonalReminder]:
    """Return this user's reminders for today (delivered or not), for the Today list."""
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    statement = (
        select(PersonalReminder)
        .where(
            PersonalReminder.user_id == user_id,
            PersonalReminder.cancelled_at.is_(None),
            PersonalReminder.due_at >= start,
            PersonalReminder.due_at < start + timedelta(days=1),
        )
        .order_by(PersonalReminder.due_at)
    )
    return list(session.scalars(statement))


def cancel_reminder(session, user_id: int, reminder_id: int) -> bool:
    """Cancel one of this user's reminders. Return False if it is not theirs or does not exist."""
    reminder = session.get(PersonalReminder, reminder_id)
    if reminder is None or reminder.user_id != user_id or reminder.cancelled_at is not None:
        return False
    reminder.cancelled_at = datetime.now()
    session.commit()
    return True


def deliver_due_reminders(session, now: datetime) -> int:
    """Say every reminder whose time has come (called by the scheduler each minute). Return how many were sent."""
    statement = select(PersonalReminder).where(
        PersonalReminder.delivered_at.is_(None),
        PersonalReminder.cancelled_at.is_(None),
        PersonalReminder.due_at <= now,
    )
    due = list(session.scalars(statement))
    for reminder in due:
        user = session.get(User, reminder.user_id)
        if user is None:
            continue
        notify_user(session, reminder.user_id, user.preferred_name or user.name, f"Reminder: {reminder.text}")
        reminder.delivered_at = now
    session.commit()
    return len(due)