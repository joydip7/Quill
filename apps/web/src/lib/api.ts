import type { Status, User } from "@/types/account"
import type { Clearing, Draft } from "@/types/chat"
import type { Card, Reminder, Stage } from "@/types/jobs"
import type { Category, Email, EmailText, Inbox, Outgoing, Today } from "@/types/mail"

/** An error whose message can be shown to the person using Quill. */
export class ApiError extends Error {}

export function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again."
}

/** Loads the page afresh, so nothing of the previous person stays in memory. */
export function goTo(path: string) {
  window.location.href = path
}

type Method = "GET" | "POST" | "PATCH" | "DELETE"

async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(90_000),
    })
  } catch {
    throw new ApiError("I can't reach Quill's server. Check that it is running, then try again.")
  }
  if (res.ok) return res.json()
  if (res.status === 401) goTo("/?problem=expired")
  const detail = await res.json().then((data) => data.detail, () => null)
  throw new ApiError(
    typeof detail === "string" ? detail : "Quill's server had a problem. Please try again."
  )
}

// Account

export const GOOGLE_SIGN_IN = "/api/auth/google/start"
export const GMAIL_CONNECT = "/api/auth/google/start?gmail=true"

type Done = { revoked: boolean }

export const getStatus = () => request<Status>("GET", "/status")
export const startDemo = (timezone: string) => request<Done>("POST", "/auth/demo", { timezone })
export const signOut = () => request<Done>("POST", "/auth/logout")
export const updateAccount = (changes: { name?: string; timezone?: string }) =>
  request<User>("PATCH", "/me", changes)
export const disconnectGmail = () => request<Done>("POST", "/me/disconnect")
export const deleteAccount = () => request<Done>("DELETE", "/me")

// Conversation

type Reply = {
  response: string
  draft: Draft | null
  clearing: Clearing | null
  email: Email | null
  sources?: Email[]
  bye?: boolean // the user is finished
}

export const sendMessage = (conversationId: string, text: string) =>
  request<Reply>("POST", "/chat", { conversation_id: conversationId, text })

export const decideDraft = (
  conversationId: string,
  draftId: string,
  decision: "send" | "cancel"
) =>
  request<Reply>("POST", "/drafts/decision", {
    conversation_id: conversationId,
    draft_id: draftId,
    decision,
  })

export type DraftFields = Pick<Draft, "to" | "subject" | "body">

export const editDraft = (conversationId: string, draftId: string, fields: DraftFields) =>
  request<Reply>("POST", "/drafts/edit", {
    conversation_id: conversationId,
    draft_id: draftId,
    ...fields,
  })

export const resetConversation = (conversationId: string) =>
  request<{ status: string }>("POST", "/reset", { conversation_id: conversationId })

export const getSpeechToken = () =>
  request<{ token: string }>("POST", "/speech/token").then((data) => data.token)

// Mail

export const getToday = () => request<Today>("GET", "/today")
export const getInbox = (category: Category | null) =>
  request<Inbox>("GET", category ? `/emails?category=${category}` : "/emails")
export const getEmailText = (id: string) =>
  request<EmailText>("GET", `/emails/${encodeURIComponent(id)}/text`)
export type EmailChanges = {
  category?: Category
  done?: boolean
  trusted?: true
  starred?: boolean
  trashed?: boolean
}

export const changeEmail = (id: string, changes: EmailChanges) =>
  request<Email>("PATCH", `/emails/${encodeURIComponent(id)}`, changes)

/** Turns a few words into an email, or into a reply to one. Nothing is sent. */
export const writeEmail = (words: string, answers?: string) =>
  request<{ subject: string; body: string }>("POST", "/emails/write", { request: words, answers })
export const sendEmail = (email: Outgoing) =>
  request<{ status: "sent" | "demo" }>("POST", "/emails/send", email)

// Jobs and reminders

export const getJobs = () => request<Card[]>("GET", "/jobs")
export const moveJob = (id: string, stage: Stage) =>
  request<{ status: string }>("PATCH", `/jobs/${id}`, { stage })
export const removeJob = (id: string) => request<{ status: string }>("DELETE", `/jobs/${id}`)
export const getReminders = () => request<Reminder[]>("GET", "/reminders")
export const dismissReminder = (key: string) =>
  request<{ status: string }>("POST", "/reminders/dismiss", { key })
