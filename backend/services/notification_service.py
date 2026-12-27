"""Sends reminders to the user, alerts family members, and keeps track of open emergencies."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.connection import SessionLocal
from backend.database.models import EmergencyEvent, FamilyContact
from backend.database.queries import log_call
from backend.services.sms_service import send_sms


# ---------- Messages to the user ----------

def notify_user(user_name: str, text: str) -> None:
    """Deliver a reminder or message to the user.

    Demo mode: the message is printed. The voice service and the mobile app will speak
    it and show it on the phone later, without any other part of the system changing.
    """
    print(f"🔔 [To {user_name}] {text}")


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
            log_call(session, user_id, contact.id)
            call_list.append({"name": contact.name, "phone": contact.phone_number})
        session.commit()

    if not call_list:
        return []
    return [{"type": "emergency_calls", "contacts": call_list}]