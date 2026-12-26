from sqlalchemy.exc import IntegrityError

from quill.db.base import Database
from quill.db.models import ActionLog, SortedEmail
from quill.mailbox.base import Email, Mailbox, MailboxError


class Actions:
    """The only door for changing or sending mail. Everything done is written down."""

    def __init__(self, db: Database, mailbox: Mailbox, user_id: str):
        self._db = db
        self._mailbox = mailbox
        self._user_id = user_id

    def _log(self, action: str, email_id: str) -> None:
        with self._db.begin() as s:
            s.add(ActionLog(user_id=self._user_id, action=action, email_id=email_id))

    def _mark(self, email_id: str, trashed: bool) -> None:
        with self._db.begin() as s:
            row = s.get(SortedEmail, (self._user_id, email_id))
            if row:
                row.trashed = trashed

    def star(self, email_id: str) -> None:
        self._mailbox.star(email_id)
        self._log("star", email_id)

    def unstar(self, email_id: str) -> None:
        self._mailbox.unstar(email_id)
        self._log("unstar", email_id)

    def trash(self, email_id: str) -> None:
        self._mailbox.trash(email_id)
        self._log("trash", email_id)
        self._mark(email_id, trashed=True)

    def untrash(self, email_id: str) -> None:
        self._mailbox.untrash(email_id)
        self._log("untrash", email_id)
        self._mark(email_id, trashed=False)

    def send(
        self, draft_id: str, to: str, subject: str, body: str, answers: Email | None = None
    ) -> None:
        """Sends a draft at most once, even when two approvals arrive together."""
        try:
            with self._db.begin() as s:
                s.add(
                    ActionLog(id=draft_id, user_id=self._user_id, action="send", status="started")
                )
        except IntegrityError as error:
            raise MailboxError("That draft was already handled.") from error
        status = "unknown"
        try:
            self._mailbox.send(to, subject, body, answers)
            status = "done"
        finally:
            with self._db.begin() as s:
                entry = s.get(ActionLog, draft_id)
                if entry:
                    entry.status = status
