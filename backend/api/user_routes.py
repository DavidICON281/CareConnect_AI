"""Endpoints for a user's own details, used by the setup form and the family dashboard."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.dependencies import get_current_user
from backend.database.connection import get_db
from backend.database.models import (
    Appointment,
    FamilyContact,
    Medication,
    Preference,
    ShoppingItem,
    User,
)
from backend.database.queries import (
    add_appointment,
    add_contact,
    add_medication,
    add_shopping_item,
    clear_shopping_list,
    delete_appointment,
    delete_contact,
    get_appointment,
    get_appointments,
    get_contact,
    get_contacts,
    get_medication,
    get_medications,
    get_or_create_preferences,
    get_shopping_item,
    get_shopping_items,
    remove_shopping_item,
    stop_medication,
    update_appointment,
    update_contact,
    update_medication,
    update_preferences,
    update_profile,
)
from backend.safety.validation import normalise_time, normalise_uk_phone

router = APIRouter(prefix="/me", tags=["my details"])


def clean_time(raw: str) -> str:
    """Check one time is a real 24-hour time, or stop with a clear message."""
    time = normalise_time(raw)
    if time is None:
        raise HTTPException(
            status_code=422, detail=f"'{raw}' is not a valid time. Use 24-hour format, like 09:00."
        )
    return time


def clean_phone(raw: str) -> str:
    """Check a UK phone number, or stop with a clear message."""
    phone = normalise_uk_phone(raw)
    if phone is None:
        raise HTTPException(status_code=422, detail="Please enter a valid UK phone number.")
    return phone


# ---------- Profile (page 1) ----------

class ProfileOut(BaseModel):
    """The user's own details shown on screen."""

    id: int
    name: str
    preferred_name: str | None
    email: str


class ProfileUpdate(BaseModel):
    """Changes to the user's name. Only the fields that are sent are changed."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    preferred_name: str | None = Field(default=None, min_length=1, max_length=50)


def to_profile_out(user: User) -> ProfileOut:
    """Convert a database user into the shape shown on screen."""
    return ProfileOut(id=user.id, name=user.name, preferred_name=user.preferred_name, email=user.email)


@router.get("/profile", response_model=ProfileOut)
def show_my_profile(user: User = Depends(get_current_user)) -> ProfileOut:
    """Show the logged-in user's details."""
    return to_profile_out(user)


