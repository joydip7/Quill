"use client"
import { Check, Reply, RotateCcw, ShieldAlert, Star, Trash2, X } from "lucide-react"
import { useEffect, useState } from "react"
import { CATEGORY } from "./category"
import Composer from "./Composer"
import EmailText from "./EmailText"
import SpeakButton from "./SpeakButton"
import { ICON, PRIMARY, SECONDARY } from "./ui"
import { useMail } from "@/hooks/useMail"
import { type EmailChanges, errorText, getEmailText } from "@/lib/api"
import { formatWhen, senderName } from "@/lib/format"
import { cn } from "@/lib/utils"
import { CATEGORIES, type Category, type Email, type EmailText as Full } from "@/types/mail"

type EmailViewProps = {
  email: Email
  onChanged: (email: Email) => Promise<void> | void
  /** Done or in the trash, so there is nothing more to read here. */
  onFinished: (how: "done" | "trashed") => void
  onClose?: () => void
}

/** One open email: what it says, what it means, and what you can do with it. Give it a key. */
const EmailView = ({ email: given, onChanged, onFinished, onClose }: EmailViewProps) => {
  const [own, setOwn] = useState<{ from: Email; email: Email } | null>(null)
  const email = own?.from === given ? own.email : given // the page's newer copy wins
  const [full, setFull] = useState<Full | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [replying, setReplying] = useState(false)
  const change = useMail(() => {})
  const { id } = given

  useEffect(() => {
    let left = false
    getEmailText(id).then(
      (next) => !left && setFull(next),
      (problem) => !left && setError(errorText(problem))
    )
    return () => {
      left = true
    }
  }, [id])

  const run = async (changes: EmailChanges) => {
    setBusy(true)
    setError(null)
    try {
      const next = await change(email, changes)
      setOwn({ from: given, email: next })
      if (changes.starred !== undefined && full) setFull({ ...full, starred: changes.starred })
      await onChanged(next)
      if (changes.trashed) onFinished("trashed")
      else if (changes.done) onFinished("done")
    } catch (problem) {
      setError(errorText(problem))
    } finally {
      setBusy(false)
    }
  }

  const sender = senderName(email.sender)
  const { badge } = CATEGORY[email.category]
  const known = email.known !== false

  return (
    <article className="flex h-full flex-col">
      <header className="flex shrink-0 items-center gap-1 border-b border-ink/10 px-3 py-2 md:px-6">
        {known && (
          <button
            onClick={() => void run({ done: !email.done })}
            disabled={busy}
            className={cn(email.done ? SECONDARY : PRIMARY, "mr-1 px-4")}
          >
            {email.done ? <RotateCcw size={16} aria-hidden /> : <Check size={17} aria-hidden />}
            <span className="max-sm:sr-only">{email.done ? "Not done" : "Done"}</span>
          </button>
        )}
        <button
          onClick={() => void run({ starred: !full?.starred })}
          disabled={busy || !full}
          aria-pressed={!!full?.starred}
          aria-label="Star"
          title="Star"
          className={cn(ICON, "aria-pressed:text-amber")}
        >
          <Star size={19} fill={full?.starred ? "currentColor" : "none"} aria-hidden />
        </button>
        <button
          onClick={() => void run({ trashed: true })}
          disabled={busy}
          aria-label="Move to trash"
          title="Move to trash"
          className={cn(ICON, "hover:text-rose")}
        >
          <Trash2 size={19} aria-hidden />
        </button>
        <label
          className={cn("ml-auto flex min-w-0 items-center gap-2 text-mute", !known && "hidden")}
        >
          <span className="sr-only sm:not-sr-only">Sorted as</span>
          <select
            value={email.category}
            disabled={busy}
            title={email.reason}
            onChange={(event) => void run({ category: event.target.value as Category })}
            className="min-h-11 min-w-0 cursor-pointer rounded-full border-r-12 border-transparent bg-raised pl-4 text-base text-ink"
          >
            {CATEGORIES.map((category) => (
              <option key={category} value={category}>
                {CATEGORY[category].name}
              </option>
            ))}
          </select>
        </label>
        {onClose && (
          <button onClick={onClose} aria-label="Close" className={cn(ICON, !known && "ml-auto")}>
            <X size={21} aria-hidden />
          </button>
        )}
      </header>

      <div className="scroll-soft min-h-0 flex-1 space-y-6 overflow-y-auto px-5 pt-6 pb-10 md:px-10 md:pt-9">
        <h2 className="text-[1.75rem] leading-[1.12] font-extrabold tracking-tight text-balance wrap-anywhere md:text-4xl">
          {email.subject || "No subject"}
        </h2>
        <div className="flex items-center gap-3">
          <span
            aria-hidden
            className={cn(
              "grid size-12 shrink-0 place-items-center rounded-full text-lg font-extrabold",
              badge
            )}
          >
            {sender.charAt(0).toUpperCase()}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate font-semibold">{sender}</p>
            <p className="truncate text-sm text-mute">{full?.address}</p>
          </div>
          <p className="shrink-0 text-sm text-mute">{formatWhen(email.received_at)}</p>
        </div>

        {email.warnings.length > 0 && (
          <div className="space-y-3 rounded-3xl bg-rose/10 p-5 text-rose">
            <p className="flex items-center gap-2 text-lg font-extrabold">
              <ShieldAlert size={21} aria-hidden />
              This looks like a job scam
            </p>
            <ul className="list-disc space-y-1 pl-5">
              {email.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
            <button
              onClick={() => void run({ trusted: true })}
              disabled={busy}
              className={SECONDARY}
            >
              It&apos;s not a scam
            </button>
          </div>
        )}

        {email.summary && (
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-3xl bg-raised px-5 py-4">
            <div className="min-w-0 flex-1 basis-64">
              <p className="text-sm text-mute">In short</p>
              <p className="font-semibold">{email.summary}</p>
              {email.due_at && (
                <p className="pt-0.5 font-semibold text-amber">{formatWhen(email.due_at)}</p>
              )}
            </div>
            <SpeakButton text={full?.text || email.summary} />
          </div>
        )}

        {!full && !error && <p className="animate-blink text-mute">Opening...</p>}
        {full && (
          <EmailText
            text={full.text || "This email has no text."}
            links={email.warnings.length === 0}
          />
        )}
        {error && (
          <p role="alert" className="text-rose">
            {error}
          </p>
        )}

        {full &&
          (replying ? (
            <Composer
              answers={{ id, address: full.address, subject: email.subject }}
              onClose={() => setReplying(false)}
              onSent={() => void onChanged({ ...email, needs_reply: false })}
            />
          ) : (
            <button
              onClick={() => setReplying(true)}
              className={cn(SECONDARY, "ring-1 ring-ink/15")}
            >
              <Reply size={18} aria-hidden />
              Reply
            </button>
          ))}
      </div>
    </article>
  )
}

export default EmailView
