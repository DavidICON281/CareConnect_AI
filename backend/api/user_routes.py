"""Endpoints for a user's own details, used by the setup form and the family dashboard."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.dependencies import get_current_user
from backend.database.connection import get_db
from backend.database.models import FamilyContact, Medication, User
from backend.database.queries import (
    add_contact,
    add_medication,
    get_contacts,
    get_medication,
    get_medications,
    stop_medication,
    update_medication,
)
from backend.safety.validation import normalise_time, normalise_uk_phone

router = APIRouter(prefix="/me", tags=["my details"])


# ---------- Contacts ----------

class ContactIn(BaseModel):
    """A contact entered on the setup form."""

    name: str = Field(min_length=1, max_length=100)
    relationship: str = Field(min_length=1, max_length=50)
    phone_number: str = Field(min_length=7, max_length=20)


class ContactOut(BaseModel):
    """A contact shown back on screen. The phone number is not included."""

    id: int
    name: str
    relationship: str
    is_verified: bool


def to_contact_out(contact: FamilyContact) -> ContactOut:
    """Convert a database contact into the shape shown on screen."""
    return ContactOut(
        id=contact.id,
        name=contact.name,
        relationship=contact.relationship_type,
        is_verified=contact.is_verified,
    )


@router.get("/contacts", response_model=list[ContactOut])
def list_my_contacts(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ContactOut]:
    """Show the logged-in user's contacts."""
    return [to_contact_out(c) for c in get_contacts(db, user.id)]


@router.post("/contacts", response_model=ContactOut, status_code=status.HTTP_201_CREATED)
def add_my_contact(
    body: ContactIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ContactOut:
    """Add a contact for the logged-in user."""
    phone = normalise_uk_phone(body.phone_number)
    if phone is None:
        raise HTTPException(status_code=422, detail="Please enter a valid UK phone number.")

    contact = add_contact(db, user.id, body.name.strip(), body.relationship.strip().lower(), phone)
    return to_contact_out(contact)


# ---------- Medications ----------

class MedicationIn(BaseModel):
    """A medicine entered on the setup form, copied from the prescription label."""

    name: str = Field(min_length=1, max_length=100)
    dose: str = Field(min_length=1, max_length=100)
    instructions: str | None = Field(default=None, max_length=255)
    times: list[str] = Field(min_length=1, max_length=6)


class MedicationUpdate(BaseModel):
    """Changes to a medicine. Only the fields that are sent are changed."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    dose: str | None = Field(default=None, min_length=1, max_length=100)
    instructions: str | None = Field(default=None, max_length=255)
    times: list[str] | None = Field(default=None, min_length=1, max_length=6)


class MedicationOut(BaseModel):
    """A medicine shown back on screen."""

    id: int
    name: str
    dose: str
    instructions: str | None
    times: list[str]


def to_medication_out(medication: Medication) -> MedicationOut:
    """Convert a database medicine into the shape shown on screen."""
    return MedicationOut(
        id=medication.id,
        name=medication.name,
        dose=medication.dose,
        instructions=medication.instructions,
        times=[s.time_of_day for s in medication.schedules],
    )


def clean_times(raw_times: list[str]) -> list[str]:
    """Check every time is a real 24-hour time and remove repeats."""
    cleaned = []
    for raw in raw_times:
        time = normalise_time(raw)
        if time is None:
            raise HTTPException(
                status_code=422, detail=f"'{raw}' is not a valid time. Use 24-hour format, like 09:00."
            )
        cleaned.append(time)
    return sorted(set(cleaned))


def find_my_medication(db: Session, user: User, medication_id: int) -> Medication:
    """Return one of the user's current medicines, or stop with 404 if it is not found."""
    medication = get_medication(db, user.id, medication_id)
    if medication is None or not medication.is_active:
        raise HTTPException(status_code=404, detail="Medicine not found.")
    return medication


@router.get("/medications", response_model=list[MedicationOut])
def list_my_medications(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[MedicationOut]:
    """Show the logged-in user's current medicines and their times."""
    return [to_medication_out(m) for m in get_medications(db, user.id)]


@router.post("/medications", response_model=MedicationOut, status_code=status.HTTP_201_CREATED)
def add_my_medication(
    body: MedicationIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> MedicationOut:
    """Add a medicine for the logged-in user."""
    medication = add_medication(
        db, user.id, body.name.strip(), body.dose.strip(), body.instructions, clean_times(body.times)
    )
    return to_medication_out(medication)


@router.patch("/medications/{medication_id}", response_model=MedicationOut)
def change_my_medication(
    medication_id: int,
    body: MedicationUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationOut:
    """Change a medicine's details or times."""
    medication = find_my_medication(db, user, medication_id)
    times = clean_times(body.times) if body.times is not None else None
    medication = update_medication(
        db, medication, name=body.name, dose=body.dose, instructions=body.instructions, times=times
    )
    return to_medication_out(medication)


@router.delete("/medications/{medication_id}", status_code=status.HTTP_204_NO_CONTENT)
def stop_my_medication(
    medication_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    """Stop a medicine. It is kept in the history but no longer reminded."""
    medication = find_my_medication(db, user, medication_id)
    stop_medication(db, medication)