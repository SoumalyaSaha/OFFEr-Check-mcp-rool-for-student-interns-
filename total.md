# OfferCheck — Total Work Report

Date: 2026-11-30
Repository: `SoumalyaSaha/OFFEr-Check-mcp-rool-for-student-interns-`

## 1. What the project is

OfferCheck is a zero-API-key, zero-account system that helps users inspect job
and internship offers. It has one pure-Python core and two front doors:

- **MCP server** for Claude Code, Claude Desktop, Codex CLI, Gemini CLI, Cursor,
  Antigravity, OpenCode, and VS Code.
- **Web app** with one HTML page and two screens, built from the provided Stitch
  designs.

Pitch: **Lens tells you where text appeared. OfferCheck tells you whether to trust it.**

## 2. Honesty rules enforced

- No LLM and no LLM API key in the server or web app.
- No login, no accounts, no database, no stored offers, snippets, emails, or
  reports, and no pasted offer text in logs.
- Never scrape LinkedIn, Indeed, Glassdoor, Naukri, or Unstop. Data comes from
  registries, WHOIS/DNS, the company site, and search-API snippets only.
- Never request, handle, or echo Aadhaar, PAN, passport, card, or account
  numbers. Long digit runs are redacted.
- Golden rule: a finding means something was actually seen. Missing evidence,
  failed lookups, JS-rendered pages, "not found", and small/unfunded/unlisted
  companies are `triggered=false`, `verified=false`, `could not verify (...)`.
- Network calls are capped at 5 seconds and never raise.
- Banned positive wording is avoided. Best positive wording is
  **"No major warning signs found"**.
- Disclaimer always present:
  **OfferCheck flags risk signals. It cannot certify an offer as genuine.**

## 3. Completed build steps

### Scaffold and packaging

- `pyproject.toml` with `offercheck-mcp` and `offercheck-web` console scripts.
- Root `server.py` shim for running directly from a checkout.
- Editable install verified with Python 3.11.
- `README.md` with pitch, honesty section, data-pool section, keys table, and
  copy-paste MCP configs for eight clients.
- `.env.example` documenting optional keys.
- `.gitignore` excludes `.env`, `.env.local`, and `.stitch-key`.

### Offer text checks

- `scan_text` regex rules: fee, refund hook, urgency, no interview, credential
  requests, unrealistic pay, WhatsApp/Telegram-only, guaranteed job, chat-only
  contact.
- `id_documents` was removed completely. Aadhaar/PAN-style handling does not
  exist.
- ID-like and card-like numbers are never echoed.

### Sender checks

- Free-provider detection.
- MX lookup by `dnspython`.
- WHOIS domain age by `python-whois`.
- Lookalike detection including word-prefix, hyphen normalization, subdomain
  tricks, and `rn`/`m`, `vv`/`w`, `0`/`o`, `1`/`l` de-confusion.
- Domain-age finding is deduplicated so one fact is one finding.

### Company and domain footprint

- Site reachability.
- Site identity.
- Careers-page probe.
- Role listed check.
- JS-rendered roles and missing careers pages are `could not verify`, not flags.

### Company X-ray

- `incorporation_age`: struck-off/inactive is a high-severity verified fact;
  under six months is a medium finding; unknown registry data is unverified.
- `claim_consistency`: compares claimed years/headcount with registry facts;
  missing data is unverified.
- `funding_presence`: found evidence is soft `ok` evidence; not found is
  unverified and never a flag.
- Optional `OPENCORPORATES_KEY`; host can pass registry facts directly.

### Group voting engine

Five groups vote `scam`, `risky`, `ok`, or `abstain`:

- money
- identity
- footprint
- quality
- company_xray

Rules implemented:

- Scam if a verified high-severity check triggers, or 2+ verified checks
  trigger, or a majority of 3+ verified checks trigger.
- Risky for one lower-severity verified finding.
- Ok if at least one verified check exists and none triggered.
- Abstain if no verified checks exist.
- Fee/credential veto runs first.
- Fewer than two voting groups gives `Not enough data`, score 50.
- Ordered `Verdict` enum is used for all caps; no `min()` on strings.
- Score is clamped into the verdict band: 0–35 / 36–65 / 66–100.
- Tally denominator equals the number of groups that actually voted.
- Unknown check names go to `other`; excluded from verdict arithmetic, still
  counted in flags and risk.
