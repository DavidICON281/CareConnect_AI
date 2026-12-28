"""Sends reminders to the user, alerts family members, and keeps track of open emergencies."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.connection import SessionLocal
from backend.database.models import EmergencyEvent, FamilyContact, Notification
from backend.database.queries import log_call
from backend.services.call_service import safe_call
from backend.services.sms_service import send_sms
from backend.services.telegram_service import send_telegram
from backend.services.real_alerts import real_alerts_allowed


# ---------- Messages to the user ----------

def notify_user(session: Session, user_id: int, user_name: str, text: str) -> None:
    """Save a reminder or message for the user's app to show and speak, and print it for testing."""
    session.add(Notification(user_id=user_id, text=text))
    session.commit()
    print(f"🔔 [To {user_name}] {text}")


def get_new_notifications(session: Session, user_id: int) -> list[Notification]:
    """Return the user's messages that their app has not shown yet, oldest first."""
    statement = (
        select(Notification)
        .where(Notification.user_id == user_id, Notification.delivered_at.is_(None))
        .order_by(Notification.created_at)
    )
    return list(session.scalars(statement))


def mark_delivered(session: Session, notifications: list[Notification]) -> None:
    """Record that these messages have been shown and spoken to the user."""
    for notification in notifications:
        notification.delivered_at = datetime.now()
    session.commit()


# ---------- Family contacts ----------

def get_emergency_contacts(session: Session, user_id: int) -> list[FamilyContact]:
    """Return the user's verified emergency contacts, in the order they should be called."""
    statement = (
        select(FamilyContact)
        .where(
            FamilyContact.user_id == user_id,
            FamilyContact.emergency_order.is_not(None),
            FamilyContact.is_verified.is_(True),
        )
        .order_by(FamilyContact.emergency_order)
    )
    return list(session.scalars(statement))


def alert_carer(session: Session, user_id: int, text: str) -> str | None:
    """Text the first emergency contact about a non-urgent concern, and return their name."""
    contacts = get_emergency_contacts(session, user_id)
    if not contacts:
        return None
    carer = contacts[0]
    send_sms(carer.phone_number, text)
    if real_alerts_allowed(user_id):
        send_telegram(f"💊 {text}")
    return carer.name


# ---------- Emergencies ----------

def get_open_emergency(session: Session, user_id: int) -> EmergencyEvent | None:
    """Return the user's latest emergency that has not been resolved yet, or None."""
    statement = (
        select(EmergencyEvent)
        .where(EmergencyEvent.user_id == user_id, EmergencyEvent.resolved_at.is_(None))
        .order_by(EmergencyEvent.started_at.desc())
    )
    return session.scalars(statement).first()


def resolve_emergencies(session: Session, user_id: int) -> int:
    """Mark all of the user's open emergencies as resolved, and return how many were closed."""
    statement = select(EmergencyEvent).where(
        EmergencyEvent.user_id == user_id, EmergencyEvent.resolved_at.is_(None)
    )
    open_events = list(session.scalars(statement))
    for event in open_events:
        event.resolved_at = datetime.now()
    session.commit()
    return len(open_events)


def start_emergency_alert(user_id: int, user_name: str) -> list[dict]:
    """Record the emergency, text every emergency contact, and return the list of people to call."""
    alert = (
        f"CareConnect alert: {user_name} may need urgent help. "
        "They have been told to call 999. Please check on them now."
    )
    call_list = []
    with SessionLocal() as session:
        session.add(EmergencyEvent(user_id=user_id))
        for contact in get_emergency_contacts(session, user_id):
            send_sms(contact.phone_number, alert)
            if real_alerts_allowed(user_id):
                safe_call(contact.phone_number, alert)
            log_call(session, user_id, contact.id)
            call_list.append({"name": contact.name, "phone": contact.phone_number})
        session.commit()

    if call_list:
        people = ", then ".join(person["name"] for person in call_list)
        calling = f"Calling {people} now."
    else:
        calling = "No emergency contacts are saved."
    if real_alerts_allowed(user_id):
        send_telegram(
        f"🚨 CareConnect emergency ({datetime.now():%H:%M})\n"
        f"{user_name} may need urgent help and has been told to call 999.\n"
        f"{calling} Please check on them now."
    )

    if not call_list:
        return []
    return [{"type": "emergency_calls", "contacts": call_list}]