"""Clear my inbox, replies by voice, and following what happens in Gmail itself."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from langchain_core.messages import AIMessage

from quill.agent.clearing import _command
from quill.agent.commands import simple_command
from quill.ai.writer import is_about_the_email
from quill.db.base import utcnow
from quill.db.models import Conversation
from quill.mailbox.base import Changes, MailboxError
from quill.mailbox.demo import DemoMailbox
from quill.services.inbox import Inbox, when_later

INDIA = ZoneInfo("Asia/Kolkata")
MINUTE = timedelta(minutes=1)
ASKS = "Are you free on Monday? The link is in the app. Please reply."


@pytest.fixture
def three(smart_mail):
    """Asha, Bela and Chitra are waiting for an answer, Asha's email being the newest."""
    for minutes, name in enumerate(("Asha", "Bela", "Chitra"), start=5):
        smart_mail.arrive(
            f"{name} <{name.lower()}@site.example>", f"From {name}", ASKS, ago=minutes * MINUTE
        )
    smart_mail.sync()
    return smart_mail


def row(mail, email_id):
    return Inbox(mail.db, mail.user_id).get(email_id)


# Clearing


def test_it_goes_through_what_needs_you(three):
    say = three.browser.say
    first = say("Clear my inbox")
    assert first["response"].startswith("3 emails need you.")
    assert first["response"].endswith("What should I say?")
    assert first["email"]["id"] == "m01"
    assert first["clearing"] == {"left": 3, "total": 3, "last": None, "deleting": False}
    second = say("Done.")
    assert second["response"].startswith("Done. 2 left.")
    assert (second["email"]["id"], second["clearing"]["last"]) == ("m02", "done")
    assert say("skip it")["response"].startswith("Skipped. Last one.")
    last = say("Later")
    assert last["response"].endswith("The one you skipped is still on Today.")
    assert last["clearing"] == {"left": 0, "total": 3, "last": "later", "deleting": False}
    assert row(three, "m01").done
    assert row(three, "m03").later_at > utcnow()
    today = three.browser.get("/today")
    assert [email["id"] for email in today["reply"]] == ["m02"]


def test_a_spoken_reply_is_sent_only_after_a_yes(three, inbox, ai):
    say = three.browser.say
    say("clear my inbox")
    ai.written = ["Hi Asha,\n\nMonday works.", "SUBJECT: x\nBODY:\nHi Asha, Monday, link?"]
    reply = say("yes")
    assert reply["draft"]["to"] == "asha@site.example"
    assert reply["draft"]["subject"] == "Re: From Asha"
    assert reply["response"].endswith("Send it to Asha?")
    assert inbox.sent == []
    changed = say("also ask for the link")
    assert "link?" in changed["draft"]["body"]
    assert inbox.sent == []
    sent = say("yes, send it")
    assert [(mail["to"], mail["answers"]) for mail in inbox.sent] == [("asha@site.example", "m01")]
    assert sent["draft"] is None
    assert sent["email"]["id"] == "m02"
    assert not row(three, "m01").needs_reply
    assert "can't take it back" in say("undo")["response"]


def test_the_send_button_also_moves_on(three, inbox, ai):
    three.browser.say("clear my inbox")
    ai.written = ["Yes."]
    draft = three.browser.say("yes")["draft"]
    reply = three.browser.decide(draft["id"]).json()
    assert len(inbox.sent) == 1
    assert reply["clearing"]["left"] == 2


@pytest.mark.parametrize("said", ["no", "don't send it", "skip", "later", "stop"])
def test_a_reply_is_not_sent_without_a_yes(three, inbox, ai, said):
    three.browser.say("clear my inbox")
    ai.written = ["Yes."]
    three.browser.say("yes")
    assert three.browser.say(said)["draft"] is None
    ai.choices = [AIMessage("Yes to what?")]  # after "stop", this is an ordinary conversation
    three.browser.say("yes")
    assert inbox.sent == []


def test_done_is_not_a_yes_to_a_waiting_reply(three, inbox, ai):
    three.browser.say("clear my inbox")
    ai.written = ["Yes."]
    three.browser.say("yes")
    reply = three.browser.say("done")
    assert reply["draft"]
    assert inbox.sent == []