- Looks OK requires identity or money to vote ok.
- Suspicious sender caps verdict at Suspicious.

### Conclusion field

Deterministic templates, max 25 words, no model:

- Likely Scam: payment/document/reply warning plus top flag reason.
- Suspicious: "Don't pay or share anything yet. Verify the sender and company first."
- Looks OK: "No major warning signs found, but verify the sender and company before sharing documents."
- Not enough data: verification failure guidance.
- If identity abstained, appends "Sender was not checked."

### Search presence and key rotator

- `SEARCH_PROVIDER=tavily|brave|none`.
- Search API results normalized to `{title, url, snippet}`.
- Seven public query templates.
- Parses role, headcount, review count, funding mentions.
- Missing results, no key, or provider errors are `could not verify`, not flags.
- MCP zero-key mode returns `queries` for the host model's web search and
  accepts `search_results` back.
- Up to four keys via `SEARCH_API_KEY`, `SEARCH_API_KEY_2..4`, or
  `SEARCH_API_KEYS`.
- Round-robin spreading and retry-with-next-key after rate limit, quota error,
  timeout, or any provider failure.
- Keys are never logged, returned, or written to reports.

### Extraction and confirm flow

- `OfferFacts` dataclass with optional company, sender email, domain, role,
  salary, claimed years, claimed employees, fee words.
- Regex extraction plus user-typed overrides.
- Web `/extract` returns editable facts before any checks run.
- ID-like numbers never echoed.

### Core/interfaces refactor

- `src/offercheck/core/` contains checks, voting, verdict, scoring, report
  builder, extraction, analysis orchestration, and env loading.
- `src/offercheck/interfaces/` contains MCP and FastAPI interfaces.
- Both front doors call `core.analyze()`.
- Backward-compatible shims keep old imports and MCP tool names working.

### Web app

- FastAPI with `/extract`, `/analyze`, `/`, `/live`, `/events`,
  `/report/{id}`, `/api/report/{id}`, and `/health`.
- In-memory per-IP rate limit: 30 checks/hour, friendly 429, no crash.
- Browser-only Tesseract.js OCR for screenshots; image is never uploaded or
  stored.
- UI rebuilt from the two supplied Stitch screens:
  - `OfferCheck - Warm Cocoa Comfort` — page 1.
  - `OfferCheck - X-Ray Report (Page 2)` — page 2.
- Other uploaded Stitch image screens were ignored.
- Stitch HTML exports are saved in `stitch_pages/`.
- UI uses DM Sans, Tailwind, warm cocoa/dark espresso palette, glass trust
  meter, vote strip, scoreboard, five accordions, Company X-ray mini-card,
  verify links, conclusion bar, and footer disclaimer.
- EN/বাংলা toggle, dark/espresso styling, mobile-first grid.
- No login UI.

### Live MCP ↔ web UI link

- `score_offer` lazily starts FastAPI inside the MCP process on `127.0.0.1`
  only, using `OFFERCHECK_PORT` or the first free port.
- Reports pushed to an in-memory store: max 20 reports, 30-minute TTL, no disk
  writes.
- `score_offer` returns `report_url` and still returns `text_meter` and
  `conclusion`.
- If the web server fails to start, the MCP tool still returns text.
- `share_url` is returned when `WEB_BASE_URL` is set:
  `{WEB_BASE_URL}/#r={base64url(zlib(report_json))}`.
- Page decodes `#r=` client-side with pako; no server call and nothing stored.
- Published/shared reports exclude raw offer text, full recruiter email
  (domain only), and ID-like numbers.
- UI shows `Live from your AI assistant` olive pill and `New report` toast.

### Fixtures and tuning

- `fixtures/offers.json` with 8 samples: 3 legit and 5 scam.
- Includes a clean real company with a Gmail recruiter and fee veto, a
  JS-rendered careers page, a small unfunded unlisted company, a struck-off
  company, and a 9-day-old company claiming 5 years.
- Scam and legit scores separate.

### MCP protocol and reliability fixes

- OpenCode config uses V2 `mcp.servers`.
- `protocol: "2026-07-28"` set for offercheck to resolve the MCP handshake
  failure.
