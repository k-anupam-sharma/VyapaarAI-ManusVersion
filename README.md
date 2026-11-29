# Vyapaar AI — SME Business Intelligence Dashboard

Vyapaar AI is a business intelligence and management platform for Indian small and medium enterprises (SMEs). It brings sales analytics, inventory, collections, pricing, growth planning and supplier management into one responsive dashboard, with five AI agents built around them. Owner-authorized users can also start real **Bolna AI phone conversations** with three of those agents.

**Merchant AI Box** is the hardware side of the same platform: a Raspberry Pi 4 voice assistant that gives owners hands-free access to Vyapaar AI. It is not a separate product. In this repository it appears as a labeled browser simulation.

> **About the data in this repository:** every dashboard figure, name and transaction comes from an illustrative **synthetic demo dataset**. No real business records, customer/supplier contact details, credentials or private development history are included.

---

## Table of contents

1. [Features at a glance](#features-at-a-glance)
2. [The five AI agents](#the-five-ai-agents)
3. [System architecture](#system-architecture)
4. [How a voice call works](#how-a-voice-call-works)
5. [Owner sign-in flow](#owner-sign-in-flow)
6. [Call request validation](#call-request-validation)
7. [Call status lifecycle](#call-status-lifecycle)
8. [Growth Simulator model](#growth-simulator-model)
9. [Project structure](#project-structure)
10. [Getting started](#getting-started)
11. [Configuration](#configuration)
12. [API reference](#api-reference)
13. [Testing](#testing)
14. [Deployment](#deployment)
15. [Data and security safeguards](#data-and-security-safeguards)
16. [Current scope and limitations](#current-scope-and-limitations)
17. [Roadmap](#roadmap)

---

## Features at a glance

| Area | What it does | Status in this release |
| --- | --- | --- |
| Dashboard | KPI cards, revenue and gross-profit trends, collection analytics, top products, purchase vs. sales charts | Working (demo data) |
| Sales analytics | Weekly trends, category breakdown, searchable sale records, CSV export | Working (demo data) |
| Inventory | Stock levels, reorder thresholds, low/out-of-stock filters | Working (demo data) |
| Collections Agent | Receivables, overdue tracking, follow-up drafts, payment commitments, **Call Meera** | Live Bolna calling; outcomes stored in the browser |
| Price Advisor | Price-change history with volume/margin impact, research-brief preparation | Working; live competitor scraping (Anakin) not connected |
| Growth Simulator | What-if price and demand scenarios with revenue, gross profit and margin estimates | Working |
| Supplier Intelligence | Reliability scores, purchase spend, PO counts, supplier records, **Call Aarav** | Live Bolna calling |
| AI Advisor (Boss Agent) | Conversational assistant that routes questions to the right specialist; browser voice input/output | Rule-based preview |
| Merchant AI Box | Hardware interface concept, multilingual voice demo, simulated device session | Simulated |
| Settings & Help | Business profile, integration overview, voice-calling team, guidance | Working |

The app supports light and dark themes, global search (`Ctrl/⌘ + K`), and layouts for desktop, tablet and mobile. Currency uses Indian lakh/crore formatting.

---

## The five AI agents

The **AI Advisor** is the central orchestration agent. It keeps business context across the four specialists and hands each question to the right one. Three agents can also hold real phone conversations through Bolna AI.

```mermaid
flowchart TD
    Owner([SME owner]) -->|Asks a question by text or voice| Advisor
    Box([Merchant AI Box<br/>Raspberry Pi 4]) -.->|Same platform, hardware interface| Advisor

    Advisor{{"AI Advisor<br/>Boss Agent"}}
    Advisor -->|Pricing questions| Price["Price Advisor"]
    Advisor -->|What-if decisions| Growth["Growth Simulator"]
    Advisor -->|Vendor questions| Supplier["Supplier Intelligence"]
    Advisor -->|Payment follow-ups| Collect["Collections Agent"]

    Price --- Anakin[("Anakin<br/>competitor research")]
    Advisor --- Genie[("Databricks Genie<br/>analytics")]
    Advisor --- Eleven[("ElevenLabs<br/>advisor voice")]

    Collect ==>|Phone call| Meera["Meera<br/>Collections voice agent"]
    Supplier ==>|Phone call| Aarav["Aarav<br/>Supplier voice agent"]
    Sales["Sales analytics / ledger"] ==>|Phone call| Priya["Priya<br/>Ledger voice agent"]

    Meera --- Bolna[("Bolna AI<br/>voice calling")]
    Aarav --- Bolna
    Priya --- Bolna
```

| Agent | Purpose | Voice agent | Integration |
| --- | --- | --- | --- |
| Price Advisor | Compares competitor prices to support pricing decisions | — | Anakin (planned) |
| Growth Simulator | Estimates the impact of price/demand changes on revenue and gross profit | — | Built-in model |
| Supplier Intelligence | Organizes and analyzes supplier records and performance | **Aarav** | Bolna AI (live) |
| Collections Agent | Tracks overdue payments, follow-ups and commitments | **Meera** | Bolna AI (live) |
| AI Advisor | Orchestrates all agents and keeps shared business context | — | Databricks Genie, ElevenLabs (planned) |
| Sales / Ledger | Financial and ledger conversations | **Priya** | Bolna AI (live) |

---

## System architecture

The website has a dependency-free browser frontend (HTML, CSS and ES modules) and a small Python standard-library server. The server serves the static assets and a private same-origin API. Credentials stay on the server, and the browser never talks to Bolna directly.

```mermaid
flowchart LR
    subgraph Browser["Browser (public assets)"]
        UI["index.html + app.js<br/>navigation and interactions"]
        Pages["pages.js<br/>page renderers"]
        Charts["charts.js / icons.js<br/>SVG charts and icons"]
        Calls["voice-calls.js<br/>secure call dialog"]
        Local[("localStorage<br/>profile, scenarios,<br/>demo outcomes")]
        UI --> Pages --> Charts
        UI --> Calls
        UI <--> Local
    end

    subgraph Server["Python server (scripts/serve.py)"]
        Static["Safe static file serving<br/>public/ only, no listing"]
        Health["/health"]
        API["/api/* private routes"]
        Backend["call_backend.py<br/>auth, CSRF, validation,<br/>rate limits, idempotency"]
        Memory[("In-memory state<br/>call records, nonces,<br/>rate windows")]
        API --> Backend <--> Memory
    end

    subgraph External["External services"]
        Manus["Manus OAuth<br/>identity"]
        Bolna["Bolna AI API<br/>calls and executions"]
        Phone(["Recipient phone"])
    end

    Env[["Protected environment<br/>BOLNA_API_KEY, agent IDs,<br/>CALLS_OWNER_EMAIL, MANUS_*"]]

    UI -->|GET pages, assets,<br/>dashboard.demo.json| Static
    Calls -->|same-origin JSON| API
    Backend -->|verify identity| Manus
    Backend -->|POST /call, GET status| Bolna
    Bolna -->|telephony| Phone
    Env -.->|read at runtime| Backend
```

---

## How a voice call works

Opening a call dialog never places a call. A request reaches Bolna only after the owner is signed in and authorized, has entered a valid number, has given explicit consent and has clicked **Place call**.

```mermaid
sequenceDiagram
    autonumber
    actor Owner
    participant UI as Call dialog (voice-calls.js)
    participant API as Server API (call_backend.py)
    participant Manus as Manus OAuth
    participant Bolna as Bolna AI
    participant Phone as Recipient phone

    Owner->>UI: Click "Call Meera / Priya / Aarav"
    UI->>API: GET /api/calls/session
    API->>Manus: Verify session JWT and resolve identity
    Manus-->>API: openId, email
    API-->>UI: authenticated, authorized, configured, csrfToken
    Owner->>UI: Enter +country-code number, tick consent, click "Place call"
    UI->>API: POST /api/calls (agent, recipientPhone, consent, requestId) + CSRF header
    API->>API: Validate auth, CSRF, body, E.164, rate limit, idempotency
    API->>Bolna: GET /v2/agent/{id} (read-only carrier check)
    Bolna-->>API: provider (e.g. Vobiz or trunk)
    API->>Bolna: POST /call (agent_id from protected env)
    Bolna-->>API: execution_id, status = queued
    API-->>UI: executionId, status
    Bolna->>Phone: Outbound call
    Phone-->>Owner: Phone rings, conversation with the agent
    loop Every 5 seconds until a final status (max 15 minutes)
        UI->>API: GET /api/calls/{executionId}
        API->>Bolna: GET /executions/{id} (cached for 5 s)
        API-->>UI: Sanitized status and duration only
    end
```

**Agent mapping.** The browser sends only a role key (`collections`, `ledger` or `supplier`). The server maps that key to the real Bolna agent ID from a protected environment variable, so arbitrary agent IDs cannot be injected from the browser.

---

## Owner sign-in flow

Calling is limited to the configured project owner. Sign-in uses Manus OAuth with a single-use state nonce tied to the browser.

```mermaid
flowchart TD
    A(["Owner clicks Sign in securely"]) --> B["Browser POST /api/oauth/start<br/>body: window.location.origin"]
    B --> C{"Origin header matches<br/>the requested origin?"}
    C -- No --> X1["403 Rejected"]
    C -- Yes --> D["Server creates a nonce and a<br/>signed, short-lived HttpOnly state cookie"]
    D --> E["Redirect to Manus /app-auth<br/>appId, redirectUri, state"]
    E --> F["Owner signs in with Manus"]
    F --> G["GET /api/oauth/callback<br/>with code and state"]
    G --> H{"State matches the signed cookie,<br/>not expired, nonce unused?"}
    H -- No --> X2["400 Invalid or expired state"]
    H -- Yes --> I["Consume nonce once, then exchange code<br/>via ExchangeToken"]
    I --> J["GetUserInfo returns openId and email"]
    J --> K["Issue webdev_app_session<br/>HS256 JWT, 12 h, HttpOnly, Secure"]
    K --> L["Redirect to fixed path /settings"]
    L --> M{"Verified email matches<br/>CALLS_OWNER_EMAIL?"}
    M -- Yes --> N(["Calling unlocked:<br/>CSRF token issued"])
    M -- No --> O(["Signed in, but calling<br/>stays disabled"])
```

Each request re-verifies the session cookie: the HS256 signature with `MANUS_JWT_SECRET`, the expiry, `appId == MANUS_PROJECT_ID`, and an `openId` confirmed through `GetUserInfoWithJwt`. Resolved identities are cached for up to 5 minutes.

---

## Call request validation

Every `POST /api/calls` goes through these checks in order. Any failure stops the request before Bolna is contacted.

```mermaid
flowchart TD
    S([POST /api/calls]) --> A{"JSON content type,<br/>body under 16 KB?"}
    A -- No --> E415["415 / 413 / 411"]
    A -- Yes --> B{"Valid session cookie<br/>and verified identity?"}
    B -- No --> E401["401 Sign in again"]
    B -- Yes --> C{"Email matches<br/>CALLS_OWNER_EMAIL?"}
    C -- No --> E403a["403 Not authorized"]
    C -- Yes --> D{"Valid session-bound<br/>CSRF token?"}
    D -- No --> E403b["403 Invalid token"]
    D -- Yes --> F{"Only allowed fields, known agent,<br/>E.164 numbers, consent = true,<br/>UUID v4 requestId?"}
    F -- No --> E400["400 Invalid request"]
    F -- Yes --> G{"Agent ID and API key<br/>configured?"}
    G -- No --> E503["503 Agent not configured"]
    G -- Yes --> H{"Read-only agent config:<br/>trunk carrier?"}
    H -- "Lookup failed" --> E503b["503 Fail closed"]
    H -- "Trunk without caller number" --> E400b["400 Caller number required"]
    H -- "OK" --> I{"requestId seen before?"}
    I -- "Same details" --> R["Return the original result<br/>(no second call)"]
    I -- "Different details" --> E409["409 Conflict"]
    I -- New --> J{"Under 5 per minute and 20 per hour,<br/>and 30 s recipient cooldown passed?"}
    J -- No --> E429["429 Rate limited"]
    J -- Yes --> K["POST Bolna /call once<br/>(no automatic retry)"]
    K -- "Accepted" --> OK(["200: executionId, status"])
    K -- "Timeout or 5xx" --> U["502: outcome uncertain,<br/>request locked, check Bolna history"]
    K -- "4xx" --> RJ["502: provider rejected"]
```

---

## Call status lifecycle

The UI polls the server, which returns only allowlisted fields: execution ID, status, whether the status is final, and duration. Transcripts, recordings, raw provider errors and agent configurations are never sent to the browser.

```mermaid
stateDiagram-v2
    [*] --> queued: Bolna accepts the request
    queued --> initiated: Dialing
    initiated --> ringing: Phone ringing
    ringing --> in_progress: Answered
    in_progress --> call_disconnected: Hang-up
    call_disconnected --> completed: Finalized
    ringing --> no_answer
    ringing --> busy
    queued --> failed
    initiated --> failed
    queued --> balance_low: Insufficient balance
    in_progress --> error
    queued --> canceled
    in_progress --> stopped
    completed --> [*]
    no_answer --> [*]
    busy --> [*]
    failed --> [*]
    balance_low --> [*]
    error --> [*]
    canceled --> [*]
    stopped --> [*]
```

`call-disconnected` is **not** a final status, because Bolna is still finalizing the call. Final statuses are `completed`, `no-answer`, `busy`, `failed`, `canceled`, `stopped`, `error` and `balance-low`. Polling stops at a final status or after 15 minutes.

---

## Growth Simulator model

The simulator uses a transparent formula. Unit costs and product mix stay fixed; taxes, operating expenses, supply constraints and payment timing are excluded.

```mermaid
flowchart LR
    B["Baseline revenue R<br/>and COGS C"] --> M
    P["Price change p%<br/>(-30% to +30%)"] --> M
    D["Demand change d%<br/>(-50% to +50%)"] --> M
    M["Scenario revenue =<br/>R x (1+p) x (1+d)<br/><br/>Scenario COGS =<br/>C x (1+d)"] --> GP["Gross profit =<br/>revenue - COGS"]
    GP --> MG["Margin =<br/>gross profit / revenue"]
    MG --> S[("Save scenario<br/>in browser")]
```

Presets cover common decisions (−20%, −10%, 0, +10%, +20%). Saved scenarios can be reloaded or cleared, and they stay in the browser.

---

## Project structure

```text
VyapaarAI-ManusVersion/
├── Dockerfile                  # Production container (Python 3.12 slim, unprivileged user)
├── package.json                # npm scripts: start, check, test:calls
├── README.md
├── .gitignore                  # Blocks secrets, raw exports, databases, private JSON
├── public/                     # Everything the browser can load
│   ├── index.html              # App shell, sidebar navigation, dialogs
│   ├── app.js                  # Routing, state, interactions, AI Advisor logic
│   ├── pages.js                # Page renderers for all 11 routes
│   ├── charts.js               # SVG line/donut charts, formatting, HTML escaping
│   ├── icons.js                # Shared inline SVG icon set
│   ├── voice-calls.js          # Secure call dialog, sign-in, status polling
│   ├── styles.css              # Responsive light/dark design system
│   ├── calls.css               # Call dialog styles
│   ├── manus-routes.json       # Route manifest
│   ├── assets/vyapaar-logo.png
│   └── data/dashboard.demo.json  # Synthetic demo dataset (only data file)
└── scripts/
    ├── serve.py                # HTTP server: safe static files, SPA routes, private API
    ├── call_backend.py         # OAuth, sessions, CSRF, validation, Bolna integration
    ├── generate_demo.py        # Regenerates the synthetic dataset (no external inputs)
    ├── check.mjs               # Frontend render, privacy and calculation checks
    └── test_calls.py           # Backend security tests (all network calls mocked)
```

### Application routes

| Route | Page |
| --- | --- |
| `/` | Dashboard overview |
| `/sales` | Sales analytics (Call Priya) |
| `/inventory` | Inventory |
| `/collections` | Collections Agent (Call Meera) |
| `/advisor` | AI Advisor (all three voice agents) |
| `/pricing` | Price Advisor |
| `/growth` | Growth Simulator |
| `/suppliers` | Supplier Intelligence (Call Aarav) |
| `/merchant-box` | Merchant AI Box |
| `/settings` | Settings and integrations (all three voice agents) |
| `/help` | Help and resources |

---

## Getting started

### Requirements

- Python 3.10 or newer (standard library only, no `pip install` needed)
- Node.js 18 or newer, used only for the checks (no npm packages needed)

### Run locally

```bash
git clone https://github.com/k-anupam-sharma/VyapaarAI-ManusVersion.git
cd VyapaarAI-ManusVersion
npm start            # same as: python3 scripts/serve.py
```

Open `http://localhost:3000`. Set `PORT` to use a different port. All dashboard pages work without any configuration. Voice calling stays disabled until the environment variables below are set and the owner signs in.

### Regenerate the demo data

```bash
python3 scripts/generate_demo.py
```

This rewrites `public/data/dashboard.demo.json` with fictional sample values. It never reads external files.

---

## Configuration

All values are read from environment variables when the server runs. Never put them in source files, `.env` files committed to Git, or browser code.

| Variable | Required for | Description |
| --- | --- | --- |
| `PORT` | Server | Listening port (default `3000`) |
| `BOLNA_API_KEY` | Calling | Server-only Bolna API key |
| `BOLNA_AGENT_ID_COLLECTIONS` | Calling | Bolna agent ID for Meera (Collections) |
| `BOLNA_AGENT_ID_LEDGER` | Calling | Bolna agent ID for Priya (Ledger/Sales) |
| `BOLNA_AGENT_ID_SUPPLIER` | Calling | Bolna agent ID for Aarav (Suppliers) |
| `CALLS_OWNER_EMAIL` | Calling | Only this verified email can place calls |
| `MANUS_PROJECT_ID` | Sign-in | OAuth client/app ID (supplied by the platform) |
| `MANUS_OAUTH_PORTAL_URL` | Sign-in | OAuth authorization base URL (supplied by the platform) |
| `MANUS_OAUTH_API_URL` | Sign-in | Token exchange and identity API (supplied by the platform) |
| `MANUS_JWT_SECRET` | Sign-in | HS256 signing secret for sessions, CSRF and OAuth state (supplied by the platform) |

**Telephony provider.** The current Bolna agents use their existing carrier configuration (verified as **Vobiz**). The app never changes the carrier. If an agent is configured for a SIP **trunk** (for example Vonage), the server requires the calling-from number registered on that trunk and rejects calls without it.

---

## API reference

All API responses use `Cache-Control: no-store, private`. API routes are same-origin only: there is no CORS, and unknown `/api/*` paths return JSON `404` instead of the HTML app.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | None | Readiness check, returns `{"status":"ok"}` |
| `GET` | `/api/calls/session` | Optional | Sign-in, authorization and configuration state; includes `csrfToken` only for the authorized owner |
| `POST` | `/api/calls` | Owner + CSRF | Start one outbound call |
| `GET` | `/api/calls/{executionId}` | Owner | Sanitized status for a call started by this owner |
| `POST` | `/api/oauth/start` | None | Returns the Manus sign-in URL and sets the state cookie |
| `GET` | `/api/oauth/callback` | State cookie | Completes sign-in and redirects to `/settings` |

**Start a call**

```http
POST /api/calls
Content-Type: application/json
X-Vyapaar-CSRF: <token from /api/calls/session>

{
  "agent": "collections",
  "recipientPhone": "+919876543210",
  "fromPhone": "",
  "consent": true,
  "requestId": "3f1c2a4e-8b7d-4c2a-9e1f-5a6b7c8d9e0f"
}
```

```json
{ "executionId": "…", "status": "queued", "agent": "collections" }
```

**Check status**

```json
{ "executionId": "…", "status": "in-progress", "terminal": false, "duration": 42 }
```

`agent` must be `collections`, `ledger` or `supplier`. Phone numbers must be in E.164 format (`+` followed by 8–15 digits). `fromPhone` can be empty for the current Vobiz configuration.

---

## Testing

```bash
npm run check        # Frontend syntax, renders all 11 pages, privacy and calculation checks
npm run test:calls   # 16 backend security tests, with all external HTTP mocked
```

The backend tests use fake credentials and never place real calls. They cover:

- missing, expired, tampered and wrong-app session tokens
- owner email allowlisting (case-insensitive) and denial of other accounts
- missing CSRF tokens and missing consent
- invalid numbers, unknown agents and injected fields
- the exact allowlisted payload sent to Bolna
- Vobiz vs. trunk caller-number rules, and failing closed when the agent lookup fails
- idempotent replays, and rejection of changed details for the same `requestId`
- uncertain outcomes being locked and never retried automatically
- recipient cooldowns and per-minute rate limits
- owner-scoped, sanitized status (no transcripts or recordings)
- OAuth origin binding, tamper rejection, one-time state use and the fixed redirect
- path traversal and symlink escapes, and API routes never falling back to the HTML app

---

## Deployment

The included `Dockerfile` runs the same server as an unprivileged user:

```bash
docker build -t vyapaar-ai .
docker run -p 3000:3000 \
  -e BOLNA_API_KEY=... \
  -e BOLNA_AGENT_ID_COLLECTIONS=... \
  -e BOLNA_AGENT_ID_LEDGER=... \
  -e BOLNA_AGENT_ID_SUPPLIER=... \
  -e CALLS_OWNER_EMAIL=... \
  vyapaar-ai
```

Use `/health` as the readiness probe. Pass secrets when the container starts, not when the image is built. On Manus WebDev, the project runs as a server deployment, the platform supplies the `MANUS_*` values, and the Bolna values are stored as protected project secrets.

```mermaid
flowchart LR
    Code["Git repository"] --> Build["Docker image build<br/>(no secrets)"]
    Build --> Run["Container start"]
    Secrets[["Protected runtime secrets"]] -.-> Run
    Run --> Probe{"GET /health<br/>returns 200?"}
    Probe -- Yes --> Live(["Serving traffic"])
    Probe -- No --> Fix["Check logs and fix"]
```

---

## Data and security safeguards

```mermaid
flowchart TD
    Raw[("Private business data<br/>CSV / XLSX / DB")] -.->|Never committed| X(("Excluded"))
    Keys[("API keys, agent IDs,<br/>owner email")] -.->|Runtime env only| Server
    Gen["generate_demo.py"] --> Demo[("dashboard.demo.json<br/>fictional, no contacts")]
    Demo --> Browser["Public dashboard"]
    Server["Python server"] -->|Sanitized status only| Browser
    Ignore[".gitignore blocks<br/>secrets, exports, databases,<br/>private JSON"] --> Repo["Public repository"]
    Check["check.mjs privacy checks"] --> Repo
```

- **Synthetic data only:** the frontend loads only `dashboard.demo.json`. Sample customers and suppliers have generic names and blank contact fields, and the tests enforce this.
- **No secrets in the browser:** browser files never reference credential variables, and a check fails the build if a Bolna key pattern appears.
- **Defense in depth on calls:** owner allowlist, session-bound CSRF, strict schemas, explicit consent, rate limits, cooldowns, idempotency and no automatic redials.
- **Minimal disclosure:** call status returns no transcripts, recordings, raw errors or agent configuration. Server logs never record request paths or OAuth codes.
- **Safe static serving:** only files inside `public/` are served. Directory listings, hidden files, traversal and symlink escapes are blocked.

---

## Current scope and limitations

- **Call state is in memory.** Call records, deduplication and OAuth nonces reset when the server restarts and are not shared between instances. After an uncertain result, check Bolna call history before trying again.
- **Calls do not update records.** Demo follow-up outcomes are saved only in the browser. A call never marks an invoice as paid or changes supplier data.
- **AI Advisor is rule-based.** It routes topics using the demo data. It does not use a live LLM, Databricks Genie or ElevenLabs. Browser speech depends on device support.
- **Price Advisor shows history only.** Live competitor research needs the Anakin integration, and the app never invents competitor prices.
- **Merchant AI Box is simulated.** Raspberry Pi firmware, pairing and audio hardware are not included.
- **Calls are billable.** Bolna and carrier charges apply, and outbound calling depends on the provider account's balance and configuration.

---

## Roadmap

- Durable call records and Bolna outcome webhooks, using a database instead of memory
- Updating collections status and payment commitments automatically from call outcomes
- Live Databricks Genie analytics over the owner's own data
- Anakin-powered competitor price research with source links and timestamps
- ElevenLabs conversational voice for the AI Advisor
- Merchant AI Box firmware and device pairing on Raspberry Pi 4
- Multilingual voice support across Hindi, Marathi, Tamil, Telugu and English

---

*Made for the way India does business.*
