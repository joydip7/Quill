import threading
from datetime import timedelta

import pytest
from conftest import ORIGIN, Browser, FakeAI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from quill.db.base import Base, utcnow
from quill.db.models import Conversation, LoginSession, MailConnection, User
from quill.services.accounts import Accounts
from quill.services.usage import AIBudget


@pytest.fixture
def app(make_app):
    return make_app()


def rows(app, table):
    with app.state.context.db.begin() as s:
        return list(s.scalars(select(table)))


def person(app, name, gmail=False):
    browser = Browser(app)
    assert browser.google(name) == f"{ORIGIN}/talk"
    if gmail:
        assert browser.google(name, gmail=True) == f"{ORIGIN}/talk"
    return browser


# Signing in


def test_signing_in_twice_is_the_same_person(app):
    first, second = person(app, "asha"), person(app, "asha")
    assert first.user()["email"] == second.user()["email"] == "asha@gmail.example"
    assert len(rows(app, User)) == 1


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/chat"),
        ("POST", "/drafts/decision"),
        ("POST", "/reset"),
        ("POST", "/speech/token"),
        ("PATCH", "/me"),
        ("POST", "/me/disconnect"),
        ("DELETE", "/me"),
    ],
)
def test_everything_private_needs_a_session(app, method, path):
    body = {"conversation_id": "test-conversation", "text": "hi", "draft_id": "x"}
    body["decision"] = "send"
    assert Browser(app).http.request(method, path, json=body).status_code == 401


def test_a_sign_in_started_elsewhere_is_refused(app):
    """Otherwise a link could sign someone in to an attacker's account."""
    browser = Browser(app)
    link = "/auth/google/callback?state=guess&code=mallory"
    reply = browser.http.get(link, follow_redirects=False)
    assert "problem=expired" in reply.headers["location"]
    browser.http.get("/auth/google/start", follow_redirects=False)
    reply = browser.http.get(link, follow_redirects=False)
    assert "problem=cancelled" in reply.headers["location"]
    assert browser.user() is None


def test_a_failed_exchange_is_reported(app):
    assert Browser(app).google("broken").endswith("?problem=google")


def test_signing_out_ends_the_session_on_the_server(app):
    browser = person(app, "asha")
    token = browser.http.cookies["cyra_session"]
    browser.http.post("/auth/logout")
    browser.http.cookies.set("cyra_session", token)
    assert browser.user() is None


def test_a_session_expires(app):
    browser = person(app, "asha")
    with app.state.context.db.begin() as s:
        s.scalar(select(LoginSession)).expires_at = utcnow() - timedelta(seconds=1)
    assert browser.user() is None


def test_the_database_never_holds_a_usable_session(app):
    token = person(app, "asha").http.cookies["cyra_session"]
    assert rows(app, LoginSession)[0].token_hash != token


def test_another_website_cannot_make_changes(app):
    browser = person(app, "asha")
    for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}):
        assert browser.http.request("DELETE", "/me", headers=headers).status_code == 403
    no_origin = TestClient(app, base_url="http://localhost", cookies=browser.http.cookies)
    assert no_origin.delete("/me").status_code == 403
    assert browser.user()


def test_other_hosts_are_refused(app):
    reply = Browser(app).http.get("/status", headers={"Host": "evil.example"})
    assert reply.status_code == 400


def test_cookies_are_locked_down_online(make_app):
    app = make_app(web_origin="https://quill.example")
    browser = Browser(app)
    browser.http.headers["Origin"] = "https://quill.example"
    cookie = browser.http.post("/auth/demo", json={}).headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie


# Gmail


def test_gmail_access_is_stored_encrypted(app):
    browser = person(app, "asha", gmail=True)
    assert browser.user()["mailbox"] == "gmail"
    sealed = rows(app, MailConnection)[0].refresh_token
    assert "refresh-asha" not in sealed
    assert app.state.context.tokens.open(sealed) == "refresh-asha"


def test_unticking_gmail_is_explained(app):
    app.state.context.google.gmail = False
    browser = person(app, "asha")
    assert browser.google("asha", gmail=True).endswith("?problem=no-gmail")
    assert browser.user()["mailbox"] == "none"


def test_the_gmail_must_belong_to_the_same_person(app):
    browser = person(app, "asha")
    assert browser.google("ravi", gmail=True).endswith("?problem=wrong-account")
    assert rows(app, MailConnection) == []


def test_without_gmail_the_chat_says_what_to_do(app):
    body = {"conversation_id": "test-conversation", "text": "read my mail"}
    reply = person(app, "asha").http.post("/chat", json=body)
    assert reply.status_code == 409
    assert "Connect your Gmail" in reply.json()["detail"]


