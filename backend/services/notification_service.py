"""Alerts family members when the user may need urgent help."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.connection import SessionLocal
from backend.database.models import FamilyContact
from backend.database.queries import log_call
from backend.services.sms_service import send_sms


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


def start_emergency_alert(user_id: int, user_name: str) -> list[dict]:
    """Text every emergency contact and return the list of people to call, in order."""
    alert = (
        f"CareConnect alert: {user_name} may need urgent help. "
        "They have been told to call 999. Please check on them now."
    )
    call_list = []
    with SessionLocal() as session:
        for contact in get_emergency_contacts(session, user_id):
            send_sms(contact.phone_number, alert)
            log_call(session, user_id, contact.id)
            call_list.append({"name": contact.name, "phone": contact.phone_number})

    if not call_list:
        return []
    return [{"type": "emergency_calls", "contacts": call_list}]