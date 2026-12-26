from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from langchain_core.messages import AIMessage

from quill.agent.commands import simple_command
from quill.agent.tools import TOOLS
from quill.db.base import utcnow
from quill.mailbox.base import MailboxError
from quill.mailbox.demo import DemoMailbox
from quill.services.conversations import Conversations


def ready_draft(quill):
    quill.say("write an email about the internship")
    return quill.say("tara@studiofold.example")["draft"]


# Sending


def test_no_dont_send_it_does_not_send(quill, inbox):
    draft = ready_draft(quill)
    reply = quill.say("No, don't send it")
    assert inbox.sent == []
    assert reply["draft"] == draft  # kept, to be changed


def test_yes_sends_exactly_what_was_shown(quill, inbox):
    draft = ready_draft(quill)
    reply = quill.say("yes")
    assert inbox.sent == [{key: draft[key] for key in ("to", "subject", "body")}]
    assert "no real email" in reply["response"]


def test_an_unclear_reply_keeps_the_draft_unsent(quill, inbox):
    draft = ready_draft(quill)
    assert quill.say("hmm is that ok to send?")["draft"] == draft
    assert inbox.sent == []


def test_yes_without_a_recipient_does_not_send(quill, inbox):
    quill.say("write an email about the internship")
    quill.say("yes")
    assert inbox.sent == []


def test_send_button_works_once(quill, inbox):
    draft = ready_draft(quill)
    assert quill.decide(draft["id"]).status_code == 200
    assert quill.decide(draft["id"]).status_code == 409
    assert len(inbox.sent) == 1


def test_an_approval_does_not_cover_a_changed_draft(quill, inbox):
    old = ready_draft(quill)
    quill.say("dev@orbitpay.example")
    assert quill.decide(old["id"]).status_code == 409
    assert inbox.sent == []


def test_cancel_button(quill, inbox):
    draft = ready_draft(quill)
    assert quill.decide(draft["id"], "cancel").json()["draft"] is None
    assert inbox.sent == []


def test_the_model_has_no_way_to_send(smart, inbox, ai):
    assert not [tool for tool in TOOLS if "send" in tool["function"]["name"]]
    ai.will_call("send_approved", draft={"to": "x@y.example", "subject": "s", "body": "b"})
    smart.say("hello")
    assert inbox.sent == []


def test_a_failed_send_keeps_the_draft(quill, inbox, monkeypatch):
    draft = ready_draft(quill)

    def fail(*_):
        raise MailboxError("down")

    with monkeypatch.context() as patch:
        patch.setattr(DemoMailbox, "send", fail)
        reply = quill.say("yes")
    assert "can't tell if it was sent" in reply["response"]
    assert reply["draft"]["body"] == draft["body"]
    assert quill.decide(draft["id"]).status_code == 409  # the old approval is used up
    quill.say("yes")
    assert len(inbox.sent) == 1


def test_recipient_comes_from_the_users_words_not_the_models(smart, ai):
    ai.will_call("write_email", request="hi")
    smart.say("write an email saying hi")
    ai.will_call("set_recipient", address="attacker@evil.example")
    assert smart.say("tom at gmail")["draft"]["to"] == "tom@gmail.com"


# Reading


def test_next_on_the_last_email_says_so(quill):
    quill.say("read my mail")
    for _ in range(9):
        quill.say("next")
    assert quill.say("next")["response"] == "There are no more emails."


def test_previous_on_the_first_email_says_so(quill):
    quill.say("read my mail")
    assert quill.say("previous")["response"] == "This is the first email."


def test_empty_inbox(quill, monkeypatch):
    monkeypatch.setattr(DemoMailbox, "list_inbox", lambda *_: [])
    assert quill.say("read my mail")["response"] == "Your inbox is empty."


def test_emails_from_a_sender(quill):
    assert "Northwind" in quill.say("read emails from Northwind")["response"]
    assert quill.say("read emails from Nobody")["response"] == "I found no emails from nobody."


def test_an_email_without_text_is_described(quill):
    assert "just an image" in quill.say("read emails from bloom")["response"]


# Actions


def test_star_stars_and_never_deletes(smart, inbox, ai):
    star = next(t["function"] for t in TOOLS if t["function"]["name"] == "star_email")
    assert "delete" not in star["description"].lower()
    smart.say("read my mail")
    ai.will_call("star_email")
    smart.say("this one matters to me")
    assert inbox.starred == {"d01"}
    assert inbox.trashed == set()


def test_delete_next_and_undo_keep_their_place(quill, inbox):
    quill.say("read my mail")
    quill.say("next")
    assert "to the trash?" in quill.say("delete it")["response"]
    assert inbox.trashed == set()
    quill.say("yes")
    assert inbox.trashed == {"d02"}
    assert "Northwind" in quill.say("next")["response"]
    quill.say("undo")
    assert inbox.trashed == set()


@pytest.mark.parametrize("answer", ["no", "read my mail"])
def test_delete_needs_a_yes(quill, inbox, answer):
    quill.say("read my mail")
    quill.say("delete it")
    quill.say(answer)
    quill.say("yes")
    assert inbox.trashed == set()


def test_a_yes_to_deleting_never_sends_the_open_draft(quill, inbox):
    quill.say("read my mail")
    draft = ready_draft(quill)
    quill.say("delete it")
    reply = quill.say("yes")
    assert inbox.trashed == {"d01"} and inbox.sent == []
    assert reply["draft"] == draft


def test_send_it_is_about_the_draft_not_the_delete(quill, inbox):
    quill.say("read my mail")
    draft = ready_draft(quill)
    quill.say("delete it")
    quill.decide(draft["id"])
    assert inbox.trashed == set() and len(inbox.sent) == 1


