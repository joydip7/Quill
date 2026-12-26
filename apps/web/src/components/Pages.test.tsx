import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import type { ReactElement } from "react"
import { afterEach, beforeEach, expect, test, vi } from "vitest"
import Account from "./Account"
import InboxPage from "./InboxPage"
import JobsPage from "./JobsPage"
import { NoticeProvider } from "./NoticeProvider"
import { SessionProvider } from "./SessionProvider"
import TodayPage from "./TodayPage"

const router = vi.hoisted(() => ({ replace: vi.fn() }))
vi.mock("next/navigation", () => ({ useRouter: () => router }))

const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone
const user = { name: "Asha", email: "asha@site.example", timezone, mailbox: "gmail" }
const status = { google: true, ai: true, voice: false, user }
const email = {
  id: "e1",
  sender: "Quill HR <hr@quill.example>",
  subject: "You are selected",
  received_at: new Date().toISOString(),
  category: "job",
  sorted_by: "ai",
  reason: "A job offer",
  summary: "They want a fee.",
  needs_reply: false,
  due_at: null,
  done: false,
  warnings: ["It asks you to pay."],
}
const job = {
  id: "j1",
  company: "Lumen",
  role: "Designer",
  stage: "applied",
  deadline_at: null,
  interview_at: null,
  location: "Pune",
  pay: "",
  skills: [],
}
const counts = { urgent: 0, job: 1, meeting: 0, promotion: 0, general: 0 }
const today = {
  headline: "Good morning, Asha.",
  briefing: "Good morning, Asha. All of it.",
  urgent: [],
  reply: [],
  warnings: [email],
  new_jobs: [job],
  upcoming: [],
  counts,
  waiting: 2,
  starting: false,
}

let replies: Record<string, unknown>
const fetchMock = vi.fn()
const sent = (method: string) =>
  fetchMock.mock.calls
    .filter(([, init]) => init.method === method)
    .map(([url, init]) => [url, init.body && JSON.parse(init.body)])

function open(page: ReactElement) {
  render(
    <SessionProvider>
      <NoticeProvider>{page}</NoticeProvider>
    </SessionProvider>
  )
}

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true // jsdom has no dialogs yet
  }
  replies = {
    "GET /api/status": status,
    "GET /api/today": today,
    "GET /api/emails": { emails: [email], counts, waiting: 0 },
    "GET /api/emails?category=meeting": { emails: [], counts, waiting: 0 },
    "GET /api/emails/e1/text": {
      text: "Pay the joining fee.",
      address: "hr@quill.example",
      starred: false,
    },
    "PATCH /api/emails/e1": email,
    "GET /api/jobs": [{ job, events: [] }],
    "PATCH /api/jobs/j1": { status: "moved" },
    "GET /api/reminders": [{ key: "k1", kind: "deadline", text: "Report: today at 6 PM." }],
    "POST /api/reminders/dismiss": { status: "dismissed" },
    "DELETE /api/me": { revoked: false },
  }
  fetchMock.mockReset()
  fetchMock.mockImplementation(async (url: string, init: RequestInit) => {
    const reply = replies[`${init.method} ${url}`]
    return new Response(JSON.stringify(reply ?? { detail: "Missing" }), {
      status: reply ? 200 : 404,
    })
  })
  vi.stubGlobal("fetch", fetchMock)
  router.replace.mockReset()
})
afterEach(cleanup)

test("today shows the briefing, reminders, jobs and what to be careful with", async () => {
  open(<TodayPage />)
  expect(await screen.findByText("Good morning, Asha.")).toBeTruthy()
  expect(await screen.findByText("Report: today at 6 PM.")).toBeTruthy()
  expect(screen.getByText("Designer, Lumen")).toBeTruthy()
  expect(screen.getByText("Be careful")).toBeTruthy()
  expect(screen.getByText(/2 emails wait for a closer look/)).toBeTruthy()
})

test("a reminder can be dismissed", async () => {
  open(<TodayPage />)
  fireEvent.click(await screen.findByLabelText("Dismiss: Report: today at 6 PM."))
  await waitFor(() =>
    expect(sent("POST")).toEqual([["/api/reminders/dismiss", { key: "k1" }]])
  )
})

