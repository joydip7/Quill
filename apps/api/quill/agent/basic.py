"""Choosing a tool with fixed phrases, for when no AI model is available."""

import re
import uuid

from langchain_core.messages import AIMessage

from quill.agent.asking import keywords
from quill.agent.state import AgentState
from quill.agent.understanding import parse_address, parse_decision

HELP = (
    "The AI isn't available right now, but I still know a few commands: "
    "clear my inbox, what's on today, read my mail, read urgent emails, next, previous, "
    "reply, emails from someone, star, delete, undo, or write an email about something."
)

EDITS = "make it|shorter|longer|formal|friendlier|change|add|improve|enhance"

KINDS = {
    "urgent": "urgent",
    "job": "job",
    "internship": "job",
    "meeting": "meeting",
    "promotion": "promotion",
    "promotional": "promotion",
    "general": "general",
}

COMMANDS = [
    (r"today|briefing|needs me", "today", {}),
    (r"undo|restore|undelete|untrash", "untrash_email", {}),
    (r"unstar|remove the star|remove star", "unstar_email", {}),
    (r"star|flag|mark|important", "star_email", {}),
    (r"delete|trash|remove|get rid of", "delete_mail", {}),
    (r"next|forward", "navigate_email", {"direction": "next"}),
    (r"previous|prev|back", "navigate_email", {"direction": "prev"}),
]


QUESTION = re.compile(
    r"(?:(?:and|so|but|ok|okay) )*(?:when|where|who|what|which|why|how (?:much|many|long)|did|does"
    r"|has|have|is there|do i)\b"
)


def call_tool(name: str, **args) -> AIMessage:
    call = {"name": name, "args": args, "id": uuid.uuid4().hex}
    return AIMessage(content="", tool_calls=[call])


def choose_basic(text: str, state: AgentState) -> AIMessage:
    said = text.lower().replace("’", "'")

    if state.get("draft"):
        if parse_decision(text) == "no":
            return call_tool("cancel_draft")
        if parse_address(text):
            return call_tool("set_recipient", address=text)
        if re.search(rf"\b(?:{EDITS})\b", said):
            return call_tool("edit_draft", request=text)

    if re.search(r"\b(don't|dont|do not|never)\b", said):
        return AIMessage(content="Okay, I won't.")
    if re.match(r"(?:please )?(?:reply|answer|respond)\b|tell (?:him|her|them)\b", said):
        return call_tool("reply_email", request=text)
    if re.search(r"\b(write|compose|draft|create)\b", said):
        return call_tool("write_email", request=text)

    sender = re.search(r"\b(?:e-?mails?|mails?|messages?|anything) from (.+)", said)
    if sender:
        return call_tool("read_filtered_mails", sender=sender[1].strip(" .?!"))
    if re.search(r"\b(applications?|who has replied|my jobs|interviews?)\b", said):
        return call_tool("job_status", stage="interview" if "interview" in said else "all")
    kind = re.search(rf"\b({'|'.join(KINDS)})s?\b", said)
    if kind and re.search(r"\b(this is|sort|belongs)\b", said):
        return call_tool("teach_category", category=KINDS[kind[1]])
    if kind and re.search(r"\b(e-?mails?|mails?|messages?|read|show)\b", said):
        return call_tool("read_category", category=KINDS[kind[1]])
    if QUESTION.match(said) and keywords(text):
        return call_tool("ask_inbox", question=text, words=[])
    for pattern, name, args in COMMANDS:
        if re.search(rf"\b(?:{pattern})\b", said):
            return call_tool(name, **args)
    if re.search(r"\b(read|check|open|inbox|e-?mails?|mails?|new)\b", said):
        return call_tool("read_mail")
    return AIMessage(content=HELP)
