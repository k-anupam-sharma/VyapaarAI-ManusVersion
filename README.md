# Vyapaar AI — SME Dashboard

A responsive, dependency-free dashboard concept for Indian small and medium enterprises. Vyapaar AI is the software platform; Merchant AI Box is the proposed Raspberry Pi 4 voice interface to the same five-agent team: Price Advisor, Growth Simulator, Supplier Intelligence, Collections Agent, and the central AI Advisor.

## Public-data safety

This repository contains **only an illustrative synthetic demo dataset** (`public/data/dashboard.demo.json`). The names and figures are fictional examples and must not be interpreted as real company performance. No customer or supplier contact details, source CSV/XLSX/database files, API credentials, or original business-data Git history are included. The public repository was prepared with a fresh export history rather than pushing the private development history.

`.gitignore` blocks credentials, common business exports, databases, and live dashboard JSON. Ignore rules do not remove files already tracked or erase previous commits; review the staged files and commit history before every public push. Do not force-add a private import. For real records, keep a local/private copy, use proper access controls and a protected backend, and do not publish a static dashboard containing sensitive data.

## Run locally

Requirements: Python 3 and Node.js (for the checks). From the repository root:

```bash
npm start
```

The site serves at `http://localhost:3000` by default. Set `PORT` to use another port. The app first looks for a local, ignored `public/data/dashboard.json`; if it is absent, it falls back to the committed synthetic demo fixture. Keep any real `dashboard.json` local and untracked.

Run the source and demo-data checks with:

```bash
npm run check
```

`python3 scripts/generate_demo.py` regenerates the synthetic fixture; it never reads external files or source business records.

## Features and limitations

The dashboard includes sales, inventory, collections, pricing history, growth simulation, supplier intelligence, an AI Advisor preview, settings/integration guidance, and the Merchant AI Box hardware concept. Navigation, search, charts, CSV export, browser-local preferences, scenario simulation, and demo collection outcomes are implemented. AI responses are rule-based; the voice demonstration uses browser capabilities where available.

Databricks Genie, Anakin, Bolna AI, and ElevenLabs are not connected. No competitor research, external API request, customer call, purchase, or hardware pairing is performed. Production use would require an authenticated backend, data governance, authorization, secure secret storage, and review of relevant consent and operational requirements.