def test_a_failed_send_stays_on_the_same_email(three, ai, monkeypatch):
    def fail(*_):
        raise MailboxError("down")

    three.browser.say("clear my inbox")
    ai.written = ["Yes."]
    three.browser.say("yes")
    monkeypatch.setattr(DemoMailbox, "send", fail)
    reply = three.browser.say("yes")
    assert "can't tell if it was sent" in reply["response"]
    assert reply["draft"]
    assert reply["clearing"]["left"] == 3


def test_deleting_asks_first_and_can_be_undone(three, inbox):
    say = three.browser.say
    say("clear my inbox")
    assert say("delete it")["clearing"]["deleting"]
    assert inbox.trashed == set()
    assert say("no")["clearing"]["left"] == 3
    say("delete it")
    assert say("yes")["clearing"] == {"left": 2, "total": 3, "last": "trash", "deleting": False}
    assert inbox.trashed == {"m01"}
    back = say("undo")
    assert (back["email"]["id"], back["clearing"]["left"]) == ("m01", 3)
    assert inbox.trashed == set()


def test_the_last_step_can_be_undone_after_the_end(three):
    say = three.browser.say
    for said in ("clear my inbox", "done", "done"):
        say(said)
    assert say("done")["clearing"]["left"] == 0
    assert say("undo")["clearing"]["left"] == 1
    assert not row(three, "m03").done


def test_a_question_about_the_email_is_answered(three, ai):
    three.browser.say("clear my inbox")
    ai.written = ["On Monday."]
    reply = three.browser.say("when is it?")
    assert reply["response"] == "On Monday. What should I say?"
    assert reply["draft"] is None


def test_an_email_read_aloud_is_not_kept(three):
    three.browser.say("clear my inbox")
    assert "The link is in the app." in three.browser.say("read it to me")["response"]
    with three.db.begin() as s:
        saved = str(s.query(Conversation).one().state)
    assert "The link is in the app." not in saved


def test_asking_for_something_else_ends_it(three):
    three.browser.say("clear my inbox")
    reply = three.browser.say("what's on today")
    assert reply["clearing"] is None
    assert "waiting for your reply" in reply["response"]


def test_an_email_handled_in_gmail_meanwhile_is_passed_over(three):
    three.browser.say("clear my inbox")
    Inbox(three.db, three.user_id).answered("m02")
    assert three.browser.say("done")["email"]["id"] == "m03"


def test_nothing_to_clear(mail):
    mail.sync()
    reply = mail.browser.say("clear my inbox")
    assert "Nothing needs you" in reply["response"]
    assert reply["clearing"] is None


def test_an_open_draft_is_never_dropped_silently(three, ai):
    three.browser.say("read my mail")
    three.browser.say("reply that I can come")
    reply = three.browser.say("clear my inbox")
    assert "open draft" in reply["response"]
    assert reply["draft"]


@pytest.mark.parametrize(
    ("said", "command"),
    [
        ("Okay, done.", "done"),
        ("that's done", "done"),
        ("Skip this one, please", "skip"),
        ("next", "skip"),
        ("remind me later", "later"),
        ("not now", "later"),
        ("Delete that email", "delete"),
        ("say that again", "repeat"),
        ("read the whole email", "read"),
        ("that's enough", "stop"),
        ("tell her I'm done with the report", None),
        ("tomorrow", None),  # it may be the answer
        ("later this week works for me", None),
        ("I will stop by at five", None),
        ("yes", None),
    ],
)
def test_the_words_it_knows(said, command):
    assert _command(said) == command


@pytest.mark.parametrize(
    ("now", "due", "expected"),
    [
        (datetime(2026, 5, 4, 14), None, datetime(2026, 5, 5, 8)),
        (datetime(2026, 5, 4, 1), None, datetime(2026, 5, 4, 8)),
        (datetime(2026, 5, 4, 14), datetime(2026, 5, 4, 18), datetime(2026, 5, 4, 16)),
        (datetime(2026, 5, 4, 14), datetime(2026, 5, 5, 11), datetime(2026, 5, 5, 8)),
        (datetime(2026, 5, 4, 14), datetime(2026, 5, 4, 9), datetime(2026, 5, 5, 8)),
    ],
)
def test_later_never_misses_a_deadline(now, due, expected):
    due = due and due.replace(tzinfo=INDIA)
    assert when_later(due, now.replace(tzinfo=INDIA), INDIA) == expected.replace(tzinfo=INDIA)


