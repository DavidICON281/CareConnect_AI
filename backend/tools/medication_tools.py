"""Agent tools for reading the user's medication schedule."""

from agents import RunContextWrapper, function_tool

from backend.database.connection import SessionLocal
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