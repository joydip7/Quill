from fastapi import APIRouter, HTTPException

from quill.routes.deps import Ctx, CurrentUser
from quill.schemas import CardOut, DismissIn, JobIn, ReminderOut
from quill.services.jobs import Jobs
from quill.services.reminders import build_reminders, dismiss

router = APIRouter()
GONE = "That card is no longer there."


@router.get("/jobs")
def jobs(ctx: Ctx, user: CurrentUser) -> list[CardOut]:
    return [CardOut.model_validate(card) for card in Jobs(ctx.db, user.id).cards()]


@router.patch("/jobs/{job_id}")
def move_job(job_id: str, payload: JobIn, ctx: Ctx, user: CurrentUser) -> dict[str, str]:
    if not Jobs(ctx.db, user.id).move(job_id, payload.stage):
        raise HTTPException(404, GONE)
    return {"status": "moved"}


@router.delete("/jobs/{job_id}")
def remove_job(job_id: str, ctx: Ctx, user: CurrentUser) -> dict[str, str]:
    if not Jobs(ctx.db, user.id).remove(job_id):
        raise HTTPException(404, GONE)
    return {"status": "removed"}


@router.get("/reminders")
def reminders(ctx: Ctx, user: CurrentUser) -> list[ReminderOut]:
    return [ReminderOut.model_validate(found) for found in build_reminders(ctx.db, user)]


@router.post("/reminders/dismiss")
def dismiss_reminder(payload: DismissIn, ctx: Ctx, user: CurrentUser) -> dict[str, str]:
    dismiss(ctx.db, user, payload.key)
    return {"status": "dismissed"}
