"use client"
import { AnimatePresence, motion } from "framer-motion"
import { ChevronDown } from "lucide-react"
import { useState } from "react"
import PageState, { ConnectFirst, Empty } from "./PageState"
import { useSession } from "./SessionProvider"
import StageTrack, { STAGE_NAMES } from "./StageTrack"
import { DANGER, QUIET, SECONDARY, SPRING } from "./ui"
import { useLive } from "@/hooks/useLive"
import { errorText, getJobs, moveJob, removeJob } from "@/lib/api"
import { formatWhen } from "@/lib/format"
import { cn } from "@/lib/utils"
import type { Card, JobEvent, Stage } from "@/types/jobs"

// The ones that need attention come first.
const ORDER: Stage[] = ["offer", "interview", "applied", "found", "closed"]

function describe({ kind, stage, subject, email_id }: JobEvent): string {
  if (!email_id) return `You moved it to ${STAGE_NAMES[stage]}`
  if (kind === "added") return `Added as ${STAGE_NAMES[stage]}: ${subject}`
  if (kind === "moved") return `Moved to ${STAGE_NAMES[stage]}: ${subject}`
  return subject
}

/** The next interview or deadline comes first, cards without a date last. */
const when = ({ job }: Card) => Date.parse(job.interview_at ?? job.deadline_at ?? "") || Infinity
const byDate = (a: Card, b: Card) => (when(a) === when(b) ? 0 : when(a) - when(b))

type JobCardProps = { card: Card; run: (action: () => Promise<unknown>) => Promise<void> }

const JobCard = ({ card: { job, events }, run }: JobCardProps) => {
  const [open, setOpen] = useState(false)
  const [removing, setRemoving] = useState(false)
  const name = job.role || job.company
  const closed = job.stage === "closed"
  const details = [job.location, job.pay, job.skills.join(", ")].filter(Boolean)
  const move = (stage: Stage) => void run(() => moveJob(job.id, stage))

  return (
    <motion.li
      layout
      exit={{ opacity: 0, scale: 0.94 }}
      transition={SPRING}
      style={{ borderRadius: 28 }}
      className={`overflow-hidden bg-panel p-5 md:p-6 ${closed ? "opacity-65" : ""}`}
    >
      <motion.div layout="position" transition={SPRING} className="space-y-4">
        <div className="grid items-center gap-x-8 gap-y-4 md:grid-cols-2">
          <div className="min-w-0">
            <h3 className="text-xl font-extrabold tracking-tight wrap-anywhere">{name}</h3>
            {job.role && <p className="text-soft">{job.company}</p>}
            {job.interview_at && !closed && (
              <p className="pt-1 font-semibold text-amber">
                Interview {formatWhen(job.interview_at)}
              </p>
            )}
            {job.deadline_at && job.stage === "found" && (
              <p className="pt-1 font-semibold text-amber">Apply by {formatWhen(job.deadline_at)}</p>
            )}
          </div>
          {closed ? (
            <button onClick={() => move("applied")} className={cn(SECONDARY, "md:justify-self-end")}>
              Open again
            </button>
          ) : (
            <StageTrack name={name} stage={job.stage} onMove={move} />
          )}
        </div>
        <button
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className={cn(QUIET, "-my-2 -ml-3 text-sm")}
        >
          Details
          <ChevronDown
            size={16}
            aria-hidden
            className={`transition-transform duration-300 ${open ? "rotate-180" : ""}`}
          />
        </button>
        {open && (
          <div className="animate-rise space-y-4">
            {details.length > 0 && <p className="text-soft">{details.join(", ")}</p>}
            <ol className="space-y-3 border-l-2 border-glow/30 pl-4">
              {events.map((event) => (
                <li key={event.id}>
                  <span className="block wrap-anywhere">{describe(event)}</span>
                  <span className="text-sm text-mute">{formatWhen(event.at)}</span>
                </li>
              ))}
            </ol>
            <div className="flex flex-wrap gap-2">
              {removing ? (
                <>
                  <button onClick={() => void run(() => removeJob(job.id))} className={DANGER}>
                    Yes, remove this card
                  </button>
                  <button onClick={() => setRemoving(false)} className={SECONDARY}>
                    Keep it
                  </button>
                </>
              ) : (
                <>
                  {!closed && (
                    <button onClick={() => move("closed")} className={SECONDARY}>
                      Close it
                    </button>
                  )}
                  <button onClick={() => setRemoving(true)} className={DANGER}>
                    Remove card
                  </button>
                </>
              )}
            </div>
          </div>
        )}
      </motion.div>
    </motion.li>
  )
}

const Jobs = () => {
  const { data, error, refresh, setError } = useLive(getJobs)
  if (!data) return <PageState error={error} />

  const run = async (action: () => Promise<unknown>) => {
    try {
      await action()
      await refresh()
    } catch (problem) {
      setError(errorText(problem))
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-8">
      <h1 className="text-4xl font-extrabold tracking-tight md:text-5xl">Jobs</h1>
      {error && (
        <p role="alert" className="text-rose">
          {error}
        </p>
      )}
      {data.length === 0 && (
        <Empty>No jobs yet. A card appears when an email about a job arrives.</Empty>
      )}
      {ORDER.map((stage) => {
        const cards = data.filter(({ job }) => job.stage === stage).sort(byDate)
        return (
          cards.length > 0 && (
            <motion.section layout="position" transition={SPRING} key={stage} className="space-y-3">
              <h2 className="text-lg font-extrabold text-mute">
                {STAGE_NAMES[stage]} <span className="font-normal">{cards.length}</span>
              </h2>
              <ul className="space-y-3">
                <AnimatePresence initial={false} mode="popLayout">
                  {cards.map((card) => (
                    <JobCard key={card.job.id} card={card} run={run} />
                  ))}
                </AnimatePresence>
              </ul>
            </motion.section>
          )
        )
      })}
    </div>
  )
}

const JobsPage = () => (useSession().user.mailbox === "none" ? <ConnectFirst /> : <Jobs />)

export default JobsPage
