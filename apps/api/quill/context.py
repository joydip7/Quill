from dataclasses import dataclass
from functools import cached_property

from quill.ai.llm import AI
from quill.config import Settings
from quill.crypto import TokenBox
from quill.db.base import Database
from quill.google import Google
from quill.mailbox.registry import Mailboxes
from quill.services.usage import TALKING, AIBudget


@dataclass
class Context:
    """What the API and the worker share."""

    settings: Settings
    db: Database
    ai: AI
    google: Google

    @cached_property
    def mailboxes(self) -> Mailboxes:
        return Mailboxes(self.db, self.settings)

    @cached_property
    def tokens(self) -> TokenBox:
        return TokenBox(self.settings)

    @cached_property
    def budget(self) -> AIBudget:
        return AIBudget(self.db, self.settings)

    def ai_for(self, user_id: str, use: str = TALKING) -> AI:
        return self.ai.limited(lambda: self.budget.allow(user_id, use))


def build_context(settings: Settings, ai: AI | None = None, google: Google | None = None):
    return Context(
        settings=settings,
        db=Database(settings.database_url),
        ai=ai or AI(settings),
        google=google or Google(settings),
    )
