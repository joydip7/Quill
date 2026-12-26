import secrets
from datetime import timedelta

from sqlalchemy import delete, func, select

from quill.context import Context
from quill.crypto import fingerprint
from quill.db.base import utcnow
from quill.db.models import (
    Conversation,
    DismissedReminder,
    Job,
    LoginSession,
    MailConnection,
    SenderRule,
    SortedEmail,
    Usage,
    User,
)
from quill.google import Grant
from quill.mailbox.demo import add_demo_inbox

SESSION_DAYS = 30
DEMO_HOURS = 24
CONVERSATION_DAYS = 30
FROM_MAIL = (MailConnection, Conversation, SortedEmail, SenderRule, Job, DismissedReminder)


class DemoLimit(Exception):
    pass


class WrongAccount(Exception):
    pass


class Accounts:
    def __init__(self, ctx: Context):
        self._ctx = ctx
        self._db = ctx.db

    # Sessions

    def _start_session(self, session, user: User) -> str:
        token = secrets.token_urlsafe(32)
        life = timedelta(hours=DEMO_HOURS) if user.is_demo else timedelta(days=SESSION_DAYS)
        session.add(
            LoginSession(token_hash=fingerprint(token), user_id=user.id, expires_at=utcnow() + life)
        )
        return token

    def user_for(self, token: str | None) -> User | None:
        if not token:
            return None
        with self._db.begin() as s:
            return s.scalar(
                select(User)
                .join(LoginSession, LoginSession.user_id == User.id)
                .where(
                    LoginSession.token_hash == fingerprint(token),
                    LoginSession.expires_at > utcnow(),
                )
            )

    def sign_out(self, token: str) -> None:
        user = self.user_for(token)
        with self._db.begin() as s:
            s.execute(delete(LoginSession).where(LoginSession.token_hash == fingerprint(token)))
        if user and user.is_demo:
            self.delete(user.id)

    # Signing in

    def start_demo(self, timezone: str) -> str:
        with self._db.begin() as s:
            recent = User.is_demo, User.created_at > utcnow() - timedelta(hours=1)
            made = s.scalar(select(func.count()).select_from(User).where(*recent))
            if made >= self._ctx.settings.demos_per_hour:
                raise DemoLimit
            user = User(is_demo=True, timezone=timezone)
            s.add(user)
            s.flush()
            s.add(MailConnection(user_id=user.id))
            add_demo_inbox(s, user.id)
            return self._start_session(s, user)

    def sign_in(self, grant: Grant) -> str:
        with self._db.begin() as s:
            user = s.scalar(select(User).where(User.google_sub == grant.sub))
            if user is None:
                user = User(google_sub=grant.sub, name=grant.name[:100])
                s.add(user)
            user.email = grant.email
            s.flush()
            return self._start_session(s, user)

    # Gmail

    def connect_gmail(self, user: User, grant: Grant) -> None:
        if user.google_sub != grant.sub:
            raise WrongAccount
        self._ctx.mailboxes.forget(user.id)
        with self._db.begin() as s:
            connection = s.get(MailConnection, user.id) or MailConnection(user_id=user.id)
            connection.refresh_token = self._ctx.tokens.seal(grant.refresh_token)
            connection.connected_at = utcnow()
            connection.needs_reconnect = False
            connection.next_sync_at = utcnow()
            s.add(connection)

    def _revoke(self, user_id: str) -> bool:
        with self._db.begin() as s:
            connection = s.get(MailConnection, user_id)
        sealed = connection.refresh_token if connection else None
        token = self._ctx.tokens.open(sealed) if sealed else None
        return self._ctx.google.revoke(token) if token else not sealed

    def disconnect(self, user_id: str) -> bool:
        """Forgets the mailbox and everything read from it. False if Google wasn't told."""
        revoked = self._revoke(user_id)
        self._ctx.mailboxes.forget(user_id)
        with self._db.begin() as s:
            for table in FROM_MAIL:
                s.execute(delete(table).where(table.user_id == user_id))
        return revoked

    def delete(self, user_id: str) -> bool:
        """Removes the person and all their data. False if Google wasn't told."""
        revoked = self._revoke(user_id)
        self._ctx.mailboxes.forget(user_id)
        with self._db.begin() as s:
            s.execute(delete(Usage).where(Usage.user_id == user_id))
            s.execute(delete(User).where(User.id == user_id))
        return revoked

    def update(self, user_id: str, **changes) -> User:
        with self._db.begin() as s:
            user = s.get_one(User, user_id)
            for name, value in changes.items():
                setattr(user, name, value)
            return user

    def clean_up(self) -> None:
        now = utcnow()
        old_demo = User.is_demo, User.created_at < now - timedelta(hours=DEMO_HOURS)
        with self._db.begin() as s:
            demo_ids = select(User.id).where(*old_demo)
            s.execute(delete(Usage).where(Usage.user_id.in_(demo_ids)))
            s.execute(delete(User).where(*old_demo))
            s.execute(delete(LoginSession).where(LoginSession.expires_at < now))
            old = Conversation.updated_at < now - timedelta(days=CONVERSATION_DAYS)
            s.execute(delete(Conversation).where(old))
            seen = DismissedReminder.at < now - timedelta(days=60)
            s.execute(delete(DismissedReminder).where(seen))
