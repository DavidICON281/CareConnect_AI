"""Per-run context describing who is using CareConnect."""

from dataclasses import dataclass


@dataclass
class CareContext:
    """The logged-in user. Set by the app, never by the language model."""

    user_id: int
    user_name: str