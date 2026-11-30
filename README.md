# OfferCheck

![OfferCheck — Intern Recruitment Tool](assets/offercheck-banner.png)

Full work report: [total.md](total.md)

> **Lens tells you where text appeared. OfferCheck tells you whether to trust it.**

An X-ray for job and internship offers. One pure-Python core, two front doors:

- **MCP server** for Claude Code, Claude Desktop, Codex CLI, Gemini CLI, Cursor, Antigravity, OpenCode and VS Code.
- **Web app** — one HTML page, two screens, no build step.

Hackathon-ready: no LLM, no API key required, no login, no accounts, nothing saved.

---

## Honesty contract

OfferCheck never says an offer is *safe*, *genuine*, *approved* or *legit*. The
strongest positive wording is **"No major warning signs found"**. Every report
carries:

> OfferCheck flags risk signals. It cannot certify an offer as genuine.

A **finding means we saw something wrong**. Missing evidence, a failed lookup,
a JavaScript-rendered careers page, "not found", and small, unfunded or
unlisted companies are all `triggered=false`, `verified=false` with a
`could not verify (...)` reason. They are never flags. Network calls are capped
at 5 seconds and never raise.

- No Aadhaar, PAN, passport, card or account numbers are requested, stored or
  echoed. Long digit runs in pasted text are redacted before extraction.
- Always confirm the vacancy on the company's own site, reached from a search
  engine — not from a link in the message. **Never pay for a job.**

## Data pool

Live public signals only: company registries (MCA21 / OpenCorporates when you
supply a key), WHOIS and DNS, the company's own website, and search API
snippets. OfferCheck **never scrapes** LinkedIn, Indeed, Glassdoor, Naukri or
Unstop, and never collects personal information about individuals. With no
search key, the MCP server returns queries for the host model's own web search
and accepts the snippets back; "not found" is still not a flag.

## Battle-tested outputs — side by side

Live MCP runs against real company names and company-owned sender domains. These are sanitized examples: no raw offer text, full emails reduced to domains, and no ID-like numbers.

| Aspect | Google | Sapphire iQ |
|---|---|---|
| Input | company `Google`, sender domain `google.com`, site `google.com` | company `Sapphire iQ`, sender domain `sapphireiq.in`, site `sapphireiq.in` |
| Trust score | `100` | `65` |
| Verdict | `Looks OK` | `Suspicious` |
| Tally | `0 of 2 groups flagged this` | `2 of 2 groups flagged this` |
| Votes | money abstain, identity ok, footprint ok, quality abstain, company_xray abstain | money abstain, identity risky, footprint risky, quality abstain, company_xray abstain |
| Flags | none | `domain_age` medium — domain registered 179 days ago; `careers_page` low — no careers page at usual paths |
| Passed checks | company-owned email, MX records, domain about 29 years old, no lookalike, site reachable, site identity, careers page, public search | company-owned email, MX records, no lookalike, site reachable, site identity, public search |
| Could not verify | incorporation age, claim consistency, funding presence | incorporation age, claim consistency, funding presence |
| Conclusion | "No major warning signs found, but verify the sender and company before sharing documents." | "Don't pay or share anything yet. Verify the sender and company first." |
| Full report | [google.json](battle_tested/google.json) | [sapphire_iq.json](battle_tested/sapphire_iq.json) |

Both reports carry the same disclaimer: OfferCheck flags risk signals. It cannot certify an offer as genuine.

## Install and run

```sh
# MCP server (stdio)
uvx offercheck-mcp

# Web app
offercheck-web
# then open http://127.0.0.1:8000
```

From a checkout, `python server.py` also starts the MCP server.

## Keys (all optional)

Secrets live in `.env` only (gitignored). Copy `.env.example` to `.env`.
Missing keys make that check abstain; they never make it fail or flag.

