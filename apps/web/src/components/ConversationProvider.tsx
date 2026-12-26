"use client"
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react"
import { useSession } from "./SessionProvider"
import { useVoiceAgent } from "@/hooks/useVoiceAgent"
import { decideDraft, type DraftFields, editDraft, errorText, resetConversation, sendMessage } from "@/lib/api"
import type { VoiceSession, VoiceState } from "@/lib/voiceSession"
import type { ChatMessage, Clearing, Draft } from "@/types/chat"
import type { Email } from "@/types/mail"

const GREETING = "Hi, I am Quill. How can I help you?"

type Conversation = {
  messages: ChatMessage[]
  draft: Draft | null
  clearing: Clearing | null
  busy: boolean
  voice: VoiceState & { session: VoiceSession }
  talk: () => void
  say: (text: string) => void
  clearInbox: () => void
  decide: (decision: "send" | "cancel") => void
  /** While a draft is changed by hand, Quill doesn't listen. */
  editing: (on: boolean) => void
  saveDraft: (fields: DraftFields) => Promise<boolean>
  replaceEmail: (email: Email) => void
  reset: () => void
}

export const ConversationContext = createContext<Conversation | null>(null)

export function useConversation(): Conversation {
  const conversation = useContext(ConversationContext)
  if (!conversation) throw new Error("useConversation needs a ConversationProvider")
  return conversation
}

/** One conversation for the whole app, so it keeps going when you change page. */
export function ConversationProvider({ children }: { children: ReactNode }) {
  const session = useSession()
  const [conversationId, setConversationId] = useState(() => crypto.randomUUID())
  const current = useRef(conversationId) // an answer to an old conversation is dropped
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState<Draft | null>(null)
  const [clearing, setClearing] = useState<Clearing | null>(null)
  const [busy, setBusy] = useState(false)
  const leave = useRef(() => {})
  const failed = useRef(false)
  const wasTalking = useRef(false)

  const addMessage = useCallback((message: Omit<ChatMessage, "id">) => {
    setMessages((prev) => [...prev, { id: crypto.randomUUID(), ...message }])
  }, [])

  /** Every request goes through here, so a failure is always shown and spoken, never lost. */
  const ask = useCallback(
    async (request: () => ReturnType<typeof sendMessage>) => {
      setBusy(true)
      const reply = await request().catch((error) => ({
        response: errorText(error),
        draft: undefined, // unknown, so what is on screen stays
        clearing: undefined,
        email: null,
        sources: [],
        bye: false,
        failed: true,
      }))
      if (current.current !== conversationId) return ""
      if (reply.draft !== undefined) setDraft(reply.draft)
      if (reply.clearing !== undefined) setClearing(reply.clearing)
      addMessage({ role: "agent", text: reply.response, email: reply.email, sources: reply.sources })
      setBusy(false)
      if (reply.bye) leave.current()
      failed.current = "failed" in reply
      return reply.response
    },
    [addMessage, conversationId]
  )

  const respond = useCallback(
    (text: string) => {
      addMessage({ role: "user", text })
      return ask(() => sendMessage(conversationId, text))
    },
    [addMessage, ask, conversationId]
  )

  const voice = useVoiceAgent(respond, session.voice, !!draft)

  const speaker = voice.session
  useEffect(() => {
    leave.current = () => speaker.leave()
  }, [speaker])

  const value: Conversation = {
      messages,
      draft,
      clearing,
      busy,
      voice,
      /** The one button of the orb: start, cut in, or pause. */
      talk: () => {
        if (voice.phase === "off") void speaker.start(messages.length ? undefined : GREETING)
        else if (voice.phase === "paused") void speaker.start()
        else if (voice.phase === "speaking") void speaker.interrupt()
        else speaker.pause()
      },
      say: (text) => void speaker.submit(text),
      /** Hands-free from the first word: Quill speaks, then listens. */
      clearInbox: () => {
        const off = voice.phase === "off" || voice.phase === "paused"
        void (off ? speaker.startWith("Clear my inbox") : speaker.submit("Clear my inbox"))
      },
      decide: (decision) => {
        if (draft) void ask(() => decideDraft(conversationId, draft.id, decision))
      },
      editing: (on) => {
        if (on) {
          wasTalking.current = voice.phase !== "off" && voice.phase !== "paused"
          if (wasTalking.current) speaker.pause()
        } else if (wasTalking.current) void speaker.start()
      },
      saveDraft: async (fields) => {
        if (!draft) return false
        const said = await ask(() => editDraft(conversationId, draft.id, fields))
        if (failed.current) return false
        if (wasTalking.current) void speaker.start(said)
        return true
      },
      replaceEmail: (email) =>
        setMessages((prev) =>
          prev.map((message) => ({
            ...message,
            email: message.email?.id === email.id ? email : message.email,
            sources: message.sources?.map((source) => (source.id === email.id ? email : source)),
          }))
        ),
      reset: () => {
        speaker.stop()
        resetConversation(conversationId).catch(() => {}) // a new id starts clean either way
        const next = crypto.randomUUID()
        current.current = next
        setConversationId(next)
        setMessages([])
        setDraft(null)
        setClearing(null)
        setBusy(false)
      },
  }

  return <ConversationContext value={value}>{children}</ConversationContext>
}
