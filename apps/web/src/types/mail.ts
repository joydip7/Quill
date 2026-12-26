import type { Job } from "./jobs"

export const CATEGORIES = ["urgent", "job", "meeting", "promotion", "general"] as const
export type Category = (typeof CATEGORIES)[number]

export type Email = {
  id: string
  sender: string
  subject: string
  received_at: string
  category: Category
  sorted_by: "rules" | "ai" | "you"
  reason: string
  summary: string
  needs_reply: boolean
  due_at: string | null
  done: boolean
  warnings: string[]
  known?: boolean // false for an older one that was only looked up, and never sorted
}

export type EmailText = {
  text: string
  address: string // who a reply goes to
  starred: boolean
}

export type Outgoing = {
  id: string
  to: string
  subject: string
  body: string
  answers?: string
}

export type Inbox = {
  emails: Email[]
  counts: Record<Category, number>
  waiting: number
}

export type Today = {
  headline: string
  briefing: string
  urgent: Email[]
  reply: Email[]
  warnings: Email[]
  new_jobs: Job[]
  upcoming: { kind: "interview" | "deadline"; at: string; job: Job }[]
  counts: Record<Category, number>
  waiting: number
  starting: boolean
}
