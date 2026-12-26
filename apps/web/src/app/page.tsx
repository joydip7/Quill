import Hero from "@/components/Hero"
import { problemText } from "@/lib/problems"

const Page = async ({ searchParams }: { searchParams: Promise<{ problem?: string }> }) => (
  <Hero problem={problemText((await searchParams).problem)} />
)

export default Page
