"use client"
import { AnimatePresence, motion } from "framer-motion"
import { Check, Clock, SkipForward, Trash2, Undo2, X } from "lucide-react"
import { useState } from "react"
import { CATEGORY } from "./category"
import { useConversation } from "./ConversationProvider"
import DraftCard from "./DraftCard"
import EmailSheet from "./EmailSheet"
import Message from "./Message"
import Thinking from "./Thinking"
import { DANGER, ICON, PRIMARY, QUIET, SECONDARY, SPRING } from "./ui"
import { formatShort, formatWhen, senderName } from "@/lib/format"
import { cn } from "@/lib/utils"
import type { Clearing } from "@/types/chat"
import type { Email } from "@/types/mail"

type Last = Clearing["last"]

/** Each letter leaves in its own way, so you see what happened to it. */
const LEAVE = {
  done: { y: -240, rotate: 4 },
  sent: { x: 340, y: -200, rotate: 14 },
  later: { x: 360, rotate: 3 },
  skip: { x: -360, rotate: -3 },
  trash: { y: 260, rotate: -14, scale: 0.7 },
}
const LETTER = {
  waiting: { opacity: 0, y: 30, scale: 0.94 },
  here: { opacity: 1, y: 0, scale: 1 },
  gone: (last: Last) => ({ opacity: 0, ...LEAVE[last ?? "skip"], transition: { duration: 0.35 } }),
}

/** A drop of wax, pressed once an email is dealt with. */
const Seal = ({ className }: { className: string }) => (
  <motion.span
    initial={{ scale: 2.4, opacity: 0, rotate: -30 }}
    animate={{ scale: 1, opacity: 1, rotate: -8 }}
    transition={{ type: "spring", stiffness: 420, damping: 18 }}
    className={cn("wax grid place-items-center text-white", className)}
  >
    <Check strokeWidth={3.5} className="size-1/2" aria-hidden />
  </motion.span>
)

const Progress = ({ left, total }: Clearing) => (
  <div
    role="img"
    aria-label={`${total - left} of ${total} done`}
    className="flex min-w-0 flex-1 flex-wrap items-center gap-2"
  >
    {Array.from({ length: total }, (_, index) =>
      index < total - left ? (
        <Seal key={`${index} done`} className="size-7" />
      ) : (
        <span key={index} className="size-7 rounded-full border-2 border-dashed border-ink/30" />
      )
    )}
  </div>
)

const Letter = ({ email, last, more }: { email: Email; last: Last; more: boolean }) => {
  const { replaceEmail } = useConversation()
  const [open, setOpen] = useState(false)
  const sender = senderName(email.sender)
  return (
    <div className="relative shrink-0">
      {more && (
        <span aria-hidden className="absolute inset-x-5 -bottom-2 h-12 rounded-3xl bg-white/45" />
      )}
      <AnimatePresence mode="popLayout" initial={false} custom={last}>
        <motion.button
          key={email.id}
          custom={last}
          variants={LETTER}
          initial="waiting"
          animate="here"
          exit="gone"
          transition={SPRING}
          onClick={() => setOpen(true)}
          aria-label={`Open: ${email.subject || "No subject"}`}
          className="paper relative flex w-full cursor-pointer flex-col gap-2.5 rounded-3xl p-4 text-left shadow-[0_14px_44px_rgb(51_11_20/0.35)] md:gap-4 md:p-7"
        >
          <span className="flex w-full items-center gap-3">
            <span
              aria-hidden
              className={cn(
                "grid size-11 shrink-0 place-items-center rounded-full text-lg font-extrabold",
                CATEGORY[email.category].badge
              )}
            >
              {sender.charAt(0).toUpperCase()}
            </span>
            <span className="min-w-0 flex-1 truncate font-semibold">{sender}</span>
            <span className="shrink-0 text-sm text-mute">{formatShort(email.received_at)}</span>
          </span>
          <span className="line-clamp-2 text-xl leading-tight font-extrabold tracking-tight text-balance md:text-3xl">
            {email.subject || "No subject"}
          </span>
          {email.due_at && (
            <span className="font-semibold text-amber">{formatWhen(email.due_at)}</span>
          )}
        </motion.button>
      </AnimatePresence>
      {open && <EmailSheet email={email} onChanged={replaceEmail} onClose={() => setOpen(false)} />}
    </div>
  )
}

const ACTIONS = [
  { said: "Done", Icon: Check },
  { said: "Later", Icon: Clock },
  { said: "Skip", Icon: SkipForward },
  { said: "Delete", Icon: Trash2 },
]

/** One letter at a time. Everything here can be said instead of pressed. */
const ClearDeck = ({ clearing }: { clearing: Clearing }) => {
  const { messages, draft, busy, say, decide, editing, saveDraft } = useConversation()
  const { left, last, deleting } = clearing
  const line = messages.findLast((message) => message.role === "agent")
  const email = messages.findLast((message) => message.email)?.email
  const undo = last && last !== "sent" && !draft && !deleting && (
    <button onClick={() => say("Undo")} disabled={busy} className={cn(QUIET, "shrink-0")}>
      <Undo2 size={17} aria-hidden />
      Undo
    </button>
  )
  const spoken = line && (
    // With a draft on screen, only the question is left to show.
    <Message
      key={line.id}
      role="agent"
      text={draft ? line.text.split("\n\n").at(-1)! : line.text}
      latest
    />
  )

  if (left === 0)
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-6 py-6 text-center">
        <Seal className="size-28 md:size-36" />
        <div aria-live="polite">{spoken}</div>
        {undo}
      </div>
    )

  return (
    <section
      aria-label="Clear my inbox"
      className="flex min-h-0 flex-1 flex-col gap-3 pt-2 pb-4 md:justify-center md:gap-5"
    >
      <div className="flex shrink-0 items-center gap-3">
        <Progress {...clearing} />
        {undo}
        <button
          onClick={() => say("Stop")}
          disabled={busy}
          aria-label="Stop clearing"
          title="Stop clearing"
          className={ICON}
        >
          <X size={20} aria-hidden />
        </button>
      </div>
      <div className="scroll-soft -mx-4 flex min-h-0 flex-col gap-4 overflow-x-hidden overflow-y-auto px-4 pt-1 pb-3 max-md:flex-1 md:gap-6">
        {draft ? (
          <DraftCard
            key={draft.id}
            draft={draft}
            disabled={busy}
            onDecide={decide}
            onEditing={editing}
            onSave={saveDraft}
          />
        ) : (
          email && <Letter email={email} last={last} more={left > 1} />
        )}
        <div aria-live="polite" className="shrink-0">
          {busy ? <Thinking /> : spoken}
        </div>
      </div>
      {!draft && (
        <div className="flex shrink-0 flex-wrap gap-2">
          {deleting ? (
            <>
              <button onClick={() => say("Yes")} disabled={busy} className={DANGER}>
                <Trash2 size={17} aria-hidden />
                Yes, delete
              </button>
              <button onClick={() => say("No")} disabled={busy} className={SECONDARY}>
                Keep it
              </button>
            </>
          ) : (
            ACTIONS.map(({ said, Icon }) => (
              <button
                key={said}
                onClick={() => say(said)}
                disabled={busy}
                className={cn(said === "Done" ? PRIMARY : SECONDARY, "px-4")}
              >
                <Icon size={17} aria-hidden className="max-sm:hidden" />
                {said}
              </button>
            ))
          )}
        </div>
      )}
    </section>
  )
}

export default ClearDeck
