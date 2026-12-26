const PREFERRED = [
  "Google UK English Female",
  "Google US English",
  "Microsoft Zira",
  "Microsoft Jenny",
  "Microsoft Aria",
  "Samantha",
  "Victoria",
]

function pickVoice(): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices()
  for (const name of PREFERRED) {
    const voice = voices.find((v) => v.name.includes(name))
    if (voice) return voice
  }
  return voices.find((v) => v.lang.startsWith("en")) ?? null
}

function withoutMarkdown(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[*`]|#{1,6}\s/g, "")
}

/** Reads text aloud. Resolves when it ends, fails or is stopped. */
export function speak(text: string): Promise<void> {
  if (!("speechSynthesis" in window)) return Promise.resolve()
  window.speechSynthesis.cancel()

  // Long speech is cut off by some browsers, so say it one sentence at a time.
  const sentences = withoutMarkdown(text).match(/[^.!?\n]+[.!?]*/g) ?? []
  const parts = sentences.map((part) => part.trim()).filter(Boolean)
  if (parts.length === 0) return Promise.resolve()

  return new Promise((resolve) => {
    const giveUp = setTimeout(resolve, 5_000 + text.length * 150)
    const finish = () => {
      clearTimeout(giveUp)
      resolve()
    }
    const voice = pickVoice()
    parts.forEach((part, index) => {
      const utterance = new SpeechSynthesisUtterance(part)
      utterance.voice = voice
      utterance.rate = 0.95
      utterance.pitch = 1.2
      if (index === parts.length - 1) utterance.onend = finish
      utterance.onerror = finish
      window.speechSynthesis.speak(utterance)
    })
  })
}

export function stopSpeaking() {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel()
}
