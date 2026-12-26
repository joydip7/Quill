"""What the agent can do. Sending is deliberately not here: only an approval can send."""

import uuid
from zoneinfo import ZoneInfo

from quill.agent.asking import Asker
from quill.agent.clearing import Clearer
from quill.agent.drafting import address_for, ask_about, quick_change, says_nothing_yet
from quill.agent.state import AgentState, Draft
from quill.agent.understanding import address_in, join_spelled
from quill.ai.llm import AI, AIUnavailable
from quill.ai.writer import reply_subject, revise_draft, summarize, write_draft, write_reply
from quill.db.base import Database, utcnow
from quill.db.models import User
from quill.mailbox.base import Email, EmailGone, Mailbox, MailboxError
from quill.mailbox.gmail import AccessLost
from quill.services.actions import Actions
from quill.services.inbox import CATEGORIES, Inbox
from quill.services.jobs import STAGES, Jobs, job_title
from quill.services.today import build_today, job_overview, say_email

SPOKEN = {
    "urgent": "urgent",
    "job": "job",
    "meeting": "meeting",
    "promotion": "promotional",
    "general": "general",
}
Result = tuple[str, dict]  # what Quill says, and what changes in the conversation


def _tool(name: str, description: str, **params: dict) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": params, "required": list(params)},
        },
    }


TOOLS = [
    _tool("read_mail", "Read the newest email in the inbox."),
    _tool(
        "navigate_email",
        "Read the next (older) or previous (newer) email.",
        direction={"type": "string", "enum": ["next", "prev"]},
    ),
    _tool(
        "read_filtered_mails",
        "Read emails from one person or company.",
        sender={"type": "string", "description": "Name or address of the sender"},
    ),
    _tool("today", "Tell the user what matters today: urgent things and who waits for a reply."),
    _tool(
        "clear_inbox",
        "Go through every email that needs the user, one by one, such as 'clear my inbox'.",
    ),
    _tool(
        "ask_inbox",
        "Answer a question from the user's emails, old or new, such as 'when is my interview?', "
        "'how much does Northwind pay?' or 'did Tara write back?'.",
        question={
            "type": "string",
            "description": "The whole question, clear on its own. Replace 'it' with what is meant",
        },
        words={
            "type": "array",
            "items": {"type": "string"},
            "description": "1 to 4 single words that the email itself would hold, the most telling "
            "first: a name, a company, the topic, or another word for it",
        },
    ),
    _tool(
        "read_category",
        "Read the emails of one kind.",
        category={"type": "string", "enum": list(CATEGORIES)},
    ),
    _tool(
        "teach_category",
        "The user says where the current email belongs, such as 'this is a promotion'.",
        category={"type": "string", "enum": list(CATEGORIES)},
    ),
    _tool(
        "job_status",
        "Say where the user's job applications stand, such as 'who has replied?'.",
        stage={"type": "string", "enum": ["all", *STAGES]},
    ),
    _tool(
        "move_job",
        "The user says what happened with a job, such as 'I applied to Northwind'.",
        company={"type": "string", "description": "The company, as the user said it"},
        stage={"type": "string", "enum": list(STAGES)},
    ),
    _tool("star_email", "Star the current email to mark it as important."),
    _tool("unstar_email", "Remove the star from the current email."),
    _tool("delete_mail", "Ask to move the current email to the trash."),
    _tool("untrash_email", "Undo: restore the last deleted email."),
    _tool(
        "reply_email",
        "Draft a reply to the current email. It is not sent.",
        request={"type": "string", "description": "Everything the user wants to answer"},
    ),
    _tool(
        "write_email",
        "Draft a new email. It is not sent.",
        request={"type": "string", "description": "Everything the user said about the email"},
    ),
    _tool(
        "edit_draft",
        "Change the open draft.",
        request={"type": "string", "description": "The change the user asked for"},
    ),
    _tool(
        "set_recipient",
        "Set who the open draft goes to.",
        address={"type": "string", "description": "The address, as the user said it"},
    ),
    _tool("read_draft", "Read the open draft aloud again."),
    _tool("undo_edit", "Take back the last change to the open draft."),
    _tool("cancel_draft", "Throw away the open draft."),
]


