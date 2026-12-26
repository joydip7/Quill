# CYRA 📩
## A Voice-First AI Career & Autonomous Inbox Agent

CYRA is an AI-powered, career-centric email agent designed to transform traditional inbox management into an intelligent decision engine. It helps students and professionals prioritize important emails, extract actionable career insights, automate repetitive inbox tasks, and optimize cold outreach — all through a voice-first interface.

---

## 📚 Documentation & Architecture

This project follows a modular, agent-based architecture with clear separation between reasoning and execution.

The complete blueprint is available below:

| Document | Description |
|----------|------------|
| 📘 [Requirements Specification](.docs/requirement.md) | User stories, MVP scope, agent capabilities, safety constraints |
| 🏗️ [System Design](.docs/design.md) | Architecture diagram, Gmail API integration, LangGraph flow |

---

## 🚀 Key Features (MVP)

### 📥 Smart Email Prioritization Engine
- Automatically classifies emails into:
  - Urgent
  - Job/Internship
  - Promotional
  - Meetings
  - General
- Provides intelligent summary:
  > “You have 12 unread emails. 2 urgent. 3 job-related.”

### 🎓 Career Intelligence Mode
- Detects internship and job opportunities
- Extracts:
  - Role
  - Company
  - Deadline
  - Location
  - Stipend/Salary
  - Required skills
- Presents concise structured summaries

### 🤖 Autonomous Decision Mode
- Auto-archive promotional emails
- Star job-related emails
- Highlight urgent messages
- Suggest context-aware replies

### ✉️ Cold Email Optimizer
- Tone analysis
- Personalization score
- Spam probability
- Response likelihood prediction

### 🗣️ Voice-First Interface
- Speech-to-text input
- Text-to-speech output
- Fallback to text input

### 📊 Productivity Dashboard
- Emails auto-filtered
- Career opportunities detected
- Promotions removed
- Time saved metrics

---

## 🛡️ Safety & Privacy

- OAuth-based Gmail integration
- No permanent storage of email bodies
- Explicit confirmation before destructive actions
- Strict reasoning vs execution separation

---

## 🏗️ System Architecture Overview

User (Voice/Text)
↓
Intent Detection (LLM)
↓
Email Classification Engine
↓
LangGraph Agent Logic
↓
Execution Layer
↓
Gmail API
↓
Text + Voice Output

---

## 🛠️ Tech Stack

- **Web app:** Next.js, React, Tailwind CSS
- **Server:** Python, FastAPI, LangGraph
- **AI:** Groq (`openai/gpt-oss-120b` and two backup models), then Cloudflare Workers AI
- **Voice:** Deepgram for listening, the browser for speaking
- **Email:** Gmail API, or a built-in demo inbox
- **Data:** SQLite on a laptop, Postgres on a server

---

## 🚦 Status

Cyra is being built in stages. The [build plan](.docs/plan.md) lists them.

Stages 1 to 4 are built and run on your own computer:

- **Accounts:** a demo inbox, sign-in with Google, separate consent for Gmail, disconnect and delete.
- **Sorting:** new mail is sorted by itself into five kinds. One correction is remembered for that sender.
- **Today:** what needs you, who waits for a reply, and what is coming, on screen or read aloud.
- **Jobs:** a card for every opportunity that moves as emails arrive, reminders, and warnings about job scams.
- **Talk:** all of this by voice or typing, and emails that are sent only after you approve them. Change a draft by saying it ("the name is Priya", "undo") or tap it and type.
- **Clear my inbox:** go through what needs you, one email at a time, by voice.
- **Ask my inbox:** "When is my interview?" is answered from all your mail, with the email it came from.

Not built yet: putting it online, reminders while Cyra is closed, a briefing by email, and follow-up drafts.

---

## ▶️ Run it

You need Python 3.11 or newer and Node.js 22 or newer.

Server:

```bash
cd apps/api
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
.venv/bin/uvicorn --factory cyra.main:create_app --port 8000
```

Web app, in a second terminal:

```bash
cd apps/web
npm install
npm run dev
```

Open http://localhost:3000 and choose **Try the demo**. It needs no keys. Without a Groq key, Cyra sorts with simple rules and understands a few fixed commands. Keys go in `apps/api/.env`; restart the server after changing them.

Voice works in Chrome and Safari with the browser's own speech recognition. In Chrome, that sends your voice to Google. With a Deepgram key, Cyra uses Deepgram instead. Create that key with the **Member** role; with less, Deepgram refuses and Cyra goes back to the browser.

Tests: `.venv/bin/pytest` in `apps/api`, and `npm test` in `apps/web`.

How well the sorting works: `.venv/bin/python -m evals.sorting --ai` in `apps/api`.

### Free AI

Cyra can run without paying for AI. It asks these in turn, and moves on when one reaches its limit:

1. **Groq**, three models with about 100 free requests a day each.
2. **Cloudflare Workers AI**, about 220 sorted emails a day.
3. **Simple rules**, which need no AI and sort less accurately.

To add Cloudflare:

1. Create a free account at [Cloudflare](https://dash.cloudflare.com/sign-up). Stay on the free plan: it stops at the limit and never bills.
2. Open [Workers AI](https://dash.cloudflare.com/?to=/:account/ai/workers-ai) and choose **Use REST API**.
3. Create a Workers AI API token there and copy it, and copy the account ID.
4. Put them in `apps/api/.env` as `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`, and restart the server.
5. Check it, in `apps/api`: `.venv/bin/python -m evals.sorting --ai cloudflare`

Plain commands such as "next" or "read urgent emails" use no AI, and a sorted email is read aloud from its saved summary. Everyone shares the free limits, so each person gets 60 AI requests a day, of which sorting can use 40.

### Connect Google

1. In [Google Cloud](https://console.cloud.google.com), create a project and enable the **Gmail API**.
2. Set up the consent screen as **External**, and add your own address as a **test user**.
3. Add the scope `https://www.googleapis.com/auth/gmail.modify`.
4. Create an OAuth client of type **Web application**, with this redirect address:
   `http://localhost:3000/api/auth/google/callback`
5. Put the client id and secret in `apps/api/.env`, and make a `TOKEN_KEYS` value with the command written there.

While the project is in testing, Google asks test users to connect again every 7 days.

### On a server

Use Postgres (`DATABASE_URL`), run `python -m cyra.db.migrate` before each start, and run the worker on its own with `python -m cyra.worker` and `RUN_WORKER=false` for the API. Set `API_URL` for the web app when you build it.

---

## 🙏 Credits

Cyra is built on [Project_Cyra](https://github.com/DhruvBarthwal/Project_Cyra) by Dhruv Barthwal, used with permission.

---

## ⚠️ Usage Disclaimer

CYRA is an AI-powered productivity assistant.  
It does not replace professional communication judgment.  
All automated actions can be confirmed or overridden by the user.

---

## 🎯 Vision

Transforming inbox management from a passive notification stream into an intelligent, autonomous career decision system.
