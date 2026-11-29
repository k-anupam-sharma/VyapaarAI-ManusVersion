# Vyapaar AI — Android App

**An AI business partner for Indian SMEs, in your pocket.** This branch contains the native Android app for Vyapaar AI and the FastAPI backend it talks to. The app turns a shop's sales, inventory, supplier and receivables data into decisions. It brings together five specialist AI agents and one Boss Agent you can talk to, and it can place real AI voice calls to collect dues, follow up with suppliers, or walk the owner through pending ledger entries.

> **Branches in this repository**
> - [`webapp`](../../tree/webapp): the responsive web dashboard (Python server, HTML/CSS/JS).
> - **`mobile-app`** (this branch): the native Android app (Kotlin + Jetpack Compose) and its FastAPI backend.
>
> Both are front ends for the same Vyapaar AI platform and agent team. **Merchant AI Box**, a Raspberry Pi 4 voice device, is planned as a third interface.

Built for a hackathon. Kotlin 2.0 · Jetpack Compose (Material 3) · Retrofit/OkHttp · Python FastAPI · Databricks · Anakin · Bolna AI · ElevenLabs.

## Download the APK

The latest build is on the [Releases page](../../releases/latest) (`VyapaarAI-debug.apk`, v1.0-hackathon). A copy is also kept in this branch at [`release/VyapaarAI-debug.apk`](release/VyapaarAI-debug.apk).

