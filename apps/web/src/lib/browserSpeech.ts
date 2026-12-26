/** The browser's own speech recognition. Free and needs no key. In Chrome, Google does the work. */

import { waitFor } from "@/lib/endpoint"

type Recognition = {
  lang: string
  interimResults: boolean
  start: () => void
  abort: () => void
  onstart: (() => void) | null
  onend: (() => void) | null
  onerror: ((event: { error: string }) => void) | null
  onresult:
    | ((event: {
        results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal?: boolean }>
      }) => void)
    | null
}

type Handlers = {
  onReady: () => void
  onWords: (text: string) => void
  onUtterance: (text: string) => void
  onSilence: () => void
  onError: (message: string) => void
}

const ERRORS: Record<string, string> = {
  "not-allowed": "I can't use the microphone. Allow it, or type instead.",
  "audio-capture": "I can't find a microphone. Connect one, or type instead.",
}
const FAILED = "Voice doesn't work in this browser. Try Chrome or Safari, or type instead."

function getRecognition(): (new () => Recognition) | undefined {
  const scope = globalThis as Record<string, unknown>
  return (scope.SpeechRecognition ?? scope.webkitSpeechRecognition) as
    (new () => Recognition) | undefined
}

/** Listens for one utterance, also when it has pauses. Returns a function that stops listening. */
export function listenInBrowser(handlers: Handlers, dictating = false): () => void {
  const Recognition = getRecognition()
  if (!Recognition) {
    handlers.onError(FAILED)
    return () => {}
  }
  let done = false
  let heard = "" // from before a pause
  let finishing: ReturnType<typeof setTimeout> | undefined
  let current: Recognition | null = null

  const finish = (report: () => void) => {
    if (done) return
    done = true
    clearTimeout(finishing)
    current?.abort()
    report()
  }

  const listen = () => {
    const recognition = new Recognition()
    let ended = false // each one hears a single stretch of speech
    current = recognition
    recognition.lang = "en-IN"
    recognition.interimResults = true
    recognition.onstart = () => {
      if (!done && !heard) handlers.onReady()
    }
    recognition.onresult = (event) => {
      const results = Array.from(event.results)
      const text = results
        .map((result) => result[0]?.transcript ?? "")
        .join("")
        .trim()
      if (!text || done || ended) return
      clearTimeout(finishing) // there is more
      const all = `${heard} ${text}`.trim()
      if (results.some((result) => result.isFinal === false)) return handlers.onWords(all)
      ended = true
      heard = all
      handlers.onWords(all)
      const wait = waitFor(all, dictating)
      if (!wait) return finish(() => handlers.onUtterance(all))
      finishing = setTimeout(() => finish(() => handlers.onUtterance(all)), wait)
    }
    recognition.onerror = ({ error }) => {
      if (error === "no-speech" || error === "aborted" || done) return
      if (heard) finish(() => handlers.onUtterance(heard))
      else finish(() => handlers.onError(ERRORS[error] ?? FAILED))
    }
    recognition.onend = () => {
      if (done) return
      if (ended)
        listen() // a pause: hear the rest
      else if (heard) finish(() => handlers.onUtterance(heard))
      else finish(handlers.onSilence)
    }
    recognition.start()
  }
  listen()

  return () => {
    done = true
    clearTimeout(finishing)
    current?.abort()
  }
}
