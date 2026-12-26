"""Reminders are worked out from the cards and emails as they are now, so they are never stale."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from email.utils import parseaddr
from zoneinfo import ZoneInfo

from sqlalchemy import select

from quill.dates import say_when
from quill.db.base import Database, utcnow
from quill.db.models import DismissedReminder, Job, SortedEmail, User
from quill.services.inbox import Inbox
from quill.services.jobs import Jobs, job_title

HOUR = timedelta(hours=1)
APPLY_AHEAD = 48 * HOUR
INTERVIEW_AHEAD = 24 * HOUR
DUE_AHEAD = 24 * HOUR
REPLY_AFTER = 24 * HOUR


@dataclass
class Reminder:
    key: str  # changes with the date, so a moved interview reminds again
    kind: str  # interview, deadline, due or reply
    text: str
    at: datetime | None


def _stamp(moment: datetime) -> str:
    return f"{moment:%Y%m%dT%H%M}"


def _from_job(job: Job, now: datetime, zone: ZoneInfo):
    interview = job.interview_at if job.stage != "closed" else None
    if interview and now < interview < now + INTERVIEW_AHEAD:
        when = say_when(job.interview_at, now, zone)
        key = f"interview:{job.id}:{_stamp(job.interview_at)}"
        yield Reminder(key, "interview", f"Interview {when}: {job_title(job)}.", job.interview_at)
    if job.stage == "found" and job.deadline_at and now < job.deadline_at < now + APPLY_AHEAD:
        when = say_when(job.deadline_at, now, zone)
        key = f"deadline:{job.id}:{_stamp(job.deadline_at)}"
        yield Reminder(key, "deadline", f"Apply by {when}: {job_title(job)}.", job.deadline_at)


def _from_email(email: SortedEmail, now: datetime, zone: ZoneInfo):
    name, address = parseaddr(email.sender)
    if email.category != "job" and email.due_at and now < email.due_at < now + DUE_AHEAD:
        key = f"due:{email.id}:{_stamp(email.due_at)}"
        text = f"Due {say_when(email.due_at, now, zone)}: {email.subject}."
        yield Reminder(key, "due", text, email.due_at)
    elif email.needs_reply and email.received_at < now - REPLY_AFTER:
        text = f"{name or address} is still waiting for your reply about {email.subject}."
        yield Reminder(f"reply:{email.id}", "reply", text, None)


def build_reminders(db: Database, user: User) -> list[Reminder]:
    now, zone = utcnow(), ZoneInfo(user.timezone)
    found = [found for job in Jobs(db, user.id).all() for found in _from_job(job, now, zone)]
    for email in Inbox(db, user.id).recent(7):
        if not email.warnings and email.category != "promotion":
            found.extend(_from_email(email, now, zone))
    with db.begin() as s:
        query = select(DismissedReminder.key).where(DismissedReminder.user_id == user.id)
        dismissed = set(s.scalars(query))
    kept = [reminder for reminder in found if reminder.key not in dismissed]
    return sorted(kept, key=lambda reminder: (reminder.at is None, reminder.at or now))


def dismiss(db: Database, user: User, key: str) -> None:
    with db.begin() as s:
        s.merge(DismissedReminder(user_id=user.id, key=key))
