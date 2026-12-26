/** What went wrong while signing in or connecting, by the code the server puts in the link. */
const PROBLEMS: Record<string, string> = {
  expired: "Please sign in again.",
  cancelled: "Sign-in was cancelled. You can try again.",
  google: "Google didn't finish the sign-in. Please try again.",
  "no-gmail": "Gmail wasn't connected. On Google's screen, tick the box that allows Gmail.",
  "wrong-account": "That is a different Google account. Choose the one you signed in with.",
}

export const problemText = (code: string | undefined) => (code ? PROBLEMS[code] : undefined)
