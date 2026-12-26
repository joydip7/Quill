"""Everyday commands that need no AI. Only a whole message that says nothing else counts."""

import re

from langchain_core.messages import AIMessage

from quill.agent.asking import is_clear_question
from quill.agent.basic import KINDS, call_tool
from quill.agent.drafting import about_draft, ask_about, is_new_email
from quill.agent.state import AgentState
from quill.agent.understanding import parse_decision

_POLITE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|please|quill|now|can you|could you|i want to|let's)\s+)+"
    r"|(?:\s+(?:please|quill|now|thanks|thank you|for me))+$"
)
_IT = r"(?:it|this|that|(?:this|that|the) (?:e ?mail|mail|message|one))"
_ONE = r"(?: (?:one|e ?mail|mail|message))?"
_MAIL = r"(?:inbox|e ?mails?|mails?|messages?)"
_READ = r"(?:read|check|open|show)(?: me)?"
_KIND = rf"(?P<kind>{'|'.join(KINDS)})s?"

_COMMANDS = [
    (
        r"(?:what is|what's|whats) (?:on|up|happening)(?: for)? today|what needs me(?: today)?"
        r"|(?:(?:read|give|tell)(?: me)? )?(?:my|the) (?:morning )?briefing|today",
        "today",
        {},
    ),
    (rf"{_READ}(?: my| the)?(?: new| latest| newest)? {_MAIL}|any new {_MAIL}", "read_mail", {}),
    (
        rf"(?:(?:read|go to|show)(?: me)? )?(?:the )?next{_ONE}|skip(?: {_IT})?",
        "navigate_email",
        {"direction": "next"},
    ),
    (
        rf"(?:(?:read|go to|show)(?: me)? )?(?:the )?previous{_ONE}|go back",
        "navigate_email",
        {"direction": "prev"},
    ),
    (rf"(?:{_READ} )?(?:my |the |all my )?{_KIND} {_MAIL}", "read_category", {}),
    (
        rf"(?:this is|sort {_IT} as|{_IT} belongs in) (?:an? )?{_KIND}{_ONE}",
        "teach_category",
        {},
    ),
    (
        r"who has replied(?: to my applications?)?|(?:show me |how are )?my (?:job )?applications?",
        "job_status",
        {"stage": "all"},
    ),
    (
        r"(?:do i have )?any interviews?|(?:show me )?my interviews?",
        "job_status",
        {"stage": "interview"},
    ),
    (rf"(?:delete|trash|remove) {_IT}", "delete_mail", {}),
    (rf"(?:star|flag) {_IT}|mark {_IT} as important", "star_email", {}),
    (rf"unstar {_IT}|remove the star", "unstar_email", {}),
    (rf"undo(?: {_IT})?|restore {_IT}|bring {_IT} back", "untrash_email", {}),
]
_COMMANDS = [(re.compile(pattern), name, args) for pattern, name, args in _COMMANDS]


_CLEAR = re.compile(
    r"(?:clear|clean|empty|go through|sort out)(?: up| out)?(?: my| the)?"
    r" (?:inbox|e ?mails?|mails?)(?: with me)?"
)
_REPLY = re.compile(
    r"(?:reply|answer|respond)(?: to)?(?: (?:it|this|that|him|her|them))?"
    r"(?: and)?(?: (?:say|saying|that|with|tell (?:him|her|them)))? .+"
)


def plain(text: str) -> str:
    """What was said, in lower case, without punctuation and polite words."""
    said = re.sub(r"[^a-z' ]+", " ", text.lower().replace("’", "'"))
    return _POLITE.sub("", " ".join(said.split()))


_BYE = re.compile(
    r"(?:(?:fine|alright|no|thanks) )*(?:stop(?: listening| talking)?|that's all|that is all"
    r"|(?:good)?bye(?: bye)?|good night|nothing else)"
)
_DURING_A_DRAFT = {"today", "read_mail", "navigate_email", "read_category", "job_status"}
_ABOUT_THE_DRAFT = re.compile(r"\b(?:name|subject|greeting|line|date|draft|e ?mail|word)\b")


def is_goodbye(said: str) -> bool:
    return bool(_BYE.fullmatch(said))


def simple_command(text: str, state: AgentState) -> AIMessage | None:
    """The tool for a plain command, or None when the AI should decide."""
    said = plain(text)
    draft = state.get("draft")
    if _CLEAR.fullmatch(said):
        return call_tool("clear_inbox")
    if is_goodbye(said) and not draft:
        return AIMessage(
            content="Okay. I'm here when you need me.", additional_kwargs={"bye": True}
        )
    if not draft and is_new_email(said, text):
        return call_tool("write_email", request=text)
    if not draft and state.get("email_id") and _REPLY.fullmatch(said):
        return call_tool("reply_email", request=text)
    for pattern, name, args in _COMMANDS:
        match = pattern.fullmatch(said)
        if match and (not draft or (name in _DURING_A_DRAFT and said not in ("today", "go back"))):
            kind = match.groupdict().get("kind")
            return call_tool(name, **args, **({"category": KINDS[kind]} if kind else {}))
    if is_clear_question(text) and not (draft and _ABOUT_THE_DRAFT.search(said)):
        return call_tool("ask_inbox", question=text, words=[])
    if draft and parse_decision(text) == "yes":  # but something is still missing
        return AIMessage(content=ask_about(draft))
    if draft:
        name = about_draft(said, text, state)
        words = {"set_recipient": {"address": text}, "edit_draft": {"request": text}}
        return call_tool(name, **words.get(name, {})) if name else None
    return None
