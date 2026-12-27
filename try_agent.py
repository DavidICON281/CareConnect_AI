"""Developer helper: log in and chat with the CareConnect agent in the terminal."""

import asyncio
import getpass

from sqlalchemy import select

from backend.database.connection import SessionLocal
from backend.database.models import User
from backend.memory.session import CareContext
from backend.orchestrator import run_care_agent
from backend.safety.permissions import verify_password


def log_in() -> CareContext | None:
    """Ask for an email and password, and return the logged-in user's context."""
    email = input("Email: ").strip().lower()
    password = getpass.getpass("Password: ")

    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == email))

    if user is None or not verify_password(password, user.password_hash):
        print("Incorrect email or password.")
        return None
    return CareContext(user_id=user.id, user_name=user.preferred_name or user.name)


def show_action(action: dict) -> None:
    """Show what the phone would do. The mobile app or a calling service will do this for real."""
    if action["type"] == "call":
        print(f"📞 [Phone action] Calling {action['name']}...")
    elif action["type"] == "emergency_calls":
        print("🚨 [Emergency] Calling each person in turn until someone answers:")
        for number, person in enumerate(action["contacts"], start=1):
            print(f"   {number}. {person['name']}")


async def main() -> None:
    """Log in, then chat with the agent until the user types 'quit'."""
    context = log_in()
    if context is None:
        return

    print(f"\nHello {context.user_name}. Type 'quit' to stop.\n")
    while True:
        message = input("You: ").strip()
        if message.lower() in {"quit", "exit"}:
            break
        if not message:
            continue
        result = await run_care_agent(context, message)
        print(f"CareConnect: {result.reply}")
        for action in result.actions:
            show_action(action)
        print()


if __name__ == "__main__":
    asyncio.run(main())