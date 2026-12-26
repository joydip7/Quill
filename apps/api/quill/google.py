"""Signing in with Google, and asking for Gmail access. The two are separate steps."""

import base64
import hashlib
import logging
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from quill.config import Settings
from quill.mailbox.gmail import GMAIL_SCOPE

log = logging.getLogger(__name__)
AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SIGN_IN_SCOPES = "openid email profile"


class GoogleError(Exception):
    pass


@dataclass(frozen=True)
class Grant:
    sub: str
    email: str
    name: str
    refresh_token: str | None
    gmail: bool  # people can untick Gmail on Google's screen


class Google:
    def __init__(self, settings: Settings):
        self._id = settings.google_client_id
        self._secret = settings.google_client_secret
        self._redirect = f"{settings.web_origin}/api/auth/google/callback"

    def authorize_url(self, state: str, verifier: str, gmail: bool, hint: str | None) -> str:
        digest = hashlib.sha256(verifier.encode()).digest()
        query = {
            "client_id": self._id,
            "redirect_uri": self._redirect,
            "response_type": "code",
            "scope": f"{SIGN_IN_SCOPES} {GMAIL_SCOPE}" if gmail else SIGN_IN_SCOPES,
            "state": state,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
            "code_challenge_method": "S256",
        }
        if gmail:  # both are needed to get access that lasts
            query |= {"access_type": "offline", "prompt": "consent"}
        else:
            query["prompt"] = "select_account"
        if hint:
            query["login_hint"] = hint
        return f"{AUTHORIZE_URL}?{urlencode(query)}"

    def exchange(self, code: str, verifier: str) -> Grant:
        try:
            reply = httpx.post(
                TOKEN_URL,
                data={
                    "client_id": self._id,
                    "client_secret": self._secret.get_secret_value(),
                    "code": code,
                    "code_verifier": verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": self._redirect,
                },
                timeout=15,
            )
            reply.raise_for_status()
            tokens = reply.json()
            who = id_token.verify_oauth2_token(tokens["id_token"], Request(), self._id)
        except (httpx.HTTPError, GoogleAuthError, KeyError, ValueError) as error:
            log.warning("Google sign-in failed: %s", type(error).__name__)
            raise GoogleError from error
        return Grant(
            sub=who["sub"],
            email=who.get("email", ""),
            name=who.get("given_name") or who.get("name") or "",
            refresh_token=tokens.get("refresh_token"),
            gmail=GMAIL_SCOPE in tokens.get("scope", "").split(),
        )

    def revoke(self, token: str) -> bool:
        try:
            reply = httpx.post(REVOKE_URL, data={"token": token}, timeout=10)
        except httpx.HTTPError as error:
            log.warning("Google revoke failed: %s", type(error).__name__)
            return False
        return reply.status_code in (200, 400)  # 400 means it was no longer valid