test("an email opens, explains the warning and can be sorted again", async () => {
  open(<InboxPage />)
  fireEvent.click((await screen.findAllByText("You are selected"))[0])
  expect(await screen.findByText("Pay the joining fee.")).toBeTruthy()
  expect(screen.getByText("It asks you to pay.")).toBeTruthy()
  fireEvent.change(screen.getByLabelText("Sorted as"), { target: { value: "promotion" } })
  await waitFor(() =>
    expect(sent("PATCH")).toEqual([["/api/emails/e1", { category: "promotion" }]])
  )
})

test("done can be undone", async () => {
  open(<InboxPage />)
  fireEvent.click(await screen.findByLabelText("Done: You are selected"))
  fireEvent.click(await screen.findByText("Undo"))
  await waitFor(() =>
    expect(sent("PATCH")).toEqual([
      ["/api/emails/e1", { done: true }],
      ["/api/emails/e1", { done: false }],
    ])
  )
})

test("a reply is written by Cyra, and sent only by pressing Send", async () => {
  replies["POST /api/emails/write"] = { subject: "Re: You are selected", body: "No, thank you." }
  replies["POST /api/emails/send"] = { status: "sent" }
  open(<InboxPage />)
  fireEvent.click((await screen.findAllByText("You are selected"))[0])
  fireEvent.click(await screen.findByText("Reply"))
  fireEvent.click(screen.getByText("Sorry, I can't"))
  expect(await screen.findByDisplayValue("No, thank you.")).toBeTruthy()
  expect(sent("POST").map(([url]) => url)).toEqual(["/api/emails/write"])
  fireEvent.click(screen.getByText("Send"))
  expect(await screen.findByText("Sent to hr@quill.example")).toBeTruthy()
  expect(sent("POST")[1][1]).toMatchObject({
    to: "hr@quill.example",
    subject: "Re: You are selected",
    body: "No, thank you.",
    answers: "e1",
  })
})

test("an email goes to the trash and Undo brings it back", async () => {
  replies["PATCH /api/emails/e1"] = {}
  open(<InboxPage />)
  fireEvent.click((await screen.findAllByText("You are selected"))[0])
  fireEvent.click(await screen.findByLabelText("Move to trash"))
  fireEvent.click(await screen.findByText("Undo"))
  await waitFor(() =>
    expect(sent("PATCH").map(([, body]) => body)).toEqual([{ trashed: true }, { trashed: false }])
  )
})

test("search and the category buttons narrow the inbox", async () => {
  open(<InboxPage />)
  fireEvent.change(await screen.findByLabelText("Search your mail"), { target: { value: "quill" } })
  expect(screen.getByLabelText("Done: You are selected")).toBeTruthy()
  fireEvent.click(screen.getByText("Meetings", { selector: "button span" }))
  expect(await screen.findByText("No email matches that.")).toBeTruthy()
})

test("a card can be moved, and a failure is shown", async () => {
  open(<JobsPage />)
  fireEvent.click(await screen.findByRole("button", { name: "Interview" }))
  await waitFor(() => expect(sent("PATCH")).toEqual([["/api/jobs/j1", { stage: "interview" }]]))
  delete replies["PATCH /api/jobs/j1"]
  fireEvent.click(screen.getByRole("button", { name: "Offer" }))
  expect(await screen.findByText("Missing")).toBeTruthy()
})

test("without Gmail every page says what to do first", async () => {
  replies["GET /api/status"] = { ...status, user: { ...user, mailbox: "none" } }
  open(<TodayPage />)
  expect(await screen.findByText("Connect your Gmail to begin")).toBeTruthy()
  expect(fetchMock.mock.calls.map(([url]) => url)).not.toContain("/api/today")
})

test("consent names who reads the emails before anything is connected", async () => {
  replies["GET /api/status"] = { ...status, user: { ...user, mailbox: "none" } }
  open(<Account />)
  expect(await screen.findByText(/sent to Groq or Cloudflare/)).toBeTruthy()
  const link = screen.getByText("I agree, connect Gmail")
  expect(link.getAttribute("href")).toBe("/api/auth/google/start?gmail=true")
})

test("deleting an account asks first, and says when Google wasn't told", async () => {
  open(<Account />)
  fireEvent.click(await screen.findByText("Delete my account"))
  expect(sent("DELETE")).toEqual([])
  fireEvent.click(screen.getByText("Yes, delete my account"))
  expect(await screen.findByText(/Google couldn't be told/)).toBeTruthy()
})

test("a visitor without a session goes to the front page", async () => {
  replies["GET /api/status"] = { ...status, user: null }
  open(<TodayPage />)
  await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"))
})
