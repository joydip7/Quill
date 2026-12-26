"""What Quill needs from a mailbox. Gmail and the demo inbox both provide it."""

from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parseaddr
from typing import Protocol


class MailboxError(Exception):
    """The mailbox could not do what was asked. The message is safe to show the user."""


class EmailGone(MailboxError):
    def __init__(self):
        super().__init__("I can't find that email any more.")


@dataclass(frozen=True)
class Email:
    id: str
    sender: str
    subject: str
    body: str
    received_at: datetime
    thread_id: str = ""
    reply_to: str = ""
    promotion: bool = False  # the provider itself filed it under promotions
    invite: bool = False  # it carries a calendar invite
    links: tuple[str, ...] = field(default=())
    message_id: str = ""  # the Message-ID header, so that a reply joins the conversation
    starred: bool = False

    @property
    def sender_name(self) -> str:
        name, address = parseaddr(self.sender)
        return name or address or self.sender

    @property
    def sender_address(self) -> str:
        return parseaddr(self.sender)[1].lower() or self.sender.lower()

    @property
    def answer_to(self) -> str:
        """Where a reply goes."""
        return parseaddr(self.reply_to)[1] or parseaddr(self.sender)[1]


@dataclass(frozen=True)
class Changes:
    """What happened in the mailbox since the last look."""

    cursor: str  # where the next look begins
    new: list[str] = field(default_factory=list)  # ids of emails that are in the inbox
    inbox: dict[str, bool] = field(default_factory=dict)  # moved into the inbox, or archived
    trash: dict[str, bool] = field(default_factory=dict)  # deleted, or brought back
    answered: list[str] = field(default_factory=list)  # threads in which the user wrote
    fresh: bool = False  # not a list of changes: `new` is what the inbox holds now
    whole_since: datetime | None = None  # `new` is the whole inbox from this moment on


class Mailbox(Protocol):
    is_demo: bool

    def list_inbox(self, limit: int = 10) -> list[str]: ...
    def search_sender(self, sender: str, limit: int = 10) -> list[str]: ...
    def search(self, words: list[str], limit: int = 50) -> list[str]:
        """Emails that hold all of these words, newest first. Sent and archived ones count too."""
        ...

    def get(self, email_id: str) -> Email: ...
    def prefetch(self, email_ids: list[str]) -> None: ...
    def trash(self, email_id: str) -> None: ...
    def untrash(self, email_id: str) -> None: ...
    def star(self, email_id: str) -> None: ...
    def unstar(self, email_id: str) -> None: ...
    def send(self, to: str, subject: str, body: str, answers: Email | None = None) -> None: ...

    def answered(self, thread_id: str, after: datetime) -> bool:
        """Whether the user wrote in this thread after that moment."""
        ...

    def changes(self, cursor: str | None) -> Changes: ...
