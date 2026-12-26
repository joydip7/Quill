"""Everything Quill stores. Every row about a person is removed with their user row."""

import uuid
from datetime import date, datetime

from sqlalchemy import JSON, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from quill.db.base import Base, UTCDateTime, utcnow


def new_id() -> str:
    return uuid.uuid4().hex


def owner(**options) -> Mapped[str]:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), **options)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    email: Mapped[str | None] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(String(100), default="")
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class LoginSession(Base):
    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = owner(index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)


class MailConnection(Base):
    """A mailbox Quill may read. Demo users have one too, without a token."""

    __tablename__ = "mail_connections"

    user_id: Mapped[str] = owner(primary_key=True)
    refresh_token: Mapped[str | None] = mapped_column(Text)  # encrypted
    connected_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    needs_reconnect: Mapped[bool] = mapped_column(default=False)
    cursor: Mapped[str | None] = mapped_column(String(64))  # how far the inbox was read
    next_sync_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class Conversation(Base):
    __tablename__ = "conversations"

    user_id: Mapped[str] = owner(primary_key=True)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    state: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class ActionLog(Base):
    """What Quill changed or sent. For a send, the id is the draft's, so it can only happen once."""

    __tablename__ = "action_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = owner()
    action: Mapped[str] = mapped_column(String(20))
    email_id: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(10), default="done")  # done, started or unknown
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    __table_args__ = (Index("ix_action_log_user_at", "user_id", "at"),)


class Usage(Base):
    """AI requests per day. The row for everyone together uses the user id "all"."""

    __tablename__ = "usage"

    user_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    ai_calls: Mapped[int] = mapped_column(default=0)


class DemoEmail(Base):
    """The made-up inbox of a demo user. An email appears once its time has come."""

    __tablename__ = "demo_emails"

    user_id: Mapped[str] = owner(primary_key=True)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(32))
    sender: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime)
    promotion: Mapped[bool] = mapped_column(default=False)
    starred: Mapped[bool] = mapped_column(default=False)
    trashed: Mapped[bool] = mapped_column(default=False)


class SortedEmail(Base):
    """What Quill knows about an email. The text itself is never stored."""

    __tablename__ = "sorted_emails"

    user_id: Mapped[str] = owner(primary_key=True)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    state: Mapped[str] = mapped_column(String(10), default="new")  # new, rules (AI next) or done
    ai_tries: Mapped[int] = mapped_column(default=0)
    thread_id: Mapped[str] = mapped_column(String(64), default="")
    sender: Mapped[str] = mapped_column(Text, default="")
    sender_address: Mapped[str] = mapped_column(Text, default="")
    subject: Mapped[str] = mapped_column(Text, default="")
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    category: Mapped[str | None] = mapped_column(String(10))
    sorted_by: Mapped[str] = mapped_column(String(5), default="rules")  # rules, ai or you
    reason: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    needs_reply: Mapped[bool] = mapped_column(default=False)
    due_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    answered: Mapped[bool] = mapped_column(default=False)  # the user replied, here or in Gmail
    done: Mapped[bool] = mapped_column(default=False)
    later_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # put off until then
    trashed: Mapped[bool] = mapped_column(default=False)
    warnings: Mapped[list] = mapped_column(JSON, default=list)  # signs of a job scam
    trusted: Mapped[bool] = mapped_column(default=False)  # the user said it is not a scam

    __table_args__ = (Index("ix_sorted_emails_user_received", "user_id", "received_at"),)


class SenderRule(Base):
    """What the user taught Quill about a sender."""

    __tablename__ = "sender_rules"

    user_id: Mapped[str] = owner(primary_key=True)
    address: Mapped[str] = mapped_column(Text, primary_key=True)
    category: Mapped[str] = mapped_column(String(10))


class Job(Base):
    """One opportunity: a card that moves as emails arrive."""

    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = owner(index=True)
    company: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, default="")
    stage: Mapped[str] = mapped_column(String(10))
    stage_at: Mapped[datetime] = mapped_column(UTCDateTime)  # when the email or the user set it
    deadline_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    interview_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    location: Mapped[str] = mapped_column(Text, default="")
    pay: Mapped[str] = mapped_column(Text, default="")
    skills: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class JobEvent(Base):
    """Why a card is where it is."""

    __tablename__ = "job_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = owner()
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    email_id: Mapped[str | None] = mapped_column(String(64))  # empty when the user moved it
    thread_id: Mapped[str] = mapped_column(String(64), default="")
    kind: Mapped[str] = mapped_column(String(10))  # added, moved or email
    stage: Mapped[str] = mapped_column(String(10))
    subject: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = mapped_column(UTCDateTime)

    __table_args__ = (Index("ix_job_events_user_email", "user_id", "email_id"),)


class DismissedReminder(Base):
    __tablename__ = "dismissed_reminders"

    user_id: Mapped[str] = owner(primary_key=True)
    key: Mapped[str] = mapped_column(String(150), primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
