"""Questions about anything in the mailbox, such as "when is my interview?"."""

import re
from collections import defaultdict
from math import log

from quill.agent.state import AgentState
from quill.ai.answers import answer_from, search_words
from quill.ai.llm import AIUnavailable
from quill.db.base import utcnow
from quill.mailbox.base import Email, EmailGone

MOST_WORDS = 4
MOST_READ = 6  # emails the AI looks at for one question
MOST_SHOWN = 3
NOT_FOUND = "I looked through your mail, but I didn't find that."
_COMMON = set(
    "a about all am an and any anyone anything are as at be been but by can could date did do does"
    " email emails ever find for from get got had has have he her him his how i if in inbox is it"
    " its long mail mails many me message messages much my new of on or our say said says send sent"
    " she should so some tell than that the their them then there these they this time to today"
    " tomorrow was we were what when where which who whom whose why will with would yet you your"
    " next previous first last latest undo delete star important briefing please quill".split()
)


def keywords(question: str) -> list[str]:
    """The words of a question that an email about it could hold."""
    words = re.findall(r"[\w@.+-]+", re.sub(r"['’]\w*", "", question.lower()))
    words = [word.strip(".-+") for word in words]
    return list(dict.fromkeys(word for word in words if len(word) > 1 and word not in _COMMON))


# Questions that are clear without knowing what was said before, or how Quill works.
_QUESTION = re.compile(
    r"(?:when|where|who|what|which|how (?:much|many|long)|did|does|has|have|is there|do i)\b"
)
_UNCLEAR = re.compile(
    r"\b(?:you|your|quill|it|its|that|this|these|those|they|them|their|he|him|his|she|her|there|today"
    r"|one|ones|other|first|second|third|else|urgent|jobs?|meetings?|promotions?|applications?)\b"
)


def is_clear_question(text: str) -> bool:
    said = text.lower().replace("’", "'").strip()
    clear = _QUESTION.match(said) and not _UNCLEAR.search(said.removeprefix("is there"))
    return bool(clear and keywords(text))


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 4 and word.endswith("s") else word


class Asker:
    def __init__(self, tools):
        self._tools = tools

    def _find(self, state: AgentState, words: list[str]) -> tuple[list[Email], bool]:
        """The emails most likely to hold the answer, and whether the first matches the words.

        A rare word says more than a common one."""
        rows = self._tools.inbox.emails(limit=200)
        found: list[tuple[list[str], float]] = []
        for word in words:
            pattern = re.compile(rf"\b{re.escape(_stem(word))}", re.IGNORECASE)
            known = [r.id for r in rows if pattern.search(f"{r.sender} {r.subject} {r.summary}")]
            found.append((known, 1.5))  # it is about this, and doesn't just mention it
            found.append((self._tools.mailbox.search([word]), 1))
        if len(words) > 1:
            found.append((self._tools.mailbox.search(words), 2))
        if not words:
            found.append(([row.id for row in rows[:MOST_READ]], 1))

        scores: dict[str, float] = defaultdict(float)
        for ids, weight in found:
            for place, email_id in enumerate(ids):
                newer = 1 - place / (2 * len(ids))
                scores[email_id] += weight * newer / (1 + log(len(ids)))
        now = utcnow()
        for row in rows:  # adverts use the same words, and what is still to come matters more
            if row.id in scores and row.category == "promotion":
                scores[row.id] /= 4
            elif row.id in scores and row.due_at and row.due_at > now:
                scores[row.id] *= 1.5
        best = sorted(scores, key=scores.get, reverse=True)

        # What was just talked about always gets a place, so "and where is it?" works.
        recent = state.get("email_ids") or []
        if len(recent) > MOST_SHOWN or state.get("email_id") not in recent:
            recent = [state["email_id"]] if state.get("email_id") else []
        best = [*(i for i in best if i not in recent)][: MOST_READ - len(recent)] + recent

        emails = []
        for email_id in best:
            try:
                emails.append(self._tools.mailbox.get(email_id))
            except EmailGone:
                continue
        return emails, bool(emails) and emails[0].id in scores

    def _careful(self, emails: list[Email]) -> str:
        for email in emails:
            saved = self._tools.inbox.get(email.id)
            if saved and saved.warnings:
                return f"Be careful, the email from {email.sender_name} may be a scam. "
        return ""

    def _with_sources(self, said: str, emails: list[Email]) -> tuple[str, dict]:
        """The emails become the ones being talked about, so "reply" and "next" work on them."""
        ids = [email.id for email in emails]
        return self._careful(emails) + said, {
            "email_ids": ids,
            "email_index": 0,
            "email_id": ids[0],
            "sources": ids,
            "private": True,  # it was read from the emails, so it isn't kept
        }

    def _try(self, state: AgentState, question: str, words: list[str]) -> tuple[str, dict] | None:
        emails, matches = self._find(state, words)
        if not emails:
            return None
        user = self._tools.user
        try:
            answer, sources = answer_from(
                self._tools.ai,
                question,
                emails,
                words,
                utcnow(),
                self._tools.zone,
                user.email or "",
            )
        except AIUnavailable:
            if not matches:
                return None
            closest = emails[0]
            said = f"The closest email is from {closest.sender_name}: {closest.subject}."
            return self._with_sources(f"I can't read closely right now. {said}", [closest])
        return self._with_sources(answer, sources[:MOST_SHOWN]) if answer else None

    def ask(self, state: AgentState, question: str, words: list[str]) -> tuple[str, dict]:
        """Without words, those of the question are used, and the AI helps only if they fail."""
        given = [" ".join(str(word).lower().split()) for word in words]
        given = [word for word in dict.fromkeys(given) if word and word not in _COMMON]
        first = (given or keywords(question))[:MOST_WORDS]
        found = self._try(state, question, first)
        if not found and not given:
            try:
                others = search_words(self._tools.ai, question, first)
            except AIUnavailable:
                others = []
            found = self._try(state, question, others) if others else None
        return found or (NOT_FOUND, {})
