"use client"
import { Send, Sparkle, X } from "lucide-react"
import { type FormEvent, useState } from "react"
import { useNotice } from "./NoticeProvider"
import { ICON, PRIMARY, SECONDARY } from "./ui"
import { errorText, sendEmail, writeEmail } from "@/lib/api"
import { cn } from "@/lib/utils"

const QUICK = ["Yes, that works", "Sorry, I can't", "Thank you"]
const FIELD =
  "min-h-11 w-full min-w-0 bg-transparent text-base outline-none placeholder:text-mute"

const newId = () => crypto.randomUUID().replaceAll("-", "")

type ComposerProps = {
  answers?: { id: string; address: string; subject: string }
  onClose: () => void
  onSent?: () => void
}

/** Writes an email or a reply. Quill can turn a few words into the text; only you can send it. */
const Composer = ({ answers, onClose, onSent }: ComposerProps) => {
  const notice = useNotice()
  const [id, setId] = useState(newId) // the server sends each id once
  const [to, setTo] = useState(answers?.address ?? "")
  const [subject, setSubject] = useState(
    answers ? answers.subject.replace(/^(re:\s*)?/i, "Re: ") : ""
  )
  const [body, setBody] = useState("")
  const [words, setWords] = useState("")
  const [busy, setBusy] = useState<"writing" | "sending" | null>(null)
  const [error, setError] = useState<string | null>(null)

  const write = async (request: string) => {
    if (!request.trim() || busy) return
    setBusy("writing")
    setError(null)
    try {
      const written = await writeEmail(request.trim(), answers?.id)
      setBody(written.body)
      if (!subject) setSubject(written.subject)
      setWords("")
    } catch (problem) {
      setError(errorText(problem))
    } finally {
      setBusy(null)
    }
  }

  const send = async (event: FormEvent) => {
    event.preventDefault()
    setBusy("sending")
    setError(null)
    try {
      const { status } = await sendEmail({ id, to, subject, body, answers: answers?.id })
      notice(status === "demo" ? "Done. The demo never sends real email." : `Sent to ${to}`)
      onSent?.()
      onClose()
    } catch (problem) {
      setError(`${errorText(problem)} Look in your Sent mail before you send it again.`)
      setId(newId())
      setBusy(null)
    }
  }

  return (
    <section
      aria-label={answers ? "Reply" : "New email"}
      className="airmail animate-rise overflow-hidden rounded-3xl bg-ground shadow-[0_10px_44px_rgb(51_11_20/0.16)] ring-1 ring-ink/10"
    >
      <div className="space-y-3 p-5 md:p-6">
        <div className="flex items-center justify-between">
          <h3 className="text-xl font-extrabold tracking-tight">
            {answers ? "Reply" : "New email"}
          </h3>
          <button onClick={onClose} aria-label="Close without sending" className={cn(ICON, "-mr-2")}>
            <X size={19} aria-hidden />
          </button>
        </div>

        <form
          onSubmit={(event) => {
            event.preventDefault()
            void write(words)
          }}
          className="flex items-center gap-2 rounded-full bg-raised py-1 pr-1 pl-5 focus-within:ring-2 focus-within:ring-glow"
        >
          <input
            value={words}
            onChange={(event) => setWords(event.target.value)}
            aria-label="Tell Quill what to say"
            placeholder="Tell Quill what to say"
            maxLength={2000}
            className={FIELD}
          />
          <button type="submit" disabled={!!busy || !words.trim()} className={cn(PRIMARY, "px-4")}>
            <Sparkle size={16} aria-hidden />
            {busy === "writing" ? "Writing" : "Write"}
          </button>
        </form>
        {answers && !body && (
          <div className="flex flex-wrap gap-2">
            {QUICK.map((quick) => (
              <button
                key={quick}
                onClick={() => void write(quick)}
                disabled={!!busy}
                className={cn(SECONDARY, "px-4 font-normal")}
              >
                {quick}
              </button>
            ))}
          </div>
        )}

        <form onSubmit={(event) => void send(event)}>
          <label className="flex items-center gap-3 border-b border-ink/10 text-mute">
            To
            <input
              type="email"
              required
              value={to}
              onChange={(event) => setTo(event.target.value)}
              className={cn(FIELD, "text-ink")}
            />
          </label>
          <label className="flex items-center gap-3 border-b border-ink/10 text-mute">
            Subject
            <input
              value={subject}
              maxLength={500}
              onChange={(event) => setSubject(event.target.value)}
              className={cn(FIELD, "font-semibold text-ink")}
            />
          </label>
          <textarea
            aria-label="Your email"
            required
            value={body}
            onChange={(event) => setBody(event.target.value)}
            placeholder={busy === "writing" ? "Quill is writing..." : "Or write it yourself"}
            className="scroll-soft field-sizing-content max-h-80 min-h-36 w-full resize-none bg-transparent py-4 text-base leading-relaxed outline-none placeholder:text-mute"
          />
          {error && (
            <p role="alert" className="pb-3 text-rose">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={!!busy || !body.trim() || !to.trim()}
            className={cn(PRIMARY, "bg-seal px-6 text-white hover:bg-ink")}
          >
            <Send size={17} aria-hidden />
            {busy === "sending" ? "Sending" : "Send"}
          </button>
        </form>
      </div>
    </section>
  )
}

export default Composer
