"""Keeps every connected inbox up to date. Runs inside the API, or alone: python -m quill.worker"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from sqlalchemy import select

from quill.config import get_settings
from quill.context import Context, build_context
from quill.db.base import utcnow
from quill.db.models import MailConnection, User
from quill.mailbox.base import MailboxError
from quill.services.accounts import Accounts
from quill.services.sync import LATER, Disconnected, Sync

log = logging.getLogger(__name__)
PEOPLE_AT_ONCE = 4
LEASE = timedelta(minutes=10)  # if a worker dies, another one takes over after this
TICK = 2  # seconds
CLEAN_UP_EVERY = timedelta(hours=1)


class Worker:
    def __init__(self, ctx: Context):
        self._ctx = ctx
        self._stop = threading.Event()
        self._cleaned_at: datetime | None = None

    def _claim(self) -> list[tuple[User, datetime]]:
        """Takes the people whose turn it is. Two workers never take the same person."""
        now = utcnow()
        due = (
            select(MailConnection)
            .where(MailConnection.next_sync_at <= now, MailConnection.needs_reconnect.is_(False))
            .order_by(MailConnection.next_sync_at)
            .limit(PEOPLE_AT_ONCE)
            .with_for_update(skip_locked=True)
        )
        with self._ctx.db.begin() as s:
            claimed = []
            for connection in s.scalars(due):
                connection.next_sync_at = now + LEASE
                claimed.append((s.get_one(User, connection.user_id), connection.connected_at))
            return claimed

    def _sync(self, claim: tuple[User, datetime]) -> None:
        user, connected_at = claim
        try:
            wait = Sync(self._ctx, user, connected_at).run()
        except Disconnected:
            return
        except MailboxError:
            wait = LATER
        except Exception as error:  # one person's problem must not stop the others
            # The error's text could hold part of an email, so only its type is logged.
            log.error("Sync failed for %s: %s", user.id, type(error).__name__)
            wait = 5 * LATER
        with self._ctx.db.begin() as s:
            connection = s.get(MailConnection, user.id)
            if connection and connection.connected_at == connected_at:
                connection.next_sync_at = utcnow() + timedelta(seconds=wait)

    def run_once(self) -> int:
        """Handles everyone whose turn it is, at most a few at a time. Returns how many."""
        now = utcnow()
        if self._cleaned_at is None or now - self._cleaned_at > CLEAN_UP_EVERY:
            Accounts(self._ctx).clean_up()
            self._cleaned_at = now
        claims = self._claim()
        if claims:
            with ThreadPoolExecutor(PEOPLE_AT_ONCE) as pool:
                list(pool.map(self._sync, claims))
        return len(claims)

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                handled = self.run_once()
            except Exception as error:
                log.error("Worker round failed: %s", type(error).__name__)
                handled = 0
            if not handled:
                self._stop.wait(TICK)

    def stop(self) -> None:
        self._stop.set()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    worker = Worker(build_context(get_settings()))
    try:
        worker.run()
    except KeyboardInterrupt:
        worker.stop()