def new_draft(
    to: str,
    subject: str,
    body: str,
    answers: str | None = None,
    was: dict | None = None,
    asked: str = "",
) -> Draft:
    return {
        "id": uuid.uuid4().hex,
        "to": to,
        "subject": subject,
        "body": body,
        "answers": answers,
        "was": was,
        "asked": asked,
    }


def changed(draft: Draft, **values) -> Draft:
    """Under a new id, because an approval counts only for what was shown."""
    return {**draft, **values, "id": uuid.uuid4().hex}


def _what_changed(old: Draft, new: Draft) -> str:
    """Only the new lines, because hearing the whole email again takes long."""
    before = [old["subject"], *old["body"].splitlines()]
    lines = [line for line in new["body"].splitlines() if line.strip() and line not in before]
    if new["subject"] != old["subject"]:
        lines.insert(0, f"Subject: {new['subject'].rstrip('.')}.")
    return f"Now it says: {' '.join(lines)}" if lines else "Changed."


class Tools:
    def __init__(self, db: Database, user: User, mailbox: Mailbox, ai: AI):
        self.db = db
        self.user = user
        self.zone = ZoneInfo(user.timezone)
        self.mailbox = mailbox
        self.ai = ai
        self.actions = Actions(db, mailbox, user.id)
        self.inbox = Inbox(db, user.id)
        self.jobs = Jobs(db, user.id)

    def run(self, name: str, args: dict, state: AgentState, said: str) -> Result:
        """`said` is the user's own message, used where their exact words matter."""
        if name not in {tool["function"]["name"] for tool in TOOLS}:
            raise ValueError(f"Unknown tool: {name}")
        if name == "set_recipient":
            return self.set_recipient(state, said, **args)
        if name == "write_email":
            return self.write_email(state, said, **args)
        return getattr(self, name)(state, **args)

    # Reading

    def _open(self, ids: list[str], index: int) -> Result:
        email = self.mailbox.get(ids[index])
        summary = self._saved_summary(email) or summarize(self.ai, email)
        self.mailbox.prefetch(ids[index + 1 : index + 2])
        return summary, {"email_ids": ids, "email_index": index, "email_id": ids[index]}

    def _saved_summary(self, email: Email) -> str | None:
        """What was written when the email was sorted, so the AI doesn't read it twice."""
        saved = self.inbox.get(email.id)
        if not saved or not email.body:
            return None
        if saved.sorted_by != "ai" and saved.category != "promotion":
            return None  # only a first look by the rules
        said = say_email(saved, utcnow(), self.zone)
        return f"Be careful, this may be a scam. {said}" if saved.warnings else said

    def read_mail(self, state: AgentState) -> Result:
        ids = self.mailbox.list_inbox()
        if not ids:
            return "Your inbox is empty.", {"email_ids": [], "email_index": 0, "email_id": None}
        return self._open(ids, 0)

    def read_filtered_mails(self, state: AgentState, sender: str) -> Result:
        ids = self.mailbox.search_sender(sender)
        if not ids:
            return f"I found no emails from {sender}.", {}
        return self._open(ids, 0)

    def navigate_email(self, state: AgentState, direction: str) -> Result:
        ids = state.get("email_ids") or []
        if not ids:
            return self.read_mail(state)
        index = state.get("email_index", 0)
        if direction == "prev":
            index -= 1
        elif state.get("email_id"):  # after a delete, the index already points at the next one
            index += 1
        if index < 0:
            return "This is the first email.", {}
        if index >= len(ids):
            return "There are no more emails.", {}
        return self._open(ids, index)

    # The sorted inbox

    def clear_inbox(self, state: AgentState) -> Result:
        return Clearer(self).start(state)

    def ask_inbox(self, state: AgentState, question: str, words: list[str]) -> Result:
        return Asker(self).ask(state, question, words)

    def today(self, state: AgentState) -> Result:
        return build_today(self.db, self.user).briefing, {}

    def read_category(self, state: AgentState, category: str) -> Result:
        emails = self.inbox.emails(category, limit=10)
        kind = SPOKEN[category]
        if not emails:
            return f"You have no {kind} emails.", {}
        said, changes = self._open([email.id for email in emails], 0)
        count = "one" if len(emails) == 1 else str(len(emails))
        plural = "" if len(emails) == 1 else "s"
        return f"You have {count} {kind} email{plural}. {said}", changes

    def teach_category(self, state: AgentState, category: str) -> Result:
        if not state.get("email_id"):
            return "Open an email first, then tell me where it belongs.", {}
        email = self.mailbox.get(state["email_id"])
        self.inbox.teach(email.sender_address, category)
        return f"Got it. I'll sort mail from {email.sender_name} as {SPOKEN[category]}.", {}

    # Jobs

    def job_status(self, state: AgentState, stage: str) -> Result:
        return job_overview(self.jobs.all(), None if stage == "all" else stage, self.user), {}

    def move_job(self, state: AgentState, company: str, stage: str) -> Result:
        found = self.jobs.at_company(company)
        still_open = [job for job in found if job.stage != "closed"] or found
        if not still_open:
            return f"I'm not tracking a job at {company}.", {}
        if len(still_open) > 1:
            roles = ", ".join(job.role or "no role" for job in still_open)
            return f"You have {len(still_open)} there: {roles}. Move it on the Jobs page.", {}
        self.jobs.move(still_open[0].id, stage)
        return f"I moved {job_title(still_open[0])} to {stage}.", {}

    # Actions on the current email

    def star_email(self, state: AgentState) -> Result:
        if not state.get("email_id"):
            return "Open an email first, then I can star it.", {}
        self.actions.star(state["email_id"])
        return "Starred.", {}

    def unstar_email(self, state: AgentState) -> Result:
        if not state.get("email_id"):
            return "Open an email first, then I can remove its star.", {}
        self.actions.unstar(state["email_id"])
        return "I removed the star.", {}

    def delete_mail(self, state: AgentState) -> Result:
        email_id = state.get("email_id")
        if not email_id:
            return "Open an email first, then I can delete it.", {}
        email = self.mailbox.get(email_id)
        question = f"Move '{email.subject}' from {email.sender_name} to the trash?"
        return f"{question} Say yes or no.", {"deleting": email_id}

    # Only reached after the user said yes to exactly this email

    def delete_approved(self, state: AgentState) -> Result:
        email_id = state["deleting"]
        self.actions.trash(email_id)
        index = state.get("email_index", 0)
        return "Moved to trash. Say undo to bring it back.", {
            "email_ids": [other for other in state.get("email_ids", []) if other != email_id],
            "email_id": None,
            "last_deleted": {"id": email_id, "index": index},
        }

    def untrash_email(self, state: AgentState) -> Result:
        deleted = state.get("last_deleted")
        if not deleted:
            return "There is nothing to undo.", {}
        self.actions.untrash(deleted["id"])
        ids = [email_id for email_id in state.get("email_ids", []) if email_id != deleted["id"]]
        index = min(deleted["index"], len(ids))
        ids.insert(index, deleted["id"])
        return "I brought that email back.", {
            "email_ids": ids,
            "email_index": index,
            "email_id": deleted["id"],
            "last_deleted": None,
        }

    # Writing

    def write_email(self, state: AgentState, said: str, request: str) -> Result:
        found = address_in(said)
        to, rest = found or ("", said)
        if says_nothing_yet(rest):
            draft = new_draft(to, "", "", asked=rest)
            return f"Okay{f', to {to}' if to else ''}. {ask_about(draft)}", {"draft": draft}
        subject, body = write_draft(self.ai, join_spelled(request), self.user.name)
        return self._written(new_draft(to, subject, body))

    def _written(self, draft: Draft) -> Result:
        said = f"Here's your draft. Subject: {draft['subject']}.\n\n{draft['body']}"
        return f"{said}\n\n{ask_about(draft)}", {"draft": draft}

    def reply_draft(self, email: Email, body: str) -> tuple[Draft, str]:
        """The draft, and the question to ask. An address that isn't the sender's is said aloud."""
        to = email.answer_to
        who = email.sender_name if to.lower() == email.sender_address else to
        draft = new_draft(to, reply_subject(email.subject), body, email.id)
        return draft, f"Send it to {who}?"

    def reply_email(self, state: AgentState, request: str) -> Result:
        if not state.get("email_id"):
            return "Open an email first, then tell me what to answer.", {}
        email = self.mailbox.get(state["email_id"])
        body = write_reply(self.ai, email, request, self.user.name)
        draft, question = self.reply_draft(email, body)
        return f"{body}\n\n{question}", {"draft": draft}

    def edit_draft(self, state: AgentState, request: str) -> Result:
        draft = state.get("draft")
        if not draft:
            return "There is no open draft to change.", {}
        if not draft["body"]:
            wanted = f"{draft.get('asked', '')}. It should say: {join_spelled(request)}"
            subject, body = write_draft(self.ai, wanted, self.user.name)
            return self._written(changed(draft, subject=subject, body=body))
        try:
            subject, body = quick_change(draft, request) or revise_draft(
                self.ai, draft["subject"], draft["body"], join_spelled(request)
            )
        except AIUnavailable:
            return (
                "The AI isn't available, so your draft is unchanged. Try again in a minute, or "
                "tap Edit.",
                {},
            )
        if (subject, body) == (draft["subject"], draft["body"]):
            return (
                "I didn't catch what to change. Say it like: the name is Priya. Or tap Edit.",
                {},
            )
        was = {"subject": draft["subject"], "body": draft["body"]}
        updated = changed(draft, subject=subject, body=body, was=was)
        return f"{_what_changed(draft, updated)}\n\n{ask_about(updated)}", {"draft": updated}

    def undo_edit(self, state: AgentState) -> Result:
        draft = state.get("draft")
        if not draft or not draft.get("was"):
            return "There is no change to take back.", {}
        updated = changed(draft, **draft["was"], was=None)
        return f"I put it back. {ask_about(updated)}", {"draft": updated}

    def read_draft(self, state: AgentState) -> Result:
        draft = state.get("draft")
        if not draft:
            return "There is no open draft.", {}
        return f"{draft['body']}\n\n{ask_about(draft)}".strip(), {}

    def set_recipient(self, state: AgentState, said: str, address: str) -> Result:
        """`address` is what the model made of it. Only the user's own words count."""
        draft = state.get("draft")
        if not draft:
            return "There is no open draft. Ask me to write an email first.", {}
        to = address_for(draft, said)
        if not to:
            return "I didn't catch that address. Spell it, or tap Edit and type it.", {}
        # To someone else, it is no longer a reply.
        answers = draft.get("answers") if to.lower() == draft["to"].lower() else None
        updated = changed(draft, to=to, answers=answers)
        return ask_about(updated), {"draft": updated}

    def cancel_draft(self, state: AgentState) -> Result:
        return "Okay, I threw the draft away. Nothing was sent.", {"draft": None}

    # Only reached after the user approved this exact draft

    def _send(self, draft: Draft) -> str:
        email_id = draft.get("answers")
        try:
            answers = self.mailbox.get(email_id) if email_id else None
        except EmailGone:
            answers = None
        self.actions.send(draft["id"], draft["to"], draft["subject"], draft["body"], answers)
        if email_id:
            self.inbox.answered(email_id)
        if self.mailbox.is_demo:
            return f"Done. This is the demo inbox, so no real email went to {draft['to']}."
        return f"Sent to {draft['to']}."

    def try_send(self, draft: Draft) -> Result:
        """The draft stays, under a new id, when it may not have been sent."""
        try:
            return self._send(draft), {"draft": None}
        except AccessLost as error:
            return f"It was not sent. {error}", {"draft": changed(draft)}
        except MailboxError:
            return (
                "Something went wrong, so I can't tell if it was sent. Check your Sent "
                "folder before trying again. Your draft is still here.",
                {"draft": changed(draft)},
            )