| Variable | Used for | Default |
|---|---|---|
| `SEARCH_PROVIDER` | `tavily`, `brave` or `none` | `none` |
| `SEARCH_API_KEY` .. `SEARCH_API_KEY_4` | Up to four rotating search keys | unset |
| `SEARCH_API_KEYS` | Comma-separated alternative to the four above | unset |
| `OPENCORPORATES_KEY` | Registry fallback when no date is passed | unset |
| `VT_API_KEY` | VirusTotal, if enabled later | unset |
| `GSB_API_KEY` | Google Safe Browsing, if enabled later | unset |

The search key rotator spreads queries across all configured keys and retries
a query with the next key after any rate limit (RPD/TPD), quota error or
timeout. Keys are never logged, returned in a report, or written to disk.

## How the verdict is reached

Five groups — **money, identity, footprint, quality, company_xray** — each vote
`scam`, `risky`, `ok` or `abstain`. Abstentions are excluded from the tally.
A fee or credential demand vetoes a clean verdict. Fewer than two voting groups
gives *Not enough data*. The score is clamped into the verdict band so the two
can never contradict. Company checks alone can never produce *Looks OK*.

MCP tools: `ping`, `scan_offer_text`, `check_sender_email`,
`check_company_domain`, `check_company_xray`, `check_search_presence`,
`score_offer`, `analyze_offer`.

## MCP client setup

Field names and paths vary by client version; if a client rejects a block,
check its current MCP documentation. All examples use the published package;
replace `uvx offercheck-mcp` with `python /abs/path/server.py` for a checkout.

### Claude Code

```sh
claude mcp add offercheck -- uvx offercheck-mcp
```

### Claude Desktop

`claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`,
Windows: `%APPDATA%\Claude\`):

```json
{
  "mcpServers": {
    "offercheck": { "command": "uvx", "args": ["offercheck-mcp"] }
  }
}
```

### Codex CLI

```sh
codex mcp add offercheck -- uvx offercheck-mcp
```

or `~/.codex/config.toml`:

```toml
[mcp_servers.offercheck]
command = "uvx"
args = ["offercheck-mcp"]
```

### Gemini CLI

`~/.gemini/settings.json`:

```json
{
  "mcpServers": {
    "offercheck": { "command": "uvx", "args": ["offercheck-mcp"] }
  }
}
```

### Cursor

`.cursor/mcp.json` in your project:

```json
{
  "mcpServers": {
    "offercheck": { "command": "uvx", "args": ["offercheck-mcp"] }
  }
}
```

### Antigravity

MCP servers → raw config → paste:

```json
{
  "mcpServers": {
    "offercheck": { "command": "uvx", "args": ["offercheck-mcp"] }
  }
}
```

### OpenCode

Current V2 shape uses `mcp.servers` (older V1 examples used `mcpServers` and
an `enabled` flag — do not copy those):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "offercheck": {
        "type": "local",
        "command": ["uvx", "offercheck-mcp"],
        "cwd": "."
      }
    }
  }
}
```

Local MCP servers do not hot-reload: restart the client after changing code.

### VS Code

`.vscode/mcp.json`:

```json
{
  "servers": {
    "offercheck": { "type": "stdio", "command": "uvx", "args": ["offercheck-mcp"] }
  }
}
```

## Web app

`POST /extract` returns editable facts before any checks run. `POST /analyze`
runs `core.analyze()` and returns the report. A per-IP in-memory limit allows
30 checks per hour and returns a friendly 429 — no database, no logs of offer
text. Screenshots are read by Tesseract.js **in the browser**; the image is
never uploaded or stored.

## Report JSON

`trust_score`, `verdict`, `conclusion`, `votes`, `tally`, `xray_report` (per
group: findings / passed / could_not_verify), `flags`, `passed_checks`,
`unverified_checks`, `sources_checked`, `facts_used`, `verify_links`,
`text_meter`, `disclaimer`.

## Tests

```sh
python -m pytest -q
```

All network access is mocked; the suite runs offline.

## License

MIT.
