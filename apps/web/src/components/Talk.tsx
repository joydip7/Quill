"use client"
import { AnimatePresence, motion } from "framer-motion"
import { ArrowUp, Mic, Pause, Play, RotateCcw, Square } from "lucide-react"
import Link from "next/link"
import { type FormEvent, useEffect, useRef, useState } from "react"
import ClearButton from "./ClearButton"
import ClearDeck from "./ClearDeck"
import { useConversation } from "./ConversationProvider"
import DraftCard from "./DraftCard"
import EmailCard from "./EmailCard"
import Message from "./Message"
import OrbButton, { ACTION, PHASE_TEXT } from "./OrbButton"
import { ConnectFirst } from "./PageState"
import { useSession } from "./SessionProvider"
import Thinking from "./Thinking"
import { PRIMARY, QUIET, SECONDARY, SPRING } from "./ui"
import { useLive } from "@/hooks/useLive"
import { getToday } from "@/lib/api"
import { cn } from "@/lib/utils"
import type { ChatMessage } from "@/types/chat"

const IDEAS = ["What needs me today?", "Read my mail", "When is my interview?", "How are my applications?"]

/** What Quill hears, as it is said. */
const Caption = () => {
  const { phase, heard, error } = useConversation().voice
  return (
    <div className="min-h-7 max-w-md px-4 text-center md:min-h-12">
      <p role="status" className={error ? "text-rose" : "text-mute"}>
        {error ?? PHASE_TEXT[phase]}
      </p>
      {phase === "listening" && heard && (
        <p aria-hidden className="text-xl font-semibold text-balance">
          {heard}
        </p>
      )}
    </div>
  )
}

const Controls = () => {
  const { voice, talk, messages, reset } = useConversation()
  const on = voice.phase !== "off"
  const Icon = { off: Mic, paused: Play, speaking: Mic }[voice.phase as string] ?? Pause
  return (
    <div className="flex flex-wrap justify-center gap-2">
      <button onClick={talk} className={PRIMARY}>
        <Icon size={18} aria-hidden />
        {ACTION[voice.phase]}
      </button>
      {on && (
        <button onClick={() => voice.session.stop()} className={SECONDARY}>
          <Square size={15} aria-hidden />
          Stop
        </button>
      )}
      {messages.length > 0 && (
        <button onClick={reset} className={QUIET}>
          <RotateCcw size={16} aria-hidden />
          Start over
        </button>
      )}
    </div>
  )
}

const TypeBar = () => {
  const { say, busy, clearing } = useConversation()
  const [text, setText] = useState("")

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!text.trim() || busy) return
    say(text.trim())
    setText("")
  }

  return (
    <form
      onSubmit={submit}
      className="flex w-full shrink-0 items-center gap-2 rounded-full bg-raised p-1.5 pl-6 transition focus-within:ring-2 focus-within:ring-glow"
    >
      <input
        value={text}
        onChange={(event) => setText(event.target.value)}
        aria-label="Message Quill"
        placeholder={clearing?.left ? "Or type your answer" : "Or type here"}
        maxLength={4000}
        className="min-w-0 flex-1 bg-transparent py-2 text-base outline-none placeholder:text-mute"
      />
      <button
        type="submit"
        aria-label="Ask"
        disabled={busy || !text.trim()}
        className="grid size-11 shrink-0 cursor-pointer place-items-center rounded-full bg-ink text-ground transition duration-200 hover:bg-glow active:scale-90 disabled:cursor-default disabled:opacity-30"
      >
        <ArrowUp size={20} aria-hidden />
      </button>
    </form>
  )
}

