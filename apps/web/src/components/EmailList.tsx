"use client"
import { AnimatePresence, motion } from "framer-motion"
import { Check, Reply, ShieldAlert } from "lucide-react"
import { useState } from "react"
import { CATEGORY } from "./category"
import { useNotice } from "./NoticeProvider"
import { useMail } from "@/hooks/useMail"
import { errorText } from "@/lib/api"
import { formatShort, formatWhen, senderName } from "@/lib/format"
import { cn } from "@/lib/utils"
import type { Email } from "@/types/mail"

type EmailRowProps = {
  email: Email
  open: boolean
  onOpen: () => void
  onDone: () => Promise<void>
}

const EmailRow = ({ email, open, onOpen, onDone }: EmailRowProps) => {
  const [busy, setBusy] = useState(false)
  const done = busy ? !email.done : email.done // shown at once, before the server answers
  const sender = senderName(email.sender)
  const subject = email.subject || "No subject"
  const { name, badge } = CATEGORY[email.category]

  const toggle = async () => {
    setBusy(true)
    await onDone()
    setBusy(false)
  }

  return (
    <motion.li
      exit={{ opacity: 0, height: 0, x: 60 }}
      transition={{ duration: 0.3, ease: [0.2, 0.9, 0.25, 1] }}
      className={cn(
        "group flex items-start rounded-2xl transition-colors hover:bg-panel",
        open && "bg-raised hover:bg-raised"
      )}
    >
      <button
        onClick={onOpen}
        aria-current={open || undefined}
        className={cn(
          "flex min-w-0 flex-1 cursor-pointer items-start gap-3 rounded-2xl py-3.5 pl-3 text-left transition-opacity",
          done && "opacity-55"
        )}
      >
        <span
          aria-hidden
          className={cn(
            "mt-0.5 grid size-10 shrink-0 place-items-center rounded-full font-extrabold transition-transform duration-300 ease-spring group-hover:scale-110",
            badge
          )}
        >
          {sender.charAt(0).toUpperCase()}
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex items-baseline gap-2">
            <span className="truncate text-sm font-semibold text-soft">{sender}</span>
            <span className="ml-auto shrink-0 text-sm text-mute">
              {formatShort(email.received_at)}
            </span>
          </span>
          <span className={cn("block truncate font-extrabold", done && "line-through")}>
            {subject}
          </span>
          {email.summary && (
            <span className="line-clamp-2 text-[0.9375rem] leading-snug text-mute">
              {email.summary}
            </span>
          )}
          <span className="flex flex-wrap items-center gap-x-4 gap-y-1 pt-1.5 text-sm font-semibold empty:hidden">
            {email.warnings.length > 0 && (
              <span className="flex items-center gap-1.5 text-rose">
                <ShieldAlert size={15} aria-hidden />
                Possible job scam
              </span>
            )}
            {email.due_at && <span className="text-amber">{formatWhen(email.due_at)}</span>}
            {email.needs_reply && !done && (
              <span className="flex items-center gap-1.5 text-cyan">
                <Reply size={15} aria-hidden />
                Wants a reply
              </span>
            )}
          </span>
        </span>
        <span className="sr-only">{name}</span>
      </button>
      <button
        onClick={() => void toggle()}
        disabled={busy}
        aria-pressed={done}
        aria-label={`Done: ${subject}`}
        className="group/check mt-2 grid size-11 shrink-0 cursor-pointer place-items-center rounded-full"
      >
        <span
          className={cn(
            "grid size-6.5 place-items-center rounded-full border-2 transition duration-300 ease-spring group-active/check:scale-75",
            done
              ? "scale-110 border-mint bg-mint text-white"
              : "border-ink/25 text-transparent group-hover/check:border-mint group-hover/check:text-mint"
          )}
        >
          <Check size={15} strokeWidth={3} aria-hidden />
        </span>
      </button>
    </motion.li>
  )
}

type EmailListProps = {
  emails: Email[]
  openId?: string
  onOpen: (email: Email) => void
  onChanged: () => Promise<void> | void
}

const EmailList = ({ emails, openId, onOpen, onChanged }: EmailListProps) => {
  const change = useMail(onChanged)
  const notice = useNotice()
  return (
    <ul className="-mx-3">
      <AnimatePresence initial={false}>
        {emails.map((email) => (
          <EmailRow
            key={email.id}
            email={email}
            open={email.id === openId}
            onOpen={() => onOpen(email)}
            onDone={() =>
              change(email, { done: !email.done }).then(
                () => {},
                (problem) => notice(errorText(problem))
              )
            }
          />
        ))}
      </AnimatePresence>
    </ul>
  )
}

export default EmailList
