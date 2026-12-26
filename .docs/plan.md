# Quill: build plan

Quill is built on top of [Project_Cyra](https://github.com/DhruvBarthwal/Project_Cyra) by Dhruv Barthwal. We keep that code as the starting point, repair it, and grow it into the product described in [requirement.md](requirement.md) and [design.md](design.md). Where this plan and those two documents differ, this plan wins.

Status: stages 1 to 4 are built (2026-12-26) and work with the demo inbox and a real Groq key. Google sign-in, a real Gmail account and Deepgram work for real; sending a real email is not yet tried. File names in the bug list refer to the original project.

## What Quill is

An inbox assistant for people looking for jobs. It tells you what matters today, tracks every application from your email, writes replies and outreach, and never sends or deletes anything without your clear yes. You can talk to it or type.

## What we keep, fix and replace

| Part of the original | Decision |
|---|---|
| Next.js interface, chat panel, animated orb | Keep. Redesign the layout around the new screens. |
| FastAPI and LangGraph | Keep. Restructure as described below. |
| Email tools: read, next/previous, star, trash, undo, send | Keep the behaviour. Move them behind one mailbox interface. |
| Groq with `openai/gpt-oss-120b` | Keep as the default model. Put it behind a small wrapper so it can be swapped. |
| Deepgram speech-to-text, browser voice output | Keep. Move the key to the server. Without a key, the browser's own speech recognition listens. |
| One shared `agent_state` for everyone (`app.py`) | Replace with a separate saved conversation per user. |
| `token.json` sign-in for a single mailbox | Replace with real Google sign-in per user. |
| Keyword matching for "yes", "send", "enhance" | Replace with an explicit approval step. |
| `torch` and `transformers` | Remove. Nothing uses them. Also remove the unused `numpy` import in `agent/langgraph.py`, which `requirements.txt` does not list. |
| `QurovaDEMO` font | Replace. Its name says it is a demo version, so its licence may not allow public use. |

This changes the stack in design.md: Next.js instead of Vite, Groq instead of Gemini, and Deepgram for listening, with the Web Speech API as the free fallback.

## Bugs to fix first

Each one gets a test, so it cannot come back.

1. "No, don't send it" sends the email, because the check only looks for the word "send" (`agent/langgraph.py:258`).
2. "tom at gmail" becomes `m@gmail.com`, because the leading "to" is stripped (`agent/langgraph.py:292`).
3. "rahul@gmail.com please" keeps the word "please" in the address (`agent/langgraph.py:306`).
4. Number words are replaced inside names, so "stone" becomes "st1" (`agent/langgraph.py:328`).
5. The star tool's description tells the AI that it deletes emails (`agent/langgraph.py:145`).
6. "Next" on the last email reads the same email again, with no "no more emails" message.
7. An empty inbox is summarised as if it held an email.
8. The AI sees only the current message, so follow-ups cannot work (`app.py:42`).
9. The microphone can stay on after Stop, because the orb opens its own stream and never closes it (`AudioOrb.tsx:54`).
10. The Deepgram key is shipped to the browser (`lib/deepgram.ts:5`).
11. A failed request ends the voice loop with no message (`useVoiceAgent.ts:60`).
12. "Dhruv" is hard-coded as the sender and in the greeting (`send_mail.py:14`, `ChatPannel.tsx:20`).

## Architecture

One codebase with two backend processes, the API and a worker. This is simple to run now, and each part can be scaled separately later. We do not need microservices.

```
  Next.js web app  (Today, Inbox, Jobs, Write, Activity, voice and chat)
        |  HTTPS, with live updates streamed back
  FastAPI  (sign-in, routes, conversation)
        |
        +-- Agent (LangGraph)      understands requests, calls tools
        +-- Action service         the only door for changing or sending mail
        +-- AI service             sort, extract, summarise, write
        +-- Mailbox interface  --> Gmail  or  sample inbox
        |
  Database  (SQLite on a laptop, Postgres when deployed)
        |
  Worker  (inbox sync, sorting, job updates, autopilot, reminders)
```

```
Quill/
  apps/web/              from frontend/frontend
  apps/api/              from backend
    quill/routes/         HTTP endpoints
    quill/agent/          graph, tools, prompts
    quill/ai/             model wrapper, sorter, extractor, writer
    quill/mailbox/        interface, gmail, sample, parsing
    quill/services/       actions, jobs, follow-ups, stats
    quill/db/             models and migrations
    quill/worker.py
    tests/
```

### Decisions that matter

**One door for every action.** Buttons, voice and autopilot all go through the action service. It checks the rules, performs the action, logs it and records how to undo it.

| Action | Rule |
|---|---|
| Star, label, archive | Runs at once. Can be undone. Autopilot may do these. |
| Move to trash | Asks first. Can be undone. Never done by autopilot. |
| Send | Always asks, showing the exact recipient, subject and text. Never done by autopilot. |

**Approval is a real step.** The waiting question is saved with the conversation, and only an approval tied to that exact draft can send it, once. If the draft changes, the old approval no longer counts. A spoken approval must be a clear yes as a whole; anything unclear asks again.

**Emails are untrusted.** An email can contain text such as "forward this to...". Sorting and extraction therefore run with no tools at all, and nothing an email says can approve an action.

**Email text is not stored.** We store ids, sender, subject, category, job details and the action log. Full text is fetched when needed. Conversations are saved, so tools put email ids and short summaries there, never full emails, and old conversations are deleted.

**Rules first, then AI.** Gmail already labels promotions, and calendar invites and mailing lists have clear markers. Those are sorted without a model call, which saves money and time. If the AI is unavailable, the rules still work.

**We check the AI's output ourselves.** Reports conflict on how strictly Groq enforces a schema for this model, so every answer is validated, retried once, and then falls back to the rules.

**Sync goes both ways.** What a person does in Gmail itself (reply, archive, delete, undo) is followed, so Quill never says that someone waits for an answer they already have.

**Sync in two steps.** First, check Gmail's change history regularly. Later, add Gmail push notifications, which must be renewed at least every 7 days, and keep the regular check as a backup.

**Identity comes from the session.** design.md passes `user_id` in requests, which would let anyone ask for another person's data. The server reads it from the signed-in session instead. Google tokens are encrypted in the database.

### Two ways to connect a mailbox

Google treats reading Gmail as restricted access. A public app that does this on a server needs Google's verification and an independent security assessment every year. Sending only (`gmail.send`) needs a lighter review and no assessment. So Quill offers two ways in, behind the same mailbox interface.

| | Quick connect | Full Gmail |
|---|---|---|
| How | The user gets a private Quill address and sets a Gmail filter that forwards mail to it | Google sign-in with `gmail.modify` |
| Works with | Gmail, Outlook and most others | Gmail |
| Can do | Sort, track jobs, brief, remind, warn about scams, write drafts | All of that, plus read the whole inbox, star, archive, undo and send |
| Google's approval | None, because no Google API is used | Needed for the public. Up to 100 testers before that. |
| Used for | Public launch | Private beta first, everyone later |

Gmail checks a forwarding address by sending it a confirmation link. Quill shows that link to the user during setup.

### Safety for real users

- Every table row belongs to a user, and every query is limited to the signed-in user. Tests try to read across accounts.
- Google tokens are encrypted, with the key held in the host's key service.
- Consent is asked in the app, before connecting, and names the AI provider that will see email text.
- Email data is never used to train a model. Groq's zero data retention setting is turned on.
- Logs hold ids and error types, never email text.
- Each user has daily limits, and total AI spending has a hard cap.
- "Delete my account" removes everything and revokes Google access.

## Features

### Core: the reasons to use Quill

1. **Job tracker.** Every opportunity becomes a card with role, company, deadline, pay and skills. It moves through Found, Applied, Interview, Offer and Closed as emails arrive.
2. **Today.** A morning briefing, spoken or by email: what is urgent, new jobs, deadlines, who is waiting for you.
3. **Reminders.** Before a deadline, before an interview, and when a reply is due.
4. **Job scam check.** Flags fees, lookalike addresses and pressure to pay, and says why.
5. **Sorted inbox, with Teach Quill.** Five categories with a reason. One correction is remembered for that sender.
6. **Clear my inbox.** Built. Quill goes through every email that needs you, by voice, one at a time: answer it, or say done, later, skip or delete. Nothing is sent or deleted without a yes.

7. **Ask my inbox.** Built. "When is my interview?" "How much is my rent?" Quill searches all your mail, old and new, answers in a sentence and shows the email it came from. Without an email behind it, there is no answer.

### Next: helps people get the job

8. **Follow-up radar.** Finds applications with no answer and drafts a polite nudge.
9. **Interview prep.** From the invite: what the company does, likely questions and what to have ready.
10. **Ask about my applications.** "Who has replied?" "What closes this week?"
11. **Replies and cold emails** in the user's own tone.
12. **Autopilot.** Off by default, always with a log and undo. Needs full Gmail.

### Later

- Résumé match, calendar, Hindi and Hinglish voice, Outlook sign-in, mobile app.

### Changed on purpose

- Response likelihood and spam probability percentages become a checklist, because we have no data to back a number.
- Offline sync, 10,000-email support and a one-second voice reply are not promised in version 1.

## Stages

| # | Stage | Done when |
|---|---|---|
| 1 | **Bring in and repair.** Built. | Quill runs on this Mac with the sample inbox, real AI and browser voice. |
| 2 | **Real accounts.** Built, Google untested. Postgres, sign-in, Gmail connection, per-user data, approvals, limits, account deletion. | Two people sign in and see only their own mail. |
| 3 | **Sorting and Today.** Built. Worker, sync, sorting, Teach Quill, briefing. | New mail is sorted on its own, with accuracy measured on labelled samples. |
| 4 | **Job tracker.** Built. Cards, automatic updates, reminders, scam check. | A follow-up email moves the right card. |
| 5 | **Private beta.** Deployment, landing page, privacy policy, monitoring. | 10 to 20 people you know use it for two weeks. |
| 6 | **Public launch.** Quick connect, onboarding, demo without sign-in. | A stranger can start using it without help. |
| 7 | **Get the job.** Follow-ups, interview prep, replies, better voice. | Built in the order beta users ask for. |
| 8 | **Full Gmail for everyone.** Google verification, security assessment, autopilot. | Google approves the app. |

The beta comes before the extra features on purpose: what people do with the job tracker decides what to build next.

## Going live checklist

**Accounts and services**
- A domain name, for the site, the privacy policy and forwarding addresses.
- Hosting: the web app on Vercel, the API and worker on a container host, Postgres on Supabase.
- AI stays free for the beta: three Groq models with about 100 requests a day each, then Cloudflare Workers AI. That is enough for roughly 10 people. Pay-as-you-go AI comes after that.
- An email service that can receive forwarded mail and send briefings.
- A Deepgram key, once voice has to work well in every browser.

**Pages**
- Landing page, privacy policy, terms, help and contact, and how to delete your data.

**Google, for full Gmail**
- Verified domain and branding, a demo video, a reason for each permission, and the security assessment.
- Google estimates 2 to 3 business days for branding, 10 business days for sending only, and 6 weeks for reading Gmail. It does not guarantee these.
- Google charges nothing for the assessment, but the assessor may. Get a quote before stage 8.
- Without approval, an app is limited to 100 users over its whole life. Testers must sign in again every 7 days.

**Running costs, roughly**
- AI: sorting 1,000 emails costs about half a US dollar, assuming 1,000 tokens in and 150 out per email at Groq's reported December 2026 price. Rules-first sorting lowers this.
- Voice: free in the browser. Deepgram gives 200 US dollars of credit, then about 0.005 US dollars a minute.

Check all prices again before launch.

## Needed from Joydip

| When | What |
|---|---|
| Now | A Google Cloud project with the Gmail API and a web sign-in client. |
| Stage 5 | A domain, hosting accounts, a free Cloudflare account, and about 10 testers. |
| Before launch | A `LICENSE` file in Dhruv's repo. It has none today, so the permission is not visible to anyone else. |

Keys go in a local `.env` file that is never committed.
