export const STAGES = ["found", "applied", "interview", "offer", "closed"] as const
export type Stage = (typeof STAGES)[number]

export type Job = {
  id: string
  company: string
  role: string
  stage: Stage
  deadline_at: string | null
  interview_at: string | null
  location: string
  pay: string
  skills: string[]
}

export type JobEvent = {
  id: string
  kind: "added" | "moved" | "email"
  stage: Stage
  subject: string
  email_id: string | null
  at: string
}

export type Card = { job: Job; events: JobEvent[] }

export type Reminder = {
  key: string
  kind: "interview" | "deadline" | "due" | "reply"
  text: string
}
