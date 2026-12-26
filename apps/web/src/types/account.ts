export type User = {
  name: string
  email: string | null
  timezone: string
  mailbox: "demo" | "gmail" | "reconnect" | "none"
}

export type Status = {
  google: boolean
  ai: boolean
  voice: boolean
  user: User | null
}
