"""Agent tools for reading and adding the user's appointments."""

from datetime import date, datetime

from agents import RunContextWrapper, function_tool

from backend.database.connection import SessionLocal
from backend.database.models import Appointment
from backend.database.queries import add_appointment as add_appointment_record
from backend.database.queries import get_appointments as get_appointment_records
from backend.memory.session import CareContext


def describe(appointment: Appointment) -> str:
    """Write an appointment as a short sentence the agent can read out."""
    when = appointment.starts_at.strftime("%A %d %B at %H:%M")
    place = f" at {appointment.location}" if appointment.location else ""
    note = f". Note: {appointment.notes}" if appointment.notes else ""
    return f"{appointment.title} on {when}{place}{note}"


@function_tool
def get_appointments(ctx: RunContextWrapper[CareContext], day: str | None = None) -> str:
    """List the user's appointments, either for one day or all upcoming ones.

    Args:
        day: A date in YYYY-MM-DD format to see one day only, for example tomorrow's date.
            Leave it empty to see all upcoming appointments.
    """
    wanted = None
    if day:
        try:
            wanted = date.fromisoformat(day)
        except ValueError:
            return "The date must be in YYYY-MM-DD format."

    with SessionLocal() as session:
        appointments = get_appointment_records(session, ctx.context.user_id)

    if wanted:
        chosen = [a for a in appointments if a.starts_at.date() == wanted]
        empty_message = "No appointments on that day."
    else:
        chosen = [a for a in appointments if a.starts_at >= datetime.now()][:10]
        empty_message = "No upcoming appointments."

    if not chosen:
        return empty_message
    return "\n".join(describe(a) for a in chosen)


@function_tool
def add_appointment(
    ctx: RunContextWrapper[CareContext], title: str, starts_at: str, location: str | None = None
) -> str:
    """Save a new appointment for the user.

    Only use this after reading the details back to the user and getting a clear yes.

    Args:
        title: What the appointment is, for example "Dentist".
        starts_at: The date and time in YYYY-MM-DDTHH:MM format, for example "2027-01-10T14:00".
        location: Where the appointment is, if the user said.
    """
    try:
        when = datetime.fromisoformat(starts_at)
    except ValueError:
        return "The date and time must be in YYYY-MM-DDTHH:MM format."
    if when.tzinfo is not None:
        when = when.astimezone().replace(tzinfo=None)
    if when <= datetime.now():
        return "That date and time has already passed. Ask the user to check it."

    with SessionLocal() as session:
        appointment = add_appointment_record(
            session, ctx.context.user_id, title.strip(), when, location, None
        )
    return f"Saved: {describe(appointment)}."