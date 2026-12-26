from typing import Annotated

from fastapi import Depends, HTTPException, Request

from quill.context import Context
from quill.db.models import User
from quill.services.accounts import Accounts

SESSION_COOKIE = "cyra_session"  # the first name, kept so that nobody is signed out


def get_context(request: Request) -> Context:
    return request.app.state.context


Ctx = Annotated[Context, Depends(get_context)]


def get_accounts(ctx: Ctx) -> Accounts:
    return Accounts(ctx)


AccountsDep = Annotated[Accounts, Depends(get_accounts)]


def maybe_user(request: Request, accounts: AccountsDep) -> User | None:
    return accounts.user_for(request.cookies.get(SESSION_COOKIE))


MaybeUser = Annotated[User | None, Depends(maybe_user)]


def signed_in(user: MaybeUser) -> User:
    """Who is asking comes only from the session, never from the request itself."""
    if user is None:
        raise HTTPException(401, "Please sign in again.")
    return user


CurrentUser = Annotated[User, Depends(signed_in)]
