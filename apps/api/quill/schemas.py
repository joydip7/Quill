from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from quill.agent.understanding import parse_address
from quill.ai.reader import Category, Stage
from quill.mailbox.base import Email

ConversationId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{8,64}$")]


def _known_timezone(name: str) -> str:
    if name not in available_timezones():
        raise ValueError("Unknown timezone")
    return name


Timezone = Annotated[str, AfterValidator(_known_timezone)]


class ChatIn(BaseModel):
    conversation_id: ConversationId
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class DecisionIn(BaseModel):
    conversation_id: ConversationId
    draft_id: str
    decision: Literal["send", "cancel"]


class ResetIn(BaseModel):
    conversation_id: ConversationId


class DraftOut(BaseModel):
    id: str
    to: str
    subject: str
    body: str


class EmailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sender: str
    subject: str
    received_at: datetime
    category: Category
    sorted_by: Literal["rules", "ai", "you"]
    reason: str
    summary: str
    needs_reply: bool
    due_at: datetime | None
    done: bool
    warnings: list[str]
    known: bool = True  # False for an older one that was only looked up, and never sorted

    @classmethod
    def looked_up(cls, email: Email) -> "EmailOut":
        return cls(
            id=email.id,
            sender=email.sender,
            subject=email.subject,
            received_at=email.received_at,
            category="general",
            sorted_by="rules",
            reason="",
            summary="",
            needs_reply=False,
            due_at=None,
            done=False,
            warnings=[],
            known=False,
        )


class ClearingOut(BaseModel):
    left: int  # 0 when it is finished
    total: int
    deleting: bool  # it waits for a yes or no to deleting this one
    last: Literal["done", "later", "trash", "skip", "sent"] | None


class ChatOut(BaseModel):
    response: str
    draft: DraftOut | None = None
    email: EmailOut | None = None  # the one being talked about
    sources: list[EmailOut] = []  # the ones the answer came from
    clearing: ClearingOut | None = None
    bye: bool = False  # the user is finished, so stop listening


class DemoIn(BaseModel):
    timezone: Timezone = "UTC"


class AccountIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    timezone: Timezone | None = None


class UserOut(BaseModel):
    name: str
    email: str | None
    timezone: str
    mailbox: Literal["demo", "gmail", "reconnect", "none"]


class StatusOut(BaseModel):
    google: bool
    ai: bool
    voice: bool
    user: UserOut | None


class DoneOut(BaseModel):
    revoked: bool = True  # False when Google could not be told that access has ended


class SpeechTokenOut(BaseModel):
    token: str


class InboxOut(BaseModel):
    emails: list[EmailOut]
    counts: dict[Category, int]
    waiting: int


class EmailTextOut(BaseModel):
    text: str
    address: str  # who a reply goes to
    starred: bool


def _one_address(text: str) -> str:
    if parse_address(text) != text.lower():
        raise ValueError("Not an email address")
    return text


class WriteIn(BaseModel):
    """A few words, to be turned into an email or into a reply to one."""

    request: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    answers: str | None = None


class WrittenOut(BaseModel):
    subject: str
    body: str


Address = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=320), AfterValidator(_one_address)
]
Subject = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^[^\r\n]*$")
]


class DraftIn(BaseModel):
    """A draft changed by hand. It may still have no address."""

    conversation_id: ConversationId
    draft_id: str
    to: Literal[""] | Address
    subject: Subject
    body: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20_000)]


class SendIn(BaseModel):
    id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]  # sent at most once
    to: Address
    subject: Subject
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]
    answers: str | None = None


class EmailIn(BaseModel):
    category: Category | None = None
    done: bool | None = None
    trusted: Literal[True] | None = None
    starred: bool | None = None
    trashed: bool | None = None


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    company: str
    role: str
    stage: Stage
    deadline_at: datetime | None
    interview_at: datetime | None
    location: str
    pay: str
    skills: list[str]


class JobEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: Literal["added", "moved", "email"]
    stage: Stage
    subject: str
    email_id: str | None
    at: datetime


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job: JobOut
    events: list[JobEventOut]


class JobIn(BaseModel):
    stage: Stage


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    kind: Literal["interview", "deadline", "due", "reply"]
    text: str


class DismissIn(BaseModel):
    key: Annotated[str, StringConstraints(min_length=1, max_length=150)]


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: Literal["interview", "deadline"]
    at: datetime
    job: JobOut


class TodayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    headline: str
    briefing: str
    urgent: list[EmailOut]
    reply: list[EmailOut]
    warnings: list[EmailOut]
    new_jobs: list[JobOut]
    upcoming: list[EventOut]
    counts: dict[Category, int]
    waiting: int
    starting: bool
