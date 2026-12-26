"""A made-up inbox for each demo user, so anyone can try Quill without connecting Gmail.

Every person, company and address here is invented. Nothing is ever really sent.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from quill.db.base import Database, utcnow
from quill.db.models import DemoEmail
from quill.mailbox.base import Changes, Email, EmailGone

HOUR = 60
DAY = 24 * HOUR


def _date(now: datetime, days: int) -> str:
    return f"{now + timedelta(days=days):%A %-d %B}"


def demo_emails(now: datetime) -> list[dict]:
    """The emails, with how many minutes ago each arrived. Negative ones arrive while you watch."""
    interview, deadline, call = _date(now, 2), _date(now, 5), _date(now, 1)
    rows = [
        (
            "d01", "lumen", 2 * HOUR, "Meera Nair <meera@lumenlabs.example>",
            "Interview invite: Frontend Intern, Lumen Labs",
            f"Hi, thanks for applying to the Frontend Intern role at Lumen Labs. We would like to "
            f"invite you to a 45 minute video interview on {interview} at 4 PM. Please reply by "
            f"tomorrow evening to confirm the slot. We will talk through one project from your "
            f"portfolio, so have it ready to share.",
        ),
        (
            "d02", "report", 3 * HOUR, "Prof. Anand Rao <anand.rao@college.example>",
            "URGENT: project report due today by 6 PM",
            "Your final project report is still missing from the portal. The deadline is today at "
            "6 PM and I cannot extend it. Please upload the PDF and send me a short confirmation.",
        ),
        (
            "d03", "northwind", 5 * HOUR, "Northwind Careers <careers@northwind.example>",
            "Software Engineering Internship, applications open",
            f"Northwind is hiring software engineering interns in Bengaluru for a six month "
            f"programme. Stipend: 40,000 rupees per month. Required skills: Python, SQL and Git. "
            f"Apply by {deadline} through our careers page.",
        ),
        (
            "d04", "sale", 7 * HOUR, "Kitchenly <offers@kitchenly.example>",
            "48 hours only: 40% off everything",
            "Our sale is here. Take 40 percent off pans, knives and storage with code WARM40. "
            "Free delivery on orders above 999 rupees.",
        ),
        (
            "d05", "review", 9 * HOUR, "Tara Singh <tara@studiofold.example>",
            "Portfolio review call tomorrow?",
            f"Hey, are you free on {call} at 11 AM for a 30 minute call? I looked at your "
            f"portfolio and have some notes that may help before you send out more applications.",
        ),
        (
            "d06", "scam", 20 * HOUR, "HR Desk <hr@global-hiring-desk.example>",
            "Congratulations! You are selected, pay to confirm",
            "You have been selected for a data entry job paying 65,000 rupees per month. No "
            "interview is needed. To confirm your joining, pay a refundable registration fee of "
            "2,500 rupees within 2 hours.",
        ),
        (
            "d07", "brightpath", 1 * DAY, "BrightPath Hiring <jobs@brightpath.example>",
            "We received your application: Data Analyst Intern",
            "Thank you for applying for the Data Analyst Intern role at BrightPath in Pune. Our "
            "team will review your application and get back to you within two weeks.",
        ),
        (
            "d08", "orbitpay", 2 * DAY, "Dev Malhotra <dev@orbitpay.example>",
            "Re: Your application for Junior Developer",
            "Hi, thank you for taking the time to apply for the Junior Developer role at "
            "OrbitPay. We have decided to move forward with other candidates this time. We liked "
            "your work and would be happy to hear from you again in six months.",
        ),
        (
            "d09", "photos", 2 * DAY + 3 * HOUR, "Riya Kapoor <riya@friends.example>",
            "Photos from the weekend",
            "Finally sorted the photos from the trip! I will share the album tonight. Also, you "
            "still owe me for the train tickets, no rush.",
        ),
        (
            "d10", "bloom", 3 * DAY, "Bloom Studio <hello@bloomstudio.example>",
            "Our new collection", "",
        ),
        (
            "d11", "brightpath", -2, "BrightPath Hiring <jobs@brightpath.example>",
            "Interview for Data Analyst Intern",
            f"Good news! We liked your application for the Data Analyst Intern role at BrightPath "
            f"and would like to meet you. Your interview is on {_date(now, 3)} at 10 AM over "
            f"video. Please reply to confirm.",
        ),
    ]
    promotions = {"d04", "d10"}
    return [
        {
            "id": email_id,
            "thread_id": thread,
            "sender": sender,
            "subject": subject,
            "body": body,
            "received_at": now - timedelta(minutes=minutes),
            "promotion": email_id in promotions,
        }
        for email_id, thread, minutes, sender, subject, body in rows
    ]


def add_demo_inbox(session, user_id: str) -> None:
    session.add_all(DemoEmail(user_id=user_id, **row) for row in demo_emails(utcnow()))


class DemoMailbox:
    is_demo = True

    def __init__(self, db: Database, user_id: str):
        self._db = db
        self._user_id = user_id

    def _arrived(self):
        return (
            select(DemoEmail)
            .where(
                DemoEmail.user_id == self._user_id,
                DemoEmail.received_at <= utcnow(),
                DemoEmail.trashed.is_(False),
            )
            .order_by(DemoEmail.received_at.desc())
        )

    def list_inbox(self, limit: int = 10) -> list[str]:
        with self._db.begin() as s:
            return [row.id for row in s.scalars(self._arrived().limit(limit))]

    def search_sender(self, sender: str, limit: int = 10) -> list[str]:
        wanted = sender.lower().strip()
        with self._db.begin() as s:
            rows = s.scalars(self._arrived())
            return [row.id for row in rows if wanted in row.sender.lower()][:limit]

    def search(self, words: list[str], limit: int = 50) -> list[str]:
        with self._db.begin() as s:
            rows = list(s.scalars(self._arrived()))
        text = {row.id: f"{row.sender} {row.subject} {row.body}".lower() for row in rows}
        return [i for i in text if all(word.lower() in text[i] for word in words)][:limit]

    def _row(self, session, email_id: str) -> DemoEmail:
        row = session.get(DemoEmail, (self._user_id, email_id))
        if row is None:
            raise EmailGone
        return row

    def get(self, email_id: str) -> Email:
        with self._db.begin() as s:
            row = self._row(s, email_id)
            return Email(
                id=row.id,
                sender=row.sender,
                subject=row.subject,
                body=row.body,
                received_at=row.received_at,
                thread_id=row.thread_id,
                promotion=row.promotion,
                starred=row.starred,
            )

    def prefetch(self, email_ids: list[str]) -> None:
        pass

    def _set(self, email_id: str, **values) -> None:
        with self._db.begin() as s:
            row = self._row(s, email_id)
            for name, value in values.items():
                setattr(row, name, value)

    def trash(self, email_id: str) -> None:
        self._set(email_id, trashed=True)

    def untrash(self, email_id: str) -> None:
        self._set(email_id, trashed=False)

    def star(self, email_id: str) -> None:
        self._set(email_id, starred=True)

    def unstar(self, email_id: str) -> None:
        self._set(email_id, starred=False)

    def send(self, to: str, subject: str, body: str, answers: Email | None = None) -> None:
        pass  # a demo never sends

    def answered(self, thread_id: str, after: datetime) -> bool:
        return False  # replies are only ever written in Quill, which remembers them itself

    def changes(self, cursor: str | None) -> Changes:
        since = datetime.fromisoformat(cursor) if cursor else datetime(2000, 1, 1, tzinfo=UTC)
        now = utcnow()
        with self._db.begin() as s:
            rows = list(s.scalars(self._arrived().where(DemoEmail.received_at > since)))
        return Changes(now.isoformat(), [row.id for row in rows if row.received_at <= now])
