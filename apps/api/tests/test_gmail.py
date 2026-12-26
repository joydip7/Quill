import base64
from datetime import UTC, datetime
from email import message_from_bytes
from types import SimpleNamespace

import pytest
from googleapiclient.errors import HttpError

from quill.mailbox.gmail import AccessLost, GmailMailbox
from quill.mailbox.parsing import clean_text, extract_body


def part(mime_type, text):
    data = base64.urlsafe_b64encode(text.encode()).decode()
    return {"mimeType": mime_type, "body": {"data": data}}


class FakeGmail:
    """Records calls the way the Google client receives them."""

    def __init__(self, replies):
        self.replies, self.calls = replies, []

    def users(self):
        return self

    def messages(self):
        return self

    def __getattr__(self, name):
        def call(**kwargs):
            self.calls.append((name, kwargs))
            return type("Request", (), {"execute": lambda _: self.replies.get(name, {})})()

        return call


def gmail(replies=None):
    service = FakeGmail(replies or {})
    return GmailMailbox(lambda: service), service


def test_plain_text_wins_over_html():
    message = {"mimeType": "multipart/alternative", "body": {}}
    message["parts"] = [part("text/html", "<p>html</p>"), part("text/plain", "plain")]
    assert extract_body(message) == "plain"


def test_html_without_an_html_tag_is_still_cleaned():
    assert extract_body(part("text/html", "<div>Hi <b>you</b></div>")) == "Hi you"


def test_a_footer_is_cut_but_a_header_link_is_not():
    text = "Unsubscribe here. " + "Real news today. " * 10 + "All rights reserved, Company."
    assert clean_text(text).endswith("Real news today.")


def test_get_reads_headers_once():
    message = {"payload": {**part("text/plain", "Hello"), "headers": []}}
    message["payload"]["headers"] = [
        {"name": "FROM", "value": "Asha <asha@site.example>"},
        {"name": "Subject", "value": "Hi"},
    ]
    mailbox, service = gmail({"get": message})
    email = mailbox.get("1")
    assert (email.sender_name, email.subject, email.body) == ("Asha", "Hi", "Hello")
    mailbox.get("1")
    assert len(service.calls) == 1


def test_send_builds_a_real_message():
    mailbox, service = gmail()
    mailbox.send("asha@site.example", "नमस्ते", "Hello")
    raw = service.calls[0][1]["body"]["raw"]
    message = message_from_bytes(base64.urlsafe_b64decode(raw))
    assert message["To"] == "asha@site.example"
    assert "Hello" in message.get_payload(decode=True).decode()


def test_a_reply_stays_in_its_conversation():
    headers = [{"name": "From", "value": "Asha <asha@site.example>"}]
    headers.append({"name": "Message-ID", "value": "<one@site.example>"})
    message = {"threadId": "t1", "payload": {**part("text/plain", "Hello"), "headers": headers}}
    mailbox, service = gmail({"get": message})
    mailbox.send("asha@site.example", "Re: Hi", "Yes", mailbox.get("1"))
    outgoing = service.calls[-1][1]["body"]
    sent = message_from_bytes(base64.urlsafe_b64decode(outgoing["raw"]))
    assert outgoing["threadId"] == "t1"
    assert sent["In-Reply-To"] == sent["References"] == "<one@site.example>"


class Broken:
    def __init__(self, status):
        self.status = status

    def execute(self):
        raise HttpError(SimpleNamespace(status=self.status, reason="no"), b"")


def test_lost_access_is_reported_and_explained():
    lost = []
    service = FakeGmail({})
    service.list = lambda **_: Broken(401)
    with pytest.raises(AccessLost, match="Connect it again"):
        GmailMailbox(lambda: service, on_lost=lambda: lost.append(1)).list_inbox()
    assert lost == [1]


def test_only_new_inbox_mail_counts_as_a_change():
    def added(email_id, *labels):
        return {"messagesAdded": [{"message": {"id": email_id, "labelIds": list(labels)}}]}

    history = {"historyId": "20", "history": [added("a", "INBOX"), added("b", "SENT")]}
    mailbox, service = gmail()
    service.history = lambda: FakeGmail({"list": history})
    found = mailbox.changes("10")
    assert (found.new, found.cursor) == (["a"], "20")


def test_an_expired_cursor_starts_again():
    replies = {"getProfile": {"historyId": 99}, "list": {"messages": [{"id": "x"}]}}
    mailbox, service = gmail(replies)
    service.history = lambda: SimpleNamespace(list=lambda **_: Broken(404))
    found = mailbox.changes("1")
    assert (found.new, found.cursor) == (["x"], "99")


def test_what_happens_in_gmail_itself_is_noticed():
    def moved(kind, email_id, label):
        return {kind: [{"message": {"id": email_id}, "labelIds": [label]}]}

    entries = [
        {"messagesAdded": [{"message": {"id": "s", "threadId": "t1", "labelIds": ["SENT"]}}]},
        {"messagesAdded": [{"message": {"id": "new", "labelIds": ["INBOX"]}}]},
        moved("labelsRemoved", "new", "INBOX"),  # archived before Quill ever saw it
        moved("labelsRemoved", "archived", "INBOX"),
        moved("labelsAdded", "deleted", "TRASH"),
        moved("labelsAdded", "undone", "TRASH"),
        moved("labelsRemoved", "undone", "TRASH"),
        moved("labelsAdded", "undone", "INBOX"),
        {"messagesDeleted": [{"message": {"id": "gone"}}]},
    ]
    mailbox, service = gmail()
    service.history = lambda: FakeGmail({"list": {"historyId": "9", "history": entries}})
    found = mailbox.changes("1")
    assert found.answered == ["t1"]
    assert found.new == ["undone"]
    assert found.inbox == {"new": False, "archived": False, "undone": True}
    assert found.trash == {"deleted": True, "undone": False, "gone": True}


def test_an_answer_counts_only_when_it_came_later():
    sent = {"labelIds": ["SENT"], "internalDate": "2000000"}
    mailbox, service = gmail()
    service.threads = lambda: FakeGmail({"get": {"messages": [sent]}})
    assert mailbox.answered("t", datetime.fromtimestamp(1000, UTC))
    assert not mailbox.answered("t", datetime.fromtimestamp(3000, UTC))


def test_undoing_a_delete_puts_it_back_in_the_inbox():
    mailbox, service = gmail()
    mailbox.untrash("1")
    assert service.calls[-1][1]["body"]["addLabelIds"] == ["INBOX"]


def test_search_words_cannot_act_as_operators():
    mailbox, service = gmail({"list": {"messages": [{"id": "a"}]}})
    assert mailbox.search(["Interview", "Lumen Labs", "from:boss", "-OR", '"{x}']) == ["a"]
    query = service.calls[-1][1]["q"]
    assert query == 'interview "Lumen Labs" "from boss" or x -in:drafts'
    assert mailbox.search(["?!", '"']) == []
