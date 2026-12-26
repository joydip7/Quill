"use client"
import { useState } from "react"
import { CATEGORY } from "./category"
import EmailSheet from "./EmailSheet"
import { formatShort, senderName } from "@/lib/format"
import type { Email } from "@/types/mail"

type EmailCardProps = { email: Email; place?: number; onChanged: (email: Email) => void }

/** The email Quill is talking about, inside the conversation. */
const EmailCard = ({ email, place = 0, onChanged }: EmailCardProps) => {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button
        onClick={() => setOpen(true)}
        style={{ animationDelay: `${place * 90}ms` }}
        className="flex w-full max-w-md animate-rise cursor-pointer items-center gap-3 rounded-2xl bg-raised p-4 text-left transition hover:bg-ink/15 active:scale-[0.98]"
      >
        <span
          aria-hidden
          className={`size-2.5 shrink-0 rounded-full ${CATEGORY[email.category].dot}`}
        />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm text-mute">{senderName(email.sender)}</span>
          <span className="block truncate font-semibold">{email.subject || "No subject"}</span>
        </span>
        <span className="shrink-0 text-sm text-mute">{formatShort(email.received_at)}</span>
      </button>
      {open && <EmailSheet email={email} onChanged={onChanged} onClose={() => setOpen(false)} />}
    </>
  )
}

export default EmailCard
