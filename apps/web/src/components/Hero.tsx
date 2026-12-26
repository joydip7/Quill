"use client"
import { MotionConfig } from "framer-motion"
import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"
import { FcGoogle } from "react-icons/fc"
import { IoMdMail } from "react-icons/io"
import HeroOrb from "./HeroOrb"
import Showcase from "./Showcase"
import { PRIMARY, SECONDARY } from "./ui"
import { errorText, getStatus, GOOGLE_SIGN_IN, startDemo } from "@/lib/api"
import { cn } from "@/lib/utils"
import type { Status } from "@/types/account"

const BIG = "min-h-13 px-7 text-lg"

type EnterProps = { status: Status | null; busy: boolean; onDemo: () => void }

/** Sign in, try the demo, or go back in. */
const Enter = ({ status, busy, onDemo }: EnterProps) => {
  const router = useRouter()
  if (status?.user) {
    return (
      <button onClick={() => router.push("/talk")} className={cn(PRIMARY, BIG)}>
        Open Quill
      </button>
    )
  }
  return (
    <div className="flex flex-wrap justify-center gap-3">
      {status?.google && (
        <a href={GOOGLE_SIGN_IN} className={cn(PRIMARY, BIG)}>
          <FcGoogle size={22} aria-hidden />
          Sign in with Google
        </a>
      )}
      <button
        onClick={onDemo}
        disabled={busy}
        className={cn(status?.google ? SECONDARY : PRIMARY, BIG)}
      >
        {busy ? "Opening..." : "Try the demo"}
      </button>
    </div>
  )
}

const Hero = ({ problem }: { problem?: string }) => {
  const router = useRouter()
  const [status, setStatus] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState(problem)

  useEffect(() => {
    getStatus().then(setStatus, (error) => setNote(errorText(error)))
  }, [])

  const tryDemo = async () => {
    setBusy(true)
    try {
      await startDemo(Intl.DateTimeFormat().resolvedOptions().timeZone)
      router.push("/talk")
    } catch (error) {
      setNote(errorText(error))
      setBusy(false)
    }
  }
  const enter = <Enter status={status} busy={busy} onDemo={() => void tryDemo()} />

  return (
    <MotionConfig reducedMotion="user">
      <div className="lights overflow-x-clip">
        <header className="mx-auto max-w-6xl px-5 pt-6 text-2xl font-extrabold tracking-tight md:px-8">
          Quill
        </header>
        <main>
          <section className="flex flex-col items-center px-5 pt-12 text-center md:pt-16">
            <h1 className="animate-rise text-[clamp(2.6rem,8.2vw,6.5rem)] leading-[0.98] font-extrabold tracking-[-0.035em] text-balance">
              Tired of typing e
              <IoMdMail className="inline size-[0.86em] align-[-0.13em]" aria-label="m" />
              ails?
            </h1>
            <p
              className="max-w-xl animate-rise pt-5 pb-8 text-lg text-soft text-balance md:text-2xl"
              style={{ animationDelay: "90ms" }}
            >
              Just talk. Quill reads your inbox to you, sorts it and writes back.
            </p>
            <div className="animate-rise" style={{ animationDelay: "180ms" }}>
              {enter}
            </div>
            <p role="status" className="min-h-8 pt-2 text-rose">
              {note}
            </p>
            <HeroOrb />
            <div className="h-20 md:h-28" />
          </section>

          <Showcase />

          <section className="mx-auto max-w-4xl space-y-6 px-5 py-28 text-center md:py-40">
            <h2 className="text-4xl leading-[1.05] font-extrabold tracking-tight text-balance md:text-6xl">
              Your mail stays yours.
            </h2>
            <p className="mx-auto max-w-2xl text-lg text-soft text-balance md:text-xl">
              Quill keeps short summaries, never the full email. AI services read the text to sort it.
              You can disconnect Gmail or delete everything at any time.
            </p>
            <div className="pt-4">{enter}</div>
          </section>
        </main>
        <footer className="mx-auto flex max-w-6xl flex-wrap justify-between gap-x-8 gap-y-2 border-t border-ink/10 px-5 py-8 text-mute md:px-8">
          <p>Quill</p>
          <p>
            Built on{" "}
            <a
              href="https://github.com/DhruvBarthwal/Project_Cyra"
              className="text-soft underline underline-offset-4 hover:text-ink"
            >
              Project Cyra
            </a>{" "}
            by Dhruv Barthwal
          </p>
        </footer>
      </div>
    </MotionConfig>
  )
}

export default Hero
