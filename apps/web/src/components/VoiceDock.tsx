"use client"
import { AnimatePresence, motion } from "framer-motion"
import { Maximize2, Square } from "lucide-react"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { useEffect } from "react"
import { useConversation } from "./ConversationProvider"
import Orb from "./Orb"
import { ACTION, PHASE_TEXT } from "./OrbButton"
import { ICON, SPRING } from "./ui"

/** Quill on every other page: a small orb you can talk to without leaving. */
const VoiceDock = () => {
  const { voice, messages, draft, talk } = useConversation()
  const router = useRouter()
  const away = usePathname() !== "/talk"
  const on = voice.phase !== "off"
  const last = messages.at(-1)
  const draftId = draft?.id

  // A draft has to be seen before anyone can say yes to it.
  useEffect(() => {
    if (draftId) router.push("/talk")
  }, [draftId, router])

  const line =
    voice.error ??
    (voice.phase === "listening" && voice.heard
      ? voice.heard
      : voice.phase === "speaking" && last?.role === "agent"
        ? last.text
        : PHASE_TEXT[voice.phase])

  return (
    <AnimatePresence>
      {away && (
        <motion.div
          initial={{ scale: 0.8, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          exit={{ scale: 0.8, opacity: 0 }}
          transition={SPRING}
          className={`pointer-events-none absolute inset-x-3 bottom-[calc(4.25rem+env(safe-area-inset-bottom))] z-20 justify-center md:inset-x-28 md:top-2 md:bottom-auto lg:right-auto lg:left-28 ${on || voice.error ? "flex" : "hidden md:flex"}`}
        >
          <motion.div
            layout
            transition={SPRING}
            style={{ borderRadius: 40 }}
            className="pointer-events-auto flex max-w-md min-w-0 items-center gap-1 bg-raised p-1 max-md:shadow-[0_14px_40px_rgb(51_11_20/0.45)]"
          >
            <motion.button
              layout="position"
              onClick={talk}
              className="flex min-w-0 cursor-pointer items-center gap-2 rounded-full pr-4 text-left transition-colors hover:bg-ink/8"
            >
              <Orb phase={voice.phase} stream={voice.stream} className="-m-2.5 size-17 shrink-0" />
              <span className="min-w-0">
                <span className="block font-semibold">{on ? ACTION[voice.phase] : "Talk to Quill"}</span>
                {line && (
                  <span
                    role="status"
                    className={`line-clamp-1 text-sm max-md:line-clamp-2 ${voice.error ? "text-rose" : "text-soft"}`}
                  >
                    {line}
                  </span>
                )}
              </span>
            </motion.button>
            {on && (
              <button onClick={() => voice.session.stop()} aria-label="Stop" className={ICON}>
                <Square size={16} aria-hidden />
              </button>
            )}
            {(on || messages.length > 0) && (
              <Link href="/talk" aria-label="Open the conversation" className={ICON}>
                <Maximize2 size={17} aria-hidden />
              </Link>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export default VoiceDock
