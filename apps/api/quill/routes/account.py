import json
import secrets

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from quill.db.models import MailConnection, User
from quill.google import GoogleError
from quill.routes.deps import SESSION_COOKIE, AccountsDep, Ctx, CurrentUser, MaybeUser
from quill.schemas import AccountIn, DemoIn, DoneOut, StatusOut, UserOut
from quill.services.accounts import DEMO_HOURS, SESSION_DAYS, DemoLimit, WrongAccount

router = APIRouter()
LOGIN_COOKIE = "cyra_login"  # lives only while the person is on Google's page


def _set_cookie(response: Response, ctx: Ctx, name: str, value: str, seconds: int) -> None:
    response.set_cookie(
        name,
        value,
        max_age=seconds,
        httponly=True,
        secure=ctx.settings.secure_cookies,
        samesite="lax",
    )


def _describe(ctx: Ctx, user: User) -> UserOut:
    with ctx.db.begin() as s:
        connection = s.get(MailConnection, user.id)
    if user.is_demo:
        mailbox = "demo"
    elif connection is None:
        mailbox = "none"
    else:
        mailbox = "reconnect" if connection.needs_reconnect else "gmail"
    return UserOut(name=user.name, email=user.email, timezone=user.timezone, mailbox=mailbox)


@router.get("/status")
def status(ctx: Ctx, user: MaybeUser) -> StatusOut:
    return StatusOut(
        google=ctx.settings.google_enabled,
        ai=ctx.ai.enabled,
        voice=bool(ctx.settings.deepgram_api_key.get_secret_value()),
        user=_describe(ctx, user) if user else None,
    )


@router.post("/auth/demo")
def start_demo(payload: DemoIn, response: Response, ctx: Ctx, accounts: AccountsDep) -> DoneOut:
    try:
        token = accounts.start_demo(payload.timezone)
    except DemoLimit as error:
        raise HTTPException(429, "Too many people are trying the demo. Try again soon.") from error
    _set_cookie(response, ctx, SESSION_COOKIE, token, DEMO_HOURS * 3600)
    return DoneOut()


@router.get("/auth/google/start")
def google_start(ctx: Ctx, user: MaybeUser, gmail: bool = False) -> RedirectResponse:
    if not ctx.settings.google_enabled:
        raise HTTPException(503, "Google sign-in isn't set up yet.")
    if gmail and (user is None or user.is_demo):
        raise HTTPException(401, "Please sign in with Google first.")
    login = {
        "state": secrets.token_urlsafe(24),
        "verifier": secrets.token_urlsafe(48),
        "gmail": gmail,
    }
    hint = user.email if user and gmail else None
    url = ctx.google.authorize_url(login["state"], login["verifier"], gmail, hint)
    response = RedirectResponse(url, 303)
    _set_cookie(response, ctx, LOGIN_COOKIE, json.dumps(login), 600)
    return response


@router.get("/auth/google/callback")
def google_callback(
    request: Request,
    ctx: Ctx,
    accounts: AccountsDep,
    user: MaybeUser,
    state: str = "",
    code: str = "",
) -> RedirectResponse:
    def back(path: str) -> RedirectResponse:
        response = RedirectResponse(f"{ctx.settings.web_origin}/{path}", 303)
        response.delete_cookie(LOGIN_COOKIE)
        return response

    try:
        login = json.loads(request.cookies.get(LOGIN_COOKIE, ""))
        expected, verifier, gmail = login["state"], login["verifier"], login["gmail"]
    except (ValueError, KeyError, TypeError):
        return back("?problem=expired")
    if not code or not secrets.compare_digest(state.encode(), str(expected).encode()):
        return back("?problem=cancelled")
    try:
        grant = ctx.google.exchange(code, verifier)
    except GoogleError:
        return back("?problem=google")

    if gmail:
        if user is None:
            return back("?problem=expired")
        if not grant.gmail or not grant.refresh_token:
            return back("account?problem=no-gmail")
        try:
            accounts.connect_gmail(user, grant)
        except WrongAccount:
            return back("account?problem=wrong-account")
        return back("talk")

    token = accounts.sign_in(grant)
    if user and user.is_demo:
        accounts.delete(user.id)
    response = back("talk")
    _set_cookie(response, ctx, SESSION_COOKIE, token, SESSION_DAYS * 24 * 3600)
    return response


@router.post("/auth/logout")
def logout(request: Request, response: Response, accounts: AccountsDep) -> DoneOut:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        accounts.sign_out(token)
    response.delete_cookie(SESSION_COOKIE)
    return DoneOut()


@router.patch("/me")
def update_me(payload: AccountIn, ctx: Ctx, accounts: AccountsDep, user: CurrentUser) -> UserOut:
    return _describe(ctx, accounts.update(user.id, **payload.model_dump(exclude_none=True)))


@router.post("/me/disconnect")
def disconnect(accounts: AccountsDep, user: CurrentUser) -> DoneOut:
    if user.is_demo:
        raise HTTPException(400, "The demo has no Gmail to disconnect.")
    return DoneOut(revoked=accounts.disconnect(user.id))


@router.delete("/me")
def delete_me(response: Response, accounts: AccountsDep, user: CurrentUser) -> DoneOut:
    revoked = accounts.delete(user.id)
    response.delete_cookie(SESSION_COOKIE)
    return DoneOut(revoked=revoked)
