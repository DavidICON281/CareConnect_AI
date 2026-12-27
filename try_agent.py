"""Try the CareConnect agent from the terminal after logging in."""

import asyncio
import getpass

from sqlalchemy import select

from backend.database.connection import SessionLocal
from backend.database.models import User
from backend.memory.session import CareContext
from backend.orchestrator import run_care_agent
from backend.safety.permissions import verify_password


def log_in() -> CareContext | None:
    """Ask for an email and password and return the user's context if they are correct."""
    email = input("Email: ").strip().lower()
    password = getpass.getpass("Password: ")

    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == email))

    if user is None or not verify_password(password, user.password_hash):
        print("Incorrect email or password.")
        return None

    return CareContext(user_id=user.id, user_name=user.preferred_name or user.name)


async def main() -> None:
    """Log in, then chat with the agent until the user types quit."""
    context = log_in()
    if context is None:
        return

    print(f"Logged in as {context.user_name}. Type 'quit' to stop.\n")
    while True:
        message = input("You: ").strip()
        if message.lower() in {"quit", "exit"}:
            break
        if not message:
            continue
        reply = await run_care_agent(context, message)
        print(f"CareConnect: {reply}\n")


if __name__ == "__main__":
    asyncio.run(main())