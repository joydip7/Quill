"use client"
import { ArrowRight } from "lucide-react"
import Link from "next/link"
import { type ReactNode, useState } from "react"
import ClearButton from "./ClearButton"
import EmailList from "./EmailList"
import EmailSheet from "./EmailSheet"
import PageState, { ConnectFirst, Empty } from "./PageState"
import Reminders from "./Reminders"
import { useSession } from "./SessionProvider"
import SpeakButton from "./SpeakButton"
import { PRIMARY } from "./ui"
import { useLive } from "@/hooks/useLive"
import { getToday } from "@/lib/api"
import { formatWhen } from "@/lib/format"
import type { Job } from "@/types/jobs"
import type { Email, Today as TodayData } from "@/types/mail"

const jobTitle = (job: Job) => (job.role ? `${job.role}, ${job.company}` : job.company)

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="animate-rise">
    <h2 className="pb-1 text-2xl font-extrabold tracking-tight">{title}</h2>
    {children}
  </section>
)

/** What is coming, like the leaves of a calendar. */
const ComingUp = ({ data }: { data: TodayData }) => {
  const dated = new Set(data.upcoming.map(({ job }) => job.id))
  const fresh = data.new_jobs.filter((job) => !dated.has(job.id))
  if (data.upcoming.length + fresh.length === 0) return null
  return (
    <Section title="Coming up">
      <ul className="space-y-4 pt-2">
        {data.upcoming.map(({ kind, at, job }) => {
          const date = new Date(at)
          return (
            <li key={kind + job.id} className="flex items-center gap-4">
              <span className="grid w-14 shrink-0 overflow-hidden rounded-xl bg-raised text-center">
                <span className="bg-seal py-0.5 text-sm font-semibold text-white">
                  {date.toLocaleDateString("en-GB", { month: "short" })}
                </span>
                <span className="py-1 text-2xl font-extrabold">{date.getDate()}</span>
              </span>
              <span className="min-w-0">
                <span className="block font-extrabold">{job.role || job.company}</span>
                <span className="block text-sm text-soft">
                  {kind === "interview" ? "Interview" : "Apply by"} {formatWhen(at)}
                </span>
              </span>
            </li>
          )
        })}
        {fresh.map((job) => (
          <li key={job.id}>
            <span className="block font-extrabold">{jobTitle(job)}</span>
            <span className="text-sm text-soft">New</span>
          </li>
        ))}
      </ul>
      <Link
        href="/jobs"
        className="group mt-3 inline-flex min-h-11 items-center gap-2 font-semibold text-glow"
      >
        All jobs
        <ArrowRight
          size={18}
          aria-hidden
          className="transition-transform duration-300 ease-spring group-hover:translate-x-1.5"
        />
      </Link>
    </Section>
  )
}

const Today = () => {
  const { data, error, refresh } = useLive(getToday)
  const [opened, setOpened] = useState<Email | null>(null)
  if (!data) return <PageState error={error} />
  const lists = [
    { title: "Needs you soon", emails: data.urgent },
    { title: "Waiting for your reply", emails: data.reply },
    { title: "Be careful", emails: data.warnings },
  ].filter(({ emails }) => emails.length > 0)
  const nothing = lists.length + data.upcoming.length + data.new_jobs.length === 0

  return (
    <div className="space-y-9">
      <header className="flex flex-wrap items-end justify-between gap-5">
        <h1 className="max-w-2xl animate-rise text-4xl leading-[1.08] font-extrabold tracking-tight text-balance md:text-5xl">
          {data.headline.replace(/(\d+) /g, "$1\u00a0")}
        </h1>
        <div className="flex flex-wrap gap-2">
          {data.urgent.length + data.reply.length > 0 && <ClearButton className={PRIMARY} />}
          <SpeakButton text={data.briefing} />
        </div>
      </header>
      {error && <p className="text-rose">{error}</p>}
      <Reminders />
      {data.waiting > 0 && (
        <p role="status" className="text-mute">
          {data.waiting} {data.waiting === 1 ? "email waits" : "emails wait"} for a closer look.
        </p>
      )}
      <div className="grid grid-cols-1 gap-x-16 gap-y-10 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <div className="space-y-10">
          {lists.map(({ title, emails }) => (
            <Section key={title} title={title}>
              <EmailList emails={emails} onOpen={setOpened} onChanged={refresh} />
            </Section>
          ))}
          {nothing && !data.starting && <Empty>Nothing needs you right now.</Empty>}
        </div>
        <ComingUp data={data} />
      </div>
      {opened && (
        <EmailSheet email={opened} onChanged={refresh} onClose={() => setOpened(null)} />
      )}
    </div>
  )
}

const TodayPage = () => (useSession().user.mailbox === "none" ? <ConnectFirst /> : <Today />)

export default TodayPage
