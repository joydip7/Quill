"use client"
import { AnimatePresence, motion } from "framer-motion"
import { Square, Volume2 } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import Orb from "./Orb"
import { SECONDARY } from "./ui"
import { speak, stopSpeaking } from "@/lib/tts"
import type { VoicePhase } from "@/lib/voiceSession"
import { cn } from "@/lib/utils"

/** Made-up examples, spoken by the browser itself. */
const EXAMPLES = [
  {
    ask: "Read my mail",
    answer:
      "Meera from Lumen wants to meet you tomorrow at four, and asks you to confirm. Shall I say yes?",
  },
  {
    ask: "Any interviews?",
    answer: "One. Lumen, for the designer role, tomorrow at four in the afternoon.",
  },
  {
    ask: "Is that job offer real?",
    answer: "Be careful. They ask you to pay a joining fee. Real companies don't do that.",
  },
]

/** The orb on the front page. Press a question and hear Quill answer it. */
const HeroOrb = () => {
  const [phase, setPhase] = useState<VoicePhase>("off")
  const [example, setExample] = useState<(typeof EXAMPLES)[number] | null>(null)
  const turn = useRef(0) // moves on with every press, so an older answer stays quiet

  useEffect(() => {
    const turns = turn
    return () => {
      turns.current++
      stopSpeaking()
    }
  }, [])

  const play = async (next: (typeof EXAMPLES)[number]) => {
    const mine = ++turn.current
    stopSpeaking()
    setExample(next)
    setPhase("thinking")
    await new Promise((resolve) => setTimeout(resolve, 900))
    if (turn.current !== mine) return
    setPhase("speaking")
    await speak(next.answer)
    if (turn.current === mine) setPhase("off")
  }

  const stop = () => {
    turn.current++
    stopSpeaking()
    setPhase("off")
  }

  return (
    <div className="flex w-full flex-col items-center">
      <Orb phase={phase} className="-my-8 size-[min(24rem,88vw)] md:-my-12 md:size-[30rem]" />
      <div aria-live="polite" className="grid min-h-28 max-w-2xl place-items-center px-4">
        <AnimatePresence mode="wait">
          <motion.p
            key={phase === "thinking" ? "thinking" : (example?.ask ?? "idle")}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -12 }}
            transition={{ duration: 0.25 }}
            className="text-center text-xl font-semibold text-balance md:text-2xl"
          >
            {phase === "thinking" ? "..." : (example?.answer ?? "Ask Quill something. Sound on.")}
          </motion.p>
        </AnimatePresence>
      </div>
      <div className="flex flex-wrap justify-center gap-2 pt-2">
        {EXAMPLES.map((item) => {
          const playing = phase !== "off" && item === example
          const Icon = playing ? Square : Volume2
          return (
            <button
              key={item.ask}
              onClick={() => (playing ? stop() : void play(item))}
              aria-pressed={playing}
              className={cn(SECONDARY, "font-normal aria-pressed:bg-glow aria-pressed:text-ground")}
            >
              <Icon size={17} aria-hidden />
              {item.ask}
            </button>
          )
        })}
      </div>
    </div>
  )
}

export default HeroOrb
