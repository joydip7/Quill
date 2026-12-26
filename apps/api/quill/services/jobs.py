import re
from dataclasses import dataclass, field

from sqlalchemy import select

from quill.ai.reader import JobInfo, Stage
from quill.db.base import Database, utcnow
from quill.db.models import Job, JobEvent, new_id
from quill.mailbox.base import Email

STAGES: tuple[Stage, ...] = ("found", "applied", "interview", "offer", "closed")
RANK = {stage: rank for rank, stage in enumerate(STAGES)}

_COMPANY_NOISE = {
    "inc", "ltd", "limited", "llc", "llp", "pvt", "private", "gmbh", "corp", "co", "company",
    "the", "careers", "hiring", "recruitment", "team",
}  # fmt: skip
_ROLE_NOISE = {
    "intern", "interns", "internship", "trainee", "role", "position", "job", "the", "a", "an",
    "and", "of", "for", "in", "at",
}  # fmt: skip


def _words(text: str, noise: set[str]) -> set[str]:
    return {word for word in re.findall(r"[^\W_]+", text.lower()) if word not in noise}


def same_company(one: str, other: str) -> bool:
    """So "BrightPath" and "BrightPath Analytics Pvt Ltd" are the same."""
    a, b = _words(one, _COMPANY_NOISE), _words(other, _COMPANY_NOISE)
    return bool(a and b) and (a <= b or b <= a or "".join(sorted(a)) == "".join(sorted(b)))


def same_role(one: str, other: str) -> bool:
    """So "Software Engineer" and "Software Engineering Internship" are the same."""
    a, b = ({word[:6] for word in _words(role, _ROLE_NOISE)} for role in (one, other))
    return not a or not b or a <= b or b <= a


def job_title(job: Job) -> str:
    return f"{job.role} at {job.company}" if job.role else job.company


@dataclass
class Card:
    job: Job
    events: list[JobEvent] = field(default_factory=list)


def _find(session, user_id: str, info: JobInfo, email: Email, only_one: bool) -> Job | None:
    """The card an email is about, if there is one."""
    jobs = list(
        session.scalars(select(Job).where(Job.user_id == user_id).order_by(Job.stage_at.desc()))
    )
    in_thread = set()
    if email.thread_id:
        query = select(JobEvent.job_id).where(
            JobEvent.user_id == user_id, JobEvent.thread_id == email.thread_id
        )
        in_thread = set(session.scalars(query))
    fitting = [job for job in jobs if same_role(job.role, info.role)]
    if only_one and len(in_thread) == 1:
        for job in fitting:
            if job.id in in_thread:
                return job
    fitting = [job for job in fitting if same_company(job.company, info.company)]
    exact = [job for job in fitting if job.role.lower() == info.role.lower()]
    # A card that is still open is the more likely one.
    fitting.sort(key=lambda job: (job.id not in in_thread, job not in exact, job.stage == "closed"))
    return fitting[0] if fitting else None


def _next_stage(job: Job, stage: Stage, newer: bool) -> bool:
    """Whether an email may move the card. Old news never moves it back."""
    if newer and job.stage == "closed":
        return stage in ("applied", "interview", "offer")
    if newer:
        return RANK[stage] > RANK[job.stage]
    return stage != "closed" != job.stage and RANK[stage] > RANK[job.stage]


def update_from_email(session, user_id: str, email: Email, found: list[JobInfo]) -> None:
    """Adds or moves cards. Reading the same email again changes nothing."""
    seen = select(JobEvent.id).where(JobEvent.user_id == user_id, JobEvent.email_id == email.id)
    if session.scalar(seen.limit(1)):
        return
    for info in found:
        job = _find(session, user_id, info, email, only_one=len(found) == 1)
        if job is None:
            kind = "added"
            job = Job(
                id=new_id(),
                user_id=user_id,
                company=info.company,
                role=info.role,
                stage=info.stage,
                stage_at=email.received_at,
            )
            session.add(job)
            session.flush()
            newer = True
        else:
            newer = email.received_at >= job.stage_at
            kind = "moved" if _next_stage(job, info.stage, newer) else "email"
            if kind == "moved":
                job.stage = info.stage
                job.stage_at = max(job.stage_at, email.received_at)
        for name in ("role", "deadline_at", "interview_at", "location", "pay", "skills"):
            value = getattr(info, name)
            keep = getattr(job, name)
            if value and (not keep or (newer and name.endswith("_at"))):
                setattr(job, name, value)
        session.add(
            JobEvent(
                user_id=user_id,
                job_id=job.id,
                email_id=email.id,
                thread_id=email.thread_id,
                kind=kind,
                stage=info.stage if kind != "email" else job.stage,
                subject=email.subject,
                at=email.received_at,
            )
        )
        session.flush()


class Jobs:
    """The job cards of one person."""

    def __init__(self, db: Database, user_id: str):
        self._db = db
        self._user_id = user_id

    def all(self) -> list[Job]:
        query = select(Job).where(Job.user_id == self._user_id).order_by(Job.stage_at.desc())
        with self._db.begin() as s:
            return list(s.scalars(query))

    def cards(self) -> list[Card]:
        cards = {job.id: Card(job) for job in self.all()}
        query = select(JobEvent).where(JobEvent.user_id == self._user_id)
        with self._db.begin() as s:
            for event in s.scalars(query.order_by(JobEvent.at.desc())):
                if event.job_id in cards:
                    cards[event.job_id].events.append(event)
        return list(cards.values())

    def _mine(self, session, job_id: str) -> Job | None:
        job = session.get(Job, job_id)
        return job if job and job.user_id == self._user_id else None

    def move(self, job_id: str, stage: Stage) -> bool:
        with self._db.begin() as s:
            job = self._mine(s, job_id)
            if job is None:
                return False
            if job.stage != stage:
                job.stage, job.stage_at = stage, utcnow()
                event = {"kind": "moved", "stage": stage, "at": job.stage_at}
                s.add(JobEvent(user_id=self._user_id, job_id=job.id, **event))
            return True

    def remove(self, job_id: str) -> bool:
        with self._db.begin() as s:
            job = self._mine(s, job_id)
            if job:
                s.delete(job)
            return job is not None

    def at_company(self, company: str) -> list[Job]:
        return [job for job in self.all() if same_company(job.company, company)]
