import os
"""Load fictional demo data for development and testing."""

from sqlalchemy import select

from backend.config import DEMO_SUSAN_PHONE
from backend.database.connection import Base, SessionLocal, engine
from backend.database.models import FamilyContact, User
from backend.safety.permissions import hash_password

DEMO_EMAIL = "margaret@demo.careconnect"
DEMO_PASSWORD = os.getenv("MARGARET_PASSWORD", "Demo1234!")


def seed_demo_data() -> None:
    """Create the tables and add a fictional user with family contacts."""
    Base.metadata.create_all(engine)

    with SessionLocal() as session:
        existing = session.scalar(select(User).where(User.email == DEMO_EMAIL))
        if existing:
            print("Demo data already exists.")
            return

        margaret = User(
            name="Margaret Williams",
            preferred_name="Margaret",
            email=DEMO_EMAIL,
            password_hash=hash_password(DEMO_PASSWORD),
        )
        margaret.contacts = [
            FamilyContact(name="Susan Williams", relationship_type="daughter",
                          phone_number=DEMO_SUSAN_PHONE, is_verified=True, emergency_order=1),
            FamilyContact(name="James Williams", relationship_type="son",
                          phone_number="+447700900002", is_verified=True, emergency_order=2),
            FamilyContact(name="Robert Smith", relationship_type="brother",
                          phone_number="+447700900003", is_verified=True),
            FamilyContact(name="Elizabeth Jones", relationship_type="carer",
                          phone_number="+447700900004", is_verified=True, emergency_order=3),
        ]

        session.add(margaret)
        session.commit()
        print(f"Added {margaret.name} with {len(margaret.contacts)} contacts.")


if __name__ == "__main__":
    seed_demo_data()