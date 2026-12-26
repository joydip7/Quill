"""Reads new mail and sorts it: rules at once, then the AI makes it better."""

import logging
from datetime import datetime
from itertools import batched
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from quill.ai.llm import AIBusy, AIUnavailable, ShareUsed
from quill.ai.reader import Reading, read_with_ai, read_with_rules
from quill.context import Context
from quill.db.models import MailConnection, SenderRule, SortedEmail, User
from quill.mailbox.base import Changes, Email, EmailGone, Mailbox
from quill.services.inbox import YOURS, Inbox
from quill.services.jobs import update_from_email
from quill.services.scam import scam_signs
from quill.services.usage import SORTING

log = logging.getLogger(__name__)
AI_PER_ROUND = 8
MAX_AI_TRIES = 5
SOON, DEMO, NORMAL, LATER = 3, 15, 60, 60  # seconds until the next round
NO_AI_NEEDED = ("promotion", "general")
USEFUL_FIRST = ("urgent", "job", "meeting")  # the AI reads these before the rest


class Disconnected(Exception):
    """The person disconnected or left while their mail was being read."""


class Sync:
    def __init__(self, ctx: Context, user: User, connected_at: datetime):
        self._ctx = ctx
        self._db = ctx.db
        self._user = user
        self._zone = ZoneInfo(user.timezone)
        self._connected_at = connected_at
        self._ai = ctx.ai_for(user.id, SORTING)
        self._inbox = Inbox(ctx.db, user.id)

    def run(self) -> int:
        """One round. Returns how many seconds to wait before the next."""
        mailbox = self._ctx.mailboxes.for_user(self._user.id)
        self._find_new(mailbox)
        for email_id in self._ids("new", limit=100):
            self._first_look(mailbox, email_id)
        waiting = self._ids("rules", limit=AI_PER_ROUND)
        for email_id in waiting:
            if not self._ask_ai(mailbox, email_id):
                return LATER
        if len(waiting) == AI_PER_ROUND:
            return SOON
        return DEMO if mailbox.is_demo else NORMAL

    # Every save checks that the mailbox is still connected, so nothing is
    # written back for someone who has just disconnected.

    def _connection(self, session) -> MailConnection:
        connection = session.scalar(
            select(MailConnection).where(MailConnection.user_id == self._user.id).with_for_update()
        )
        if connection is None or connection.connected_at != self._connected_at:
            raise Disconnected
        return connection

    def _find_new(self, mailbox: Mailbox) -> None:
        with self._db.begin() as s:
            cursor = self._connection(s).cursor
        changes = mailbox.changes(cursor)
        ids = changes.new
        with self._db.begin() as s:
            connection = self._connection(s)
            self._follow(s, changes)
            known = set(
                s.scalars(
                    select(SortedEmail.id).where(
                        SortedEmail.user_id == self._user.id, SortedEmail.id.in_(ids)
                    )
                )
            )
            s.add_all(
                SortedEmail(user_id=self._user.id, id=email_id)
                for email_id in dict.fromkeys(ids)
                if email_id not in known
            )
            connection.cursor = changes.cursor
        if changes.fresh:
            self._catch_up(mailbox)

    def _follow(self, session, changes: Changes) -> None:
        """Repeats here what the person did in the mailbox itself."""
        mine = SortedEmail.user_id == self._user.id
        for some in batched({*changes.inbox, *changes.trash}, 500):
            for row in session.scalars(select(SortedEmail).where(mine, SortedEmail.id.in_(some))):
                row.trashed = changes.trash.get(row.id, row.trashed)
                in_inbox = changes.inbox.get(row.id)
                if in_inbox:
                    row.done = False
                elif in_inbox is False and not row.trashed:
                    row.done = True  # archived
        for some in batched(changes.answered, 500):
            session.execute(
                update(SortedEmail)
                .where(mine, SortedEmail.thread_id.in_(some))
                .values(answered=True, needs_reply=False)
            )
        if changes.whole_since:
            session.execute(
                update(SortedEmail)
                .where(
                    mine,
                    SortedEmail.received_at > changes.whole_since,
                    SortedEmail.state != "new",  # when it came is not known yet
                    SortedEmail.id.not_in(changes.new),
                )
                .values(done=True)
            )

    def _catch_up(self, mailbox: Mailbox) -> None:
        """After a fresh start: were the emails that wait for an answer answered meanwhile?"""
        with self._db.begin() as s:
            waiting = list(
                s.scalars(
                    select(SortedEmail).where(
                        SortedEmail.user_id == self._user.id,
                        SortedEmail.needs_reply,
                        SortedEmail.trashed.is_(False),
                    )
                )
            )
        for email in waiting:
            if mailbox.answered(email.thread_id, email.received_at):
                self._inbox.answered(email.id)

    def _ids(self, state: str, limit: int) -> list[str]:
        query = (
            select(SortedEmail.id)
            .where(
                SortedEmail.user_id == self._user.id,
                SortedEmail.state == state,
                SortedEmail.trashed.is_(False),
            )
            .order_by(SortedEmail.category.not_in(USEFUL_FIRST), SortedEmail.received_at.desc())
            .limit(limit)
        )
        with self._db.begin() as s:
            return list(s.scalars(query))

    def _open(self, mailbox: Mailbox, email_id: str) -> Email | None:
        try:
            return mailbox.get(email_id)
        except EmailGone:
            with self._db.begin() as s:
                row = s.get(SortedEmail, (self._user.id, email_id))
                if row:
                    s.delete(row)
            return None

    def _first_look(self, mailbox: Mailbox, email_id: str) -> None:
        email = self._open(mailbox, email_id)
        if email:
            reading = read_with_rules(email, self._zone)
            ai_next = self._ai.enabled and not email.promotion
            self._note_answer(mailbox, email, reading)
            self._save(email, reading, by="rules", done=not ai_next)

    def _ask_ai(self, mailbox: Mailbox, email_id: str) -> bool:
        """False when the AI is not available now, so there is no point in going on."""
        email = self._open(mailbox, email_id)
        if email is None:
            return True
        try:
            reading = read_with_ai(self._ai, email, self._zone, self._user.name)
        except (AIBusy, ShareUsed):
            return False  # nothing has failed: it goes on in a moment, or tomorrow
        except AIUnavailable:
            self._count_failure(mailbox)
            return False
        self._note_answer(mailbox, email, reading)
        self._save(email, reading, by="ai", done=True)
        return True

    def _note_answer(self, mailbox: Mailbox, email: Email, reading: Reading) -> None:
        if reading.needs_reply and mailbox.answered(email.thread_id, email.received_at):
            self._inbox.answered(email.id)

    def _count_failure(self, mailbox: Mailbox) -> None:
        """After enough failures, what the rules said is final."""
        waiting = SortedEmail.user_id == self._user.id, SortedEmail.state == "rules"
        with self._db.begin() as s:
            s.execute(update(SortedEmail).where(*waiting).values(ai_tries=SortedEmail.ai_tries + 1))
            tried = select(SortedEmail.id).where(*waiting, SortedEmail.ai_tries >= MAX_AI_TRIES)
            finished = list(s.scalars(tried))
        for email_id in finished:
            email = self._open(mailbox, email_id)
            if email:
                self._save(email, read_with_rules(email, self._zone), by="rules", done=True)

    def _save(self, email: Email, reading: Reading, by: str, done: bool) -> None:
        with self._db.begin() as s:
            self._connection(s)
            row = s.get(SortedEmail, (self._user.id, email.id))
            if row is None:
                return
            rule = s.get(SenderRule, (self._user.id, email.sender_address))
            row.thread_id = email.thread_id
            row.sender, row.sender_address = email.sender, email.sender_address
            row.subject, row.received_at = email.subject, email.received_at
            row.category = rule.category if rule else reading.category
            row.sorted_by = "you" if rule else by
            row.reason = YOURS if rule else reading.reason
            row.summary = reading.summary
            row.needs_reply = reading.needs_reply and not row.answered
            row.due_at = reading.due_at
            row.warnings = [] if row.trusted else scam_signs(email, reading)
            unwanted = rule is not None and rule.category in NO_AI_NEEDED
            row.state = "done" if done or unwanted else "rules"
            if row.state == "done" and not unwanted and not row.warnings:
                update_from_email(s, self._user.id, email, reading.jobs)
