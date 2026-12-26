from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from quill.config import Settings
from quill.db.base import Database, utcnow
from quill.db.models import Usage

EVERYONE = "all"
TALKING, SORTING = "talking", "sorting"


class AIBudget:
    """Counts AI requests, per person and in total, and says no once a day's limit is reached."""

    def __init__(self, db: Database, settings: Settings):
        self._db = db
        self._limits = {
            TALKING: settings.ai_calls_per_user_per_day,
            SORTING: min(settings.ai_sorting_per_user_per_day, settings.ai_calls_per_user_per_day),
            EVERYONE: settings.ai_calls_per_day,
        }

    def _take(self, who: str, limit: int) -> bool:
        day = utcnow().date()
        add_one = (
            update(Usage)
            .where(Usage.user_id == who, Usage.day == day, Usage.ai_calls < limit)
            .values(ai_calls=Usage.ai_calls + 1)
        )
        for _ in range(2):
            with self._db.begin() as s:
                if s.execute(add_one).rowcount:
                    return True
                if s.get(Usage, (who, day)) is not None:
                    return False
            try:
                with self._db.begin() as s:
                    s.add(Usage(user_id=who, day=day, ai_calls=0))
            except IntegrityError:
                pass  # someone else just created it
        return False

    def allow(self, user_id: str, use: str = TALKING) -> bool:
        """Sorting stops earlier than talking, so a full inbox leaves some for the person."""
        return self._take(user_id, self._limits[use]) and self._take(
            EVERYONE, self._limits[EVERYONE]
        )
