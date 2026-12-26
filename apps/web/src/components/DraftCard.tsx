"use client"
import { motion } from "framer-motion"
import { Check, Pencil, Send } from "lucide-react"
import { type FormEvent, useEffect, useRef, useState } from "react"
import { PRIMARY, QUIET, SECONDARY, SPRING } from "./ui"
import type { DraftFields } from "@/lib/api"
import { cn } from "@/lib/utils"
import type { Draft } from "@/types/chat"

const FIELD =
  "min-h-11 w-full min-w-0 bg-transparent text-base text-ink outline-none placeholder:text-mute"

type EditorProps = {
  draft: Draft
  disabled: boolean
  onSave: (fields: DraftFields) => void
  onClose: () => void
}

const Editor = ({ draft, disabled, onSave, onClose }: EditorProps) => {
  const [to, setTo] = useState(draft.to)
  const [subject, setSubject] = useState(draft.subject)
  const [body, setBody] = useState(draft.body)
  const form = useRef<HTMLFormElement>(null)
  const text = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const field = text.current!
    field.focus({ preventScroll: true })
    field.setSelectionRange(field.value.length, field.value.length)
    form.current?.scrollIntoView?.({ block: "end", behavior: "smooth" })
  }, [])

  const save = (event: FormEvent) => {
    event.preventDefault()
    onSave({ to: to.trim(), subject: subject.trim(), body: body.trim() })
  }

  return (
    <form ref={form} onSubmit={save} className="scroll-mb-4 p-5">
      <label className="flex items-center gap-3 border-b border-ink/10 text-mute focus-within:border-ink">
        To
        <input
          type="email"
          value={to}
          onChange={(event) => setTo(event.target.value)}
          placeholder="name@example.com"
          className={cn(FIELD, "font-semibold")}
        />
      </label>
      <input
        aria-label="Subject"
        value={subject}
        maxLength={500}
        onChange={(event) => setSubject(event.target.value)}
        placeholder="Subject"
        className={cn(FIELD, "border-b border-ink/10 text-lg font-extrabold focus:border-ink")}
      />
      <textarea
        aria-label="Your email"
        ref={text}
        value={body}
        onChange={(event) => setBody(event.target.value)}
        placeholder="Write your email"
        className={cn(FIELD, "field-sizing-content min-h-32 resize-none py-3 leading-normal")}
      />
      <div className="mt-2 flex gap-2">
        <button type="submit" disabled={disabled || !body.trim()} className={PRIMARY}>
          <Check size={17} aria-hidden />
          Save
        </button>
        <button type="button" onClick={onClose} className={SECONDARY}>
          Cancel
        </button>
      </div>
    </form>
  )
}

type DraftCardProps = {
  draft: Draft
  disabled: boolean
  onDecide: (decision: "send" | "cancel") => void
  onEditing?: (on: boolean) => void
  onSave?: (fields: DraftFields) => Promise<boolean>
}

/** Shows every line, so nothing is approved unseen. Tap the text to change it. */
const DraftCard = ({ draft, disabled, onDecide, onEditing, onSave }: DraftCardProps) => {
  const [editing, setEditing] = useState(false)
  const edit = (on: boolean) => {
    setEditing(on)
    onEditing?.(on)
  }

  return (
    <motion.section
      aria-label="Email draft"
      initial={{ opacity: 0, y: 24, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={SPRING}
      className="paper airmail shrink-0 overflow-hidden rounded-3xl shadow-[0_10px_44px_rgb(51_11_20/0.16)] ring-1 ring-ink/10"
    >
      {editing && onSave ? (
        <Editor
          draft={draft}
          disabled={disabled}
          onClose={() => edit(false)}
          onSave={async (fields) => {
            if (await onSave(fields)) setEditing(false)
          }}
        />
      ) : (
        <div className="p-5">
          <div
            className={onSave && "cursor-text"}
            onClick={() => onSave && !disabled && edit(true)}
          >
            <p className="flex gap-3 border-b border-ink/10 pb-2">
              <span className="text-mute">To</span>
              <span className="min-w-0 truncate font-semibold">{draft.to || "no one yet"}</span>
            </p>
            {draft.body ? (
              <>
                <p className="pt-3 text-lg font-extrabold">{draft.subject}</p>
                <p className="mt-1 whitespace-pre-wrap wrap-anywhere text-soft">{draft.body}</p>
              </>
            ) : (
              <p className="pt-3 text-mute">Say or type what it should say.</p>
            )}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {draft.to && draft.body && (
              <button
                onClick={() => onDecide("send")}
                disabled={disabled}
                className={cn(PRIMARY, "bg-seal text-white hover:bg-ink")}
              >
                <Send size={17} aria-hidden />
                Send
              </button>
            )}
            {onSave && (
              <button onClick={() => edit(true)} disabled={disabled} className={SECONDARY}>
                <Pencil size={16} aria-hidden />
                Edit
              </button>
            )}
            <button
              onClick={() => onDecide("cancel")}
              disabled={disabled}
              className={onSave ? cn(QUIET, "max-md:px-2") : SECONDARY}
            >
              Discard
            </button>
          </div>
        </div>
      )}
    </motion.section>
  )
}

export default DraftCard
