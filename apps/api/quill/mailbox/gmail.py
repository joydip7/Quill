import base64
import logging
import re
import threading
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from google.auth.exceptions import GoogleAuthError, RefreshError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from quill.config import Settings
from quill.mailbox.base import Changes, Email, EmailGone, MailboxError
from quill.mailbox.parsing import extract_body, extract_links, has_part

log = logging.getLogger(__name__)

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.modify"
CACHE_SIZE = 50
MAX_BODY = 20_000
MESSAGE_ID = re.compile(r"<[^<>\s]+>")
FIRST_SYNC = {"q": "newer_than:30d", "maxResults": 100}
SURELY_LISTED = timedelta(days=29)  # a day less, because Gmail counts days its own way
WATCHED = ["messageAdded", "messageDeleted", "labelAdded", "labelRemoved"]


class AccessLost(MailboxError):
    """Google no longer accepts our access, so the person has to connect again."""

    def __init__(self):
        super().__init__("Quill lost access to your Gmail. Connect it again on the Account page.")


def gmail_service(settings: Settings, refresh_token: str):
    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret.get_secret_value(),
    )
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)


class GmailMailbox:
    is_demo = False

    def __init__(self, make_service, on_lost=lambda: None):
        self._make_service = make_service
        self._on_lost = on_lost
        self._service = None
        self._lock = threading.RLock()  # the Google client is not safe across threads
        self._cache: OrderedDict[str, Email] = OrderedDict()

    def _run(self, make_request):
        with self._lock:
            try:
                if self._service is None:
                    self._service = self._make_service()
                return make_request(self._service.users()).execute()
            except RefreshError as error:
                self._on_lost()
                raise AccessLost from error
            except HttpError as error:
                if error.resp.status == 401:
                    self._on_lost()
                    raise AccessLost from error
                if error.resp.status == 404:
                    raise EmailGone from error
                log.warning("Gmail request failed: %s", error.resp.status)
                raise MailboxError("Gmail didn't respond properly. Please try again.") from error
            except (GoogleAuthError, OSError) as error:
                log.warning("Gmail request failed: %s", type(error).__name__)
                raise MailboxError("Gmail didn't respond properly. Please try again.") from error

    def _list(self, **query) -> list[str]:
        result = self._run(lambda users: users.messages().list(userId="me", **query))
        return [message["id"] for message in result.get("messages", [])]

    def list_inbox(self, limit: int = 10) -> list[str]:
        return self._list(labelIds=["INBOX"], maxResults=limit)

    def search_sender(self, sender: str, limit: int = 10) -> list[str]:
        cleaned = re.sub(r'["\\{}()]', "", sender)
        return self._list(q=f'from:"{cleaned}"', maxResults=limit)

    def search(self, words: list[str], limit: int = 50) -> list[str]:
        """Only plain words get through, so none of them can act as a Gmail search operator."""
        cleaned = [" ".join(re.sub(r"[^\w@.' -]", " ", word).split()).strip("-.") for word in words]
        terms = [word.lower() if word.isalnum() else f'"{word}"' for word in cleaned if word]
        if not terms:
            return []
        return self._list(q=f"{' '.join(terms)} -in:drafts", maxResults=limit)

    def get(self, email_id: str) -> Email:
        with self._lock:
            if email_id in self._cache:
                self._cache.move_to_end(email_id)
                return self._cache[email_id]
            message = self._run(
                lambda users: users.messages().get(userId="me", id=email_id, format="full")
            )
            payload = message["payload"]
            headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
            email = Email(
                id=email_id,
                sender=headers.get("from", "unknown sender"),
                subject=headers.get("subject", "") or "no subject",
                body=extract_body(payload)[:MAX_BODY],
                received_at=datetime.fromtimestamp(int(message.get("internalDate", 0)) / 1000, UTC),
                thread_id=message.get("threadId", ""),
                reply_to=headers.get("reply-to", ""),
                promotion="CATEGORY_PROMOTIONS" in message.get("labelIds", []),
                invite=has_part(payload, "text/calendar"),
                links=extract_links(payload),
                message_id=headers.get("message-id", "").strip(),
                starred="STARRED" in message.get("labelIds", []),
            )
            self._cache[email_id] = email
            if len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
            return email

    def prefetch(self, email_ids: list[str]) -> None:
        def load():
            for email_id in email_ids:
                try:
                    self.get(email_id)
                except MailboxError:
                    return

        threading.Thread(target=load, daemon=True).start()

    def _labels(self, email_id: str, add=(), remove=()) -> None:
        body = {"addLabelIds": list(add), "removeLabelIds": list(remove)}
        self._run(lambda users: users.messages().modify(userId="me", id=email_id, body=body))
        with self._lock:
            self._cache.pop(email_id, None)  # it holds the old labels

    def trash(self, email_id: str) -> None:
        self._run(lambda users: users.messages().trash(userId="me", id=email_id))

    def untrash(self, email_id: str) -> None:
        self._run(lambda users: users.messages().untrash(userId="me", id=email_id))
        self._labels(email_id, add=["INBOX"])  # untrash alone doesn't put it back there

    def star(self, email_id: str) -> None:
        self._labels(email_id, add=["STARRED"])

    def unstar(self, email_id: str) -> None:
        self._labels(email_id, remove=["STARRED"])

    def send(self, to: str, subject: str, body: str, answers: Email | None = None) -> None:
        message = EmailMessage()
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        if answers and MESSAGE_ID.fullmatch(answers.message_id):
            message["In-Reply-To"] = message["References"] = answers.message_id
        outgoing = {"raw": base64.urlsafe_b64encode(message.as_bytes()).decode()}
        if answers and answers.thread_id:
            outgoing["threadId"] = answers.thread_id
        self._run(lambda users: users.messages().send(userId="me", body=outgoing))

    def answered(self, thread_id: str, after: datetime) -> bool:
        if not thread_id:
            return False
        try:
            thread = self._run(
                lambda users: users.threads().get(userId="me", id=thread_id, format="minimal")
            )
        except EmailGone:
            return False
        moment = after.timestamp() * 1000
        return any(
            "SENT" in message.get("labelIds", []) and int(message.get("internalDate", 0)) > moment
            for message in thread.get("messages", [])
        )

    def changes(self, cursor: str | None) -> Changes:
        if cursor:
            found = self._history(cursor)
            if found is not None:
                return found
        # Take the position first, so nothing that arrives while listing is missed.
        now = datetime.now(UTC)
        position = self._run(lambda users: users.getProfile(userId="me"))["historyId"]
        listed = self._run(
            lambda users: users.messages().list(userId="me", labelIds=["INBOX"], **FIRST_SYNC)
        )
        return Changes(
            cursor=str(position),
            new=[message["id"] for message in listed.get("messages", [])],
            fresh=True,
            whole_since=None if listed.get("nextPageToken") else now - SURELY_LISTED,
        )

    def _history(self, cursor: str) -> Changes | None:
        """None when Gmail no longer knows the cursor and everything must be listed again."""
        added: dict[str, None] = {}
        answered: dict[str, None] = {}
        inbox: dict[str, bool] = {}
        trash: dict[str, bool] = {}
        page, latest = None, cursor
        while True:
            query = {"startHistoryId": cursor, "historyTypes": WATCHED, "maxResults": 500}
            if page:
                query["pageToken"] = page
            try:
                result = self._run(lambda users, q=query: users.history().list(userId="me", **q))
            except EmailGone:  # a 404, which here means that the cursor is too old
                return None
            for entry in result.get("history", []):
                for item in entry.get("messagesAdded", []):
                    message = item["message"]
                    labels = message.get("labelIds", [])
                    if "INBOX" in labels:
                        added[message["id"]] = None
                    elif "SENT" in labels:
                        answered[message.get("threadId", "")] = None
                for kind, there in (("labelsRemoved", False), ("labelsAdded", True)):
                    for item in entry.get(kind, []):
                        if "INBOX" in item.get("labelIds", []):
                            inbox[item["message"]["id"]] = there
                        if "TRASH" in item.get("labelIds", []):
                            trash[item["message"]["id"]] = there
                for item in entry.get("messagesDeleted", []):
                    trash[item["message"]["id"]] = True
            latest = str(result.get("historyId", latest))
            page = result.get("nextPageToken")
            if not page:
                break
        with self._lock:
            for email_id in (*inbox, *trash):
                self._cache.pop(email_id, None)
        there = [*added, *(email_id for email_id, moved_in in inbox.items() if moved_in)]
        return Changes(
            cursor=latest,
            new=[i for i in dict.fromkeys(there) if inbox.get(i, True) and not trash.get(i)],
            inbox=inbox,
            trash=trash,
            answered=[thread for thread in answered if thread],
        )
