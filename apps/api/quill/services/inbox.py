from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, update

from quill.ai.reader import Category
from quill.dates import say_when
from quill.db.base import Database, utcnow
from quill.db.models import SenderRule, SortedEmail
from quill.mailbox.base import EmailGone

CATEGORIES: tuple[Category, ...] = ("urgent", "job", "meeting", "promotion", "general")
YOURS = "You sorted mail from this sender here."
MORNING = time(8)


def when_later(due: datetime | None, now: datetime, zone: ZoneInfo) -> datetime:
    """The next morning, or halfway to the deadline when that would be too late."""
    morning = datetime.combine(now.astimezone(zone), MORNING, zone)
    if morning < now + timedelta(hours=4):
        morning += timedelta(days=1)
    if due and now < due < morning + timedelta(hours=1):
        return now + (due - now) / 2
    return morning


class Inbox:
    """The sorted inbox of one person."""

    def __init__(self, db: Database, user_id: str):
        self._db = db
        self._user_id = user_id
        self._mine = SortedEmail.user_id == user_id
        self._shown = self._mine, SortedEmail.category.is_not(None), SortedEmail.trashed.is_(False)

    def emails(self, category: str | None = None, limit: int = 100) -> list[SortedEmail]:
        query = select(SortedEmail).where(*self._shown)
        if category:
            query = query.where(SortedEmail.category == category)
        with self._db.begin() as s:
            return list(s.scalars(query.order_by(SortedEmail.received_at.desc()).limit(limit)))

    def get(self, email_id: str) -> SortedEmail | None:
        with self._db.begin() as s:
            return s.get(SortedEmail, (self._user_id, email_id))

    def counts(self) -> dict[str, int]:
        query = (
            select(SortedEmail.category, func.count())
            .where(*self._shown)
            .group_by(SortedEmail.category)
        )
        with self._db.begin() as s:
            found = dict(s.execute(query).all())
        return {category: found.get(category, 0) for category in CATEGORIES}

    def waiting(self) -> int:
        """How many emails are still to be sorted."""
        with self._db.begin() as s:
            return s.scalar(
                select(func.count())
                .select_from(SortedEmail)
                .where(self._mine, SortedEmail.state != "done", SortedEmail.trashed.is_(False))
            )

    def recent(self, days: int) -> list[SortedEmail]:
        """What is not dealt with yet, newest first."""
        now = utcnow()
        since = SortedEmail.received_at > now - timedelta(days=days)
        back = or_(SortedEmail.later_at.is_(None), SortedEmail.later_at <= now)
        query = select(SortedEmail).where(*self._shown, SortedEmail.done.is_(False), since, back)
        with self._db.begin() as s:
            return list(s.scalars(query.order_by(SortedEmail.received_at.desc()).limit(200)))

    def set_done(self, email_id: str, done: bool) -> bool:
        with self._db.begin() as s:
            row = s.get(SortedEmail, (self._user_id, email_id))
            if row:
                row.done = done
            return row is not None

    def answered(self, email_id: str) -> None:
        with self._db.begin() as s:
            row = s.get(SortedEmail, (self._user_id, email_id))
            if row:
                row.answered, row.needs_reply = True, False

    def put_off(self, email_id: str, zone: ZoneInfo) -> str:
        """Hides it from Today for a while. Returns when it comes back, as words."""
        now = utcnow()
        with self._db.begin() as s:
            row = s.get(SortedEmail, (self._user_id, email_id))
            if row is None:
                raise EmailGone
            row.later_at = when_later(row.due_at, now, zone)
            return say_when(row.later_at, now, zone)

    def bring_back(self, email_id: str) -> None:
        with self._db.begin() as s:
            row = s.get(SortedEmail, (self._user_id, email_id))
            if row:
                row.later_at = None

    def trust(self, email_id: str) -> bool:
        """The user says it is not a scam, so read it again and add its job."""
        with self._db.begin() as s:
            row = s.get(SortedEmail, (self._user_id, email_id))
            if row:
                row.trusted, row.warnings = True, []
                row.state, row.ai_tries = "new", 0
            return row is not None

    def teach(self, address: str, category: Category) -> int:
        """Remembers where this sender belongs, and moves what already came from them."""
        values = {"category": category, "sorted_by": "you", "reason": YOURS}
        if category == "job":  # read them again, to find the jobs in them
            values |= {"state": "new", "ai_tries": 0}
        with self._db.begin() as s:
            s.merge(SenderRule(user_id=self._user_id, address=address, category=category))
            moved = s.execute(
                update(SortedEmail)
                .where(self._mine, SortedEmail.sender_address == address)
                .values(**values)
            )
            return moved.rowcount
