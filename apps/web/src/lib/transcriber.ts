import { waitFor } from "@/lib/endpoint"

const HINTS = ["Quill", "Gmail", "at the rate", "dot com", "inbox", "draft"] // words it should expect
const URL =
  "wss://api.deepgram.com/v1/listen" +
  "?model=nova-3&language=en-IN&punctuate=true&numerals=true" +
  "&interim_results=true&utterance_end_ms=1000&vad_events=true" +
  HINTS.map((hint) => `&keyterm=${encodeURIComponent(hint)}`).join("")

const MIME_TYPE = "audio/webm;codecs=opus"

const NO_END = 5000 // when Deepgram never says that the speech ended
const SPEAKS_AGAIN = 1500 // time for the first words after a pause to arrive

type Handlers = {
  onReady: () => void
  onWords: (text: string) => void
  onUtterance: (text: string) => void
  onRefused: () => void // there is no pass for Deepgram
  onLost: () => void
}

export function canRecord(): boolean {
  return typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(MIME_TYPE)
}

/**
 * Streams the microphone to Deepgram until one full utterance is heard. Returns a close function.
 * It records from the first moment and sends that once connected, so no first word is lost.
 */
export function transcribe(
  stream: MediaStream,
  getToken: () => Promise<string>,
  dictating: boolean,
  handlers: Handlers
): () => void {
  const recorder = new MediaRecorder(stream, { mimeType: MIME_TYPE })
  let socket: WebSocket | null = null
  let unsent: Blob[] = []
  let heard = "" // for certain
  let words = "" // with what is still being worked out
  let ended = false // a pause was heard, and nothing after it yet
  let closed = false
  let finishing: ReturnType<typeof setTimeout> | undefined

  const close = () => {
    if (closed) return
    closed = true
    clearTimeout(finishing)
    if (recorder.state !== "inactive") recorder.stop()
    socket?.close()
  }
  const finish = () => {
    if (closed) return
    close()
    handlers.onUtterance(words)
  }
  const finishIn = (wait: number) => {
    clearTimeout(finishing)
    finishing = setTimeout(finish, wait)
  }
  const lost = () => {
    if (closed) return
    if (words) return finish() // better than losing what was said
    close()
    handlers.onLost()
  }

  const connect = (token: string) => {
    if (closed) return
    // Short-lived tokens use the "bearer" protocol, as in Deepgram's own browser SDK.
    socket = new WebSocket(URL, ["bearer", token])
    socket.onopen = () => {
      if (closed) return
      unsent.forEach((chunk) => socket!.send(chunk))
      unsent = []
    }
    socket.onclose = lost
    socket.onmessage = (message) => {
      if (closed) return
      const data = JSON.parse(message.data)
      if (data.type === "UtteranceEnd" && words) {
        ended = true
        finishIn(waitFor(words, dictating))
      } else if (data.type === "SpeechStarted" && ended) {
        finishIn(SPEAKS_AGAIN)
      } else if (data.type === "Results") {
        const text = data.channel?.alternatives?.[0]?.transcript
        if (!text) return
        ended = false
        words = `${heard} ${text}`.trim()
        if (data.is_final) heard = words
        handlers.onWords(words)
        finishIn(NO_END)
      }
    }
  }

  recorder.ondataavailable = (event) => {
    if (closed) return
    if (socket?.readyState === WebSocket.OPEN) socket.send(event.data)
    else unsent.push(event.data)
  }
  recorder.start(250)
  handlers.onReady()
  getToken().then(connect, () => {
    if (closed) return
    close()
    handlers.onRefused()
  })
  return close
}
