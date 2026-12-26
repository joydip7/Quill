"""Clear my inbox: goes through what needs the user, one email at a time, by voice.

The everyday words (done, later, skip, delete) need no AI. Anything else is what to answer, or a
question about the email. A reply is sent, and an email deleted, only after a clear yes.
"""

import re

from quill.agent.commands import plain, simple_command
from quill.agent.drafting import about_draft
from quill.agent.state import AgentState, Clearing
from quill.agent.understanding import parse_decision
from quill.ai.writer import answer_question, is_about_the_email, write_reply
from quill.db.base import utcnow
from quill.db.models import SortedEmail
from quill.mailbox.base import EmailGone
from quill.services.today import build_today, say_email

Result = tuple[str, dict]
MOST = 20  # emails in one go
READ_ALOUD = 1200  # characters

_IT = r"(?: (?:it|this|that|(?:this|that|the) (?:one|e ?mail|mail|message)))?"
_WORDS = {
    "stop": r"(?:stop|quit|exit|end|finish)(?: (?:it|this|here|clearing(?: my inbox)?))?"
    r"|(?:that's |that is )?enough|that's all|that is all|i'm done|i am done",
    "done": rf"(?:(?:it's|it is|that's|that is|this is|already|all|mark{_IT}(?: as)?) )*"
    r"(?:done|handled|dealt with)|i (?:already )?did (?:it|that)(?: already)?",
    "later": rf"(?:do{_IT} |remind me |ask me |maybe )?later|snooze{_IT}|not(?: now)?",
    "skip": rf"(?:skip|pass|leave|move on|go on|next)(?: to)?(?: the)?{_IT}(?: next)?(?: one)?",
    "delete": rf"(?:delete|trash|bin|remove|get rid of){_IT}",
    "undo": rf"undo{_IT}|go back|bring{_IT} back|restore{_IT}",
    "read": rf"(?:read|open)(?: me)?{_IT}(?: out| aloud| to me| in full)?"
    r"|read(?: me)? (?:the )?(?:whole|full|entire)(?: (?:thing|e ?mail|mail|message|text))?"
    r"|what does (?:it|the e ?mail) say|tell me more|more",
    "repeat": r"(?:(?:say|repeat)(?: (?:it|that))?(?: again)?|again|pardon|what was that|what)",
}
_WORDS = {name: re.compile(pattern) for name, pattern in _WORDS.items()}
_ANOTHER_EMAIL = re.compile(r"(?:write|compose|draft) an?(?: new)? (?:e ?mail|mail|message)\b.*")
_ELSEWHERE = ("today", "read_mail", "read_category", "job_status", "clear_inbox")
OPTIONS = "Say done, later, or what to reply."


def _command(said: str) -> str | None:
    words = plain(said)
    return next((name for name, pattern in _WORDS.items() if pattern.fullmatch(words)), None)


def _still_open(email: SortedEmail | None) -> bool:
    """Not dealt with meanwhile, here or in Gmail itself."""
    return bool(email) and not (email.done or email.trashed or email.answered)


