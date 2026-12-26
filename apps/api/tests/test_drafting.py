"""Talking about a draft. Several cases are what a real microphone heard."""

import pytest

from quill.agent.commands import is_goodbye, plain, simple_command
from quill.agent.drafting import quick_change, says_nothing_yet
from quill.agent.understanding import address_in, join_spelled, parse_decision

BODY = "Hi Radeep,\n\nHow are you?\n\nBest regards,\nJoydip"
DRAFT = {"id": "1", "to": "a@b.example", "subject": "Interview", "body": BODY}


# Addresses and spelling


@pytest.mark.parametrize(
    ("said", "address", "rest"),
    [
        (
            "Email to d e b a n u eight four at the rate Gmail dot com.",
            "debanu84@gmail.com",
            "Email to",
        ),
        ("Email to d e b a n u 8 4 at the rate g mail dot com", "debanu84@gmail.com", "Email to"),
        (
            "Email to Rahul dot Verma at Gmail dot com saying we have an interview",
            "rahul.verma@gmail.com",
            "Email to saying we have an interview",
        ),
        ("write to a.b@college.ac.in saying hi", "a.b@college.ac.in", "write to saying hi"),
        ("no, the address is a n u at outlook", "anu@outlook.com", "no, the address is"),
    ],
)
def test_an_address_inside_a_sentence(said, address, rest):
    assert address_in(said) == (address, rest)


@pytest.mark.parametrize(
    "said",
    ["let's meet at the office", "we have a call at four", "name should be hi Anu deb", "at", ""],
)
def test_no_address_where_there_is_none(said):
    assert address_in(said) is None


@pytest.mark.parametrize(
    ("said", "joined"),
    [
        ("Hi. A n u t e b.", "Hi. Anuteb."),
        ("the name is A, n, u, d, e, b", "the name is Anudeb"),
        ("I am a B student", "I am a B student"),
        ("it's a I think", "it's a I think"),
    ],
)
def test_spelled_letters_become_a_word(said, joined):
    assert join_spelled(said) == joined


# Changes that need no AI


@pytest.mark.parametrize(
    ("said", "first"),
    [
        ("name should be hi Anu deb", "Hi Anu Deb,"),
        ("Hi. A n u t e b.", "Hi Anuteb,"),
        ("Hi. Hi. Mudep.", "Hi Mudep,"),
        ("The name should be Hi, Anudev.", "Hi Anudev,"),
        ("No, change Radeep to Anudeb", "Hi Anudeb,"),
        ("No. Change Radit to Mudev.", "Hi Mudev,"),
        ("not Radeep, it's Priya", "Hi Priya,"),
        ("the name is dear Mrs Rao", "Dear Mrs Rao,"),
    ],
)
def test_a_name_is_corrected_and_nothing_else(said, first):
    subject, body = quick_change(DRAFT, said)
    assert subject == "Interview"
    assert body == BODY.replace("Hi Radeep,", first)


def test_the_subject_is_changed():
    assert quick_change(DRAFT, "Change the subject to call on Monday.") == ("Call on Monday", BODY)


@pytest.mark.parametrize(
    "said",
    [
        "make it shorter",
        "add that I am late",
        "change it to Monday",
        "it should be Tuesday",
        "should be shorter",
        "say hi to Meera",
        "Hi, how are you?",
        "the name is wrong",
        "not that one",
    ],
)
def test_other_changes_are_left_to_the_ai(said):
    draft = {**DRAFT, "body": BODY + " Is it that one? It is."}
    assert quick_change(draft, said) is None


# What is said while a draft is open


@pytest.mark.parametrize(
    ("said", "tool"),
    [
        ("name should be hi Anu deb", "edit_draft"),
        ("Hi. A n u t e b.", "edit_draft"),
        ("Not rather", "edit_draft"),
        ("add that he can reach me at joy at gmail dot com", "edit_draft"),
        ("what about the name", "edit_draft"),
        ("remove the last line", "edit_draft"),
        ("send it to tom at gmail", "set_recipient"),
        ("no, the address is a n u at gmail dot com", "set_recipient"),
        ("read it again", "read_draft"),
        ("undo that", "undo_edit"),
        ("read my mail", "read_mail"),
        ("when is my interview?", "ask_inbox"),
    ],
)
def test_the_right_thing_happens_without_guessing(said, tool):
    assert simple_command(said, {"draft": DRAFT}).tool_calls[0]["name"] == tool


@pytest.fixture
def asked(smart):
    return smart.say("Email to d e b a n u eight four at the rate Gmail dot com.")


def test_nothing_is_made_up_when_only_the_address_was_said(asked, smart, ai, inbox):
    assert asked["response"] == "Okay, to debanu84@gmail.com. What should it say?"
    assert (asked["draft"]["to"], asked["draft"]["body"]) == ("debanu84@gmail.com", "")
    assert smart.decide(asked["draft"]["id"]).status_code == 409  # nothing to send yet
    smart.say("yes")
    assert inbox.sent == []

    ai.written = [f"SUBJECT: Interview\nBODY:\n{BODY}"]
    draft = smart.say("So, Radeep, hi. We have a interview scheduled on twenty four")["draft"]
    assert (draft["to"], draft["body"]) == ("debanu84@gmail.com", BODY)

    reply = smart.say("name should be hi Anu deb")
    assert reply["response"].startswith("Now it says: Hi Anu Deb,")
    assert reply["draft"]["body"].startswith("Hi Anu Deb,\n\nHow are you?")
    assert smart.say("undo")["draft"]["body"] == BODY
    assert inbox.sent == []


