"""Reading exact things out of what someone said: a yes or no, an address, a spelled name."""

import re
from typing import Literal

_YES = r"(?:yes|yeah|yep|yup|sure|ok|okay|confirm|confirmed)"
_IT = r"(?:it|this|that|(?:the )?(?:e ?mail|mail|message))"
_ACT = rf"(?:go ahead(?: and send(?: {_IT})?)?|send(?: {_IT})?|do it|confirm(?: {_IT})?)"
_CLEAR_YES = re.compile(
    rf"(?:please )?(?:{_YES}(?: {_YES})*(?: please)?(?: {_ACT})?|{_ACT})"
    r"(?: now)?(?: please)?(?: quill)?"
)
_CLEAR_NO = re.compile(
    r"(?:no|nope|nah)(?: (?:no|thanks|thank you|please|quill))*"
    r"|.*\b(?:don t|dont|do not|never|not) (?:\w+ ){0,2}?(?:send|okay|ok|yet|now)\b.*"
    r"|.*(?<!don t )(?<!dont )(?<!do not )"
    r"\b(?:cancel|discard|stop|abort|never mind|nevermind|forget it)\b.*"
)
_LONGEST_NO = 6  # "add that I had to cancel my trip" is an edit, not a no


def parse_decision(text: str) -> Literal["yes", "no"] | None:
    """A yes only when the whole reply is a clear yes. Anything else is no or None (unclear)."""
    words = re.sub(r"[^a-z0-9]+", " ", text.lower()).split()
    said = " ".join(words)
    if len(words) <= _LONGEST_NO and _CLEAR_NO.fullmatch(said):
        return "no"
    if _CLEAR_YES.fullmatch(said):
        return "yes"
    return None


_PROVIDERS = {
    "gmail": "gmail.com",
    "outlook": "outlook.com",
    "hotmail": "hotmail.com",
    "yahoo": "yahoo.com",
    "icloud": "icloud.com",
}
_DIGITS = {
    word: str(number)
    for number, word in enumerate(
        ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    )
}
_SYMBOLS = {"dot": ".", "underscore": "_", "dash": "-", "hyphen": "-", "at": "@"}
_LEAD_IN = re.compile(
    r"^(?:(?:yes|ok|okay|please|quill)[, ]+)*"
    r"(?:(?:(?:send|mail|email)(?: (?:it|this|that|the (?:mail|email)))?(?: to)?"
    r"|to|(?:the |my |his |her |their )?(?:email |mail )?(?:address|id|email|recipient) is"
    r"|it is|it's)\s+)+"
)
_TRAILING = re.compile(r"(?:[\s,.!?]+(?:please|thanks|thank you|now|ok|okay))*[\s,.!?]*$")
_ADDRESS = re.compile(r"[a-z0-9](?:[a-z0-9._%+-]*[a-z0-9_+-])?@[a-z0-9-]+(?:\.[a-z0-9-]+)+")


def find_address(text: str) -> str | None:
    """An address written out in full anywhere in the text. None if there are several."""
    found = set(_ADDRESS.findall(text.lower()))
    return found.pop() if len(found) == 1 else None


def parse_address(text: str) -> str | None:
    """An address from a reply that should be just an address, typed or spoken."""
    said = re.sub(r"\s*@\s*", "@", text.lower().strip())
    said = _TRAILING.sub("", _LEAD_IN.sub("", said))

    if "@" in said:
        # Leftover words may be part of the name ("rahul verma@..."), so ask instead of guessing.
        return said if _ADDRESS.fullmatch(said) else None

    said = re.sub(r"\bat the rate(?: of)?\b", "at", said)
    words = [word.strip(",!?") for word in said.split()]
    words = [_DIGITS.get(word, _SYMBOLS.get(word, word)) for word in words]
    if "@" not in words and len(words) > 1 and words[-1] in _PROVIDERS:
        words.insert(-1, "@")
    if words.count("@") != 1:
        return None

    split = words.index("@")
    name, domain = "".join(words[:split]), "".join(words[split + 1 :])
    domain = _PROVIDERS.get(domain, domain)
    address = f"{name}@{domain}"
    return address if _ADDRESS.fullmatch(address) else None


_LETTERS = re.compile(r"(?<![\w'’])[A-Za-z](?:[\s,.-]+[A-Za-z](?![\w'’])){2,}")


def join_spelled(text: str) -> str:
    """ "A, n, u, d, e, b" becomes "Anudeb". Fewer than three letters may be words like "I"."""
    return _LETTERS.sub(lambda run: re.sub(r"[^A-Za-z]", "", run[0]).capitalize(), text)


_BEFORE_ADDRESS = {"to", "is", "be", "address", "id", "for", "email", "mail", "use"}
_MOST_PARTS = 24  # a long address, spelled out


def address_in(text: str) -> tuple[str, str] | None:
    """An address said anywhere in a sentence, and the sentence without it.

    As in "email to d e b 8 4 at the rate gmail dot com saying hello"."""
    written = find_address(text)
    if written:
        return written, " ".join(re.sub(re.escape(written), " ", text, flags=re.I).split())
    words = text.split()
    said = [word.lower().strip(",.!?;:") for word in words]
    for at, word in enumerate(said):
        if word not in ("at", "@"):
            continue
        end = at + 1
        if said[end : end + 2] == ["the", "rate"]:
            end += 3 if said[end + 2 : end + 3] == ["of"] else 2
        if said[end : end + 2] == ["g", "mail"]:
            domain, end = "gmail", end + 2
        elif end < len(said):
            domain, end = said[end], end + 1
        else:
            continue
        while said[end : end + 1] == ["dot"] and end + 1 < len(said):
            domain, end = f"{domain}.{said[end + 1]}", end + 2
        domain = _PROVIDERS.get(domain, domain)
        leads = [i for i in range(at) if said[i] in _BEFORE_ADDRESS]
        start = leads[-1] + 1 if leads else 0
        if not 0 < at - start <= _MOST_PARTS:
            continue
        name = "".join(_DIGITS.get(part, _SYMBOLS.get(part, part)) for part in said[start:at])
        address = f"{name}@{domain}"
        if _ADDRESS.fullmatch(address):
            return address, " ".join(words[:start] + words[end:])
    return None
