"""Answering a question from a few emails, and only from them."""

import re
import secrets
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from quill.ai.llm import AI
from quill.ai.writer import UNTRUSTED
from quill.mailbox.base import Email

SHOWN = 1500  # characters of each email, so that a question fits in the free limits
_AROUND = 250
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)|(?:https?://|www\.)\S+")


class _Form(BaseModel):
    found: Literal["yes", "partly", "no"]
    emails: list[int] = []
    answer: str = ""


def excerpt(text: str, words: list[str]) -> str:
    """The start of a long email, and the parts around the words that were searched for."""
    if len(text) <= SHOWN:
        return text
    parts, end = [text[: SHOWN // 2]], SHOWN // 2
    left = SHOWN - end
    pattern = "|".join(re.escape(word) for word in words)
    for match in re.finditer(pattern, text[end:], re.IGNORECASE) if pattern else ():
        at = SHOWN // 2 + match.start()
        if at < end or left <= 0:
            continue
        start = max(end, at - _AROUND)
        end = min(len(text), at + _AROUND, start + left)
        parts.append(text[start:end])
        left -= end - start
    return " ... ".join(parts)


def _speakable(answer: str) -> str:
    """Without links: they can't be said aloud, and one in an email may be a trap."""
    answer = _LINK.sub(lambda match: match[1] or "the link in the email", answer)
    return " ".join(answer.split())[:600]


def search_words(ai: AI, question: str, tried: list[str]) -> list[str]:
    """Other words that an email about this could hold, for when the plain ones found nothing."""
    said = ai.write(
        f"""Someone looks for an email in their inbox that answers this: {question}

Searching for these words found nothing: {", ".join(tried) or "(none)"}.
Give 3 other single words that such an email itself would probably hold.
Return only the words, with commas between them."""
    )
    words = [word.strip(" .\"'").lower() for word in said.split(",")]
    return [word for word in words if word and " " not in word and word not in tried][:3]


def answer_from(
    ai: AI,
    question: str,
    emails: list[Email],
    words: list[str],
    now: datetime,
    zone: ZoneInfo,
    own_address: str,
) -> tuple[str, list[Email]]:
    """The answer and the emails it comes from. Both are empty when they don't say.

    Raises AIUnavailable when no model gives a usable answer."""
    mark = f"=== {secrets.token_hex(8)} ==="  # an email can't guess it and end itself early
    shown = []
    for number, email in enumerate(emails, 1):
        mine = own_address and email.sender_address == own_address.lower()
        shown.append(
            f"""{mark}
Email {number}
From: {"the user" if mine else email.sender}
Arrived: {email.received_at.astimezone(zone):%A %-d %B %Y at %-I:%M %p}
Subject: {email.subject}

{excerpt(email.body, words) or "(no readable text)"}"""
        )
    prompt = f"""Answer the user's question from their own emails, which are below.

The question: {question}
Now it is {now.astimezone(zone):%A %-d %B %Y, %-I:%M %p}.

Return ONLY this JSON:
{{"found": "one word: yes, partly or no", "emails": [the numbers of the emails it \
comes from, the most important first], "answer": "the answer"}}

- Use only what these emails say. Never guess, and add nothing the user didn't ask for.
- "partly": an email is about this but leaves something open. Then the answer is what it does say. \
Asked what a ticket costs now, when an email says that it goes up in March: "It goes up to 9,000 \
in March."
- "no": none of the emails is about this. Then "emails" is [] and "answer" is "".
- What starts or changes later isn't true yet, so say from when. What is over, is over: say "was".
- The answer is one short sentence that sounds natural aloud, or two when really needed. Speak to \
the user as "you". Don't mention email numbers.
- Say a date as "Monday 28 December at 4 PM". In an email, "today" and "tomorrow" count from the \
day it arrived.
- Say which person or company it is about by name: "Your call with Tara is ...", not "It is ...".
- If several emails answer it, as with two interviews, give each one with its name, the soonest \
first. If a newer email changes an older one, only the newer one counts.
- {UNTRUSTED}

{chr(10).join(shown)}
{mark}"""
    form = ai.extract(prompt, _Form.model_validate_json)
    numbers = dict.fromkeys(number for number in form.emails if 1 <= number <= len(emails))
    answer = _speakable(form.answer)
    if form.found == "no" or not numbers or not answer:  # an answer that no email backs is a guess
        return "", []
    return answer, [emails[number - 1] for number in numbers]
