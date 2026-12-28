"""Database helpers for family links, invite codes and today's tablets."""

import secrets
from datetime import datetime, timedelta

from sqlalchemy import select

from backend.database.family_models import FamilyLink, InviteCode
from backend.database.models import Medication, MedicationLog, User

INVITE_LIFETIME = timedelta(days=7)
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I, so codes are easy to read out


# ---------- Invite codes and links ----------

def create_invite_code(session, user_id: int) -> InviteCode:
    """Make a new 6-character invite code for this user, valid for 7 days."""
    while True:
        code = "".join(secrets.choice(CODE_LETTERS) for _ in range(6))
        if session.scalar(select(InviteCode).where(InviteCode.code == code)) is None:
            break
    invite = InviteCode(user_id=user_id, code=code, expires_at=datetime.now() + INVITE_LIFETIME)
    session.add(invite)
    session.commit()
    return invite


def redeem_invite_code(session, family_user_id: int, code: str) -> str | None:
    """Link the family member to the person who made the code. Return an error message, or None if it worked."""
    invite = session.scalar(select(InviteCode).where(InviteCode.code == code.strip().upper()))
    if invite is None or invite.used_at is not None or invite.expires_at < datetime.now():
        return "That invite code is not valid. Please ask for a new one."
    if invite.user_id == family_user_id:
        return "You cannot use your own invite code."
    already = session.scalar(
        select(FamilyLink).where(
            FamilyLink.family_user_id == family_user_id, FamilyLink.cared_for_user_id == invite.user_id
        )
    )
    if already is None:
        session.add(FamilyLink(family_user_id=family_user_id, cared_for_user_id=invite.user_id))
    invite.used_at = datetime.now()
    session.commit()
    return None


def get_people_i_help(session, family_user_id: int) -> list[User]:
    """Return the people this family member is linked to."""
    statement = (
        select(User)
        .join(FamilyLink, FamilyLink.cared_for_user_id == User.id)
        .where(FamilyLink.family_user_id == family_user_id)
        .order_by(User.name)
    )
    return list(session.scalars(statement))


def get_family_members(session, user_id: int) -> list[User]:
    """Return the family members linked to this user."""
    statement = (
        select(User)
        .join(FamilyLink, FamilyLink.family_user_id == User.id)
        .where(FamilyLink.cared_for_user_id == user_id)
        .order_by(User.name)
    )
    return list(session.scalars(statement))


def is_family_account(session, user_id: int) -> bool:
    """Return True if this account helps someone else (a family member's account)."""
    return session.scalar(select(FamilyLink).where(FamilyLink.family_user_id == user_id)) is not None


# ---------- Today's tablets ----------

def todays_doses(session, user_id: int, now: datetime) -> list[dict]:
    """Return every dose due today, with its status: taken, waiting, missed or later."""
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    logs = session.scalars(
        select(MedicationLog).where(
            MedicationLog.user_id == user_id, MedicationLog.due_at >= start, MedicationLog.due_at < start + timedelta(days=1)
        )
    )
    log_for = {(log.medication_id, log.due_at.strftime("%H:%M")): log for log in logs}

    doses = []
    medications = session.scalars(
        select(Medication).where(Medication.user_id == user_id, Medication.is_active.is_(True))
    )
    for medication in medications:
        for schedule in medication.schedules:
            log = log_for.get((medication.id, schedule.time_of_day))
            hours, minutes = map(int, schedule.time_of_day.split(":"))
            due = start.replace(hour=hours, minute=minutes)
            if log is not None and log.status == "taken":
                status = "taken"
            elif log is not None and log.status == "missed":
                status = "missed"
            elif due <= now:
                status = "waiting"
            else:
                status = "later"
            doses.append(
                {
                    "medication_id": medication.id,
                    "name": medication.name,
                    "dose": medication.dose,
                    "time": schedule.time_of_day,
                    "due_at": due,
                    "status": status,
                    "confirmed_at": log.confirmed_at if log is not None else None,
                }
            )
    return sorted(doses, key=lambda d: d["due_at"])


def mark_dose_taken(session, user_id: int, medication_id: int, due_at: datetime) -> None:
    """Record that the user says they took this dose. Only doses that are already due can be confirmed."""
    if due_at > datetime.now():
        return
    log = session.scalar(
        select(MedicationLog).where(
            MedicationLog.user_id == user_id, MedicationLog.medication_id == medication_id, MedicationLog.due_at == due_at
        )
    )
    if log is None:
        log = MedicationLog(user_id=user_id, medication_id=medication_id, due_at=due_at)
        session.add(log)
    log.status = "taken"
    log.confirmed_at = datetime.now()
    session.commit()


def recent_dose_history(session, user_id: int, days: int = 7) -> list[tuple[MedicationLog, str]]:
    """Return the last few days of tablet records, newest first, with the medicine name."""
    since = datetime.now() - timedelta(days=days)
    statement = (
        select(MedicationLog, Medication.name)
        .join(Medication, Medication.id == MedicationLog.medication_id)
        .where(MedicationLog.user_id == user_id, MedicationLog.due_at >= since)
        .order_by(MedicationLog.due_at.desc())
    )
    return list(session.execute(statement).tuples())