import Link from "next/link"
import Orb from "./Orb"
import { PRIMARY } from "./ui"

/** What a page shows before it has anything to show. */
const PageState = ({ error }: { error: string | null }) => (
  <div className="grid justify-items-center gap-2 py-16 text-soft">
    <Orb phase={error ? "off" : "thinking"} className="size-40" />
    <p role="status">{error ?? "Loading..."}</p>
  </div>
)

export const Empty = ({ children }: { children: string }) => (
  <div className="grid justify-items-center gap-2 py-10 text-center text-lg text-soft">
    <Orb phase="off" className="size-40" />
    <p className="max-w-sm text-balance">{children}</p>
  </div>
)

export const ConnectFirst = () => (
  <div className="grid justify-items-center gap-4 px-4 py-10 text-center">
    <Orb phase="off" className="-mb-4 size-64" />
    <h1 className="text-4xl font-extrabold tracking-tight text-balance md:text-5xl">
      Connect your Gmail to begin
    </h1>
    <p className="pb-2 text-lg text-soft">Quill will sort your mail and find what needs you.</p>
    <Link href="/account" className={PRIMARY}>
      Go to Account
    </Link>
  </div>
)

export default PageState