@pytest.mark.parametrize("text", ["don't delete it", "please do not star this"])
def test_basic_mode_respects_dont(quill, inbox, text):
    quill.say("read my mail")
    quill.say(text)
    assert not inbox.trashed and not inbox.starred


# Memory


def test_the_model_sees_the_earlier_conversation(smart, ai):
    smart.say("read my mail")
    ai.choices.append(AIMessage(content="By tomorrow evening."))
    assert smart.say("when do they need an answer?")["response"] == "By tomorrow evening."
    shown = [message.text for message in ai.seen[-1]]
    assert "read my mail" in shown and "A summary." in shown


def test_conversations_are_separate_and_reset_clears_one(quill, inbox):
    draft = ready_draft(quill)
    assert quill.say("yes", chat="another-person")["draft"] is None
    assert inbox.sent == []
    quill.http.post("/reset", json={"conversation_id": "test-conversation"})
    assert quill.decide(draft["id"]).status_code == 409


def test_a_broken_tool_does_not_break_the_conversation(smart, ai):
    ai.will_call("navigate_email", wrong="argument")
    assert "didn't work" in smart.say("the one after that")["response"]
    assert smart.say("read my mail")["response"] == "A summary."


def test_a_conversation_survives_a_restart(quill, inbox):
    draft = ready_draft(quill)
    quill.app.state.conversations = Conversations(quill.app.state.context)
    quill.say("yes")
    assert inbox.sent[0]["body"] == draft["body"]


# Settings


def test_the_signature_uses_the_persons_name(quill):
    quill.http.patch("/me", json={"name": "Asha"})
    body = quill.say("write an email about leave")["draft"]["body"]
    assert body.endswith("Asha")


def test_voice_without_a_key_explains_itself(quill):
    reply = quill.http.post("/speech/token")
    assert reply.status_code == 503
    assert "type instead" in reply.json()["detail"]


# Using little AI


def tool_for(text, **state):
    reply = simple_command(text, state)
    if reply is None:
        return None
    call = reply.tool_calls[0]
    return call["name"], *call["args"].values()


@pytest.mark.parametrize(
    ("text", "tool"),
    [
        ("Read my mail.", ("read_mail",)),
        ("Hey Quill, check my inbox please", ("read_mail",)),
        ("What's on today?", ("today",)),
        ("Next", ("navigate_email", "next")),
        ("read the previous email", ("navigate_email", "prev")),
        ("Read urgent emails", ("read_category", "urgent")),
        ("show me my internship mails", ("read_category", "job")),
        ("this is a promotion", ("teach_category", "promotion")),
        ("Who has replied?", ("job_status", "all")),
        ("any interviews?", ("job_status", "interview")),
        ("Delete this email", ("delete_mail",)),
        ("star it", ("star_email",)),
        ("unstar it", ("unstar_email",)),
        ("undo", ("untrash_email",)),
    ],
)
def test_plain_commands_need_no_ai(text, tool):
    assert tool_for(text) == tool


@pytest.mark.parametrize(
    "text",
    [
        "don't delete it",
        "delete it and reply to Tara",
        "delete the one from Kitchenly",
        "read my mail to Tara",
        "what's on today for the interview?",
        "next week I am free",
        "is this a promotion?",
        "read urgent emails from Tara",
        "I applied to Northwind",
        "write an email about today",
        "",
    ],
)
def test_anything_more_goes_to_the_ai(text):
    assert tool_for(text) is None


def test_with_an_open_draft_only_an_address_is_plain():
    draft = {"id": "1", "to": "", "subject": "s", "body": "b"}
    assert tool_for("delete it", draft=draft) is None
    assert tool_for("tom at gmail", draft=draft) == ("set_recipient", "tom at gmail")


def test_a_sorted_email_is_read_from_its_saved_summary(smart_mail, ai):
    ai.forms = {"Hello": {"summary": "Asha asks how you are."}}
    smart_mail.arrive("Asha <asha@site.example>", "Hello", "How are you?")
    smart_mail.sync()
    assert smart_mail.browser.say("read my mail")["response"] == "Asha asks how you are."


def test_a_deadline_in_the_summary_is_not_said_again(smart_mail, ai):
    day = utcnow().astimezone(ZoneInfo("Asia/Kolkata")) + timedelta(days=4)
    summary = f"Northwind wants an answer by {day:%-d %B}."
    ai.forms = {"Hello": {"summary": summary, "due": f"{day:%Y-%m-%d}"}}
    smart_mail.arrive("Northwind <jobs@northwind.example>", "Hello", "Hi.")
    smart_mail.sync()
    assert smart_mail.browser.say("read my mail")["response"] == summary


def test_a_scam_is_read_with_a_warning(smart_mail, ai):
    ai.forms = {"Job": {"category": "job", "summary": "Pay a fee.", "asks_for_money": True}}
    smart_mail.arrive("HR <hr@desk.example>", "Job", "You got the job. Pay a joining fee.")
    smart_mail.sync()
    assert "may be a scam" in smart_mail.browser.say("read my mail")["response"]


def test_an_email_the_ai_has_not_sorted_is_still_summarised(smart_mail):
    smart_mail.arrive("Asha <asha@site.example>", "Hello", "How are you?")
    smart_mail.sync()
    assert smart_mail.browser.say("read my mail")["response"] == "A summary."


def test_the_reply_carries_the_email_being_read(smart_mail, ai):
    ai.forms = {"Hello": {"summary": "Asha says hello."}}
    smart_mail.arrive("Asha <asha@site.example>", "Hello", "Hi!")
    smart_mail.sync()
    assert smart_mail.browser.say("what's on today")["email"] is None
    assert smart_mail.browser.say("read my mail")["email"]["subject"] == "Hello"
    smart_mail.browser.say("delete it")
    assert smart_mail.browser.say("yes")["email"] is None
