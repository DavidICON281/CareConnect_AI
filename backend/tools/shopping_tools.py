"""Agent tools for managing the user's shopping list."""

from agents import RunContextWrapper, function_tool

from backend.database.connection import SessionLocal
from backend.database.queries import add_shopping_item as add_shopping_record
from backend.database.queries import get_shopping_items, remove_shopping_item as remove_shopping_record
from backend.memory.session import CareContext


@function_tool
def get_shopping_list(ctx: RunContextWrapper[CareContext]) -> str:
    """Read out everything on the user's shopping list."""
    with SessionLocal() as session:
        items = get_shopping_items(session, ctx.context.user_id)

    if not items:
        return "The shopping list is empty."
    return "\n".join(f"{i.name} ({i.quantity})" if i.quantity else i.name for i in items)


@function_tool
def add_shopping_item(
    ctx: RunContextWrapper[CareContext], name: str, quantity: str | None = None
) -> str:
    """Add one item to the user's shopping list, unless it is already there. Call it once for each item.

    Args:
        name: The item, for example "milk".
        quantity: How much, if the user said, for example "2 pints".
    """
    item_name = name.strip().lower()
    with SessionLocal() as session:
        existing = [i for i in get_shopping_items(session, ctx.context.user_id) if i.name.lower() == item_name]
        if existing:
            return f"{item_name} is already on the shopping list, so it was not added again."
        item = add_shopping_record(session, ctx.context.user_id, item_name, quantity)
    return f"Added {item.name} to the shopping list."


@function_tool
def remove_shopping_item(ctx: RunContextWrapper[CareContext], name: str) -> str:
    """Take an item off the user's shopping list, for example when it has been bought.

    Args:
        name: The item to remove, for example "milk".
    """
    item_name = name.strip().lower()
    with SessionLocal() as session:
        items = get_shopping_items(session, ctx.context.user_id)

        exact = [i for i in items if i.name.lower() == item_name]
        if exact:
            for item in exact:
                remove_shopping_record(session, item)
            return f"Removed {item_name} from the shopping list."

        partial = [i for i in items if item_name in i.name.lower()]
        if not partial:
            return f"'{name}' is not on the shopping list."
        if len(partial) > 1:
            names = ", ".join(i.name for i in partial)
            return f"More than one match: {names}. Ask the user which one to remove."
        remove_shopping_record(session, partial[0])
        return f"Removed {partial[0].name} from the shopping list."