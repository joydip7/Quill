"""Talking about an open draft: what was asked, and the changes that need no AI."""

import re
from difflib import SequenceMatcher

from quill.agent.state import AgentState, Draft
from quill.agent.understanding import address_in, join_spelled, parse_address

_NAME = r"[A-Za-z][\w'.-]*(?: [A-Za-z][\w'.-]*){0,2}"
_HELLO = r"(?:hi|hello|hey|dear)"
_GREETING = re.compile(rf"\s*({_HELLO})\b([^,\n]{{0,60}})(,?)", re.IGNORECASE)
_NEW_NAME = re.compile(
    rf"(?:(?:no|sorry|and|so|please|actually) )*(?:(?:the |his |her |their |change the |change )?"
    rf"name (?:should be|must be|will be|is|to|as)(?: (?P<hello>{_HELLO}))?"
    rf"|(?:(?:it )?should (?:be|say) |say )?(?P<only>{_HELLO})) (?P<name>{_NAME})",
    re.IGNORECASE,
)
_SWAP = re.compile(
    r"(?:(?:no|sorry|and|please|actually) )*(?:change|replace|correct|make) (?:the (?:word|name) )?"
    r"(?P<old>.+?) (?:to|with|into|by) (?P<new>.+)"
    r"|(?:(?:no|it's|its|it is) )*not (?P<old2>\w+) (?:but |it's |its |it is )?(?P<new2>\w+)",
    re.IGNORECASE,
)
_SUBJECT = re.compile(
    r"(?:(?:please|and) )*(?:change |make )?(?:the )?subject (?:line )?"
    r"(?:should be|must be|to|is|as) (?P<subject>.+)",
    re.IGNORECASE,
)
_NOT_A_NAME = set(
    "a all am an and are at everyone he how i in is it less more my not of on she so something"
    " that the there they this to very was we what wrong you your".split()
)


def ask_about(draft: Draft) -> str:
    """Ends with the address: if the microphone hears Quill itself, that is never a yes."""
    if not draft["body"]:
        return "What should it say?"
    return f"Shall I send it to {draft['to']}?" if draft["to"] else "Who should I send it to?"


def _tidy(said: str) -> str:
    """Without the commas and full stops that speech recognition adds."""
    said = " ".join(re.sub(r"[,.!?;:]+(?=\s|$)", " ", join_spelled(said)).split())
    return re.sub(rf"\b({_HELLO})(?: \1\b)+", r"\1", said, flags=re.IGNORECASE)


def _as_name(name: str) -> str:
    return " ".join(word[:1].upper() + word[1:] for word in name.split())


def _greet(body: str, name: str, hello: str | None = None) -> str:
    found = _GREETING.match(body)
    if not found:
        return f"{_as_name(hello or 'hi')} {_as_name(name)},\n\n{body}"
    return f"{_as_name(hello or found[1])} {_as_name(name)},{body[found.end() :]}"


def quick_change(draft: Draft, said: str) -> tuple[str, str] | None:
    """The new subject and text for a plain correction, or None when the AI should do it."""
    subject, body, said = draft["subject"], draft["body"], _tidy(said)
    match = _SUBJECT.fullmatch(said)
    if match:
        return match["subject"][:1].upper() + match["subject"][1:], body
    match = _NEW_NAME.fullmatch(said)
    if match:
        if not _NOT_A_NAME & set(match["name"].lower().split()):
            return subject, _greet(body, match["name"], match["hello"] or match["only"])
    match = _SWAP.fullmatch(said)
    if match and (match["old"] or match["old2"]).lower() not in _NOT_A_NAME:
        old, new = match["old"] or match["old2"], match["new"] or match["new2"]
        exact = re.compile(rf"(?<!\w){re.escape(old)}(?!\w)", re.IGNORECASE)
        if exact.search(f"{subject}\n{body}"):
            return exact.sub(lambda _: new, subject), exact.sub(lambda _: new, body)
        greeting = _GREETING.match(body)  # the old name may be misheard as well
        there = greeting[2].strip().lower() if greeting else ""
        if there and SequenceMatcher(None, there, old.lower()).ratio() >= 0.5:
            return subject, _greet(body, new)
    return None


