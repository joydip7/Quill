from fastapi import APIRouter, HTTPException

from quill.ai.reader import Category
from quill.ai.writer import reply_subject, write_draft, write_reply
from quill.mailbox.base import EmailGone
from quill.routes.deps import Ctx, CurrentUser
from quill.schemas import (
    EmailIn,
    EmailOut,
    EmailTextOut,
    InboxOut,
    SendIn,
    TodayOut,
    WriteIn,
    WrittenOut,
)
from quill.services.actions import Actions
from quill.services.inbox import Inbox
from quill.services.today import build_today

router = APIRouter()


@router.get("/today")
def today(ctx: Ctx, user: CurrentUser) -> TodayOut:
    return TodayOut.model_validate(build_today(ctx.db, user))


@router.get("/emails")
def emails(ctx: Ctx, user: CurrentUser, category: Category | None = None) -> InboxOut:
    inbox = Inbox(ctx.db, user.id)
    return InboxOut(
        emails=[EmailOut.model_validate(email) for email in inbox.emails(category)],
        counts=inbox.counts(),
        waiting=inbox.waiting(),
    )


@router.get("/emails/{email_id}/text")
def email_text(email_id: str, ctx: Ctx, user: CurrentUser) -> EmailTextOut:
    """The text comes straight from the mailbox, because Quill doesn't keep it."""
    email = ctx.mailboxes.for_user(user.id).get(email_id)
    return EmailTextOut(text=email.body, address=email.answer_to, starred=email.starred)


@router.post("/emails/write")
def write(payload: WriteIn, ctx: Ctx, user: CurrentUser) -> WrittenOut:
    """Writes the words only. Nothing is sent."""
    ai = ctx.ai_for(user.id)
    if payload.answers:
        email = ctx.mailboxes.for_user(user.id).get(payload.answers)
        return WrittenOut(
            subject=reply_subject(email.subject),
            body=write_reply(ai, email, payload.request, user.name),
        )
    subject, body = write_draft(ai, payload.request, user.name)
    return WrittenOut(subject=subject, body=body)


@router.post("/emails/send")
def send(payload: SendIn, ctx: Ctx, user: CurrentUser) -> dict[str, str]:
    """The Send button under an email the person can see in full."""
    mailbox = ctx.mailboxes.for_user(user.id)
    answers = mailbox.get(payload.answers) if payload.answers else None
    Actions(ctx.db, mailbox, user.id).send(
        payload.id, payload.to, payload.subject, payload.body, answers
    )
    if answers:
        Inbox(ctx.db, user.id).answered(answers.id)
    return {"status": "demo" if mailbox.is_demo else "sent"}


@router.patch("/emails/{email_id}")
def change_email(email_id: str, payload: EmailIn, ctx: Ctx, user: CurrentUser) -> EmailOut:
    inbox = Inbox(ctx.db, user.id)
    email = inbox.get(email_id)
    known = email is not None and email.category is not None
    needs_known = (payload.category, payload.trusted, payload.done) != (None, None, None)
    if not known and needs_known:
        raise HTTPException(404, str(EmailGone()))
    if payload.category:
        inbox.teach(email.sender_address, payload.category)
    if payload.trusted:
        inbox.trust(email_id)
    if payload.done is not None:
        inbox.set_done(email_id, payload.done)
    if payload.starred is not None or payload.trashed is not None:
        actions = Actions(ctx.db, ctx.mailboxes.for_user(user.id), user.id)
        try:
            if payload.starred is not None:
                (actions.star if payload.starred else actions.unstar)(email_id)
            if payload.trashed is not None:
                (actions.trash if payload.trashed else actions.untrash)(email_id)
        except EmailGone as error:
            raise HTTPException(404, str(error)) from error
    if not known:
        return EmailOut.looked_up(ctx.mailboxes.for_user(user.id).get(email_id))
    return EmailOut.model_validate(inbox.get(email_id))
