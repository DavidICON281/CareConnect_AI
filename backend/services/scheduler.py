"""Background scheduler: sends medicine, appointment, briefing and check-in reminders on time."""

import argparse
from datetime import datetime, timedelta

from apscheduler.schedulers.blocking import BlockingScheduler
from backend.services.personal_reminders import deliver_due_reminders
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.connection import SessionLocal
from backend.database.models import (
    Appointment,
    Medication,
    MedicationLog,
    MedicationSchedule,
    Preference,
    Reminder,
    User,
)
from backend.services.notification_service import alert_carer, notify_user

REMIND_AGAIN_AFTER = timedelta(minutes=30)
ALERT_FAMILY_AFTER = timedelta(minutes=60)


def display_name(user: User) -> str:
    """Return the name CareConnect uses when talking to the user."""
    return user.preferred_name or user.name


def tell_user(session: Session, user: User, text: str) -> None:
    """Send a message to the user's app."""
    notify_user(session, user.id, display_name(user), text)


def send_once(session: Session, user: User, kind: str, ref_id: int | None, due_at: datetime, text: str) -> None:
    """Send a reminder, unless this exact reminder has already been sent."""
    statement = select(Reminder).where(
        Reminder.user_id == user.id,
        Reminder.kind == kind,
        Reminder.ref_id == ref_id,
        Reminder.due_at == due_at,
    )
    if session.scalars(statement).first() is not None:
        return
    tell_user(session, user, text)
    session.add(Reminder(user_id=user.id, kind=kind, ref_id=ref_id, due_at=due_at))
    session.commit()


# ---------- Medicines ----------

def medicine_text(medication: Medication) -> str:
    """Write a medicine reminder from the details saved in the database."""
    extra = f", {medication.instructions}" if medication.instructions else ""
    return (
        f"It's time for your {medication.name}, {medication.dose}{extra}. "
        "Please tell me when you have taken it."
    )


def remind_medicines(session: Session, now: datetime) -> None:
    """Remind users about every medicine that is due at this minute."""
    statement = (
        select(Medication)
        .join(MedicationSchedule)
        .where(MedicationSchedule.time_of_day == now.strftime("%H:%M"), Medication.is_active.is_(True))
    )
    for medication in session.scalars(statement).all():
        already_logged = session.scalars(
            select(MedicationLog).where(
                MedicationLog.medication_id == medication.id, MedicationLog.due_at == now
            )
        ).first()
        user = session.get(User, medication.user_id)
        if already_logged or user is None:
            continue
        tell_user(session, user, medicine_text(medication))
        session.add(MedicationLog(user_id=user.id, medication_id=medication.id, due_at=now))
        session.commit()


def follow_up_medicines(session: Session, now: datetime) -> None:
    """Remind again after 30 minutes, then tell a family member after 60, if a dose is not confirmed."""
    for log in session.scalars(select(MedicationLog).where(MedicationLog.status == "reminded")).all():
        medication = session.get(Medication, log.medication_id)
        user = session.get(User, log.user_id)
        if medication is None or user is None:
            continue
        waited = now - log.due_at

        if waited >= ALERT_FAMILY_AFTER:
            text = (
                f"CareConnect: {display_name(user)} has not confirmed their {medication.name} due at "
                f"{log.due_at:%H:%M}. You may want to check in with them. This is not an emergency."
            )
            carer = alert_carer(session, user.id, text)
            log.status = "missed"
            log.family_alerted = carer is not None
            session.commit()
        elif waited >= REMIND_AGAIN_AFTER and log.reminder_count == 1:
            tell_user(session, user, f"Just a gentle reminder: have you taken your {medication.name}?")
            log.reminder_count = 2
            session.commit()


# ---------- Appointments ----------

def remind_appointments(session: Session, now: datetime) -> None:
    """Remind users the day before and one hour before each appointment."""
    statement = select(Appointment).where(
        Appointment.starts_at > now, Appointment.starts_at <= now + timedelta(days=1)
    )
    for appointment in session.scalars(statement).all():
        user = session.get(User, appointment.user_id)
        if user is None:
            continue
        place = f" at {appointment.location}" if appointment.location else ""
        at_time = appointment.starts_at.strftime("%H:%M")

        if appointment.starts_at - now <= timedelta(hours=1):
            text = f"Your {appointment.title} appointment is in less than an hour, at {at_time}{place}."
            send_once(session, user, "appointment_hour", appointment.id, appointment.starts_at, text)
        else:
            day = "today" if appointment.starts_at.date() == now.date() else "tomorrow"
            text = f"Reminder: {day} at {at_time} you have your {appointment.title}{place}."
            send_once(session, user, "appointment_day", appointment.id, appointment.starts_at, text)


# ---------- Daily routine ----------

def briefing_text(session: Session, user: User, now: datetime) -> str:
    """Write the morning briefing: today's date, medicines and appointments."""
    parts = [f"Good morning {display_name(user)}. Today is {now:%A %d %B}."]

    medications = session.scalars(
        select(Medication).where(Medication.user_id == user.id, Medication.is_active.is_(True))
    ).all()
    medicine_times = [
        f"{m.name} at {', '.join(s.time_of_day for s in m.schedules)}" for m in medications if m.schedules
    ]
    if medicine_times:
        parts.append("Your medicines today: " + "; ".join(medicine_times) + ".")

    appointments = [
        a
        for a in session.scalars(select(Appointment).where(Appointment.user_id == user.id)).all()
        if a.starts_at.date() == now.date()
    ]
    if appointments:
        parts.append("You have " + ", ".join(f"{a.title} at {a.starts_at:%H:%M}" for a in appointments) + ".")
    else:
        parts.append("You have no appointments today.")
    return " ".join(parts)


def remind_routine(session: Session, now: datetime) -> None:
    """Send each user's morning briefing and evening check-in at the times they chose."""
    time_now = now.strftime("%H:%M")
    today = now.replace(hour=0, minute=0)
    for preference in session.scalars(select(Preference)).all():
        user = session.get(User, preference.user_id)
        if user is None:
            continue
        if preference.daily_briefing_time == time_now:
            send_once(session, user, "briefing", None, today, briefing_text(session, user, now))
        if preference.check_in_time == time_now:
            text = f"Hello {display_name(user)}, is everything alright this evening? Do you need anything?"
            send_once(session, user, "check_in", None, today, text)


# ---------- Running the scheduler ----------

def run_checks(now: datetime | None = None) -> None:
    """Run every reminder check once. The scheduler calls this at the start of every minute."""
    now = (now or datetime.now()).replace(second=0, microsecond=0)
    with SessionLocal() as session:
        remind_medicines(session, now)
        follow_up_medicines(session, now)
        remind_appointments(session, now)
        remind_routine(session, now)
        deliver_due_reminders(session, now)


def start() -> None:
    """Keep running and check for reminders every minute until stopped."""
    scheduler = BlockingScheduler()
    scheduler.add_job(run_checks, "cron", second=0)
    print("CareConnect scheduler is running. Press Ctrl + C to stop.")
    try:
        scheduler.start()
    except KeyboardInterrupt:
        print("\nScheduler stopped.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the CareConnect reminder scheduler.")
    parser.add_argument("--at", help='Run the checks once as if it were this time, for example "2026-12-28 08:00".')
    args = parser.parse_args()

    if args.at:
        run_checks(datetime.strptime(args.at, "%Y-%m-%d %H:%M"))
    else:
        start()