/** The first screen: the orb, a greeting, and what today looks like. */
const Welcome = () => {
  const { user } = useSession()
  const { say, voice } = useConversation()
  const { data } = useLive(getToday)
  return (
    <div className="flex flex-col items-center gap-3 text-center">
      <h1 className="animate-rise text-4xl font-extrabold tracking-tight text-balance md:text-6xl">
        {user.name ? `Hi ${user.name}! How can I help you?` : "Hi! How can I help you?"}
      </h1>
      <Link
        href="/today"
        className="min-h-8 max-w-xl text-lg text-soft text-balance underline-offset-4 hover:text-ink hover:underline"
      >
        {data && <span className="animate-rise block">{data.headline}</span>}
      </Link>
      {(voice.phase !== "off" || voice.error) && <Caption />}
      <div className="flex flex-wrap justify-center gap-2 pt-3">
        <Controls />
        {voice.phase === "off" && <ClearButton className={SECONDARY} />}
      </div>
      {voice.phase === "off" && (
        <ul className="mt-3 flex flex-wrap justify-center gap-2">
          {IDEAS.map((idea, index) => (
            <li key={idea} className="animate-rise" style={{ animationDelay: `${200 + index * 70}ms` }}>
              <button onClick={() => say(idea)} className={cn(SECONDARY, "font-normal")}>
                {idea}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** What an answer came from, or else the email being talked about. */
const emailsOf = ({ email, sources }: Pick<ChatMessage, "email" | "sources">) =>
  sources?.length ? sources : email ? [email] : []

const Messages = () => {
  const { messages, draft, busy, decide, editing, saveDraft, replaceEmail } = useConversation()
  const list = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" })
  }, [messages.length, busy, draft])

  return (
    <div
      ref={list}
      aria-live="polite"
      className="scroll-soft mt-3 flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-1 pb-4 md:mt-0"
    >
      <div className="flex-1" />
      {messages.map(({ id, role, text, email, sources }, index) => {
        const before = messages.slice(0, index).findLast((message) => message.role === "agent")
        const shown = before ? emailsOf(before).map((other) => other.id) : []
        const cards = emailsOf({ email, sources }).filter((other) => !shown.includes(other.id))
        return (
          <div key={id} className="flex flex-col gap-3">
            <Message role={role} text={text} latest={index === messages.length - 1} />
            {cards.map((card, place) => (
              <EmailCard key={card.id} email={card} place={place} onChanged={replaceEmail} />
            ))}
          </div>
        )
      })}
      {busy && <Thinking />}
      {draft && <DraftCard
          key={draft.id}
          draft={draft}
          disabled={busy}
          onDecide={decide}
          onEditing={editing}
          onSave={saveDraft}
        />}
    </div>
  )
}

const TalkScreen = () => {
  const { user, ai } = useSession()
  const { messages, clearing } = useConversation()
  const started = messages.length > 0

  return (
    <div
      className={`mx-auto flex h-full w-full max-w-7xl flex-col overflow-y-auto px-4 pb-4 md:px-8 md:pb-6 ${started ? "md:flex-row md:gap-10" : "items-center"}`}
    >
      <motion.div
        layout
        transition={SPRING}
        className={`flex flex-col items-center justify-center ${started ? "shrink-0 gap-1 md:w-[42%] md:gap-4" : "my-auto w-full"}`}
      >
        <OrbButton
          className={started ? "-my-2 size-28 md:my-0 md:size-[min(26rem,34vw)]" : "-mb-6 size-64 md:-mb-10 md:size-[min(24rem,44vh)]"}
        />
        {started ? (
          <>
            <div className="md:-mt-14">
              <Caption />
            </div>
            <Controls />
          </>
        ) : (
          <Welcome />
        )}
      </motion.div>

      <div className={started ? "flex min-h-0 flex-1 flex-col" : "w-full max-w-2xl pt-4"}>
        <AnimatePresence>
          {started && (
            <motion.div
              initial={{ opacity: 0, y: 40 }}
              animate={{ opacity: 1, y: 0 }}
              transition={SPRING}
              className="flex min-h-0 flex-1 flex-col"
            >
              {clearing ? <ClearDeck clearing={clearing} /> : <Messages />}
            </motion.div>
          )}
        </AnimatePresence>
        <TypeBar />
        <p className="pt-2 text-center text-sm text-mute">
          {user.mailbox === "demo" ? "Demo inbox. No real email is sent." : user.email}
          {!ai && " Basic mode, without AI."}
        </p>
      </div>
    </div>
  )
}

const Talk = () => (useSession().user.mailbox === "none" ? <ConnectFirst /> : <TalkScreen />)

export default Talk