def test_what_makes_no_sense_changes_nothing(asked, smart, ai):
    ai.written = [f"SUBJECT: Interview\nBODY:\n{BODY}"] * 2
    before = smart.say("we have an interview")["draft"]
    reply = smart.say("Not rather")
    assert reply["draft"] == before
    assert "didn't catch what to change" in reply["response"]


def test_quill_hearing_herself_is_never_a_yes(asked, smart, ai):
    ai.written = [f"SUBJECT: Interview\nBODY:\n{BODY}"]
    said = smart.say("we have an interview")["response"].split()
    assert all(parse_decision(" ".join(said[-n:])) != "yes" for n in range(1, 8))


@pytest.mark.parametrize(
    ("request_text", "nothing"),
    [
        ("Email to", True),
        ("write an email to Meera", True),
        ("I want to send a mail to Anu Deb", True),
        ("Email to d e b. A n u 8 4.", True),
        ("write an email to Meera about the call", False),
        ("email to saying we have an interview", False),
    ],
)
def test_a_request_without_content(request_text, nothing):
    assert says_nothing_yet(request_text) == nothing


# Changing it by hand


def edit(browser, draft, **values):
    body = {"conversation_id": "test-conversation", "draft_id": draft["id"]}
    fields = {key: draft[key] for key in ("to", "subject", "body")}
    return browser.http.post("/drafts/edit", json=body | fields | values)


@pytest.fixture
def draft(quill):
    quill.say("write an email about the internship")
    return quill.say("tara@studiofold.example")["draft"]


def test_what_is_typed_is_what_is_sent(quill, draft, inbox):
    reply = edit(quill, draft, body="Hi Anu Deb", to="Anu@site.example").json()
    assert reply["response"] == "Saved. Shall I send it to Anu@site.example?"
    assert quill.decide(draft["id"]).status_code == 409  # approving the old text does nothing
    assert inbox.sent == []
    quill.say("yes")
    assert [(mail["to"], mail["body"]) for mail in inbox.sent] == [
        ("Anu@site.example", "Hi Anu Deb")
    ]


def test_a_typed_change_can_be_taken_back(quill, draft):
    edit(quill, draft, body="Oops")
    assert quill.say("undo")["draft"]["body"] == draft["body"]


def test_an_old_or_wrong_edit_is_refused(quill, draft):
    assert edit(quill, draft, to="not an address").status_code == 422
    assert edit(quill, draft, body="New").status_code == 200
    assert edit(quill, draft, body="Older").status_code == 409


def test_a_draft_can_lose_its_address(quill, draft, inbox):
    assert edit(quill, draft, to="").json()["response"] == "Saved. Who should I send it to?"
    quill.say("yes")
    assert inbox.sent == []


# Finishing


def test_goodbye_ends_the_conversation(quill):
    assert quill.say("Fine. Stop.")["bye"]
    assert not quill.say("read my mail")["bye"]
    assert not is_goodbye(plain("stop the emails from Kitchenly"))


# Saying no


def test_no_keeps_the_draft_so_it_can_be_changed(quill, draft, inbox):
    reply = quill.say("no")
    assert reply["response"] == "Okay, not sent. What should I change?"
    assert reply["draft"] == draft
    assert quill.say("stop")["bye"]
    assert quill.say("read it again")["draft"] == draft
    assert inbox.sent == []


@pytest.mark.parametrize("said", ["cancel", "discard it", "delete the draft", "throw it away"])
def test_a_draft_can_be_thrown_away(quill, draft, inbox, said):
    assert quill.say(said)["draft"] is None
    assert inbox.sent == []


# Starting


@pytest.mark.parametrize(
    "said",
    [
        "Email to d e b a n u eight four at the rate Gmail dot com.",
        "send a mail to tom at gmail dot com saying hi",
        "write an email",
    ],
)
def test_an_email_is_started_without_the_ai(said):
    assert simple_command(said, {}).tool_calls[0]["name"] == "write_email"


@pytest.mark.parametrize("said", ["any mail from tom?", "hello", "send this mail to Tara"])
def test_other_things_do_not_start_an_email(said):
    reply = simple_command(said, {})
    assert reply is None or reply.tool_calls[0]["name"] != "write_email"


def test_without_the_ai_the_users_words_are_the_email(quill):
    quill.say("write an email to tom@site.example")
    body = quill.say("the call is on Monday")["draft"]["body"]
    assert "he call is on Monday." in body and "should say" not in body


def test_yes_to_an_unfinished_draft_asks_for_the_rest(quill, inbox):
    quill.say("write an email to tom@site.example")
    assert quill.say("yes")["response"] == "What should it say?"
    assert inbox.sent == []


def test_a_pause_inside_an_address_does_not_lose_it(quill):
    first = quill.say("Email to d e b. A n u 8 4.")
    assert first["response"] == "Okay. What should it say?"
    assert quill.say("At the rate Gmail dot com.")["draft"]["to"] == "debanu84@gmail.com"
