"use client"
import { motion } from "framer-motion"
import { SPRING } from "./ui"
import type { Stage } from "@/types/jobs"

export const STAGE_NAMES: Record<Stage, string> = {
  found: "Found",
  applied: "Applied",
  interview: "Interview",
  offer: "Offer",
  closed: "Closed",
}
const STEPS: Stage[] = ["found", "applied", "interview", "offer"]

type StageTrackProps = { name: string; stage: Stage; onMove: (stage: Stage) => void }

/** How far an application has come. Press a step to move it there. */
const StageTrack = ({ name, stage, onMove }: StageTrackProps) => {
  const reached = STEPS.indexOf(stage)
  return (
    <div role="group" aria-label={`Stage of ${name}`} className="relative grid grid-cols-4">
      <div className="absolute inset-x-[12.5%] top-[1.3rem] h-1 rounded-full bg-ink/12">
        <motion.div
          initial={false}
          animate={{ scaleX: Math.max(reached, 0) / (STEPS.length - 1) }}
          transition={SPRING}
          className={`h-full origin-left rounded-full ${stage === "offer" ? "bg-mint" : "bg-glow"}`}
        />
      </div>
      {STEPS.map((step, index) => (
        <button
          key={step}
          onClick={() => step !== stage && onMove(step)}
          aria-pressed={step === stage}
          className="group relative flex min-h-14 cursor-pointer flex-col items-center gap-1 pt-3 text-sm text-mute transition-colors hover:text-ink aria-pressed:font-semibold aria-pressed:text-ink"
        >
          <span
            aria-hidden
            className={`size-5 rounded-full border-4 border-panel transition duration-300 ease-spring group-hover:scale-125 group-aria-pressed:scale-140 ${index <= reached ? (stage === "offer" ? "bg-mint" : "bg-glow") : "bg-[color-mix(in_srgb,var(--color-ink)_28%,var(--color-panel))]"}`}
          />
          {STAGE_NAMES[step]}
        </button>
      ))}
    </div>
  )
}

export default StageTrack
