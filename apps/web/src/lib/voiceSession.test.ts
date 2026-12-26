import { beforeEach, expect, test, vi } from "vitest"
import { ApiError, getSpeechToken } from "@/lib/api"
import { waitFor } from "@/lib/endpoint"
import { transcribe } from "@/lib/transcriber"
import { speak } from "@/lib/tts"
import { VOICE_OFF, VoiceSession, type VoiceState } from "@/lib/voiceSession"

vi.mock("@/lib/tts", () => ({ speak: vi.fn(async () => {}), stopSpeaking: vi.fn() }))
vi.mock("@/lib/transcriber", () => ({ canRecord: () => true, transcribe: vi.fn() }))
vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  getSpeechToken: vi.fn(async () => "token"),
}))

const track = { stop: vi.fn() }
const getUserMedia = vi.fn(async () => ({ getTracks: () => [track] }))
const closeListener = vi.fn()
let state: VoiceState
let session: VoiceSession
let hear: (text: string) => void
let lose: () => void

beforeEach(() => {
  vi.clearAllMocks()
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } })
  vi.mocked(transcribe).mockImplementation((_stream, getToken, _dictating, handlers) => {
    hear = handlers.onUtterance
    lose = handlers.onLost
    handlers.onReady()
    getToken().catch(handlers.onRefused)
    return closeListener
  })
  state = VOICE_OFF
  session = new VoiceSession((next) => (state = next))
  session.configure(async () => "", true)
})

test("listens, answers, then listens again on the same microphone", async () => {
  const respond = vi.fn(async () => "Here is your mail.")
  session.configure(respond, true)
  await session.start("Hi")
  expect(state.phase).toBe("listening")
  hear("read my mail")
  await vi.waitFor(() => expect(transcribe).toHaveBeenCalledTimes(2))
  expect(respond).toHaveBeenCalledWith("read my mail")
  expect(state.phase).toBe("listening")
  expect(getUserMedia).toHaveBeenCalledTimes(1)
})

test("it can start by speaking, and answers even without a microphone", async () => {
  const respond = vi.fn(async () => "3 emails need you.")
  session.configure(respond, true)
  await session.startWith("Clear my inbox")
  expect(speak).toHaveBeenCalledWith("3 emails need you.")
  expect(state.phase).toBe("listening")
  session.stop()
  getUserMedia.mockRejectedValueOnce(new Error("no"))
  await session.startWith("Clear my inbox")
  expect(respond).toHaveBeenCalledTimes(2)
  expect(state.phase).toBe("off")
})

test.each(["stop", "pause"] as const)("%s turns the microphone off", async (action) => {
  await session.start()
  session[action]()
  expect(track.stop).toHaveBeenCalled()
  expect(closeListener).toHaveBeenCalled()
  expect(state.stream).toBeNull()
})

test("stopping while the permission prompt is open still turns the microphone off", async () => {
  const starting = session.start()
  session.stop()
  await starting
  expect(track.stop).toHaveBeenCalled()
  expect(state.phase).toBe("off")
})

test("a late answer after stop does not start listening again", async () => {
  let finish: (text: string) => void = () => {}
  session.configure(() => new Promise((resolve) => (finish = resolve)), true)
  await session.start()
  hear("read my mail")
  session.stop()
  finish("Too late")
  await new Promise((resolve) => setTimeout(resolve))
  expect(state.phase).toBe("off")
  expect(transcribe).toHaveBeenCalledTimes(1)
})

test("a lost connection is explained", async () => {
  await session.start()
  lose()
  expect(state.phase).toBe("off")
  expect(state.error).toContain("lost")
})

test("a refused microphone is explained", async () => {
  getUserMedia.mockRejectedValueOnce(new Error("denied"))
  await session.start()
  expect(state.error).toContain("microphone")
})

test("interrupting stops the speech and listens", async () => {
  vi.mocked(speak).mockReturnValueOnce(new Promise(() => {}))
  const starting = session.start("A long greeting")
  await vi.waitFor(() => expect(state.phase).toBe("speaking"))
  await session.interrupt()
  expect(state.phase).toBe("listening")
  void starting
})

// Without a Deepgram key

