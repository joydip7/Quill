import type { Metadata, Viewport } from "next"
import type { ReactNode } from "react"
import "./globals.css"

export const metadata: Metadata = {
  title: "Quill, the inbox you can talk to",
  description:
    "Quill reads your email aloud, sorts it, tracks your job applications and writes replies. Just talk.",
}

export const viewport: Viewport = { themeColor: "#5c0a1f", viewportFit: "cover" }

const RootLayout = ({ children }: { children: ReactNode }) => (
  <html lang="en" suppressHydrationWarning>
    <body className="antialiased">{children}</body>
  </html>
)

export default RootLayout