- **Package:** `com.vyapaar.ai` · **Version:** 1.0-hackathon (code 1) · **Android:** 8.0+ (minSdk 26, targetSdk 35)
- **SHA-256:** `48ff53adfa5bf7dab8d3154902e3d15aaf6a69ca7bdbd31983f18860d4841225`
- This is a **debug build**. To install it, allow installs from unknown sources on your phone. It is signed with a debug key, not a Play Store key.
- By default the app expects the backend at `http://192.168.1.92:8000/`. Run the backend (see [Getting started](#getting-started)) and set the **Server URL** on the login screen (or **Backend URL** in the Advisor settings) to your machine's address.

---

## Table of contents

1. [What the app does](#what-the-app-does)
2. [The agents](#the-agents)
3. [Platform overview](#platform-overview)
4. [App architecture](#app-architecture)
5. [Screens and navigation](#screens-and-navigation)
6. [Backend architecture](#backend-architecture)
7. [Data source selection](#data-source-selection)
8. [Voice calls with Bolna](#voice-calls-with-bolna)
9. [AI Advisor: chat routing](#ai-advisor-chat-routing)
10. [AI Advisor: live voice](#ai-advisor-live-voice)
11. [Price Advisor](#price-advisor)
12. [Growth Simulator](#growth-simulator)
13. [Approvals](#approvals)
14. [Dataset and date alignment](#dataset-and-date-alignment)
15. [Repository layout](#repository-layout)
16. [Getting started](#getting-started)
17. [Configuration](#configuration)
18. [Backend API reference](#backend-api-reference)
19. [Security model](#security-model)
20. [Known limitations](#known-limitations)
21. [Roadmap](#roadmap)
22. [Tech stack](#tech-stack)

---

## What the app does

| Area | What the owner gets |
| --- | --- |
| **Dashboard** | Revenue, gross profit, pending collections and low-stock KPIs, with daily/weekly/all-period views, comparisons with the previous period, a sales chart and top products |
| **Agents hub** | Every agent, its status (online/offline) and the technology behind it |
| **AI Advisor** | Text chat that routes questions to the right agent, plus a live voice conversation (ElevenLabs) |
| **Price Advisor** | Live competitor price search for a product, with min/avg/max, % gap from your price, and source links |
| **Growth Simulator** | A ±x% price what-if for all products or one category, using demand elasticity from your own price history |
| **Suppliers** | Reliability, spend, purchase orders, low-stock items, interaction history and **Call via Aarav** |
| **Collections** | Overdue invoices ranked by urgency and risk, customer risk profile, follow-up history and **Call via Meera** |
| **Ledger** | Books summary (sales, purchases, expenses, net), pending entries and **Ask Priya to call me** |
| **Calls centre** | Every Bolna call tracked live until it finishes, with status, transcript, extracted data and recording link |
| **Approvals** | Actions proposed by agents that need the owner's approval or rejection |
| **Profile** | Business details, backend URL, data source and integration status |

---

## The agents

```mermaid
flowchart TD
    Owner([SME owner]) -->|Types or talks| Advisor{{"AI Advisor<br/>Boss Agent"}}
    Box([Merchant AI Box<br/>planned]) -.-> Advisor

    Advisor -->|"competitor / market price"| Price["Price Advisor"]
    Advisor -->|"what if +10%?"| Growth["Growth Simulator"]
    Advisor -->|"supplier, PO, stock"| Supplier["Supplier Intelligence"]
    Advisor -->|"payments, dues, udhaar"| Collect["Collection Agent"]
    Advisor -->|"ledger, khata, hisab"| Ledger["Ledger Agent"]
    Advisor -->|"approvals"| Appr["Approvals queue"]

    Price --- Anakin[("Anakin<br/>web search")]
    Growth --- Data[("Business data<br/>Databricks or dataset")]
    Advisor --- Eleven[("ElevenLabs<br/>Conversational AI")]

    Supplier ==>|Call| Aarav["Aarav<br/>Bolna voice agent"]
    Collect ==>|Call| Meera["Meera<br/>Bolna voice agent"]
    Ledger ==>|Call| Priya["Priya<br/>Bolna voice agent"]
```

| Agent | What it does | Powered by |
| --- | --- | --- |
| **AI Advisor (Boss Agent)** | Understands the question, delegates to the right specialist, and answers with real numbers. Voice mode is a live, streamed conversation. | ElevenLabs Conversational AI + backend router |
| **Price Advisor** | Searches the web for competitor prices, extracts only prices that actually appear in the results, and compares them with your price | Anakin |
| **Growth Simulator** | What-if on your real sales: change the price by ±x% and see estimated revenue, gross profit and margin. Results are always labeled as estimates and list their assumptions. | Business data |
| **Supplier Intelligence: Aarav** | Supplier performance and purchase-order follow-up calls | Bolna voice agent |
| **Collection Agent: Meera** | Overdue invoices by risk, and payment follow-up calls | Bolna voice agent |
| **Ledger Agent: Priya** | Books summary and pending entries. Priya calls the owner to update the books. | Bolna voice agent |

---

## Platform overview

The Android app holds **no API keys**. It only knows the backend URL, and the backend makes every call to an external service.

```mermaid
flowchart LR
    subgraph Phone["Android phone"]
        App["Vyapaar AI app<br/>Kotlin · Jetpack Compose"]
    end

    subgraph PC["Backend (owner's PC or server)"]
        API["FastAPI backend<br/>holds all API keys (.env)"]
        State[("backend/state/<br/>users, calls, approvals,<br/>research history")]
        DS[("datasets/aligned/<br/>local CSV data")]
        API <--> State
        API --> DS
    end

    subgraph Cloud["External services"]
        DB[("Databricks<br/>SQL Statements API")]
        AN["Anakin<br/>/v1/search"]
        BO["Bolna AI<br/>/call · /executions"]
        EL["ElevenLabs<br/>Conversational AI"]
    end

    Callee(["Customer / supplier / owner phone"])

    App -->|"HTTP JSON (Retrofit)"| API
    API -->|"optional live data"| DB
    API --> AN
    API --> BO
    BO -->|"real phone call"| Callee
    BO -.->|"status webhook"| API
    API -->|"voice session URL"| App
    App <-->|"WebSocket audio<br/>(no key in app)"| EL
```

---

## App architecture

The app follows **MVVM** with a small manual dependency container. Screens observe ViewModel state, and all network calls go through one repository that turns errors into readable messages.

```mermaid
flowchart TD
    subgraph UI["UI layer (Jetpack Compose + Material 3)"]
        Screens["Screens<br/>Login, Dashboard, Agents, Advisor,<br/>Price, Growth, Suppliers, Collections,<br/>Ledger, Calls, Approvals, Profile"]
        Comp["Components<br/>header, KPI cards, chips,<br/>band chart, pill bottom nav, state boxes"]
        Theme["Theme<br/>colors, Plus Jakarta Sans"]
        Screens --> Comp --> Theme
    end

    subgraph VM["State layer"]
        VMs["ViewModels<br/>LoginViewModel, AdvisorViewModel,<br/>PriceViewModel, GrowthViewModel,<br/>CallSheetViewModel, ApprovalsViewModel,<br/>LoaderViewModel"]
        UiState["UiState<br/>Loading / Success / Error"]
        VMs --> UiState
    end

    subgraph Data["Data layer"]
        Container["AppContainer<br/>(created in VyapaarApp)"]
        Session["SessionStore<br/>SharedPreferences:<br/>user, base URL, test phone"]
        Repo["VyapaarRepository<br/>Result + friendly errors"]
        Api["VyapaarApi<br/>Retrofit + Gson + OkHttp"]
        Voice["ElevenLabsVoice<br/>OkHttp WebSocket,<br/>AudioRecord / AudioTrack"]
        Container --> Session
        Container --> Repo --> Api
    end

    Screens --> VMs
    VMs --> Repo
    VMs --> Session
    VMs --> Voice
    Api -->|HTTP| Backend[("FastAPI backend")]
    Voice -->|WebSocket| EL[("ElevenLabs")]
```

**Error handling.** `VyapaarRepository.call { … }` wraps every request and maps failures to messages the owner can act on: the backend's `detail` message, "Can't reach the Vyapaar backend… same Wi-Fi?", or "The backend took too long to respond".

---

## Screens and navigation

The app opens on **Login** the first time, then goes to **Home**. Five tabs sit in a floating pill bottom navigation bar, and agent screens open from Home, Agents or the Advisor.

```mermaid
flowchart TD
    Start([App launch]) --> HasUser{"Saved user<br/>in SessionStore?"}
    HasUser -- No --> Login["Login<br/>name, email, business,<br/>server URL"]
    HasUser -- Yes --> Home
    Login --> Home

    subgraph Tabs["Bottom navigation"]
        Home["Home<br/>Dashboard"]
        Agents["Agents"]
        Advisor["Advisor<br/>Chat / Voice"]
        Calls["Calls"]
        Profile["Profile"]
    end

    Home --> Agents
    Agents --> Price["Price Advisor"]
    Agents --> Growth["Growth Simulator"]
    Agents --> Suppliers["Suppliers"]
    Agents --> Collections["Collections"]
    Agents --> Ledger["Ledger"]
    Suppliers --> SupDetail["Supplier detail<br/>supplier/{id}"]
    Collections --> ColDetail["Collection detail<br/>collection/{id}"]
    Home --> Approvals["Approvals"]
    Advisor -.->|"answer links"| Agents

    SupDetail -->|"Call via Aarav"| Sheet["Call confirmation sheet"]
    ColDetail -->|"Call via Meera"| Sheet
    Ledger -->|"Ask Priya to call me"| Sheet
    Sheet -->|"Confirm & call"| Calls
    Profile -->|Logout| Login
```

---

## Backend architecture

`backend/app/main.py` is a single FastAPI application. It loads data once at startup, indexes it in memory, and saves user actions as small JSON files in `backend/state/`.

```mermaid
flowchart LR
    Req["HTTP request<br/>from app"] --> Routes

    subgraph Routes["FastAPI routes"]
        R1["health · meta · auth"]
        R2["dashboard · agents · products"]
        R3["price-advisor"]
        R4["growth"]
        R5["suppliers · collections · ledger"]
        R6["approvals"]
        R7["calls · webhooks"]
        R8["advisor session · context · chat"]
    end

    subgraph Core["Core"]
        Cfg["load_env()<br/>backend/.env"]
        Data["Data class<br/>tables + indexes,<br/>unit cost per product"]
        Store["jload / jsave<br/>backend/state/*.json"]
    end

    R2 --> Data
    R3 --> Anakin[("Anakin")]
    R3 --> Store
    R4 --> Data
    R5 --> Data
    R6 --> Store
    R7 --> Bolna[("Bolna")]
    R7 --> Store
    R8 --> Eleven[("ElevenLabs")]
    R8 -->|"routes to"| R2 & R3 & R4 & R5 & R6
    Cfg -.-> Routes
```

**Cost basis.** Gross profit uses each product's weighted-average purchase cost (total PO spend ÷ total quantity ordered).

---

## Data source selection

At startup the backend uses live Databricks data if it's configured, and otherwise falls back to the local date-aligned dataset. `/api/health` and the app's Profile screen always show which source is in use.

```mermaid
flowchart TD
    S([Backend starts]) --> Q{"DATABRICKS_HOST, TOKEN,<br/>WAREHOUSE_ID, CATALOG,<br/>SCHEMA all set?"}
    Q -- Yes --> Try["Read all 17 tables via the<br/>Databricks SQL Statements API"]
    Try -- Success --> Live(["source = databricks"])
    Try -- Error --> FB["Fall back to datasets/aligned<br/>and record the reason"]
    Q -- No --> Local["Read datasets/aligned/*.csv"]
    FB --> LocalOut(["source = local-aligned-dataset"])
    Local --> LocalOut
    Live --> Index["Index products, customers,<br/>suppliers, inventory, risk;<br/>compute unit costs"]
    LocalOut --> Index
    Index --> Ready(["Serving API"])
```

Data can be reloaded without restarting by calling `POST /api/admin/reload`.

---

## Voice calls with Bolna

Each call goes through two steps. The app first shows a **preview** of exactly what the agent will be told, and a call is placed only after the owner taps **Confirm & call**.

```mermaid
sequenceDiagram
    autonumber
    actor Owner
    participant App as Android app
    participant API as FastAPI backend
    participant Bolna as Bolna AI
    participant Phone as Recipient phone

    Owner->>App: Tap "Call via Meera / Aarav" or "Ask Priya to call me"
    App->>API: POST /api/calls/preview (purpose, target_id, phone)
    API->>API: Build agent variables from the invoice, PO or ledger
    API-->>App: Agent name, variables, do-not-dial warning
    App-->>Owner: Bottom sheet: "What the agent will know"
    Owner->>App: Enter own number (+91...), tap "Confirm & call"
    App->>App: Validate E.164 format
    App->>API: POST /api/calls (confirm = true)
    API->>API: Check confirmation, E.164, dataset do-not-dial list, agent configured
    API->>Bolna: POST /call (agent_id, recipient, user_data, from number)
    Bolna-->>API: execution_id, queued
    API-->>App: Call record (QUEUED)
    App->>App: Open the Calls tab
    Bolna->>Phone: Outbound AI call
    loop Every 5 s while a call is active
        App->>API: GET /api/calls
        API->>Bolna: GET /executions/{id}
        Bolna-->>API: Status, transcript, extracted data, recording
        API-->>App: Updated call records
    end
    Bolna-)API: POST /api/webhooks/bolna (optional, needs a public URL)
```

### Safety checks before dialing

```mermaid
flowchart TD
    A([POST /api/calls]) --> B{"confirm == true?"}
    B -- No --> X1["400: Explicit confirmation required"]
    B -- Yes --> C{"Phone is E.164?<br/>e.g. +919876543210"}
    C -- No --> X2["400: Invalid phone format"]
    C -- Yes --> D{"Number appears in the<br/>customer or supplier dataset?"}
    D -- Yes --> X3["400: Demo number, do-not-dial"]
    D -- No --> E{"Bolna key and agent ID<br/>configured for this purpose?"}
    E -- No --> X4["503: Bolna not configured"]
    E -- Yes --> F{"Target exists?<br/>invoice / PO / ledger"}
    F -- No --> X5["404: Not found"]
    F -- Yes --> G["POST Bolna /call"]
    G -- "HTTP error" --> FAIL(["Call saved as FAILED<br/>with the provider message"])
    G -- OK --> Q(["Call saved as QUEUED"])
```

### What each agent is told

| Agent | Purpose | Variables sent to Bolna |
| --- | --- | --- |
| **Meera** | `COLLECTION` | `customer_name`, `shop_name`, `invoice_number`, `amount_due`, `due_date`, `days_overdue`, `part_payment_allowed` |
| **Aarav** | `SUPPLIER` | `supplier_company`, `contact_person`, `call_purpose`, `item_category`, `po_number`, `quantity_required`, `expected_delivery_date`, `payment_terms`, `last_quoted_price` |
| **Priya** | `LEDGER` | `owner_name`, `business_name`, `last_update_date`, `pending_entries_count`, `entry_detail`, `update_area` |

### Call status lifecycle

The backend maps Bolna's statuses onto a simpler set that the app displays.

```mermaid
stateDiagram-v2
    [*] --> SUBMITTING: Request created
    SUBMITTING --> QUEUED: Bolna accepted
    SUBMITTING --> FAILED: Bolna rejected
    QUEUED --> RINGING: initiated / ringing
    RINGING --> IN_PROGRESS: in-progress
    IN_PROGRESS --> IN_PROGRESS: call-disconnected (finalizing)
    IN_PROGRESS --> COMPLETED: completed
    RINGING --> NO_ANSWER: no-answer
    RINGING --> BUSY: busy
    QUEUED --> FAILED: error / canceled / balance-low / stopped
    IN_PROGRESS --> FAILED: error / stopped
    COMPLETED --> [*]
    NO_ANSWER --> [*]
    BUSY --> [*]
    FAILED --> [*]
```

The app stops polling once every call has reached `COMPLETED`, `FAILED`, `NO_ANSWER` or `BUSY`. Tapping a call shows its Bolna status, execution ID, transcript, extracted data (such as a committed payment date) and recording link.

---

## AI Advisor: chat routing

In **Chat** mode, the Boss Agent is a rule-based router. It recognizes English and common Hindi/Hinglish keywords (`daam`, `badha`, `kam`, `udhaar`, `baki`, `khata`, `hisab`), calls the matching specialist's real logic, and replies with its numbers plus a trace of which agent handled the question.

```mermaid
flowchart TD
    M([Owner message]) --> P{"Contains a % and<br/>a price / what-if word?"}
    P -- Yes --> G["Growth Simulator<br/>simulate(±x%, category?)"]
    P -- No --> C{"competitor / market price /<br/>compare price / kitne ka?"}
    C -- Yes --> PF{"Product name<br/>recognized?"}
    PF -- Yes --> PR["Price Advisor<br/>Anakin research"]
    PF -- No --> ASK["Ask which product"]
    C -- No --> S{"supplier / vendor / PO /<br/>stock / reorder?"}
    S -- Yes --> SU["Supplier Intelligence<br/>top spend, weakest reliability,<br/>low-stock count"]
    S -- No --> D{"payment / overdue / dues /<br/>udhaar / baki?"}
    D -- Yes --> CO["Collection Agent<br/>overdue total, most urgent"]
    D -- No --> L{"ledger / khata /<br/>expense / hisab?"}
    L -- Yes --> LE["Ledger Agent<br/>books summary, pending entries"]
    L -- No --> A{"approve / approval?"}
    A -- Yes --> AP["Approvals<br/>pending actions"]
    A -- No --> SUM["AI Advisor<br/>business summary"]

    G & PR & SU & CO & LE & AP & SUM --> R(["Reply text + data<br/>+ agent trace + link to the agent screen"])
```

Suggested prompts in the app include *"How are sales this week?"*, *"Simulate a 10% price increase"*, *"Which customers owe the most?"*, *"Low stock suppliers"*, *"Ledger status"* and *"Pending approvals"*.

---

## AI Advisor: live voice

In **Voice** mode, the app streams a live conversation with an ElevenLabs Conversational AI agent. The backend supplies the WebSocket URL: a public agent URL, or a signed URL when `ELEVENLABS_API_KEY` is set. It also sends a short, real-data business briefing that is passed to the agent as context.

```mermaid
sequenceDiagram
    autonumber
    actor Owner
    participant App as Android app (ElevenLabsVoice)
    participant API as FastAPI backend
    participant EL as ElevenLabs agent

    Owner->>App: Switch to Voice, tap mic
    App->>App: Request RECORD_AUDIO permission
    App->>API: GET /api/advisor/session
    API->>EL: Get signed URL (only if an API key is set)
    API-->>App: ws_url (public or signed)
    App->>API: GET /api/advisor/context
    API-->>App: Briefing: revenue, profit, dues, low stock, approvals
    App->>EL: Open WebSocket, send conversation_initiation_client_data
    App->>EL: contextual_update (business briefing)
    loop Conversation
        App->>EL: user_audio_chunk (PCM16, 16 kHz mono, base64)
        EL-->>App: user_transcript
        EL-->>App: agent_response + audio
        App->>App: Play audio via AudioTrack (status SPEAKING)
        EL-->>App: ping
        App->>EL: pong
        EL-->>App: interruption (clear playback queue)
    end
    Owner->>App: Tap stop (WebSocket closed)
```

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> CONNECTING: start()
    CONNECTING --> LISTENING: Mic recording started
    LISTENING --> SPEAKING: Agent audio received
    SPEAKING --> LISTENING: No audio for 0.9 s
    CONNECTING --> ERROR: Connection failed
    LISTENING --> ERROR: Mic unavailable / socket failure
    SPEAKING --> IDLE: stop()
    LISTENING --> IDLE: stop()
    ERROR --> CONNECTING: Retry
```

Acoustic echo cancellation is turned on when the device supports it, and the microphone can be muted mid-conversation.

---

## Price Advisor

The Price Advisor never invents competitor prices. It extracts only prices that appear in the text Anakin returns, filters out implausible values, and links every source.

```mermaid
flowchart TD
    A([Pick a product or type a query]) --> B{"ANAKIN_API_KEY set?"}
    B -- No --> X["503: Anakin not configured"]
    B -- Yes --> C["Search: product name + 'price in India buy online'<br/>Anakin /v1/search (10 results)"]
    C -- "Request failed" --> F(["status FAILED"])
    C --> D["For each result: find ₹ prices<br/>in the title and snippet"]
    D --> E{"Price between 0.3x and 3x<br/>of your own price?"}
    E -- No --> Skip["Ignore (EMI, shipping, etc.)"]
    E -- Yes --> O["Keep the offer:<br/>source, URL, price, matched text"]
    O --> S{"Any offers?"}
    Skip --> S
    S -- Yes --> Sum(["DONE: min / avg / max,<br/>% vs. your price, insight"])
    S -- "Sources only" --> Part(["PARTIAL"])
    S -- "No results" --> None(["NO_RESULTS"])
    Sum & Part & None --> H[("Saved to research history<br/>(last 50)")]
```

---

## Growth Simulator

The simulator uses **elasticity measured from your own past price changes** rather than a guessed number.

```mermaid
flowchart LR
    H[("price_history<br/>past price changes")] --> E["Elasticity e =<br/>mean(VolumeImpact% / PriceChange%)<br/>for the chosen category<br/>or all categories"]
    In["Price change p%<br/>+ optional category"] --> V
    E --> V["Volume factor =<br/>max(0, 1 + e × p)"]
    Sales[("sales_raw<br/>actual sale lines")] --> Calc
    Cost[("Unit cost =<br/>weighted avg PO cost")] --> Calc
    V --> Calc["For each sale line:<br/>new qty = qty × volume factor<br/>new revenue = new qty × price × (1+p)<br/>new GP = new qty × (price × (1+p) − cost)"]
    Calc --> Out(["Baseline vs. simulated:<br/>revenue, gross profit, units, margin<br/>+ list of assumptions<br/>(labeled: simulated estimate)"])
```

If the chosen category has no price history, the simulator uses the elasticity for all categories and says so. Unit costs stay fixed. Because past volume dips usually recovered within days, the result is a conservative short-term estimate.

---

## Approvals

Agents propose actions (pricing, supplier, collections and growth changes) that the owner must approve before they happen.

```mermaid
flowchart LR
    Q[("approval_queue<br/>proposed actions")] --> L["GET /api/approvals<br/>merged with saved decisions,<br/>newest first"]
    L --> UI["Approvals screen<br/>agent, action, entity,<br/>risk tier, reasoning"]
    UI -->|Approve / Reject| P["POST /api/approvals/{id}"]
    P --> V{"Valid action ID<br/>and decision?"}
    V -- No --> E["404 / 400"]
    V -- Yes --> S[("backend/state/approvals.json<br/>status, time, decided by")]
    S --> L
    L --> Badge["Pending count on the<br/>Dashboard and in the Advisor"]
```

---

## Dataset and date alignment

The backend was built around a 17-table SME dataset covering sales, invoices, customers, risk profiles, pending payments, collection and supplier interactions, products, categories, inventory, price history, suppliers, purchase orders, expenses, employees, growth initiatives and the approval queue. `datasets/README.md` documents every table and the relationships between them.

The original dates were in the past. `backend/scripts/align_dataset.py` shifts **every date by the same offset**, so that the most recent event lands on today. Gaps between events are preserved.

```mermaid
flowchart LR
    O[("datasets/*.csv<br/>originals, never modified")] --> S["align_dataset.py"]
    S --> R1["One uniform day offset<br/>for every date column"]
    S --> R2["Recompute only derived fields:<br/>days overdue, risk aggregates"]
    S --> R3["Normalize phones to E.164"]
    S --> R4["Skip *_backup.csv<br/>(non-backup files are canonical)"]
    R1 & R2 & R3 & R4 --> A[("datasets/aligned/*.csv")]
    S --> Log[("alignment_log.json<br/>offset, rules, row counts,<br/>date ranges")]
    A --> B["Backend (local mode)"]
```

> **The dataset CSVs are not included in this public repository**, because they contain customer and supplier names, emails, phone numbers and addresses. Only the schema (`datasets/README.md`) and the alignment log are published. To run the backend locally, place the CSV files in `datasets/` and `datasets/aligned/` (both are git-ignored), or configure Databricks.

---

## Repository layout

```text
mobile-app/
├── app/                                   Android app (package com.vyapaar.ai)
│   ├── build.gradle.kts                   SDK 35, min SDK 26, Compose, BuildConfig URL
│   └── src/main/
│       ├── AndroidManifest.xml            INTERNET, RECORD_AUDIO, network config
│       ├── java/com/vyapaar/ai/
│       │   ├── MainActivity.kt            Application, DI container, NavHost, bottom nav
│       │   ├── data/
│       │   │   ├── Repository.kt          SessionStore, VyapaarRepository, AppContainer
│       │   │   ├── model/Models.kt        Gson data models
│       │   │   └── remote/VyapaarApi.kt   Retrofit endpoints
│       │   ├── ui/
│       │   │   ├── theme/Theme.kt         Colors, typography, Material 3 theme
│       │   │   ├── components/            Header, KPI cards, charts, pill nav, states
│       │   │   └── screens/               Login, Dashboard, Agents, Advisor, Price,
│       │   │                              Growth, Ops (Suppliers, Collections,
│       │   │                              Ledger, Calls, Approvals), Profile
│       │   └── voice/ElevenLabsVoice.kt   ElevenLabs WebSocket voice client
│       └── res/                           Fonts (Plus Jakarta Sans), icons, themes
├── backend/
│   ├── app/main.py                        FastAPI app: all endpoints + agent router
│   ├── scripts/align_dataset.py           Date alignment of the dataset
│   ├── requirements.txt                   fastapi, uvicorn, httpx, pydantic
│   ├── run_backend.bat                    One-click start on Windows
│   └── .env.example                       Configuration template (copy to .env)
├── datasets/
│   ├── README.md                          Schema, coverage and relationships
│   └── aligned/alignment_log.json         Alignment record (CSVs are not published)
├── docs/                                  Build checklist, UI reference image
├── gradle/ · gradlew · *.gradle.kts       Gradle build (wrapper included)
├── implementation-plan.md                 Full design and plan
├── README-TESTING.md                      Quick test guide for the debug APK
└── README.md
```

---

## Getting started

```mermaid
flowchart LR
    A["1. Add the dataset CSVs<br/>or configure Databricks"] --> B["2. Copy backend/.env.example<br/>to backend/.env and add keys"]
    B --> C["3. Start the backend<br/>uvicorn on port 8000"]
    C --> D["4. Build and install the app<br/>Android Studio or gradlew"]
    D --> E["5. Log in and set the<br/>server URL"]
    E --> F(["Use the app"])
```

### 1. Backend

Requirements: Python 3.11 or newer.

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env          # then fill in your keys
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

On Windows you can double-click `backend/run_backend.bat` instead. Check that it's running at `http://localhost:8000/api/health`.

### 2. Android app

Requirements: Android Studio (JDK 17+) and Android SDK 35. The app runs on Android 8.0 (API 26) and above.

```bash
./gradlew :app:assembleDebug
# APK: app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

You can also open the project folder in Android Studio and press **Run**.

### 3. Connect the app to the backend

At login, enter any name and email (demo login, no password), then set the server URL:

| Device | Server URL |
| --- | --- |
| Android emulator | `http://10.0.2.2:8000/` |
| Real phone on the same Wi-Fi as the PC | `http://<PC-LAN-IP>:8000/` |

You can change the URL later under **Profile**. The default comes from `DEFAULT_API_BASE_URL` in `app/build.gradle.kts`. See [README-TESTING.md](README-TESTING.md) for a step-by-step test guide.

---

## Configuration

All settings live in `backend/.env`, which is git-ignored. **Never put them in the Android app.**

| Variable | Needed for |
| --- | --- |
| `ANAKIN_API_KEY`, `ANAKIN_BASE_URL` | Price Advisor (base URL defaults to `https://api.anakin.io/v1`) |
| `BOLNA_API_KEY` | All voice calls |
| `BOLNA_AGENT_MEERA_COLLECTIONS` | Meera (collections calls) |
| `BOLNA_AGENT_AARAV_SUPPLIER` | Aarav (supplier calls) |
| `BOLNA_AGENT_PRIYA_LEDGER` | Priya (ledger calls) |
| `BOLNA_FROM_PHONE_NUMBER` | Caller ID: a number bought or connected in your Bolna account |
| `DEFAULT_TEST_PHONE` | Number pre-filled in the call sheet (use one you own) |
| `BOLNA_WEBHOOK_SECRET` | Reserved for webhook verification |
| `ELEVENLABS_AGENT_ID` | AI Advisor voice |
| `ELEVENLABS_API_KEY` | Optional; needed only for private agents (signed URL) |
| `DATABRICKS_HOST`, `DATABRICKS_TOKEN`, `DATABRICKS_WAREHOUSE_ID`, `DATABRICKS_CATALOG`, `DATABRICKS_SCHEMA` | Live data from Databricks |
| `DATABRICKS_WORKSPACE_ID`, `DATABRICKS_GENIE_SPACE_ID` | Reserved for Genie integration |
| `BACKEND_PUBLIC_URL` | Optional; public URL for the Bolna webhook (for example a tunnel) |
| `JWT_SECRET` | Reserved for real authentication |

---

## Backend API reference

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Status, data source and integration readiness |
| `GET` | `/api/meta` | Dataset metadata (source, sales period) |
| `POST` | `/api/admin/reload` | Reload the data source |
| `POST` | `/api/auth/login` | Demo login (name + email) |
| `GET` | `/api/dashboard?period=all\|weekly\|daily` | KPIs, sales series, top products, agent status |
| `GET` | `/api/agents` | Agent list and online/offline status |
| `GET` | `/api/products?q=&limit=` · `/api/products/{id}` | Products with cost basis and price history |
| `POST` | `/api/price-advisor/research` | Competitor price research (Anakin) |
| `GET` | `/api/price-advisor/history` | Past research results |
| `GET` | `/api/growth/baseline?category_id=` | Baseline revenue, profit, categories, initiatives |
| `POST` | `/api/growth/simulate` | What-if simulation |
| `GET` | `/api/suppliers?q=` · `/api/suppliers/{id}` | Supplier list and detail (POs, interactions, low stock, calls) |
| `GET` | `/api/collections?filter=overdue\|high\|all&q=` · `/api/collections/{invoice}` | Receivables, risk and history |
| `GET` | `/api/ledger` | Books summary, entries and pending items |
| `GET` | `/api/approvals` · `POST /api/approvals/{id}` | List actions, approve or reject |
| `POST` | `/api/calls/preview` | Preview what the agent will be told |
| `POST` | `/api/calls` | Place a Bolna call (`confirm: true` required) |
| `GET` | `/api/calls?agent=` · `/api/calls/{id}` | Call records with refreshed status |
| `POST` | `/api/webhooks/bolna` | Bolna status webhook |
| `GET` | `/api/advisor/session` | ElevenLabs WebSocket URL (public or signed) |
| `GET` | `/api/advisor/context` | Real-data briefing for the voice agent |
| `POST` | `/api/advisor/chat` | Boss Agent text router |

**Example: place a call**

```http
POST /api/calls
Content-Type: application/json

{
  "purpose": "COLLECTION",
  "target_id": "INV00123",
  "phone": "+919876543210",
  "confirm": true,
  "owner_name": "Owner",
  "business_name": "My Business"
}
```

---

## Security model

```mermaid
flowchart TD
    Keys[("API keys<br/>backend/.env only")] --> BE["Backend"]
    APK["Android APK"] -.->|"contains only the backend URL"| BE
    BE -->|"server-to-server"| Ext["Anakin · Bolna · Databricks"]
    BE -->|"public or signed WebSocket URL"| APK
    APK -->|"WebSocket, no key"| EL["ElevenLabs"]
    Git[".gitignore<br/>.env, keystores, local.properties,<br/>build outputs, state, dataset CSVs"] --> Repo["Public repository"]
```

**What is protected**
- **No secrets in the APK.** Every key stays in `backend/.env`. The app receives only a ready-to-use voice URL.
- **No fabricated data.** Numbers come from the dataset or Databricks; competitor prices come only from Anakin results; simulations are labeled as estimates.
- **Explicit call confirmation.** Every call shows a preview and needs `confirm: true` plus a valid E.164 number.
- **Do-not-dial protection.** Phone numbers from the dataset are blocked, so only numbers the owner enters can be called.
- **No app backup.** `android:allowBackup="false"` keeps app data out of cloud backups.

**Built for a hackathon, not yet production-hardened.** Before deploying beyond a trusted local network:
- API endpoints have no authentication (the login is a demo), and CORS allows all origins. Anyone who can reach the backend can read the data and place calls.
- The Bolna webhook does not verify signatures (`BOLNA_WEBHOOK_SECRET` is not used yet).
- The app allows cleartext HTTP for LAN development (`network_security_config.xml`). Use HTTPS in production.
- Call records, including transcripts and recording links, are returned to the app and stored in `backend/state/`.
- Rotate any API key that has been shared outside a secure channel.

---

## Known limitations

- **Databricks:** live mode needs a personal access token (`dapi…`), a SQL warehouse ID and a schema. Until then, the local aligned dataset is used.
- **Bolna:** calls need a calling number on the Bolna account (`BOLNA_FROM_PHONE_NUMBER`). Status is polled every 5 seconds; the webhook needs a public URL.
- **Login:** demo only; there is no password or real authentication.
- **AI Advisor chat:** the text router is keyword-based. Voice uses the ElevenLabs agent with a live business briefing.
- **Dashboard comparisons:** the dataset covers about one month of sales, so comparisons are week-over-week or day-over-day rather than month-over-month.
- **State storage:** users, calls, approvals and research history are JSON files on one machine, not a database.
- **Merchant AI Box:** planned; not part of this branch.

---

## Roadmap

- Real authentication (JWT) and per-user authorization on every endpoint
- Signed Bolna webhooks, and outcomes written back to collections and the ledger
- HTTPS deployment of the backend; remove cleartext traffic
- Encrypted token storage on the device (EncryptedSharedPreferences / DataStore)
- Databricks Genie for natural-language analytics
- Push notifications for call outcomes and pending approvals
- Merchant AI Box (Raspberry Pi 4) client on the same backend
- Release builds with R8 shrinking and a signing config kept out of Git

---

## Tech stack

| Layer | Technology |
| --- | --- |
| Language | Kotlin 2.0, JVM target 17 |
| UI | Jetpack Compose (BOM 2024.09.03), Material 3, Material Icons Extended, Plus Jakarta Sans |
| Architecture | MVVM, Lifecycle ViewModel, StateFlow, Navigation Compose 2.8 |
| Networking | Retrofit 2.11 + Gson, OkHttp 4.12 (REST, WebSocket, logging) |
| Audio | AudioRecord / AudioTrack (PCM16, 16 kHz), AcousticEchoCanceler |
| Build | Android Gradle Plugin 8.13, compile/target SDK 35, min SDK 26 |
| Backend | Python 3.11+, FastAPI, Uvicorn, httpx, Pydantic 2 |
| Integrations | Databricks SQL Statements API, Anakin, Bolna AI, ElevenLabs Conversational AI |

---

*Made for the way India does business.*
