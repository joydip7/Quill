"""The buttons of the inbox: reply, write, star and trash."""

import uuid

import pytest

MEERA = "Meera <meera@lumen.example>"


def outgoing(**changes):
    return {
        "id": uuid.uuid4().hex,
        "to": "meera@lumen.example",
        "subject": "Re: Friday",
        "body": "Four works for me.",
        **changes,
    }


@pytest.fixture
def friday(smart_mail, ai):
    ai.forms = {"Friday": {"summary": "Meera asks about four.", "needs_reply": True}}
    smart_mail.arrive(MEERA, "Friday", "Is four fine?")
    smart_mail.sync()
    return smart_mail


def test_a_reply_goes_out_once_and_the_email_stops_waiting(friday, inbox):
    http = friday.browser.http
    assert friday.shown("m01")["needs_reply"]
    email = outgoing(answers="m01")
    assert http.post("/emails/send", json=email).json() == {"status": "demo"}
    assert http.post("/emails/send", json=email).status_code == 409
    assert [sent["to"] for sent in inbox.sent] == ["meera@lumen.example"]
    assert not friday.shown("m01")["needs_reply"]


def test_writing_a_reply_sends_nothing(friday, inbox, ai):
    text = friday.browser.get("/emails/m01/text")
    assert text == {"text": "Is four fine?", "address": "meera@lumen.example", "starred": False}
    body = {"request": "yes", "answers": "m01"}
    written = friday.browser.http.post("/emails/write", json=body).json()
    assert written == {"subject": "Re: Friday", "body": "A summary."}
    assert inbox.sent == []


def test_without_ai_the_reply_uses_your_own_words(mail):
    mail.arrive(MEERA, "Re: Friday")
    body = {"request": "four works", "answers": "m01"}
    written = mail.browser.http.post("/emails/write", json=body).json()
    assert written["subject"] == "Re: Friday"
    assert "Four works" in written["body"]
    assert "[" not in written["body"]


@pytest.mark.parametrize(
    "change",
    [
        {"to": "not an address"},
        {"to": "a@site.example, b@site.example"},
        {"to": "a@site.example\nBcc: b@site.example"},
        {"subject": "Hi\nBcc: b@site.example"},
        {"body": "  "},
        {"id": "again"},
    ],
)
def test_a_broken_email_is_not_sent(friday, inbox, change):
    reply = friday.browser.http.post("/emails/send", json=outgoing(**change))
    assert reply.status_code == 422
    assert inbox.sent == []


def test_star_and_trash_can_be_taken_back(friday, inbox):
    def change(**changes):
        assert friday.browser.http.patch("/emails/m01", json=changes).status_code == 200

    change(starred=True)
    assert friday.browser.get("/emails/m01/text")["starred"]
    change(starred=False)
    assert inbox.starred == set()
    change(trashed=True)
    assert inbox.trashed == {"m01"}
    assert friday.shown("m01") is None
    change(trashed=False)
    assert friday.shown("m01")


def test_nobody_can_answer_or_trash_someone_elses_email(friday, inbox):
    from conftest import Browser

    other = Browser(friday.browser.app)
    other.http.post("/auth/demo", json={"timezone": "Asia/Kolkata"})
    assert other.http.post("/emails/send", json=outgoing(answers="m01")).status_code == 409
    assert other.http.patch("/emails/m01", json={"trashed": True}).status_code == 404
    assert inbox.sent == []
    assert inbox.trashed == set()
