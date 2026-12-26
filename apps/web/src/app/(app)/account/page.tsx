import Account from "@/components/Account"
import { problemText } from "@/lib/problems"

const Page = async ({ searchParams }: { searchParams: Promise<{ problem?: string }> }) => (
  <Account problem={problemText((await searchParams).problem)} />
)

export default Page
