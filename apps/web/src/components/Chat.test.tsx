import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, expect, test, vi } from "vitest"
import { ConversationProvider } from "./ConversationProvider"
import Orb from "./Orb"
import { SessionProvider } from "./SessionProvider"
import Talk from "./Talk"

vi.mock("next/navigation", () => {
  const router = { replace: vi.fn(), push: vi.fn() } // one object, as in Next.js
  return { useRouter: () => router }
})

const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone
const user = { name: "Asha", email: null, timezone, mailbox: "demo" }
const status = { google: false, ai: false, voice: false, user }
const draft = { id: "d1", to: "tom@gmail.com", subject: "Hello", body: "Hi Tom" }
const fetchMock = vi.fn()

function serve(replies: Record<string, unknown>) {
  fetchMock.mockImplementation(async (url: string) => {
    const reply = replies[url.replace("/api", "")]
    if (!reply) throw new TypeError("Failed to fetch")
    return new Response(JSON.stringify(reply))
  })
}

async function openChat() {
  render(
    <SessionProvider>
      <ConversationProvider>
        <Talk />
      </ConversationProvider>
    </SessionProvider>
  )
  await screen.findByLabelText("Message Quill")
}

function ask(text: string) {
  fireEvent.change(screen.getByLabelText("Message Quill"), { target: { value: text } })
  fireEvent.click(screen.getByLabelText("Ask"))
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock)
  Element.prototype.scrollTo = vi.fn()
  HTMLDialogElement.prototype.showModal = vi.fn()
})
afterEach(cleanup)

test("typing works without voice", async () => {
  serve({ "/status": status, "/chat": { response: "Your inbox is empty.", draft: null, email: null } })
  await openChat()
  ask("read my mail")
  expect(await screen.findByText("Your inbox is empty.")).toBeTruthy()
  expect(screen.getByText("read my mail")).toBeTruthy()
  expect(screen.queryByLabelText("Email draft")).toBeNull()
})

test("a failed request is shown and typing still works after it", async () => {
  serve({ "/status": status })
  await openChat()
  ask("read my mail")
  expect(await screen.findByText(/can't reach Quill's server/)).toBeTruthy()
  serve({ "/chat": { response: "Back again.", draft: null, email: null } })
  ask("hello")
  expect(await screen.findByText("Back again.")).toBeTruthy()
})

test("Send approves the draft on screen", async () => {
  serve({
    "/status": status,
    "/chat": { response: "Send it?", draft, email: null },
    "/drafts/decision": { response: "Done.", draft: null, email: null },
  })
  await openChat()
  ask("write to Tom")
  fireEvent.click(await screen.findByText("Send"))
  expect(await screen.findByText("Done.")).toBeTruthy()
  const body = JSON.parse(fetchMock.mock.lastCall![1].body)
  expect(body).toMatchObject({ draft_id: "d1", decision: "send" })
  expect(screen.queryByLabelText("Email draft")).toBeNull()
})

const letter = {
  id: "e1",
  sender: "Meera <meera@lumen.example>",
  subject: "Monday at 4?",
  received_at: "2026-12-26T08:00:00Z",
  category: "job",
  sorted_by: "ai",
  reason: "",
  summary: "Meera asks about Monday.",
  needs_reply: true,
  due_at: null,
  done: false,
  warnings: [],
}

test("clearing the inbox shows one letter at a time, and nothing is sent by itself", async () => {
  const clearing = { left: 2, total: 2, deleting: false, last: null }
  const reply = { response: "What should I say?", draft: null, email: letter, clearing }
  serve({ "/status": status, "/chat": reply })
  await openChat()
  fireEvent.click(await screen.findByText("Clear my inbox"))
  expect(await screen.findByLabelText("Open: Monday at 4?")).toBeTruthy()
  expect(screen.getByLabelText("0 of 2 done")).toBeTruthy()

  serve({ "/chat": { ...reply, response: "Yes, Monday.\n\nSend it to Meera?", draft } })
  ask("yes")
  expect(await screen.findByText("Send it to Meera?")).toBeTruthy()
  expect(screen.getByLabelText("Email draft")).toBeTruthy()

  const done = { left: 0, total: 2, deleting: false, last: "sent" }
  serve({
    "/drafts/decision": { response: "That's everything.", draft: null, email: null, clearing: done },
  })
  fireEvent.click(screen.getByText("Send"))
  expect(await screen.findByText("That's everything.")).toBeTruthy()
  expect(screen.queryByText("Undo")).toBeNull() // what is sent stays sent
})

