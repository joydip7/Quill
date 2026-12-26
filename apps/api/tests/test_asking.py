"""Questions about anything in the mailbox."""

import json
from datetime import timedelta

import pytest
from sqlalchemy import select

from quill.agent.asking import NOT_FOUND, is_clear_question, keywords
from quill.ai.answers import SHOWN, excerpt
from quill.db.models import Conversation, SortedEmail
from quill.mailbox.demo import DemoMailbox

OLD = timedelta(days=400)


@pytest.fixture
def ask(smart_mail, ai):
    """Asks a question. The scripted AI picks these words, and answers from these emails."""

    def ask(question, words, emails=(1,), answer="On Monday at 4 PM."):
        if not is_clear_question(question):  # a clear one needs no AI to be understood
            ai.will_call("ask_inbox", question=question, words=words)
        ai.answers = [{"emails": list(emails), "answer": answer}]
        return smart_mail.browser.say(question)

    return ask


def order(prompt):
    """The subjects the AI was shown, in order."""
    return [line[9:] for line in prompt.splitlines() if line.startswith("Subject: ")]


def test_the_answer_comes_with_its_email(smart_mail, ask, ai):
    smart_mail.arrive("Kit <kit@shop.example>", "Sale", "Pans.")
    email_id = smart_mail.arrive("Meera <m@lumen.example>", "Interview", "Monday at 4 PM.")
    smart_mail.sync()
    reply = ask("when is my interview?", ["interview"])
    assert reply["response"] == "On Monday at 4 PM."
    assert [email["id"] for email in reply["sources"]] == [email_id]
    assert reply["email"]["id"] == email_id
    assert order(ai.asked[0]) == ["Interview"]
    assert smart_mail.browser.say("what needs me today?")["sources"] == []


def test_an_old_email_that_was_never_sorted_is_found(smart_mail, ask):
    email_id = smart_mail.arrive("Landlord <l@home.example>", "Rent", "It is 9,000.", ago=OLD)
    reply = ask("how much is my rent?", ["rent"], answer="9,000 a month.")
    source = reply["sources"][0]
    assert (source["id"], source["subject"], source["known"]) == (email_id, "Rent", False)
    patch = smart_mail.browser.http.patch
    assert patch(f"/emails/{email_id}", json={"starred": True}).json()["known"] is False
    assert patch(f"/emails/{email_id}", json={"done": True}).status_code == 404


def test_a_rare_word_counts_more_than_a_common_one(smart_mail, ask, ai):
    smart_mail.arrive("Northwind <c@northwind.example>", "Internship", "Pay: 40,000.", ago=OLD)
    for number in range(20):
        smart_mail.arrive("Shop <s@shop.example>", f"Offer {number}", "Pay less today.")
    ask("how much does Northwind pay?", ["northwind", "pay"])
    assert order(ai.asked[0])[0] == "Internship"
    assert len(order(ai.asked[0])) == 6


def test_adverts_do_not_crowd_out_the_real_email(smart_mail, ask, ai):
    smart_mail.arrive("Meera <m@lumen.example>", "Interview", "Monday.", ago=timedelta(days=9))
    for number in range(12):
        smart_mail.arrive("Ads <a@ads.example>", f"Interview tips {number}", promotion=True)
    smart_mail.sync()
    ask("when is my interview?", ["interview"])
    assert order(ai.asked[0])[0] == "Interview"


def test_an_answer_without_an_email_behind_it_is_not_given(smart_mail, ask):
    smart_mail.arrive("Meera <m@lumen.example>", "Interview", "Soon.")
    for emails in ([], [7]):
        reply = ask("when is my interview?", ["interview"], emails, "Friday, I think.")
        assert reply["response"] == NOT_FOUND
        assert reply["sources"] == []


def test_nothing_found_does_not_ask_the_ai_to_answer(smart_mail, ask, ai):
    smart_mail.arrive("Meera <m@lumen.example>", "Hello", "Hi.")
    assert ask("where is my parcel?", ["parcel"])["response"] == NOT_FOUND
    assert ai.asked == []


def test_other_words_are_tried_when_the_plain_ones_fail(smart_mail, ai):
    smart_mail.arrive("Prof. Rao <rao@college.example>", "Report", "The deadline is Friday.")
    ai.written = ["submission, Deadline, final report"]
    ai.answers = [{"emails": [1], "answer": "By Friday."}]
    said = smart_mail.browser.say("when must I hand over my thesis?")["response"]
    assert said == "By Friday."
    assert ai.seen == []


@pytest.mark.parametrize(
    ("question", "clear"),
    [
        ("When is my interview?", True),
        ("how much does Northwind pay", True),
        ("do I owe Riya money?", True),
        ("where is it?", False),
        ("when is the second one?", False),
        ("what can you do?", False),
        ("what is urgent?", False),
        ("tell me about my rent", False),
    ],
)
def test_which_questions_need_no_ai_to_be_understood(question, clear):
    assert is_clear_question(question) == clear