_ONLY_ASKING = set(
    "a an and another can compose could create quill draft email emails for hello hey hi i id is it"
    " like mail message need new now ok okay please send the to want will would write you".split()
)
_TO_SOMEONE = re.compile(
    r"(?:\w+ ){0,5}?(?:e ?mail|mail|message|write)(?: (?:e ?mail|mail|message))? to \w+(?: \w+)?"
    r"(?: (?:\d+|zero|one|two|three|four|five|six|seven|eight|nine))*",
    re.IGNORECASE,
)


def says_nothing_yet(request: str) -> bool:
    """Whether a request for an email leaves out what it should say, as "email to Tom" does."""
    said = _tidy(request)
    words = {word.lower() for word in re.findall(r"[\w']+", said)}
    return words <= _ONLY_ASKING or bool(_TO_SOMEONE.fullmatch(said))


_WRITES = re.compile(
    r"(?:(?:i want to|i need to|can you|could you|please|and|now|so) )*"
    r"(?:(?:write|compose|draft|create|send)(?: an?| new| another)* (?:e ?mail|mail|message)"
    r"|(?:write|e ?mail|mail|message) to)\b"
)


def is_new_email(said: str, text: str) -> bool:
    """Whether this surely starts an email, so an address in it can't get lost."""
    return bool(_WRITES.match(said)) and bool(address_in(text) or says_nothing_yet(text))


_DISCARD = re.compile(
    r".*\b(?:cancel|discard|abort|never ?mind|forget it)\b.*"
    r"|(?:throw|delete|remove) (?:it away|(?:the|this|that|my) draft(?: away)?)"
)


def is_discard(said: str) -> bool:
    """A plain "no" only means "not like this", so the draft is kept for that."""
    return bool(_DISCARD.fullmatch(said))


_ADDS_TEXT = re.compile(r"(?:(?:and|also|please) )*(?:add|say|tell|mention|write|include|put)\b")
_ELSEWHERE = re.compile(
    r"(?:(?:and|also|please|now|can you|could you) )*(?:(?:write|compose|draft|create|send)"
    r" (?:an?|another|a new|new) (?:e ?mail|mail|message)|e ?mail to|(?:read|show|open|check|find)"
    r" (?!it\b|that\b|this\b)|(?:any )?e?mails? from|(?:un)?star\b|(?:delete|trash|remove)"
    r" (?:it|this|that|(?:this|that|the) (?:e ?mail|mail|draft))$)"
)
_READ_IT = re.compile(
    r"(?:read|repeat|say)(?: (?:it|that|this|the (?:draft|email|mail)))?(?: (?:again|back|out))*"
    r"(?: to me)?|what does it say(?: now)?"
)
_UNDO = re.compile(r"undo(?: (?:it|that|this))?|(?:change|put|bring) (?:it|that) back|go back")


def address_for(draft: Draft, text: str) -> str | None:
    """The address in what was said, also when a pause cut it in two: "to d e b", "at gmail"."""
    found = address_in(text)
    if not found and not draft["to"] and re.match(r"\W*(?:at|@|dot)\b", text, re.IGNORECASE):
        found = address_in(f"{draft.get('asked', '')} {text}")
    return parse_address(text) or (found[0] if found else None)


def about_draft(said: str, text: str, state: AgentState) -> str | None:
    """The tool for something said while a draft is open. None when it is about something else.

    `said` is plain, `text` is what was said word for word."""
    draft = state["draft"]
    address = address_for(draft, text)
    if address and not (draft["to"] and draft["body"] and _ADDS_TEXT.match(said)):
        return "set_recipient"
    if _READ_IT.fullmatch(said):
        return "read_draft"
    if _UNDO.fullmatch(said):
        return "undo_edit"
    if len(said.split()) <= 4 and is_discard(said):
        return "cancel_draft"
    return None if _ELSEWHERE.match(said) else "edit_draft"
