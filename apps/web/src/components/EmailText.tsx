const LINK = /(https?:\/\/[^\s<>"]+)/g

function siteName(link: string): string {
  try {
    return new URL(link).hostname.replace(/^www\./, "")
  } catch {
    return link
  }
}

type EmailTextProps = { text: string; links: boolean }

/** The plain text of an email. Links show the site they go to, and stay dead in a likely scam. */
const EmailText = ({ text, links }: EmailTextProps) => (
  <div className="max-w-[68ch] animate-rise text-[1.0625rem] leading-relaxed whitespace-pre-wrap wrap-anywhere">
    {text
      .replace(/\n{3,}/g, "\n\n")
      .split(LINK)
      .map((part, index) =>
        index % 2 === 0 || !links ? (
          part
        ) : (
          <a
            key={index}
            href={part}
            title={part}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="font-semibold text-cyan underline underline-offset-4"
          >
            {siteName(part)}
          </a>
        )
      )}
  </div>
)

export default EmailText