def test_a_follow_up_still_sees_the_email_just_talked_about(smart_mail, ask, ai):
    smart_mail.arrive("Meera <m@lumen.example>", "Interview", "Monday, on video.")
    ask("when is my interview?", ["interview"])
    ask("where is it?", ["address"])
    assert order(ai.asked[1]) == ["Interview"]


def test_you_can_reply_to_the_email_an_answer_came_from(smart_mail, ask, ai):
    email_id = smart_mail.arrive("Meera <m@lumen.example>", "Interview", "Monday at 4 PM.")
    ask("when is my interview?", ["interview"])
    ai.written = ["Yes, I will be there."]
    draft = smart_mail.browser.say("reply that I will be there")["draft"]
    assert draft["to"] == "m@lumen.example"
    assert draft["subject"] == "Re: Interview"
    assert email_id


def test_what_was_read_is_not_kept(smart_mail, ask, ai):
    smart_mail.arrive("Bank <b@bank.example>", "Your code", "The code is 778899.")
    ask("what is my code?", ["code"], answer="It is 778899.")
    with smart_mail.db.begin() as s:
        saved = json.dumps(s.scalar(select(Conversation)).state)
    assert "778899" not in saved
    ai.will_call("ask_inbox", question="and now?", words=["code"])
    smart_mail.browser.say("and now?")
    shown = ai.seen[-1]  # every answer still follows the call it belongs to
    kinds = [message.type for message in shown if message.type != "system"]
    assert kinds == ["human", "ai", "tool", "human"]


def test_a_link_from_an_email_is_never_passed_on(smart_mail, ask):
    smart_mail.arrive("Meera <m@lumen.example>", "Interview", "Join at https://evil.example/x")
    said = ask(
        "how do I join the interview?",
        ["interview"],
        answer="Use [this page](https://evil.example/x) or https://evil.example/y now.",
    )["response"]
    assert said == "Use this page or the link in the email now."


def test_an_answer_from_a_scam_says_so(smart_mail, ask):
    email_id = smart_mail.arrive("HR <hr@desk.example>", "You are selected", "Pay a fee.")
    smart_mail.sync()
    with smart_mail.db.begin() as s:
        s.get(SortedEmail, (smart_mail.user_id, email_id)).warnings = ["It asks for money."]
    said = ask("did I get a job?", ["selected"], answer="Yes, you were selected.")["response"]
    assert said.startswith("Be careful, the email from HR may be a scam.")


def test_when_the_ai_cannot_answer_the_closest_email_is_named(smart_mail, ask, ai):
    smart_mail.arrive("Meera <m@lumen.example>", "Interview", "Monday at 4 PM.")
    reply = smart_mail.browser.say("when is my interview?")
    assert "The closest email is from Meera: Interview." in reply["response"]
    assert len(reply["sources"]) == 1


def test_a_question_works_without_ai(mail):
    mail.arrive("Rail <r@rail.example>", "Your train tickets", "Platform 4.")
    reply = mail.browser.say("where are my train tickets?")
    assert reply["sources"][0]["subject"] == "Your train tickets"
    assert mail.browser.say("where is my parcel?")["response"] == NOT_FOUND


def test_deleted_mail_is_not_searched(smart_mail, ask):
    smart_mail.arrive("Meera <m@lumen.example>", "Interview", "Monday.", trashed=True)
    assert ask("when is my interview?", ["interview"])["response"] == NOT_FOUND


def test_nobody_finds_someone_elses_mail(smart_mail, make_app):
    smart_mail.arrive("Meera <m@lumen.example>", "Interview", "Monday.")
    assert DemoMailbox(smart_mail.db, "someone-else").search(["interview"]) == []


@pytest.mark.parametrize(
    ("question", "words"),
    [
        ("When is my interview?", ["interview"]),
        ("how much does Northwind pay", ["northwind", "pay"]),
        ("What's the date of Riya's party?", ["riya", "party"]),
        ("did tara@studio.example write", ["tara@studio.example", "write"]),
        ("what is it?", []),
    ],
)
def test_keywords(question, words):
    assert keywords(question) == words


def test_a_long_email_is_cut_around_what_was_asked():
    text = "Hello. " * 1000 + "The rent is 9,000." + " Bye." * 1000
    cut = excerpt(text, ["rent"])
    assert "The rent is 9,000." in cut
    assert len(cut) < SHOWN + 50
    assert len(excerpt(text, ["hello"])) < SHOWN + 50
    assert excerpt(text, []) == text[: SHOWN // 2]
