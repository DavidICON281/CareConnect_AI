"""Agent tools for reading the user's medication schedule and confirming doses."""

from datetime import datetime

from agents import RunContextWrapper, function_tool
from sqlalchemy import select

from backend.database.connection import SessionLocal
from backend.database.models import Medication, MedicationLog
from backend.database.queries import get_medications
from backend.memory.session import CareContext


@function_tool
def get_medication_schedule(ctx: RunContextWrapper[CareContext]) -> str:
    """List the user's current medicines with their dose, instructions and daily times.

    Use this for questions such as "When is my tablet?". Read the details exactly as stored.
    Never suggest changing a dose or taking an extra one.
    """
    with SessionLocal() as session:
        lines = []
        for medication in get_medications(session, ctx.context.user_id):
            times = ", ".join(s.time_of_day for s in medication.schedules) or "no times set"
            extra = f" ({medication.instructions})" if medication.instructions else ""
            lines.append(f"{medication.name}: {medication.dose}{extra} at {times}")

    if not lines:
        return "No medicines are recorded. The user or a family member can add them in My details."
    return "\n".join(lines)


@function_tool
def confirm_medication(ctx: RunContextWrapper[CareContext]) -> str:
    """Record that the user says they have taken the medicine they were most recently reminded about.

    Use this when the user says they have taken it, for example "Yes, I've taken my tablet".
    This records what the user said. It is not proof that the medicine was taken.
    """
    with SessionLocal() as session:
        log = session.scalars(
            select(MedicationLog)
            .where(
                MedicationLog.user_id == ctx.context.user_id,
                MedicationLog.status.in_(["reminded", "missed"]),
            )
            .order_by(MedicationLog.due_at.desc())
        ).first()
        if log is None:
            return "There is no medicine reminder waiting to be confirmed."

        medication = session.get(Medication, log.medication_id)
        log.status = "taken"
        log.confirmed_at = datetime.now()
        session.commit()
        return f"Recorded that the user has taken their {medication.name} due at {log.due_at:%H:%M}."