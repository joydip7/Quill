"""What matters today, as lists for the screen and as a few sentences to say aloud."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from email.utils import parseaddr
from zoneinfo import ZoneInfo

from quill.dates import say_when
from quill.db.base import Database, utcnow
from quill.db.models import Job, MailConnection, SortedEmail, User
from quill.services.inbox import Inbox
from quill.services.jobs import STAGES, Jobs, job_title

DAY = timedelta(days=1)


@dataclass
class Event:
    kind: str  # interview or deadline
    at: datetime
    job: Job


@dataclass
class Today:
    headline: str  # short, for the screen
    briefing: str  # everything, to say aloud
    urgent: list[SortedEmail]
    reply: list[SortedEmail]
    warnings: list[SortedEmail]
    new_jobs: list[Job]
    upcoming: list[Event]
    counts: dict[str, int]
    waiting: int
    starting: bool  # nothing has been read yet


def sender_name(email: SortedEmail) -> str:
    name, address = parseaddr(email.sender)
    return name or address or email.sender


def join_names(names: list[str]) -> str:
    names = list(dict.fromkeys(names))
    if len(names) > 3:
        names = [*names[:2], f"{len(names) - 2} others"]
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def _greeting(now: datetime, name: str) -> str:
    part = "morning" if now.hour < 12 else "afternoon" if now.hour < 17 else "evening"
    return f"Good {part}{f', {name}' if name else ''}."


def _is_urgent(email: SortedEmail, now: datetime) -> bool:
    if email.due_at:
        return now - DAY < email.due_at < now + DAY
    return email.category == "urgent" and email.received_at > now - 3 * DAY


def _on(when: str) -> str:
    """Makes "Monday" into "on Monday", and leaves "tomorrow" alone."""
    return when if when[0].islower() else f"on {when}"


def say_email(email: SortedEmail, now: datetime, zone: ZoneInfo) -> str:
    """The summary, with the name and the date only when it doesn't mention them itself."""
    name, summary = sender_name(email), email.summary.rstrip(".")
    said = f"{summary}." if name.lower() in summary.lower() else f"{name}: {summary}."
    if email.due_at:
        when = say_when(email.due_at, now, zone)
        date = f"{email.due_at.astimezone(zone):%-d %B}"
        if not any(day.lower() in summary.lower() for day in (when.split(" at ")[0], date)):
            said += f" Due {_on(when)}."
    return said


def upcoming_events(jobs: list[Job], now: datetime) -> list[Event]:
    """Interviews, and deadlines you haven't applied for, in the next week."""
    events = [
        *(Event("interview", j.interview_at, j) for j in jobs if j.stage != "closed"),
        *(Event("deadline", j.deadline_at, j) for j in jobs if j.stage == "found"),
    ]
    soon = [event for event in events if event.at and now < event.at < now + 7 * DAY]
    return sorted(soon, key=lambda event: event.at)


def build_today(db: Database, user: User) -> Today:
    now, zone = utcnow(), ZoneInfo(user.timezone)
    inbox = Inbox(db, user.id)
    everything = inbox.recent(14)
    warnings = [email for email in everything if email.warnings]
    recent = [e for e in everything if e.category != "promotion" and not e.warnings]
    urgent = [email for email in recent if _is_urgent(email, now)]
    urgent.sort(key=lambda email: email.due_at or now)
    reply = [email for email in recent if email.needs_reply and email not in urgent]

    jobs = Jobs(db, user.id).all()
    new_jobs = [job for job in jobs if job.stage == "found" and job.created_at > now - 3 * DAY]
    upcoming = upcoming_events(jobs, now)

    with db.begin() as session:
        connection = session.get(MailConnection, user.id)
    starting = connection is not None and connection.cursor is None

    if starting:
        main = "I'm reading your mail now."
    elif urgent:
        main = f"{len(urgent)} {'thing needs' if len(urgent) == 1 else 'things need'} you soon."
    elif reply:
        main = "Nothing is urgent, but someone is waiting for your reply."
    else:
        main = "Nothing needs you right now."
    headline = f"{_greeting(now.astimezone(zone), user.name)} {main}"

    said = [headline, *(say_email(email, now, zone) for email in urgent[:3])]
    if reply:
        waits = "is" if len(reply) == 1 else "are"
        said.append(
            f"{join_names([sender_name(email) for email in reply])} {waits} waiting for your reply."
        )
    for event in upcoming[:3]:
        when = _on(say_when(event.at, now, zone))
        if event.kind == "interview":
            said.append(f"You have an interview with {event.job.company} {when}.")
        else:
            said.append(f"Applications for {event.job.company} close {when}.")
    if warnings:
        said.append(
            f"Be careful with {join_names([sender_name(email) for email in warnings])}. "
            "It looks like a job scam."
        )
    return Today(
        headline=headline,
        briefing=" ".join(said),
        urgent=urgent,
        reply=reply,
        warnings=warnings,
        new_jobs=new_jobs,
        upcoming=upcoming,
        counts=inbox.counts(),
        waiting=inbox.waiting(),
        starting=starting,
    )


SAID = {
    "offer": "Offers",
    "interview": "Interviews",
    "applied": "Applied, no answer yet",
    "found": "Not applied yet",
    "closed": "Closed",
}


def job_overview(jobs: list[Job], stage: str | None, user: User) -> str:
    """Where the applications stand, best news first."""
    if not jobs:
        return "I'm not tracking any jobs yet. They appear when emails about them arrive."
    now, zone = utcnow(), ZoneInfo(user.timezone)
    said = [] if stage else [f"I'm tracking {len(jobs)} {'job' if len(jobs) == 1 else 'jobs'}."]
    for name in [stage] if stage else sorted(STAGES, key=list(SAID).index):
        here = [job for job in jobs if job.stage == name]
        titles = []
        for job in here:
            at = job.interview_at if name == "interview" else None
            when = f", {say_when(at, now, zone)}" if at and at > now else ""
            titles.append(job_title(job) + when)
        if titles:
            said.append(f"{SAID[name]}: {'; '.join(titles)}.")
        elif stage:
            said.append(f"{SAID[name]}: none.")
    return " ".join(said)
