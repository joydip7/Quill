import threading
from collections import OrderedDict
from datetime import datetime

from quill.config import Settings
from quill.crypto import TokenBox
from quill.db.base import Database
from quill.db.models import MailConnection, User
from quill.mailbox.base import Mailbox, MailboxError
from quill.mailbox.demo import DemoMailbox
from quill.mailbox.gmail import AccessLost, GmailMailbox, gmail_service

MAX_OPEN = 200


class NotConnected(MailboxError):
    def __init__(self):
        super().__init__("Connect your Gmail first, on the Account page.")


class Mailboxes:
    """Opens the mailbox that belongs to a user, and only that one."""

    def __init__(self, db: Database, settings: Settings, make_service=gmail_service):
        self._db = db
        self._settings = settings
        self._tokens = TokenBox(settings)
        self._make_service = make_service
        self._open: OrderedDict[tuple, GmailMailbox] = OrderedDict()
        self._lock = threading.Lock()

    def for_user(self, user_id: str) -> Mailbox:
        with self._db.begin() as s:
            user = s.get(User, user_id)
            connection = s.get(MailConnection, user_id)
        if user is None or connection is None:
            raise NotConnected
        if user.is_demo:
            return DemoMailbox(self._db, user_id)
        token = self._tokens.open(connection.refresh_token or "")
        if connection.needs_reconnect or token is None:
            raise AccessLost

        key = (user_id, connection.connected_at)  # a new connection never reuses the old one
        with self._lock:
            if key not in self._open:
                self._open[key] = GmailMailbox(
                    lambda: self._make_service(self._settings, token),
                    on_lost=lambda: self._mark_lost(*key),
                )
                if len(self._open) > MAX_OPEN:
                    self._open.popitem(last=False)
            self._open.move_to_end(key)
            return self._open[key]

    def forget(self, user_id: str) -> None:
        with self._lock:
            for key in [key for key in self._open if key[0] == user_id]:
                del self._open[key]

    def _mark_lost(self, user_id: str, connected_at: datetime) -> None:
        with self._db.begin() as s:
            connection = s.get(MailConnection, user_id)
            if connection and connection.connected_at == connected_at:
                connection.needs_reconnect = True
