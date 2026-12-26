import { getSpeechToken } from "@/lib/api"
import { listenInBrowser } from "@/lib/browserSpeech"
import { canRecord, transcribe } from "@/lib/transcriber"
import { speak, stopSpeaking } from "@/lib/tts"

export type VoicePhase = "off" | "starting" | "listening" | "thinking" | "speaking" | "paused"

export type VoiceState = {
  phase: VoicePhase
  stream: MediaStream | null
  error: string | null
  heard: string // what has been said so far, while still listening
}

const MAX_SILENCES = 4 // then let go of the microphone

export const VOICE_OFF: VoiceState = { phase: "off", stream: null, error: null, heard: "" }

/**
 * One spoken conversation: listen, answer, speak, listen again.
 * It listens with Deepgram when the server has a working key, and with the browser otherwise.
 * The microphone is let go on pause, stop and failure.
 */
export class VoiceSession {
  private respond: (text: string) => Promise<string> = async () => ""
  private state = VOICE_OFF
  private turn = 0 // moves on whenever we change direction, so late results are ignored
  private closeListener: (() => void) | null = null
  private useDeepgram = false
  private silences = 0
  private dictating = false // an email is being written, so pauses are longer
  private leaving = false

  constructor(private onChange: (state: VoiceState) => void) {}

  /** Sets who answers what was said, and how to listen. The responder must not throw. */
  configure(respond: (text: string) => Promise<string>, useDeepgram: boolean, dictating = false) {
    this.dictating = dictating
    this.respond = respond
    this.useDeepgram = useDeepgram
  }

  async start(greeting?: string) {
    const turn = this.nextTurn()
    this.releaseMic()
    this.silences = 0
    this.set({ phase: "starting", error: null })
    if (this.useDeepgram && !(await this.openMic(turn))) return
    if (greeting) {
      this.set({ phase: "speaking" })
      await speak(greeting)
      if (this.turn !== turn) return
    }
    await this.listen()
  }

  /** Starts by answering this, so Quill speaks first. Without a microphone it is still answered. */
  async startWith(text: string) {
    const turn = this.nextTurn()
    this.releaseMic()
    this.silences = 0
    this.set({ phase: "starting", error: null })
    if (this.useDeepgram && !(await this.openMic(turn))) await this.respond(text)
    else await this.answer(text)
  }

  /** Stops Quill mid-sentence and listens. */
  async interrupt() {
    if (this.state.phase === "speaking") await this.listen()
  }

  /** The user said goodbye: stop after this answer instead of listening again. */
  leave() {
    this.leaving = true
  }

  pause() {
    this.end()
    this.set({ phase: "paused", error: null, heard: "" })
  }

  stop() {
    this.end()
    this.set({ phase: "off", error: null, heard: "" })
  }

  /** Something was typed. It is spoken back only while a voice conversation is running. */
  async submit(text: string) {
    if (this.state.phase !== "off" && this.state.phase !== "paused") await this.answer(text)
    else await this.respond(text)
  }

  private async openMic(turn: number): Promise<boolean> {
    if (!canRecord()) {
      this.fail("This browser can't record for Quill. Try Chrome, or type instead.")
      return false
    }
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
    } catch {
      if (this.turn === turn) this.fail("I can't use the microphone. Allow it, or type instead.")
      return false
    }
    if (this.turn !== turn) {
      stream.getTracks().forEach((track) => track.stop())
      return false
    }
    this.set({ stream })
    return true
  }

  private async listen() {
    this.nextTurn()
    this.set({ phase: "starting", heard: "" })
    const shared = {
      onReady: () => this.set({ phase: "listening" }),
      onWords: (heard: string) => this.set({ heard }),
      onUtterance: (text: string) => void this.answer(text),
    }
    if (!this.state.stream) {
      this.closeListener = listenInBrowser(
        {
          ...shared,
          onSilence: () => {
            if (++this.silences < MAX_SILENCES) void this.listen()
            else this.fail("I didn't hear anything, so I turned the microphone off.")
          },
          onError: (message) => this.fail(message),
        },
        this.dictating
      )
      return
    }
    this.closeListener = transcribe(this.state.stream, getSpeechToken, this.dictating, {
      ...shared,
      onRefused: () => {
        this.useDeepgram = false // the browser can still listen
        this.releaseMic()
        void this.listen()
      },
      onLost: () => this.fail("The voice connection was lost. Start again, or type instead."),
    })
  }

  private async answer(text: string) {
    const turn = this.nextTurn()
    this.silences = 0
    this.set({ phase: "thinking", heard: text })
    const reply = await this.respond(text)
    if (this.turn !== turn) return
    this.set({ phase: "speaking" })
    await speak(reply)
    if (this.turn !== turn) return
    if (this.leaving) this.stop()
    else await this.listen()
  }

  private nextTurn() {
    this.closeListener?.()
    this.closeListener = null
    this.leaving = false
    stopSpeaking()
    return ++this.turn
  }

  private releaseMic() {
    this.state.stream?.getTracks().forEach((track) => track.stop())
    this.set({ stream: null })
  }

  private end() {
    this.nextTurn()
    this.releaseMic()
  }

  private fail(error: string) {
    this.end()
    this.set({ phase: "off", error, heard: "" })
  }

  private set(change: Partial<VoiceState>) {
    this.state = { ...this.state, ...change }
    this.onChange(this.state)
  }
}
