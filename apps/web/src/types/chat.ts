import type { Email } from "./mail"

export type ChatMessage = {
  id: string
  role: "user" | "agent"
  text: string
  email?: Email | null // the one Quill is talking about
  sources?: Email[] // the ones an answer came from
}

/** Going through the inbox, one email at a time. */
export type Clearing = {
  left: number // 0 when it is finished
  total: number
  deleting: boolean // Quill asked whether to delete this one
  last: "done" | "later" | "trash" | "skip" | "sent" | null
}

export type Draft = {
  id: string
  to: string
  subject: string
  body: string
}