test("deleting while clearing asks first", async () => {
  const clearing = { left: 1, total: 1, deleting: true, last: null }
  serve({
    "/status": status,
    "/chat": { response: "Move it to the trash?", draft: null, email: letter, clearing },
  })
  await openChat()
  ask("clear my inbox")
  fireEvent.click(await screen.findByText("Yes, delete"))
  expect(JSON.parse(fetchMock.mock.lastCall![1].body).text).toBe("Yes")
})

test("an answer shows every email it came from, once", async () => {
  const other = { ...letter, id: "e2", subject: "Interview on Tuesday" }
  const reply = { response: "Two.", draft: null, email: letter, sources: [letter, other] }
  serve({ "/status": status, "/chat": reply })
  await openChat()
  ask("when is my interview?")
  expect(await screen.findByText("Monday at 4?")).toBeTruthy()
  expect(screen.getByText("Interview on Tuesday")).toBeTruthy()

  serve({ "/chat": { ...reply, response: "On video.", sources: [other] } })
  ask("where is the second one?")
  expect(await screen.findByText("On video.")).toBeTruthy()
  expect(screen.getAllByText("Interview on Tuesday")).toHaveLength(1)
})

test("an old email that was never sorted opens without Done", async () => {
  const old = { ...letter, known: false }
  const text = { text: "The rent is 9,000.", address: "m@home.example", starred: false }
  serve({
    "/status": status,
    "/chat": { response: "9,000.", draft: null, email: null, sources: [old] },
    "/emails/e1/text": text,
  })
  await openChat()
  ask("how much is my rent?")
  fireEvent.click(await screen.findByText("Monday at 4?"))
  expect(await screen.findByText("The rent is 9,000.")).toBeTruthy()
  expect(screen.getByLabelText("Move to trash")).toBeTruthy()
  expect(screen.queryByText("Done")).toBeNull()
})

test("a draft can be changed by hand", async () => {
  const changed = { ...draft, id: "d2", body: "Hi Anu Deb" }
  serve({
    "/status": status,
    "/chat": { response: "Send it?", draft, email: null },
    "/drafts/edit": { response: "Saved.", draft: changed, email: null },
  })
  await openChat()
  ask("write to Tom")
  fireEvent.click(await screen.findByText("Edit"))
  expect(screen.queryByText("Send")).toBeNull() // not while it is being changed
  fireEvent.change(screen.getByLabelText("Your email"), { target: { value: "Hi Anu Deb" } })
  fireEvent.click(screen.getByText("Save"))
  expect(await screen.findByText("Saved.")).toBeTruthy()
  const sent = JSON.parse(fetchMock.mock.lastCall![1].body)
  expect(sent).toMatchObject({ draft_id: "d1", to: "tom@gmail.com", body: "Hi Anu Deb" })
  expect(screen.getByText("Hi Anu Deb")).toBeTruthy()
  expect(screen.getByText("Send")).toBeTruthy()
})

test("what was typed stays when saving fails", async () => {
  serve({ "/status": status, "/chat": { response: "Send it?", draft, email: null } })
  await openChat()
  ask("write to Tom")
  fireEvent.click(await screen.findByText("Edit"))
  fireEvent.change(screen.getByLabelText("Your email"), { target: { value: "My words" } })
  fireEvent.click(screen.getByText("Save"))
  expect(await screen.findByText(/can't reach Quill's server/)).toBeTruthy()
  expect(screen.getByDisplayValue("My words")).toBeTruthy()
})

test("the orb never opens its own microphone", () => {
  const getUserMedia = vi.fn()
  const close = vi.fn(async () => {})
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } })
  vi.stubGlobal(
    "AudioContext",
    class {
      close = close
      createAnalyser = () => ({ frequencyBinCount: 4, getByteFrequencyData: () => {} })
      createMediaStreamSource = () => ({ connect: () => {} })
    }
  )
  const orb = render(<Orb phase="listening" stream={{} as MediaStream} />)
  orb.unmount()
  expect(getUserMedia).not.toHaveBeenCalled()
  expect(close).toHaveBeenCalled()
})
