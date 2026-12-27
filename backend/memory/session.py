"""Per-run context describing who is using CareConnect."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class CareContext:
    """The logged-in user, plus any actions the phone must carry out. Set by the app, never by the language model."""

    user_id: int
    user_name: str
    actions: list[dict] = field(default_factory=list)
    run_started_at: datetime = field(default_factory=datetime.now)