"""Signs that a job email is a trick. Plain rules, so an email can't talk its way out of them."""

import re

from quill.ai.reader import JOB_WORDS, Reading
from quill.mailbox.base import Email

MONEY = "It asks you to pay. Real employers don't charge for a job."
PRIVATE = "It asks for private details, such as bank details, an ID or a password."
NO_INTERVIEW = "It offers a job without an interview."
PRESSURE = "It pushes you to act within hours."
PERSONAL_ADDRESS = "It speaks for a company but comes from a personal email address."
OTHER_REPLY = "Replies would go to a different address than the sender's."
HIDDEN_LINK = "It uses a link that hides where it goes, or moves you to a chat app."
LOOKALIKE = "The sender's address uses letters that imitate another name."

# "We never charge a registration fee." A comma ends it, so "no hidden charges, pay the
# joining fee" still counts as asking.
_NOT_ASKED = re.compile(
    r"\b(?:no|never|not|without|don't|do not|zero)\b[^.!?,;:]{0,40}?"
    r"\b(?:fees?|deposits?|charges?|charge|pay)\b"
    r"(?: (?:\w+ ){0,4}(?:fees?|deposits?|charges?)\b)?",
    re.IGNORECASE,
)
_MONEY = re.compile(
    r"\b(?:registration|joining|processing|security|training|refundable|onboarding|verification"
    r"|application|documentation|laptop)\s+(?:\w+\s+){0,2}(?:fees?|deposits?|charges?)\b"
    r"|\bpay\b[^.!?]{0,60}\b(?:to confirm|to secure|to start|to join|refundable)\b",
    re.IGNORECASE,
)
_PRIVATE = re.compile(
    r"\b(?:send|share|provide|submit|give|enter|reply with)\b[^.!?]{0,60}"
    r"\b(?:otp|aadhaar|pan (?:card|number)|bank (?:account|details)|card number|cvv|passwords?"
    r"|passport (?:number|copy))\b",
    re.IGNORECASE,
)
_NO_INTERVIEW = re.compile(r"\b(?:no|without(?: an?| any)?) interviews?\b", re.IGNORECASE)
_PRESSURE = re.compile(
    r"\bwithin (?:\d+|one|two|three|a few|an) (?:hours?|minutes?)\b", re.IGNORECASE
)
_FREE_MAIL = re.compile(
    r"@(?:gmail|yahoo|outlook|hotmail|proton|protonmail|rediffmail)\.[a-z.]+$", re.IGNORECASE
)
_OFFICIAL = re.compile(
    r"\b(?:hr|careers?|hiring|recruit\w*|jobs?|talent|team|ltd|limited|inc|pvt)\b", re.IGNORECASE
)
_HIDDEN = re.compile(
    r"https?://(?:www\.)?(?:bit\.ly|tinyurl\.com|t\.me|wa\.me|chat\.whatsapp\.com|cutt\.ly"
    r"|is\.gd|rb\.gy|\d+\.\d+\.\d+\.\d+)(?:[/:]|$)",
    re.IGNORECASE,
)


def _domain(address: str) -> str:
    return ".".join(address.rsplit("@", 1)[-1].strip("<> ").lower().split(".")[-2:])


def scam_signs(email: Email, reading: Reading) -> list[str]:
    """The reasons to be careful, or nothing when there are too few to raise an alarm."""
    text = f"{email.subject}. {email.body}"
    if not reading.jobs and not JOB_WORDS.search(text):
        return []
    asked = _NOT_ASKED.sub("", text)
    strong = [
        reason
        for reason, found in (
            (MONEY, _MONEY.search(asked) or reading.asks_for_money),
            (PRIVATE, _PRIVATE.search(text) or reading.asks_for_private_details),
        )
        if found
    ]
    address = email.sender_address
    replies = email.reply_to
    weak = [
        reason
        for reason, found in (
            (NO_INTERVIEW, _NO_INTERVIEW.search(text)),
            (PRESSURE, _PRESSURE.search(text)),
            (PERSONAL_ADDRESS, _FREE_MAIL.search(address) and _OFFICIAL.search(email.sender_name)),
            (OTHER_REPLY, replies and _domain(replies) != _domain(address)),
            (HIDDEN_LINK, any(_HIDDEN.match(link) for link in email.links)),
            (LOOKALIKE, "xn--" in address or not address.isascii()),
        )
        if found
    ]
    return strong + weak if strong or len(weak) >= 2 else []
