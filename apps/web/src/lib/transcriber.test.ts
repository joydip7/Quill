import { afterEach, beforeEach, expect, test, vi } from "vitest"
import { transcribe } from "@/lib/transcriber"

class FakeRecorder {
  static last: FakeRecorder
  static isTypeSupported = () => true
  state = "inactive"
  ondataavailable = (_event: { data: string }) => void _event
  constructor() {
    FakeRecorder.last = this
  }
  start() {
    this.state = "recording"
  }
  stop() {
    this.state = "inactive"
  }
}
class FakeSocket {
  static OPEN = 1
  static last: FakeSocket
  readyState = 0
  sent: string[] = []
  onopen = () => {}
  onclose = () => {}
  onmessage = (_event: { data: string }) => void _event
  constructor(public url: string) {
    FakeSocket.last = this
  }
  send(data: string) {
    this.sent.push(data)
  }
  close() {}
  open() {
    this.readyState = 1
    this.onopen()
  }
  hear(text: string, is_final = true) {
    const channel = { alternatives: [{ transcript: text }] }
    this.onmessage({ data: JSON.stringify({ type: "Results", is_final, channel }) })
  }
  startsAgain() {
    this.onmessage({ data: JSON.stringify({ type: "SpeechStarted" }) })
  }
  pause() {
    this.onmessage({ data: JSON.stringify({ type: "UtteranceEnd" }) })
  }
}

const handlers = {
  onReady: vi.fn(),
  onWords: vi.fn(),
  onUtterance: vi.fn(),
  onRefused: vi.fn(),
  onLost: vi.fn(),
}
const begin = async (dictating = false) => {
  const close = transcribe({} as MediaStream, async () => "token", dictating, handlers)
  FakeRecorder.last.ondataavailable({ data: "first word" })
  await vi.advanceTimersByTimeAsync(0)
  return close
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers()
  vi.stubGlobal("MediaRecorder", FakeRecorder)
  vi.stubGlobal("WebSocket", FakeSocket)
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test("what is said before it is connected is not lost", async () => {
  await begin()
  expect(FakeSocket.last.sent).toEqual([])
  FakeSocket.last.open()
  FakeRecorder.last.ondataavailable({ data: "second" })
  expect(FakeSocket.last.sent).toEqual(["first word", "second"])
})

test("spelling with pauses stays one sentence", async () => {
  await begin()
  FakeSocket.last.open()
  FakeSocket.last.hear("Email to d e b")
  FakeSocket.last.pause()
  vi.advanceTimersByTime(1500)
  FakeSocket.last.hear("a n u 8 4 at the rate Gmail dot com.")
  FakeSocket.last.pause()
  vi.advanceTimersByTime(3000)
  expect(handlers.onUtterance.mock.calls).toEqual([
    ["Email to d e b a n u 8 4 at the rate Gmail dot com."],
  ])
})

test("a lost connection keeps what was already said", async () => {
  await begin()
  FakeSocket.last.hear("read my mail")
  FakeSocket.last.onclose()
  expect(handlers.onUtterance).toHaveBeenCalledWith("read my mail")
  expect(handlers.onLost).not.toHaveBeenCalled()
  await begin()
  FakeSocket.last.onclose()
  expect(handlers.onLost).toHaveBeenCalled()
})

test("it never hangs, and keeps the last words", async () => {
  await begin()
  FakeSocket.last.hear("Email to d e b")
  FakeSocket.last.hear("at the rate Gmail", false) // and then no end is reported
  vi.advanceTimersByTime(5000)
  expect(handlers.onUtterance.mock.calls).toEqual([["Email to d e b at the rate Gmail"]])
})

test("starting to speak again keeps it listening", async () => {
  await begin(true)
  FakeSocket.last.hear("We have an interview")
  FakeSocket.last.pause()
  vi.advanceTimersByTime(800)
  FakeSocket.last.startsAgain()
  vi.advanceTimersByTime(1000)
  expect(handlers.onUtterance).not.toHaveBeenCalled()
  FakeSocket.last.hear("on Monday")
  FakeSocket.last.pause()
  vi.advanceTimersByTime(900)
  expect(handlers.onUtterance).toHaveBeenCalledWith("We have an interview on Monday")
})

test("nothing arrives after it is closed", async () => {
  const close = await begin(true)
  FakeSocket.last.hear("So, hi")
  FakeSocket.last.pause()
  close()
  vi.advanceTimersByTime(5000)
  expect(handlers.onUtterance).not.toHaveBeenCalled()
  expect(FakeRecorder.last.state).toBe("inactive")
})