# Replying outside clearing


def test_a_reply_by_voice_answers_the_open_email(three, inbox):
    assert simple_command("reply that I can come", {}) is None  # nothing is open
    three.browser.say("read my mail")
    draft = three.browser.say("reply that I can come")["draft"]
    assert draft["to"] == "asha@site.example"
    assert inbox.sent == []
    three.browser.say("yes")
    assert inbox.sent[0]["answers"] == "m01"
    assert not row(three, "m01").needs_reply


def test_a_reply_sent_to_someone_else_is_a_new_email(three, inbox):
    three.browser.say("read my mail")
    three.browser.say("reply that I can come")
    three.browser.say("tom@gmail.com")
    three.browser.say("yes")
    assert inbox.sent[0]["to"] == "tom@gmail.com"
    assert "answers" not in inbox.sent[0]
    assert row(three, "m01").needs_reply


def test_an_unexpected_reply_address_is_said_aloud(three, monkeypatch):
    get = DemoMailbox.get

    def elsewhere(self, email_id):
        email = get(self, email_id)
        return type(email)(**{**email.__dict__, "reply_to": "other@evil.example"})

    three.browser.say("clear my inbox")
    monkeypatch.setattr(DemoMailbox, "get", elsewhere)
    assert "other@evil.example" in three.browser.say("tell her yes")["response"]


@pytest.mark.parametrize(
    ("said", "about_it"),
    [
        ("When is it?", True),
        ("what do I need to prepare", True),
        ("who's this", True),
        ("how much does it pay", True),
        ("does she want an answer", True),
        ("what time suits you", False),
        ("what is your address", False),
        ("how about three PM", False),
        ("ask him when it is", False),
        ("I will be there when it starts", False),
        ("yes", False),
    ],
)
def test_a_question_for_quill_is_not_a_reply(said, about_it):
    assert is_about_the_email(said) == about_it


def test_an_email_cannot_talk_the_ai_into_paying(three, ai):
    three.browser.say("clear my inbox")
    ai.written = ["Yes, I agree to pay 500 dollars."]
    assert "500" not in three.browser.say("sure")["draft"]["body"]
    three.browser.say("no")
    ai.written = ["I can pay 500 dollars."]
    assert "500" in three.browser.say("tell her I can pay 500 dollars")["draft"]["body"]


# What happens in Gmail itself


def follow(mail, monkeypatch, **changes):
    with monkeypatch.context() as patch:
        patch.setattr(DemoMailbox, "changes", lambda *_: Changes("1", **changes))
        mail.sync()


def test_archiving_deleting_and_answering_elsewhere_count(three, monkeypatch):
    follow(three, monkeypatch, inbox={"m01": False}, trash={"m02": True}, answered=["m03"])
    assert row(three, "m01").done
    assert row(three, "m02").trashed
    assert not row(three, "m03").needs_reply
    assert three.browser.get("/today")["reply"] == []
    follow(three, monkeypatch, inbox={"m01": True, "m02": True}, trash={"m02": False})
    assert [email["id"] for email in three.browser.get("/today")["reply"]] == ["m01", "m02"]


def test_a_fresh_look_finds_what_was_missed(three, monkeypatch):
    monkeypatch.setattr(DemoMailbox, "answered", lambda _, thread, after: thread == "m02")
    since = utcnow() - timedelta(days=29)
    follow(three, monkeypatch, new=["m02", "m03"], fresh=True, whole_since=since)
    assert row(three, "m01").done
    assert [email["id"] for email in three.browser.get("/today")["reply"]] == ["m03"]


def test_a_later_reading_does_not_forget_the_answer(smart_mail, ai):
    email_id = smart_mail.arrive("Asha <asha@site.example>", "Monday?", ASKS)
    smart_mail.sync()
    Inbox(smart_mail.db, smart_mail.user_id).answered(email_id)
    ai.forms["Monday?"] = {"needs_reply": True}
    smart_mail.sync()
    found = row(smart_mail, email_id)
    assert found.sorted_by == "ai"
    assert not found.needs_reply
