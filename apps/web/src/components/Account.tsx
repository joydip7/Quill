"use client"
import { type FormEvent, useState } from "react"
import { useSession } from "./SessionProvider"
import { DANGER, PRIMARY, SECONDARY } from "./ui"

import {
  deleteAccount,
  disconnectGmail,
  errorText,
  GMAIL_CONNECT,
  GOOGLE_SIGN_IN,
  goTo,
  signOut,
  updateAccount,
} from "@/lib/api"

const PART = "space-y-4 py-8"
const NOT_REVOKED =
  "Done here, but Google couldn't be told. Remove Quill at myaccount.google.com/connections."

const GmailConsent = ({ again }: { again: boolean }) => (
  <div className="space-y-4">
    <h2 className="text-xl font-extrabold">{again ? "Connect your Gmail again" : "Connect your Gmail"}</h2>
    <ul className="list-disc space-y-2 pl-5 text-soft marker:text-glow">
      <li>Quill reads your inbox to sort it, find deadlines and track jobs.</li>
      <li>
        The text of your emails is sent to Groq or Cloudflare, the AI services that read them for
        Quill.
      </li>
      <li>
        Quill saves the sender, the subject, a one-line summary and your chats. It never saves the
        full email.
      </li>
      <li>Nothing is sent or deleted unless you say yes.</li>
      <li>You can disconnect or delete everything here at any time.</li>
    </ul>
    <a href={GMAIL_CONNECT} className={PRIMARY}>
      I agree, connect Gmail
    </a>
  </div>
)

type AskFirstProps = { label: string; question: string; busy: boolean; onYes: () => void }

const AskFirst = ({ label, question, busy, onYes }: AskFirstProps) => {
  const [asking, setAsking] = useState(false)
  if (!asking) {
    return (
      <button onClick={() => setAsking(true)} className={DANGER}>
        {label}
      </button>
    )
  }
  return (
    <div className="space-y-3">
      <p>{question}</p>
      <div className="flex gap-3">
        <button onClick={onYes} disabled={busy} className={DANGER}>
          Yes, {label.toLowerCase()}
        </button>
        <button onClick={() => setAsking(false)} disabled={busy} className={SECONDARY}>
          Keep it
        </button>
      </div>
    </div>
  )
}

const Account = ({ problem }: { problem?: string }) => {
  const { user, google, refresh } = useSession()
  const [name, setName] = useState(user.name)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState(problem)
  const demo = user.mailbox === "demo"

  const run = async (action: () => Promise<string | undefined>) => {
    setBusy(true)
    try {
      setNote(await action())
    } catch (error) {
      setNote(errorText(error))
    } finally {
      setBusy(false)
    }
  }

  const saveName = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      await updateAccount({ name })
      await refresh()
      return "Saved."
    })
  }

  const leave = (action: () => Promise<{ revoked: boolean }>) =>
    run(async () => {
      const { revoked } = await action()
      if (revoked) goTo("/")
      return revoked ? undefined : NOT_REVOKED
    })

  return (
    <div className="max-w-2xl">
      <h1 className="text-4xl font-extrabold tracking-tight md:text-5xl">Account</h1>
      {note && (
        <p role="status" className="mt-6 animate-rise rounded-2xl bg-amber/15 px-5 py-3 text-amber">
          {note}
        </p>
      )}

      <section className={PART}>
        {demo ? (
          <div className="space-y-4">
            <h2 className="text-xl font-extrabold">You are trying the demo</h2>
            <p className="text-soft">
              The emails are made up and nothing is really sent. The demo is deleted after a day.
            </p>
            {google ? (
              <a href={GOOGLE_SIGN_IN} className={PRIMARY}>
                Sign in with Google
              </a>
            ) : (
              <p className="text-mute">Google sign-in isn&apos;t set up on this server yet.</p>
            )}
          </div>
        ) : user.mailbox === "gmail" ? (
          <div className="space-y-4">
            <h2 className="text-xl font-extrabold">Gmail is connected</h2>
            <p className="text-soft">{user.email}</p>
            <AskFirst
              label="Disconnect Gmail"
              question="Quill will lose access and forget what it saved from your mail, including your job cards."
              busy={busy}
              onYes={() =>
                void run(async () => {
                  const { revoked } = await disconnectGmail()
                  await refresh()
                  return revoked ? "Gmail is disconnected." : NOT_REVOKED
                })
              }
            />
          </div>
        ) : (
          <GmailConsent again={user.mailbox === "reconnect"} />
        )}
      </section>

      <form onSubmit={saveName} className={`${PART} border-t border-ink/10`}>
        <label htmlFor="name" className="block text-xl font-extrabold">
          Your name
        </label>
        <p className="text-soft">Quill uses it to greet you and to sign your emails.</p>
        <div className="flex gap-3">
          <input
            id="name"
            value={name}
            maxLength={100}
            autoComplete="given-name"
            onChange={(event) => setName(event.target.value)}
            className="min-h-11 min-w-0 flex-1 rounded-full bg-raised px-5"
          />
          <button type="submit" disabled={busy || name === user.name} className={PRIMARY}>
            Save
          </button>
        </div>
      </form>

      <section className={`${PART} border-t border-ink/10`}>
        <button onClick={() => void leave(signOut)} disabled={busy} className={SECONDARY}>
          {demo ? "Leave the demo" : "Sign out"}
        </button>
        {!demo && (
          <AskFirst
            label="Delete my account"
            question="This removes your account and everything Quill saved, for good. Your Gmail itself is not touched."
            busy={busy}
            onYes={() => void leave(deleteAccount)}
          />
        )}
      </section>
    </div>
  )
}

export default Account
