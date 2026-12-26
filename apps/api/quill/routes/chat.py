import logging

import httpx
from fastapi import APIRouter, HTTPException, Request

from quill.agent.state import AgentState
from quill.context import Context
from quill.db.models import User
from quill.mailbox.base import MailboxError
from quill.routes.deps import Ctx, CurrentUser
from quill.schemas import (
    ChatIn,
    ChatOut,
    ClearingOut,
    DecisionIn,
    DraftIn,
    EmailOut,
    ResetIn,
    SpeechTokenOut,
)
from quill.services.conversations import Conversations, DraftChanged
from quill.services.inbox import Inbox

log = logging.getLogger(__name__)
router = APIRouter()
DEEPGRAM_GRANT_URL = "https://api.deepgram.com/v1/auth/grant"


def _conversations(request: Request) -> Conversations:
    return request.app.state.conversations


def _sources(ctx: Context, user: User, ids: list[str]) -> list[EmailOut]:
    found, inbox = [], Inbox(ctx.db, user.id)
    for email_id in ids:
        email = inbox.get(email_id)
        if email and email.category:
            found.append(EmailOut.model_validate(email))
            continue
        try:
            found.append(EmailOut.looked_up(ctx.mailboxes.for_user(user.id).get(email_id)))
        except MailboxError:
            continue  # the answer still stands without it
    return found


def _reply(ctx: Context, user: User, state: AgentState) -> ChatOut:
    email_id = state.get("email_id")
    email = Inbox(ctx.db, user.id).get(email_id) if email_id else None
    clearing = state.get("clearing")
    last = clearing and clearing["last"]
    return ChatOut(
        clearing=clearing
        and ClearingOut(
            left=len(clearing["left"]),
            deleting=bool(state.get("deleting")),
            total=clearing["total"],
            last=last and last["how"],
        ),
        response=state["messages"][-1].text,
        sources=_sources(ctx, user, state.get("sources") or []),
        draft=state.get("draft"),
        bye=state["messages"][-1].additional_kwargs.get("bye", False),
        email=EmailOut.model_validate(email) if email and email.category else None,
    )


@router.post("/chat")
def chat(payload: ChatIn, request: Request, ctx: Ctx, user: CurrentUser) -> ChatOut:
    state = _conversations(request).say(user, payload.conversation_id, payload.text)
    return _reply(ctx, user, state)


@router.post("/drafts/decision")
def decide(payload: DecisionIn, request: Request, ctx: Ctx, user: CurrentUser) -> ChatOut:
    try:
        state = _conversations(request).decide(
            user, payload.conversation_id, payload.draft_id, payload.decision == "send"
        )
    except DraftChanged as error:
        raise HTTPException(409, "That draft has changed or is already handled.") from error
    return _reply(ctx, user, state)


@router.post("/drafts/edit")
def edit(payload: DraftIn, request: Request, ctx: Ctx, user: CurrentUser) -> ChatOut:
    """Saves what was typed into the draft. Nothing is sent."""
    try:
        state = _conversations(request).edit(user, **payload.model_dump())
    except DraftChanged as error:
        raise HTTPException(409, "That draft has changed or is already handled.") from error
    return _reply(ctx, user, state)


@router.post("/reset")
def reset(payload: ResetIn, request: Request, user: CurrentUser) -> dict[str, str]:
    _conversations(request).reset(user, payload.conversation_id)
    return {"status": "reset"}


@router.post("/speech/token")
def speech_token(ctx: Ctx, user: CurrentUser) -> SpeechTokenOut:
    """A 30 second pass for the browser, so the real Deepgram key stays on the server."""
    key = ctx.settings.deepgram_api_key.get_secret_value()
    if not key:
        raise HTTPException(503, "Voice needs a Deepgram key. You can type instead.")
    try:
        reply = httpx.post(
            DEEPGRAM_GRANT_URL, headers={"Authorization": f"Token {key}"}, json={}, timeout=10
        )
        reply.raise_for_status()
        return SpeechTokenOut(token=reply.json()["access_token"])
    except (httpx.HTTPError, KeyError, ValueError) as error:
        log.warning("Deepgram token request failed: %s", type(error).__name__)
        raise HTTPException(502, "Voice is unavailable right now. You can type.") from error
