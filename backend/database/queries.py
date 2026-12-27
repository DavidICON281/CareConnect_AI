"""Reusable database queries, always scoped to a single user."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.database.models import FamilyContact, Medication, MedicationSchedule, User


def get_user(session: Session, user_id: int) -> User | None:
    """Return the user with the given id, or None if not found."""
    return session.get(User, user_id)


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