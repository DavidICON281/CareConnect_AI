"""Reusable database queries, always scoped to a single user."""

from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.database.models import (
    Appointment,
    CommunicationLog,
    FamilyContact,
    Medication,
    MedicationSchedule,
    Preference,
    ShoppingItem,
    User,
)


def get_user(session: Session, user_id: int) -> User | None:
    """Return the user with the given id, or None if not found."""
    return session.get(User, user_id)


# ---------- Profile ----------

def update_profile(session: Session, user: User, changes: dict) -> User:
    """Change the user's name or preferred name. Only the given fields are changed."""
    for field, value in changes.items():
        setattr(user, field, value)
    session.commit()
    return user


# ---------- Contacts ----------

def get_contacts(session: Session, user_id: int) -> list[FamilyContact]:
    """Return all contacts that belong to the given user."""
    statement = (
        select(FamilyContact)
        .where(FamilyContact.user_id == user_id)
        .order_by(FamilyContact.name)
    )
    return list(session.scalars(statement))


def find_contacts(session: Session, user_id: int, search: str) -> list[FamilyContact]:
    """Find the user's contacts whose name or relationship matches the search text."""
    pattern = f"%{search.strip()}%"
    statement = select(FamilyContact).where(
        FamilyContact.user_id == user_id,
        or_(
            FamilyContact.name.ilike(pattern),
            FamilyContact.relationship_type.ilike(pattern),
        ),
    )
    return list(session.scalars(statement))


def get_contact(session: Session, user_id: int, contact_id: int) -> FamilyContact | None:
    """Return one of the user's contacts, or None if it is not theirs or does not exist."""
    statement = select(FamilyContact).where(
        FamilyContact.id == contact_id, FamilyContact.user_id == user_id
    )
    return session.scalar(statement)


def add_contact(
    session: Session, user_id: int, name: str, relationship_type: str, phone_number: str
) -> FamilyContact:
    """Save a new contact for the given user. New numbers start as not verified."""
    contact = FamilyContact(
        user_id=user_id,
        name=name,
        relationship_type=relationship_type,
        phone_number=phone_number,
        is_verified=False,
    )
    session.add(contact)
    session.commit()
    return contact


def update_contact(session: Session, contact: FamilyContact, changes: dict) -> FamilyContact:
    """Change only the given details. A new phone number must be verified again."""
    if "phone_number" in changes and changes["phone_number"] != contact.phone_number:
        contact.is_verified = False
    for field, value in changes.items():
        setattr(contact, field, value)
    session.commit()
    return contact


def delete_contact(session: Session, contact: FamilyContact) -> None:
    """Remove a contact from the user's list."""
    session.delete(contact)
    session.commit()


# ---------- Medications ----------

def get_medications(session: Session, user_id: int) -> list[Medication]:
    """Return the user's current medicines, in name order."""
    statement = (
        select(Medication)
        .where(Medication.user_id == user_id, Medication.is_active.is_(True))
        .order_by(Medication.name)
    )
    return list(session.scalars(statement))


def get_medication(session: Session, user_id: int, medication_id: int) -> Medication | None:
    """Return one of the user's medicines, or None if it is not theirs or does not exist."""
    statement = select(Medication).where(
        Medication.id == medication_id, Medication.user_id == user_id
    )
    return session.scalar(statement)


def add_medication(
    session: Session,
    user_id: int,
    name: str,
    dose: str,
    instructions: str | None,
    times: list[str],
) -> Medication:
    """Save a new medicine with its daily times."""
    medication = Medication(
        user_id=user_id,
        name=name,
        dose=dose,
        instructions=instructions,
        schedules=[MedicationSchedule(time_of_day=t) for t in sorted(times)],
    )
    session.add(medication)
    session.commit()
    return medication


def update_medication(
    session: Session,
    medication: Medication,
    name: str | None = None,
    dose: str | None = None,
    instructions: str | None = None,
    times: list[str] | None = None,
) -> Medication:
    """Change only the details that were given. New times replace the old ones."""
    if name is not None:
        medication.name = name
    if dose is not None:
        medication.dose = dose
    if instructions is not None:
        medication.instructions = instructions
    if times is not None:
        medication.schedules = [MedicationSchedule(time_of_day=t) for t in sorted(times)]
    session.commit()
    return medication


def stop_medication(session: Session, medication: Medication) -> None:
    """Mark a medicine as no longer taken. It is kept for the history, not deleted."""
    medication.is_active = False
    session.commit()


# ---------- Appointments ----------

def get_appointments(session: Session, user_id: int) -> list[Appointment]:
    """Return the user's appointments, earliest first."""
    statement = (
        select(Appointment)
        .where(Appointment.user_id == user_id)
        .order_by(Appointment.starts_at)
    )
    return list(session.scalars(statement))


