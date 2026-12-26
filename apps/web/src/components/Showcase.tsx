"use client"
import { AnimatePresence, motion } from "framer-motion"
import { type ReactNode, useState } from "react"
import { CATEGORY } from "./category"
import DraftCard from "./DraftCard"
import StageTrack from "./StageTrack"
import { SECONDARY, SPRING } from "./ui"
import type { Stage } from "@/types/jobs"
import type { Category } from "@/types/mail"

/** Working pieces of the app with made-up emails, so visitors can try them on the front page. */

const MAIL: { from: string; subject: string; category: Category }[] = [
  { from: "Shopkart", subject: "40% off ends tonight", category: "promotion" },
  { from: "Meera Nair", subject: "Your interview at Lumen", category: "job" },
  { from: "City Power", subject: "Bill due today", category: "urgent" },
  { from: "Weekly Reads", subject: "Ten things to try", category: "promotion" },
  { from: "Arjun", subject: "Can we meet on Friday?", category: "meeting" },
]
const RANK: Category[] = ["urgent", "job", "meeting", "general", "promotion"]

const Sorting = () => {
  const [sorted, setSorted] = useState(false)
  const mail = sorted
    ? [...MAIL].sort((a, b) => RANK.indexOf(a.category) - RANK.indexOf(b.category))
    : MAIL
  return (
    <div className="space-y-4">
      <ul className="space-y-2">
        {mail.map(({ from, subject, category }) => (
          <motion.li
            layout
            key={subject}
            transition={SPRING}
            style={{ borderRadius: 24 }}
            className="flex items-center gap-4 bg-panel px-5 py-3"
          >
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm text-mute">{from}</span>
              <span className="block truncate font-semibold">{subject}</span>
            </span>
            <AnimatePresence>
              {sorted && (
                <motion.span
                  initial={{ opacity: 0, scale: 0.6 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.6 }}
                  transition={SPRING}
                  className={`rounded-full px-3 py-1 text-sm font-semibold ${CATEGORY[category].badge}`}
                >
                  {CATEGORY[category].name}
                </motion.span>
              )}
            </AnimatePresence>
          </motion.li>
        ))}
      </ul>
      <button onClick={() => setSorted(!sorted)} className={SECONDARY}>
        {sorted ? "Mix them up again" : "Sort these"}
      </button>
    </div>
  )
}

const Tracking = () => {
  const [stage, setStage] = useState<Stage>("applied")
  return (
    <div className="space-y-6 rounded-[1.75rem] bg-panel p-6">
      <div>
        <p className="text-2xl font-extrabold tracking-tight">Product Designer</p>
        <p className="text-soft">Lumen</p>
      </div>
      <StageTrack name="Product Designer" stage={stage} onMove={setStage} />
    </div>
  )
}

const DRAFT = {
  id: "example",
  to: "meera@lumen.example",
  subject: "Tomorrow at four",
  body: "Hi Meera,\n\nFour o'clock works for me. See you then.\n\nAsha",
}
const DECIDED = { send: "Sent. Only because you said so.", cancel: "Gone. Nothing was sent." }

const Writing = () => {
  const [decision, setDecision] = useState<keyof typeof DECIDED | null>(null)
  return (
    <div className="grid min-h-80 content-center">
      {decision ? (
        <div className="animate-rise space-y-4 text-center">
          <p className="text-2xl font-extrabold tracking-tight text-balance">{DECIDED[decision]}</p>
          <button onClick={() => setDecision(null)} className={SECONDARY}>
            Write it again
          </button>
        </div>
      ) : (
        <DraftCard draft={DRAFT} disabled={false} onDecide={setDecision} />
      )}
    </div>
  )
}

type PartProps = { title: string; text: string; flip?: boolean; children: ReactNode }

const Part = ({ title, text, flip, children }: PartProps) => (
  <motion.section
    initial={{ opacity: 0, y: 50 }}
    whileInView={{ opacity: 1, y: 0 }}
    viewport={{ once: true, amount: 0.25 }}
    transition={{ duration: 0.7, ease: [0.2, 0.9, 0.25, 1] }}
    className="grid items-center gap-10 md:grid-cols-2 md:gap-20"
  >
    <div className={`space-y-4 ${flip ? "md:order-2" : ""}`}>
      <h2 className="text-4xl leading-[1.05] font-extrabold tracking-tight text-balance md:text-6xl">
        {title}
      </h2>
      <p className="max-w-md text-lg text-soft md:text-xl">{text}</p>
    </div>
    {children}
  </motion.section>
)

const Showcase = () => (
  <div className="paper rounded-[2rem] md:rounded-[3.5rem]">
    <div className="mx-auto max-w-6xl space-y-32 px-5 py-24 md:space-y-44 md:px-8 md:py-36">
    <Part title="It sorts the mess." text="What matters comes first. Sales and newsletters wait.">
      <Sorting />
    </Part>
    <Part
      flip
      title="It follows every application."
      text="Job emails turn into cards that move on when a company replies. Try a step."
    >
      <Tracking />
    </Part>
    <Part title="It writes. You decide." text="Say what you want to tell them. Nothing leaves without your yes.">
      <Writing />
    </Part>
    </div>
  </div>
)

export default Showcase