- Dedupe by check name added after Sapphire iQ testing exposed a duplicate
  `domain_age` finding from two tools.
- Restart forced through `timeout.startup` edits during live testing.

## 4. Current architecture flow

```text
User offer text / screenshot / extracted facts
        |
        v
core.analyze()
        |
        +-- scan_text()
        +-- check_email()
        +-- check_domain()
        +-- gather_xray()
        +-- search_presence()
        |
        v
core.report.build_report()
        |
        +-- group voting
        +-- veto rules
        +-- score clamping
        +-- deterministic conclusion
        +-- scrubbed live/share report
        |
        +--> MCP: score_offer -> report_url / share_url
        +--> Web: /analyze -> JSON report
        +--> Live UI: /live via SSE
        +--> Share: #r=base64url(zlib(JSON))
```

## 5. Current file tree

```text
.
├── total.md
├── README.md
├── pyproject.toml
├── server.py
├── .env.example
├── .gitignore
├── assets/
│   └── offercheck-banner.png
├── battle_tested/
│   ├── README.md
│   ├── google.json
│   └── sapphire_iq.json
├── fixtures/
│   └── offers.json
├── opencode.json
├── stitch_pages/
│   ├── page1.decoded.html
│   ├── page1.html
│   ├── page2.decoded.html
│   └── page2.html
├── src/
│   └── offercheck/
│       ├── checks/
│       ├── core/
│       │   ├── analyze.py
│       │   ├── checks/
│       │   ├── env.py
│       │   ├── extraction.py
│       │   ├── report.py
│       │   ├── scoring.py
│       │   ├── verdict.py
│       │   └── voting.py
│       └── interfaces/
│           ├── live.py
│           ├── mcp_server.py
│           ├── web_app.py
│           └── static/index.html
└── tests/
    ├── test_conclusion.py
    ├── test_core_split.py
    ├── test_domain_checks.py
    ├── test_email_checks.py
    ├── test_extraction.py
    ├── test_fixtures.py
    ├── test_live_link.py
    ├── test_packaging.py
    ├── test_scoring.py
    ├── test_search_presence.py
    ├── test_text_scan.py
    ├── test_ui.py
    ├── test_web_app.py
    └── test_xray_checks.py
```

## 6. Verification and live tests

Final suite:

```text
149 passed
```

Live MCP tests include:

- `OpenAI` with `openai.com`, role `Research Engineer`:
  `Looks OK`, score 100, no flags.
- `Sapphire iQ` with sender domain `sapphireiq.in` and website `sapphireiq.in`:
  `Suspicious`, score 65, medium domain-age finding and low careers-page
  finding; sender/company domain checks passed.
- `Google` with sender domain `google.com` and website `google.com`:
  `Looks OK`, score 100, no flags.

Sanitized outputs were pushed under `battle_tested/`.

Browser verification:

- Stitch page 1 loads.
- `/report/{id}` renders the report.
- `/live` receives reports over SSE.
- `#r=` share link renders client-side.
- No console errors were observed in the report page.

## 7. Run commands

MCP:

```sh
uvx offercheck-mcp
# or
python server.py
```

Web:

```sh
offercheck-web
# or
python -m uvicorn offercheck.interfaces.web_app:app --host 127.0.0.1 --port 8000
```

Tests:

```sh
python -m pytest -q
```

## 8. GitHub state

Repository:

```text
https://github.com/SoumalyaSaha/OFFEr-Check-mcp-rool-for-student-interns-
```

Pushed commits include:

- `4702ad9` — initial full project.
- `21ebe8c` — battle-tested Sapphire iQ and Google reports.
- `29c9e62` — OfferCheck banner under README heading.
- New commit — total work report.

## 9. Secrets and deployment notes

- Tavily keys are stored only in gitignored `.env`.
- Stitch key is stored only in gitignored `.stitch-key`, referenced by
  `{file:.stitch-key}` in `opencode.json`.
- Keys pasted in chat should be rotated.
- No public cloud deployment was performed. Web app binds only to `127.0.0.1`
  unless the user explicitly runs a different host/command.

## 10. Current limitation

OfferCheck reports risk signals. It does not certify that an offer is real.
Even `Looks OK` only means **No major warning signs found**. Always verify the
sender and company through official channels before sharing documents or money.