def test_a_changed_key_asks_to_connect_again(app):
    browser = person(app, "asha", gmail=True)
    with app.state.context.db.begin() as s:
        s.scalar(select(MailConnection)).refresh_token = "sealed with a lost key"
    body = {"conversation_id": "test-conversation", "text": "read my mail"}
    assert "Connect it again" in browser.http.post("/chat", json=body).json()["detail"]


# One person never reaches another


def test_two_people_see_only_their_own_mail(app):
    asha, ravi = Browser(app), Browser(app)
    for browser in (asha, ravi):
        browser.http.post("/auth/demo", json={})
    asha.say("read my mail")
    asha.say("delete it")
    asha.say("yes")
    assert "Meera" not in asha.say("read my mail")["response"]
    assert "Meera" in ravi.say("read my mail")["response"]


def test_a_known_draft_id_is_useless_to_someone_else(app, inbox):
    asha, ravi = Browser(app), Browser(app)
    for browser in (asha, ravi):
        browser.http.post("/auth/demo", json={})
    asha.say("write an email about the job")
    draft = asha.say("tara@studiofold.example")["draft"]
    assert ravi.decide(draft["id"]).status_code == 409
    ravi.http.post("/reset", json={"conversation_id": "test-conversation"})
    assert inbox.sent == []
    assert asha.decide(draft["id"]).status_code == 200


# Leaving


def test_deleting_an_account_removes_every_trace(app):
    asha, ravi = person(app, "asha", gmail=True), person(app, "ravi", gmail=True)
    ids = {user.name: user.id for user in rows(app, User)}
    context = app.state.context
    for user_id in ids.values():
        context.budget.allow(user_id)
        with context.db.begin() as s:
            s.add(Conversation(user_id=user_id, id="test-conversation", state={}))

    assert asha.http.request("DELETE", "/me").json() == {"revoked": True}
    assert context.google.revoked == ["refresh-asha"]
    assert asha.user() is None and ravi.user()["mailbox"] == "gmail"
    with context.db.begin() as s:
        for table in Base.metadata.sorted_tables:
            column = table.c.id if table.name == "users" else table.c.user_id
            found = s.execute(select(table).where(column == ids["Asha"])).all()
            assert not found, table.name


def test_every_table_about_a_person_goes_with_them():
    for table in Base.metadata.sorted_tables:
        if table.name in ("users", "usage"):  # usage has no link, and is removed by hand
            continue
        links = [key for key in table.c.user_id.foreign_keys if key.ondelete == "CASCADE"]
        assert links, table.name


def test_disconnecting_keeps_the_account(app):
    browser = person(app, "asha", gmail=True)
    browser.http.post("/me/disconnect")
    assert browser.user()["mailbox"] == "none"
    assert app.state.context.google.revoked == ["refresh-asha"]


def test_signing_in_or_out_removes_the_demo(app):
    browser = Browser(app)
    browser.http.post("/auth/demo", json={})
    browser.google("asha")
    assert [user.name for user in rows(app, User)] == ["Asha"]
    other = Browser(app)
    other.http.post("/auth/demo", json={})
    other.http.post("/auth/logout")
    assert len(rows(app, User)) == 1


def test_old_demos_are_cleaned_up_and_real_people_are_not(app):
    person(app, "asha")
    Browser(app).http.post("/auth/demo", json={})
    with app.state.context.db.begin() as s:
        for user in s.scalars(select(User)):
            user.created_at = utcnow() - timedelta(days=2)
    Accounts(app.state.context).clean_up()
    assert [user.name for user in rows(app, User)] == ["Asha"]


# Limits


def test_demos_are_limited(make_app):
    app = make_app(demos_per_hour=1)
    assert Browser(app).http.post("/auth/demo", json={}).status_code == 200
    assert Browser(app).http.post("/auth/demo", json={}).status_code == 429


def test_ai_limits_hold_when_requests_arrive_together(make_app):
    app = make_app(FakeAI(), ai_calls_per_user_per_day=5, ai_calls_per_day=8)
    context = app.state.context
    budget = AIBudget(context.db, context.settings)
    allowed = []

    def ask(who):
        allowed.append((who, budget.allow(who)))

    threads = [threading.Thread(target=ask, args=(who,)) for who in ["a", "b"] * 10]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    counts = [sum(ok for name, ok in allowed if name == who) for who in ("a", "b")]
    assert max(counts) <= 5 and sum(counts) == 8


def test_unknown_timezones_are_refused(app):
    assert person(app, "asha").http.patch("/me", json={"timezone": "Mars"}).status_code == 422


def test_the_migrations_match_the_models(app):
    from alembic import command

    from quill.db.migrate import alembic_config, migrate

    context = app.state.context
    with context.db.engine.begin() as connection:
        Base.metadata.drop_all(connection)
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
    migrate(context.settings.database_url)
    command.check(alembic_config(context.settings.database_url))
    with context.db.engine.begin() as connection:
        connection.execute(text("DROP TABLE alembic_version"))