@router.patch("/profile", response_model=ProfileOut)
def change_my_profile(
    body: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ProfileOut:
    """Change the logged-in user's name or what CareConnect calls them."""
    changes = body.model_dump(exclude_unset=True)
    return to_profile_out(update_profile(db, user, changes))


# ---------- Contacts (page 2) ----------

class ContactIn(BaseModel):
    """A contact entered on the setup form."""

    name: str = Field(min_length=1, max_length=100)
    relationship: str = Field(min_length=1, max_length=50)
    phone_number: str = Field(min_length=7, max_length=20)


class ContactUpdate(BaseModel):
    """Changes to a contact. Only the fields that are sent are changed."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    relationship: str | None = Field(default=None, min_length=1, max_length=50)
    phone_number: str | None = Field(default=None, min_length=7, max_length=20)
    emergency_order: int | None = Field(default=None, ge=1, le=10)


class ContactOut(BaseModel):
    """A contact shown back on screen. The phone number is not included."""

    id: int
    name: str
    relationship: str
    is_verified: bool
    emergency_order: int | None


def to_contact_out(contact: FamilyContact) -> ContactOut:
    """Convert a database contact into the shape shown on screen."""
    return ContactOut(
        id=contact.id,
        name=contact.name,
        relationship=contact.relationship_type,
        is_verified=contact.is_verified,
        emergency_order=contact.emergency_order,
    )


def find_my_contact(db: Session, user: User, contact_id: int) -> FamilyContact:
    """Return one of the user's contacts, or stop with 404 if it is not found."""
    contact = get_contact(db, user.id, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found.")
    return contact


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
    contact = add_contact(
        db, user.id, body.name.strip(), body.relationship.strip().lower(), clean_phone(body.phone_number)
    )
    return to_contact_out(contact)


@router.patch("/contacts/{contact_id}", response_model=ContactOut)
def change_my_contact(
    contact_id: int,
    body: ContactUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContactOut:
    """Change a contact, for example a new phone number or emergency call order."""
    contact = find_my_contact(db, user, contact_id)
    changes = body.model_dump(exclude_unset=True)
    if "relationship" in changes:
        changes["relationship_type"] = changes.pop("relationship").strip().lower()
    if changes.get("phone_number"):
        changes["phone_number"] = clean_phone(changes["phone_number"])
    return to_contact_out(update_contact(db, contact, changes))


@router.delete("/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_my_contact(
    contact_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    """Remove a contact from the logged-in user's list."""
    contact = find_my_contact(db, user, contact_id)
    delete_contact(db, contact)


# ---------- Medications (page 3) ----------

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
    return sorted({clean_time(raw) for raw in raw_times})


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


# ---------- Appointments (page 4) ----------

class AppointmentIn(BaseModel):
    """An appointment entered on the setup form."""

    title: str = Field(min_length=1, max_length=150)
    starts_at: datetime
    location: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=255)


class AppointmentUpdate(BaseModel):
    """Changes to an appointment. Only the fields that are sent are changed."""

    title: str | None = Field(default=None, min_length=1, max_length=150)
    starts_at: datetime | None = None
    location: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=255)


class AppointmentOut(BaseModel):
    """An appointment shown back on screen."""

    id: int
    title: str
    starts_at: datetime
    location: str | None
    notes: str | None


def to_appointment_out(appointment: Appointment) -> AppointmentOut:
    """Convert a database appointment into the shape shown on screen."""
    return AppointmentOut(
        id=appointment.id,
        title=appointment.title,
        starts_at=appointment.starts_at,
        location=appointment.location,
        notes=appointment.notes,
    )


def check_future(starts_at: datetime) -> datetime:
    """Make sure the appointment is in the future, using local time without a time zone."""
    if starts_at.tzinfo is not None:
        starts_at = starts_at.astimezone().replace(tzinfo=None)
    if starts_at <= datetime.now():
        raise HTTPException(status_code=422, detail="The appointment date and time must be in the future.")
    return starts_at


def find_my_appointment(db: Session, user: User, appointment_id: int) -> Appointment:
    """Return one of the user's appointments, or stop with 404 if it is not found."""
    appointment = get_appointment(db, user.id, appointment_id)
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    return appointment


@router.get("/appointments", response_model=list[AppointmentOut])
def list_my_appointments(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[AppointmentOut]:
    """Show the logged-in user's appointments, earliest first."""
    return [to_appointment_out(a) for a in get_appointments(db, user.id)]


@router.post("/appointments", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
def add_my_appointment(
    body: AppointmentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> AppointmentOut:
    """Add an appointment for the logged-in user."""
    appointment = add_appointment(
        db, user.id, body.title.strip(), check_future(body.starts_at), body.location, body.notes
    )
    return to_appointment_out(appointment)


@router.patch("/appointments/{appointment_id}", response_model=AppointmentOut)
def change_my_appointment(
    appointment_id: int,
    body: AppointmentUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AppointmentOut:
    """Change an appointment, for example when it is moved to a new time."""
    appointment = find_my_appointment(db, user, appointment_id)
    starts_at = check_future(body.starts_at) if body.starts_at is not None else None
    appointment = update_appointment(
        db, appointment, title=body.title, starts_at=starts_at, location=body.location, notes=body.notes
    )
    return to_appointment_out(appointment)


@router.delete("/appointments/{appointment_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_my_appointment(
    appointment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    """Remove an appointment from CareConnect. This does not cancel it with the GP or hospital."""
    appointment = find_my_appointment(db, user, appointment_id)
    delete_appointment(db, appointment)


# ---------- Preferences and daily routine (page 5) ----------

class PreferencesOut(BaseModel):
    """How the user likes CareConnect to speak, and their daily routine."""

    speech_speed: str
    volume: str
    interests: str | None
    daily_briefing_time: str | None
    check_in_time: str | None


class PreferencesUpdate(BaseModel):
    """Changes to preferences. Only the fields that are sent are changed."""

    speech_speed: Literal["slow", "normal", "fast"] | None = None
    volume: Literal["quiet", "normal", "loud"] | None = None
    interests: str | None = Field(default=None, max_length=255)
    daily_briefing_time: str | None = None
    check_in_time: str | None = None


def to_preferences_out(preferences: Preference) -> PreferencesOut:
    """Convert database preferences into the shape shown on screen."""
    return PreferencesOut(
        speech_speed=preferences.speech_speed,
        volume=preferences.volume,
        interests=preferences.interests,
        daily_briefing_time=preferences.daily_briefing_time,
        check_in_time=preferences.check_in_time,
    )


@router.get("/preferences", response_model=PreferencesOut)
def show_my_preferences(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> PreferencesOut:
    """Show the logged-in user's preferences and routine."""
    return to_preferences_out(get_or_create_preferences(db, user.id))


@router.patch("/preferences", response_model=PreferencesOut)
def change_my_preferences(
    body: PreferencesUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> PreferencesOut:
    """Change speaking speed, volume, interests, briefing time or check-in time."""
    changes = body.model_dump(exclude_unset=True)
    for field in ("daily_briefing_time", "check_in_time"):
        if changes.get(field):
            changes[field] = clean_time(changes[field])
    preferences = get_or_create_preferences(db, user.id)
    return to_preferences_out(update_preferences(db, preferences, changes))


# ---------- Shopping list (page 5) ----------

class ShoppingItemIn(BaseModel):
    """An item added to the shopping list."""

    name: str = Field(min_length=1, max_length=100)
    quantity: str | None = Field(default=None, max_length=50)


class ShoppingItemOut(BaseModel):
    """A shopping list item shown on screen."""

    id: int
    name: str
    quantity: str | None


def to_shopping_out(item: ShoppingItem) -> ShoppingItemOut:
    """Convert a database shopping item into the shape shown on screen."""
    return ShoppingItemOut(id=item.id, name=item.name, quantity=item.quantity)


@router.get("/shopping", response_model=list[ShoppingItemOut])
def list_my_shopping(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ShoppingItemOut]:
    """Show the logged-in user's shopping list."""
    return [to_shopping_out(i) for i in get_shopping_items(db, user.id)]


@router.post("/shopping", response_model=ShoppingItemOut, status_code=status.HTTP_201_CREATED)
def add_to_my_shopping(
    body: ShoppingItemIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ShoppingItemOut:
    """Add an item to the logged-in user's shopping list."""
    return to_shopping_out(add_shopping_item(db, user.id, body.name.strip(), body.quantity))


@router.delete("/shopping/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_my_shopping(
    item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    """Take one item off the shopping list."""
    item = get_shopping_item(db, user.id, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found.")
    remove_shopping_item(db, item)


@router.delete("/shopping", status_code=status.HTTP_204_NO_CONTENT)
def clear_my_shopping(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """Empty the whole shopping list."""
    clear_shopping_list(db, user.id)