"""Reusable database queries, always scoped to a single user."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.database.models import FamilyContact, User


def get_user(session: Session, user_id: int) -> User | None:
    """Return the user with the given id, or None if not found."""
    return session.get(User, user_id)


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