class Clearer:
    def __init__(self, tools):
        self._tools = tools
        self._inbox = tools.inbox

    def start(self, state: AgentState) -> Result:
        if state.get("draft"):
            return "You have an open draft. Send or discard it first.", {}
        today = build_today(self._tools.db, self._tools.user)
        emails = [email for email in (*today.urgent, *today.reply) if not email.answered][:MOST]
        if not emails:
            if today.starting:
                return "I'm still reading your mail. Ask me again in a minute.", {}
            return "Nothing needs you right now. Your inbox is clear.", {}
        ids = [email.id for email in emails]
        count = f"{len(ids)} emails need you." if len(ids) > 1 else "One email needs you."
        return f"{count} {self._present(emails[0])}", {
            "clearing": {"left": ids, "total": len(ids), "last": None, "skipped": []},
            "email_id": ids[0],
        }

    def hear(self, state: AgentState, said: str) -> Result | None:
        """None when it is about something else, so clearing ends and that is done instead."""
        clearing = state["clearing"]
        if not clearing["left"]:  # finished: only the last step can still be taken back
            can_undo = _command(said) == "undo" and clearing["last"]
            return self._undo(clearing) if can_undo else None
        try:
            if state.get("draft"):
                return self._about_draft(state, clearing, said)
            return self._about_email(state, clearing, said)
        except EmailGone:
            return self._advance(clearing, "That email is gone.", "skip")

    # The email

    def _question(self, email: SortedEmail) -> str:
        return "What should I say?" if email.needs_reply else OPTIONS

    def _present(self, email: SortedEmail) -> str:
        return f"{say_email(email, utcnow(), self._tools.zone)} {self._question(email)}"

    def _about_email(self, state: AgentState, clearing: Clearing, said: str) -> Result | None:
        email_id = clearing["left"][0]
        email = self._inbox.get(email_id)
        if email is None:
            raise EmailGone
        decision = parse_decision(said)
        if state.get("deleting") == email_id and decision:
            if decision == "no":
                return f"Okay, I kept it. {self._question(email)}", {}
            self._tools.actions.trash(email_id)
            return self._advance(clearing, "Moved to trash.", "trash")

        command = _command(said)
        if command == "stop":
            return self._stop()
        if command == "undo":
            return self._undo(clearing)
        if command == "delete":
            return "Move it to the trash? Say yes or no.", {"deleting": email_id}
        if command == "done":
            self._inbox.set_done(email_id, True)
            return self._advance(clearing, "Done.", "done")
        if command == "later":
            when = self._inbox.put_off(email_id, self._tools.zone)
            return self._advance(clearing, f"I'll bring it back {when}.", "later")
        if command == "skip":
            return self._advance(clearing, "Skipped.", "skip")
        if command == "repeat":
            return self._present(email), {}
        if command == "read":
            return f"{self._read(email_id)} {self._question(email)}", {"private": True}
        if decision and not email.needs_reply:
            return OPTIONS, {}

        call = simple_command(said, {})
        if _ANOTHER_EMAIL.fullmatch(plain(said)):
            return None
        if call:
            name, args = call.tool_calls[0]["name"], call.tool_calls[0]["args"]
            if name in _ELSEWHERE:
                return None
            if name in ("star_email", "unstar_email", "teach_category"):
                done, _ = self._tools.run(name, args, {**state, "email_id": email_id}, said)
                if name == "teach_category":
                    return self._advance(clearing, done, "skip")
                return f"{done} {self._question(email)}", {}
        return self._answer(email_id, said)

    def _read(self, email_id: str) -> str:
        text = " ".join(self._tools.mailbox.get(email_id).body.split())
        if not text:
            return "It has no readable text. It may be just an image."
        if len(text) <= READ_ALOUD:
            return text
        return f"{text[:READ_ALOUD].rsplit(' ', 1)[0]}... The rest is on your screen."

    def _answer(self, email_id: str, said: str) -> Result:
        email = self._tools.mailbox.get(email_id)
        if is_about_the_email(said):
            text = answer_question(self._tools.ai, email, said)
            return f"{text} {self._question(self._inbox.get(email_id))}", {"private": True}
        text = write_reply(self._tools.ai, email, said, self._tools.user.name)
        draft, question = self._tools.reply_draft(email, text)
        return f"{text}\n\n{question}", {"draft": draft}

    # The reply that waits for a yes

    def _about_draft(self, state: AgentState, clearing: Clearing, said: str) -> Result:
        draft = state["draft"]
        command, decision = _command(said), parse_decision(said)
        if command == "stop":
            text, changes = self._stop()
            return f"{text} That reply was not sent.", {**changes, "draft": None}
        if decision == "yes":
            text, changes = self._tools.try_send(draft)
            if changes.get("draft", draft):  # still there, so it was not sent
                return text, changes
            sent = "Done. A demo never really sends." if self._tools.mailbox.is_demo else "Sent."
            return self._advance(clearing, sent, "sent")
        if command in ("later", "skip"):
            result = self._about_email({**state, "draft": None}, clearing, said)
            return f"Not sent. {result[0]}", {**result[1], "draft": None}
        if command == "undo" and draft.get("was"):
            return self._tools.undo_edit(state)
        if decision == "no" or command in ("undo", "delete"):
            return "Okay, I won't send it. What should I say instead?", {"draft": None}
        if command == "done":
            return "Shall I send it? Say yes or no.", {}
        if command in ("read", "repeat"):
            return self._tools.read_draft(state)
        if about_draft(plain(said), said, state) == "set_recipient":
            return self._tools.set_recipient(state, said, "")
        return self._tools.edit_draft(state, said)

    # From one email to the next

    def _advance(self, clearing: Clearing, said: str, how: str) -> Result:
        handled, *left = clearing["left"]
        while left and not _still_open(self._inbox.get(left[0])):
            left = left[1:]
        skipped = [*clearing["skipped"], handled] if how == "skip" else clearing["skipped"]
        changes = {
            "clearing": {
                **clearing,
                "left": left,
                "last": {"id": handled, "how": how},
                "skipped": skipped,
            },
            "email_id": left[0] if left else None,
            "draft": None,
        }
        if left:
            count = "Last one." if len(left) == 1 else f"{len(left)} left."
            return f"{said} {count} {self._present(self._inbox.get(left[0]))}", changes
        ending = "That's everything."
        if len(skipped) == 1:
            ending += " The one you skipped is still on Today."
        elif skipped:
            ending += f" The {len(skipped)} you skipped are still on Today."
        return (ending if how == "skip" else f"{said} {ending}"), changes

    def _undo(self, clearing: Clearing) -> Result:
        last = clearing["last"]
        if not last:
            return "There is nothing to undo.", {}
        email_id, how = last["id"], last["how"]
        if how == "sent":
            return "That one is already sent, so I can't take it back.", {}
        if how == "done":
            self._inbox.set_done(email_id, False)
        elif how == "later":
            self._inbox.bring_back(email_id)
        elif how == "trash":
            self._tools.actions.untrash(email_id)
        email = self._inbox.get(email_id)
        if email is None:
            raise EmailGone
        return f"It's back. {self._present(email)}", {
            "clearing": {
                **clearing,
                "left": [email_id, *clearing["left"]],
                "last": None,
                "skipped": [other for other in clearing["skipped"] if other != email_id],
            },
            "email_id": email_id,
        }

    def _stop(self) -> Result:
        return "Okay, I stopped. The rest is still there.", {"clearing": None, "email_id": None}