def get_appointment(session: Session, user_id: int, appointment_id: int) -> Appointment | None:
    """Return one of the user's appointments, or None if it is not theirs or does not exist."""
    statement = select(Appointment).where(
        Appointment.id == appointment_id, Appointment.user_id == user_id
    )
    return session.scalar(statement)


def add_appointment(
    session: Session,
    user_id: int,
    title: str,
    starts_at: datetime,
    location: str | None,
    notes: str | None,
) -> Appointment:
    """Save a new appointment for the user."""
    appointment = Appointment(
        user_id=user_id, title=title, starts_at=starts_at, location=location, notes=notes
    )
    session.add(appointment)
    session.commit()
    return appointment


def update_appointment(
    session: Session,
    appointment: Appointment,
    title: str | None = None,
    starts_at: datetime | None = None,
    location: str | None = None,
    notes: str | None = None,
) -> Appointment:
    """Change only the details that were given, for example a new date and time."""
    if title is not None:
        appointment.title = title
    if starts_at is not None:
        appointment.starts_at = starts_at
    if location is not None:
        appointment.location = location
    if notes is not None:
        appointment.notes = notes
    session.commit()
    return appointment


def delete_appointment(session: Session, appointment: Appointment) -> None:
    """Remove an appointment from the user's records. This does not cancel it with the GP or hospital."""
    session.delete(appointment)
    session.commit()


# ---------- Shopping list ----------

def get_shopping_items(session: Session, user_id: int) -> list[ShoppingItem]:
    """Return the user's shopping list, oldest item first."""
    statement = (
        select(ShoppingItem)
        .where(ShoppingItem.user_id == user_id)
        .order_by(ShoppingItem.added_at, ShoppingItem.id)
    )
    return list(session.scalars(statement))


def get_shopping_item(session: Session, user_id: int, item_id: int) -> ShoppingItem | None:
    """Return one of the user's shopping items, or None if it is not theirs or does not exist."""
    statement = select(ShoppingItem).where(
        ShoppingItem.id == item_id, ShoppingItem.user_id == user_id
    )
    return session.scalar(statement)


def add_shopping_item(
    session: Session, user_id: int, name: str, quantity: str | None
) -> ShoppingItem:
    """Add one item to the user's shopping list."""
    item = ShoppingItem(user_id=user_id, name=name, quantity=quantity)
    session.add(item)
    session.commit()
    return item


def remove_shopping_item(session: Session, item: ShoppingItem) -> None:
    """Take one item off the shopping list."""
    session.delete(item)
    session.commit()


def clear_shopping_list(session: Session, user_id: int) -> None:
    """Remove every item from the user's shopping list."""
    for item in get_shopping_items(session, user_id):
        session.delete(item)
    session.commit()


# ---------- Preferences ----------

def get_or_create_preferences(session: Session, user_id: int) -> Preference:
    """Return the user's preferences, creating default ones the first time."""
    preferences = session.scalar(select(Preference).where(Preference.user_id == user_id))
    if preferences is None:
        preferences = Preference(user_id=user_id, speech_speed="normal", volume="normal")
        session.add(preferences)
        session.commit()
    return preferences


def update_preferences(session: Session, preferences: Preference, changes: dict) -> Preference:
    """Change only the preferences that were given."""
    for field, value in changes.items():
        setattr(preferences, field, value)
    session.commit()
    return preferences


# ---------- Messages and calls ----------

def create_message_draft(
    session: Session, user_id: int, contact_id: int, body: str
) -> CommunicationLog:
    """Save a text message as a draft. It is not sent until the user approves it."""
    draft = CommunicationLog(
        user_id=user_id, contact_id=contact_id, kind="sms", body=body, status="draft"
    )
    session.add(draft)
    session.commit()
    return draft


def get_message_draft(session: Session, user_id: int, draft_id: int) -> CommunicationLog | None:
    """Return one of the user's unsent drafts, or None if it is not found."""
    statement = select(CommunicationLog).where(
        CommunicationLog.id == draft_id,
        CommunicationLog.user_id == user_id,
        CommunicationLog.status == "draft",
    )
    return session.scalar(statement)


def set_message_status(session: Session, log: CommunicationLog, status: str) -> CommunicationLog:
    """Record what happened to a message: sent, failed or cancelled."""
    log.status = status
    if status == "sent":
        log.sent_at = datetime.now()
    session.commit()
    return log


def log_call(session: Session, user_id: int, contact_id: int) -> CommunicationLog:
    """Record that a call was started from CareConnect."""
    log = CommunicationLog(
        user_id=user_id, contact_id=contact_id, kind="call", status="requested"
    )
    session.add(log)
    session.commit()
    return log