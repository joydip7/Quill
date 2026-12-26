"use client"
import { AnimatePresence, motion } from "framer-motion"
import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react"
import { SPRING } from "./ui"

const SHOWN_FOR = 6_000

type Show = (text: string, undo?: () => void) => void

const NoticeContext = createContext<Show>(() => {})

/** Shows a short message at the bottom, with Undo when there is something to take back. */
export const useNotice = () => useContext(NoticeContext)

export function NoticeProvider({ children }: { children: ReactNode }) {
  const [notice, setNotice] = useState<{ id: number; text: string; undo?: () => void } | null>(null)
  const show = useCallback<Show>((text, undo) => setNotice({ id: Date.now(), text, undo }), [])

  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(null), SHOWN_FOR)
    return () => clearTimeout(timer)
  }, [notice])

  return (
    <NoticeContext value={show}>
      {children}
      <div
        role="status"
        className="pointer-events-none fixed inset-x-4 bottom-20 z-30 flex justify-center md:bottom-8"
      >
        <AnimatePresence>
          {notice && (
            <motion.p
              key={notice.id}
              initial={{ y: 60, opacity: 0 }}
              animate={{ y: 0, opacity: 1 }}
              exit={{ y: 60, opacity: 0 }}
              transition={SPRING}
              className="pointer-events-auto flex min-h-12 items-center gap-2 rounded-full bg-[#330b14] px-6 text-white shadow-[0_14px_40px_rgb(51_11_20/0.4)]"
            >
              {notice.text}
              {notice.undo && (
                <button
                  onClick={() => {
                    notice.undo?.()
                    setNotice(null)
                  }}
                  className="-mr-4 min-h-11 cursor-pointer rounded-full px-4 font-extrabold underline underline-offset-4"
                >
                  Undo
                </button>
              )}
            </motion.p>
          )}
        </AnimatePresence>
      </div>
    </NoticeContext>
  )
}
