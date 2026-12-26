from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class Draft(TypedDict):
    id: str  # changes with every edit, so an approval only ever covers what was shown
    to: str
    subject: str
    body: str
    answers: str | None  # the email it replies to
    was: dict | None  # subject and text before the last change, for "undo"
    asked: str  # what was asked for, while the text is still missing


class Deleted(TypedDict):
    id: str
    index: int


class Handled(TypedDict):
    id: str
    how: str  # done, later, trash, skip or sent


class Clearing(TypedDict):
    """Going through the inbox, one email at a time."""

    left: list[str]  # the first is the one being talked about. Empty: finished
    total: int
    last: Handled | None  # what undo takes back
    skipped: list[str]


class AgentState(TypedDict, total=False):
    """One conversation. Full email text is never kept here, only ids and short summaries."""

    messages: Annotated[list[BaseMessage], add_messages]
    email_ids: list[str]
    email_index: int
    email_id: str | None  # the email being talked about
    sources: list[str]  # the emails that the latest answer came from
    last_deleted: Deleted | None
    draft: Draft | None
    clearing: Clearing | None
    deleting: str | None  # the email the user was just asked about
