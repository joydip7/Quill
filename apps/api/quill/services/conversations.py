import threading
from weakref import WeakValueDictionary

from langchain_core.messages import AIMessage, HumanMessage, messages_from_dict, messages_to_dict

from quill.agent.drafting import ask_about
from quill.agent.graph import build_graph, recent
from quill.agent.state import AgentState
from quill.agent.tools import Tools, changed
from quill.context import Context
from quill.db.base import utcnow
from quill.db.models import Conversation, User

KEPT = 40  # messages saved per conversation


def _without_email_text(message):
    """What was read out of an email is not kept."""
    if message.additional_kwargs.get("private"):
        return message.model_copy(
            update={"content": "(I read from the email.)", "additional_kwargs": {}}
        )
    return message


class DraftChanged(Exception):
    pass


class Conversations:
    """Runs the agent for one person, and saves the conversation between messages."""

    def __init__(self, ctx: Context):
        self._ctx = ctx
        self._db = ctx.db
        self._locks: WeakValueDictionary[tuple, threading.Lock] = WeakValueDictionary()
        self._guard = threading.Lock()

    def _lock(self, user: User, conversation_id: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault((user.id, conversation_id), threading.Lock())

    def _load(self, user: User, conversation_id: str) -> AgentState:
        with self._db.begin() as s:
            row = s.get(Conversation, (user.id, conversation_id))
        state = dict(row.state) if row else {}
        state["messages"] = messages_from_dict(state.get("messages", []))
        return state

    def _save(self, user: User, conversation_id: str, state: AgentState) -> None:
        messages = messages_to_dict(
            [_without_email_text(message) for message in recent(state["messages"], KEPT)]
        )
        with self._db.begin() as s:
            s.merge(
                Conversation(
                    user_id=user.id,
                    id=conversation_id,
                    state={**state, "messages": messages},
                    updated_at=utcnow(),
                )
            )

    def _answer(self, user: User, conversation_id: str, state: AgentState, text: str) -> AgentState:
        mailbox = self._ctx.mailboxes.for_user(user.id)
        tools = Tools(self._db, user, mailbox, self._ctx.ai_for(user.id))
        messages = [*state["messages"], HumanMessage(content=text)]
        state = build_graph(tools).invoke({**state, "sources": [], "messages": messages})
        self._save(user, conversation_id, state)
        return state

    def say(self, user: User, conversation_id: str, text: str) -> AgentState:
        with self._lock(user, conversation_id):
            return self._answer(user, conversation_id, self._load(user, conversation_id), text)

    def decide(self, user: User, conversation_id: str, draft_id: str, send: bool) -> AgentState:
        """The Send and Cancel buttons. Only valid for the exact draft that was on screen."""
        with self._lock(user, conversation_id):
            state = self._load(user, conversation_id)
            draft = state.get("draft")
            if not draft or draft["id"] != draft_id or not draft["to"] or not draft["body"]:
                raise DraftChanged
            state["deleting"] = None  # the button answers the draft, not another question
            text = "Yes, send it" if send else "No, cancel"
            return self._answer(user, conversation_id, state, text)

    def edit(
        self, user: User, conversation_id: str, draft_id: str, to: str, subject: str, body: str
    ) -> AgentState:
        """The draft as the person typed it. Nothing is sent."""
        with self._lock(user, conversation_id):
            state = self._load(user, conversation_id)
            old = state.get("draft")
            if not old or old["id"] != draft_id:
                raise DraftChanged
            answers = old.get("answers") if to.lower() == old["to"].lower() else None
            was = {"subject": old["subject"], "body": old["body"]}
            draft = changed(old, to=to, subject=subject, body=body, answers=answers, was=was)
            said = AIMessage(content=f"Saved. {ask_about(draft)}")
            messages = [*state["messages"], said]
            state |= {"draft": draft, "deleting": None, "sources": [], "messages": messages}
            self._save(user, conversation_id, state)
            return state

    def reset(self, user: User, conversation_id: str) -> None:
        with self._lock(user, conversation_id), self._db.begin() as s:
            row = s.get(Conversation, (user.id, conversation_id))
            if row:
                s.delete(row)
