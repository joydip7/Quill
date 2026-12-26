import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from quill.ai.llm import AI
from quill.config import Settings, get_settings
from quill.context import build_context
from quill.db.migrate import migrate
from quill.google import Google
from quill.mailbox.base import MailboxError
from quill.routes import account, chat, inbox, jobs
from quill.services.conversations import Conversations
from quill.worker import Worker


def create_app(
    settings: Settings | None = None, ai: AI | None = None, google: Google | None = None
) -> FastAPI:
    settings = settings or get_settings()
    context = build_context(settings, ai, google)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.database_url.startswith("sqlite"):
            migrate(settings.database_url)  # on a server this is its own step before starting
        worker = Worker(context)
        if settings.run_worker:
            threading.Thread(target=worker.run, daemon=True).start()
        yield
        worker.stop()

    app = FastAPI(title="Quill", lifespan=lifespan)
    app.state.context = context
    app.state.conversations = Conversations(context)

    @app.middleware("http")
    async def same_site_only(request: Request, call_next):
        """Another website can't make changes with someone's session."""
        changes = request.method not in ("GET", "HEAD", "OPTIONS")
        if changes and request.headers.get("origin") != settings.web_origin:
            return JSONResponse({"detail": "This request came from another site."}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    hosts = [host.strip() for host in settings.allowed_hosts.split(",")]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    @app.exception_handler(MailboxError)
    def mailbox_problem(_: Request, error: MailboxError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 409)

    app.include_router(account.router)
    app.include_router(chat.router)
    app.include_router(inbox.router)
    app.include_router(jobs.router)
    return app
