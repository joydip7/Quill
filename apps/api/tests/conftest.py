import json
import os
from datetime import timedelta

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from sqlalchemy import delete, select

from quill.ai.llm import AI, AIUnavailable, ShareUsed
from quill.config import Settings
from quill.db.base import Base, utcnow
from quill.db.models import DemoEmail, MailConnection
from quill.google import Google, GoogleError, Grant
from quill.mailbox.demo import DemoMailbox
from quill.main import create_app
from quill.worker import Worker

CHAT = "test-conversation"
ORIGIN = "http://localhost:3000"
KEY = Fernet.generate_key().decode()


class FakeAI(AI):
    """Stands in for the model: returns queued choices and records what it was shown."""

    def __init__(self):
        self._allow = lambda: True
        self.choices: list[AIMessage] = []
        self.seen: list[list] = []
        self.forms: dict[str, dict] = {}  # what the reader answers, by subject
        self.read: list[str] = []
        self.answers: list[dict] = []  # what it answers to questions, in order
        self.asked: list[str] = []
        self.written: list[str] = []  # what the writer answers, in order

    @property
    def enabled(self):
        return True

    def choose(self, messages, tools):
        self.seen.append(messages)
        return self.choices.pop(0)

    def write(self, prompt):
        if self.written:
            return self.written.pop(0)
        return "SUBJECT: Hello\nBODY:\nHi there" if "SUBJECT:" in prompt else "A summary."

    def extract(self, prompt, parse):
        if "The question: " in prompt:
            self.asked.append(prompt)
            if not self.answers:
                raise AIUnavailable
            return parse(json.dumps({"found": "yes"} | self.answers.pop(0)))
        subject = prompt.split("\nSubject: ")[1].split("\n")[0]
        if not self._allow():
            raise ShareUsed
        if subject not in self.forms:
            raise AIUnavailable
        self.read.append(subject)
        blank = {"category": "general", "summary": f"About {subject}."}
        return parse(json.dumps(blank | self.forms[subject]))

    def will_call(self, name, **args):
        call = {"name": name, "args": args, "id": f"call-{len(self.choices)}"}
        self.choices.append(AIMessage(content="", tool_calls=[call]))


class FakeGoogle(Google):
    """Google with invented people. The code is the person's name."""

    def __init__(self, settings):
        super().__init__(settings)
        self.revoked = []
        self.gmail = True

    def exchange(self, code, verifier):
        if code == "broken":
            raise GoogleError
        return Grant(code, f"{code}@gmail.example", code.title(), f"refresh-{code}", self.gmail)

    def revoke(self, token):
        self.revoked.append(token)
        return True


class Browser:
    """One person's browser."""

    def __init__(self, app):
        self.app = app
        self.http = TestClient(app, base_url="http://localhost", headers={"Origin": ORIGIN})

    def user(self):
        return self.http.get("/status").json()["user"]

    def say(self, text, chat=CHAT):
        reply = self.http.post("/chat", json={"conversation_id": chat, "text": text})
        assert reply.status_code == 200, reply.text
        return reply.json()

    def decide(self, draft_id, decision="send", chat=CHAT):
        body = {"conversation_id": chat, "draft_id": draft_id, "decision": decision}
        return self.http.post("/drafts/decision", json=body)

    def get(self, path):
        reply = self.http.get(path)
        assert reply.status_code == 200, reply.text
        return reply.json()

    def google(self, code, gmail=False):
        start = self.http.get(f"/auth/google/start?gmail={gmail}", follow_redirects=False)
        assert start.status_code == 303, start.text
        state = start.headers["location"].split("&state=")[1].split("&")[0]
        reply = self.http.get(
            "/auth/google/callback", params={"state": state, "code": code}, follow_redirects=False
        )
        return reply.headers["location"]


class Inbox:
    """What really happened to the demo inbox."""

    def __init__(self, db):
        self.db = db
        self.sent = []

    def _ids(self, column):
        with self.db.begin() as s:
            return set(s.scalars(select(DemoEmail.id).where(column.is_(True))))

    @property
    def starred(self):
        return self._ids(DemoEmail.starred)

    @property
    def trashed(self):
        return self._ids(DemoEmail.trashed)


@pytest.fixture
def make_app(tmp_path):
    """Builds Quill on an empty database. Set TEST_DATABASE_URL to test on Postgres."""
    engines = []

    def make(ai=None, **settings):
        config = {
            "database_url": os.environ.get("TEST_DATABASE_URL", f"sqlite:///{tmp_path}/test.db"),
            "groq_api_key": "",
            "cloudflare_api_token": "",
            "deepgram_api_key": "",
            "google_client_id": "client",
            "google_client_secret": "secret",
            "token_keys": KEY,
            "run_worker": False,
            **settings,
        }
        settings = Settings(_env_file=None, **config)
        app = create_app(settings, ai, FakeGoogle(settings))
        engine = app.state.context.db.engine
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        engines.append(engine)
        return app

    yield make
    for engine in engines:
        engine.dispose()


@pytest.fixture
def inbox(monkeypatch):
    inbox = Inbox(None)
    monkeypatch.setattr(
        DemoMailbox,
        "send",
        lambda _, to, subject, body, answers=None: inbox.sent.append(
            {"to": to, "subject": subject, "body": body}
            | ({"answers": answers.id} if answers else {})
        ),
    )
    return inbox


def _demo(app, inbox):
    inbox.db = app.state.context.db
    browser = Browser(app)
    assert browser.http.post("/auth/demo", json={"timezone": "Asia/Kolkata"}).status_code == 200
    return browser


@pytest.fixture
def quill(make_app, inbox):
    """Someone trying the demo, in basic mode."""
    return _demo(make_app(), inbox)


@pytest.fixture
def ai():
    return FakeAI()


@pytest.fixture
def smart(make_app, inbox, ai):
    """Someone trying the demo, with a scripted model."""
    return _demo(make_app(ai), inbox)


class Mail:
    """A demo inbox that starts empty, so a test decides what arrives."""

    def __init__(self, browser):
        self.browser = browser
        self.context = browser.app.state.context
        self.db = self.context.db
        self.worker = Worker(self.context)
        with self.db.begin() as s:
            self.user_id = s.scalar(select(MailConnection.user_id))
            s.execute(delete(DemoEmail))
        self._count = 0

    def arrive(self, sender, subject, body="", thread=None, ago=timedelta(minutes=5), **values):
        self._count += 1
        email_id = f"m{self._count:02}"
        with self.db.begin() as s:
            s.add(
                DemoEmail(
                    user_id=self.user_id,
                    id=email_id,
                    thread_id=thread or email_id,
                    sender=sender,
                    subject=subject,
                    body=body,
                    received_at=utcnow() - ago,
                    **values,
                )
            )
        return email_id

    def sync(self):
        with self.db.begin() as s:
            for connection in s.scalars(select(MailConnection)):
                connection.next_sync_at = utcnow()
                connection.cursor = None  # tests add mail in the past
        self.worker.run_once()

    def shown(self, email_id):
        emails = self.browser.get("/emails")["emails"]
        return next((email for email in emails if email["id"] == email_id), None)


@pytest.fixture
def mail(quill):
    return Mail(quill)


@pytest.fixture
def smart_mail(smart):
    return Mail(smart)