class FakeRecognition {
  static all: FakeRecognition[] = []
  onstart = () => {}
  onend = () => {}
  onerror = (_event: { error: string }) => void _event
  onresult = (_event: unknown) => void _event
  abort = vi.fn()
  constructor() {
    FakeRecognition.all.push(this)
  }
  start() {
    this.onstart()
  }
}
const latest = () => FakeRecognition.all.at(-1)!

function useBrowser(respond = async () => "") {
  FakeRecognition.all = []
  vi.stubGlobal("webkitSpeechRecognition", FakeRecognition)
  session.configure(respond, false)
}

test("the browser listens when there is no key", async () => {
  const respond = vi.fn(async () => "Here is your mail.")
  useBrowser(respond)
  await session.start()
  latest().onresult({ results: [[{ transcript: "read my mail" }]] })
  latest().onend()
  await vi.waitFor(() => expect(FakeRecognition.all).toHaveLength(2))
  expect(respond).toHaveBeenCalledWith("read my mail")
  expect(state.phase).toBe("listening")
  expect(getUserMedia).not.toHaveBeenCalled()
  expect(getSpeechToken).not.toHaveBeenCalled()
})

test("the browser takes over when Deepgram refuses", async () => {
  useBrowser()
  session.configure(async () => "", true)
  vi.mocked(getSpeechToken).mockRejectedValueOnce(new ApiError("No permission"))
  await session.start()
  await vi.waitFor(() => expect(state.stream).toBeNull())
  expect(state).toMatchObject({ phase: "listening", stream: null, error: null })
  expect(track.stop).toHaveBeenCalled()
  expect(FakeRecognition.all).toHaveLength(1)
})

test("a pause while spelling does not cut you off", async () => {
  vi.useFakeTimers()
  const respond = vi.fn(async () => "")
  useBrowser(respond)
  await session.start()
  latest().onresult({ results: [[{ transcript: "email to d e b" }]] })
  latest().onend()
  expect(respond).not.toHaveBeenCalled()
  latest().onresult({ results: [[{ transcript: "a n u at gmail dot com" }]] })
  expect(respond).toHaveBeenCalledWith("email to d e b a n u at gmail dot com")

  await vi.waitFor(() => expect(state.phase).toBe("listening"))
  latest().onresult({ results: [[{ transcript: "email to" }]] })
  vi.advanceTimersByTime(3000) // nothing more comes
  expect(respond).toHaveBeenLastCalledWith("email to")
  vi.useRealTimers()
})

test.each([
  ["read my mail", false, 0],
  ["yes", true, 0],
  ["So, Radeep, hi", true, 900],
  ["Email to d e b a n u 8 4", false, 2200],
  ["change the name to", false, 2200],
])("after %j it waits the right time", (heard, dictating, wait) => {
  expect(waitFor(heard, dictating)).toBe(wait)
})

test("goodbye ends the conversation after the answer", async () => {
  session.configure(async () => {
    session.leave()
    return "Okay."
  }, true)
  await session.start()
  hear("stop")
  await vi.waitFor(() => expect(state.phase).toBe("off"))
  expect(speak).toHaveBeenCalledWith("Okay.")
  expect(track.stop).toHaveBeenCalled()
})

test("stop ends browser listening", async () => {
  useBrowser()
  await session.start()
  session.stop()
  expect(latest().abort).toHaveBeenCalled()
  latest().onend()
  expect(FakeRecognition.all).toHaveLength(1)
  expect(state.phase).toBe("off")
})

test("long silence turns the microphone off", async () => {
  useBrowser()
  await session.start()
  for (let i = 0; i < 4; i++) latest().onend()
  expect(FakeRecognition.all).toHaveLength(4)
  expect(state).toMatchObject({ phase: "off", error: expect.stringContaining("didn't hear") })
})

test.each([
  ["not-allowed", "Allow it"],
  ["network", "Try Chrome"],
])("the browser error %s is explained", async (error, message) => {
  useBrowser()
  await session.start()
  latest().onerror({ error })
  expect(state).toMatchObject({ phase: "off", error: expect.stringContaining(message) })
})

test("a browser without speech recognition is explained", async () => {
  vi.stubGlobal("webkitSpeechRecognition", undefined)
  session.configure(async () => "", false)
  await session.start()
  expect(state).toMatchObject({ phase: "off", error: expect.stringContaining("Try Chrome") })
})
