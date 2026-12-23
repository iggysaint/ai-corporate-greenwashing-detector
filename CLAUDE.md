# CLAUDE.md — AI Corporate Greenwashing Detector

Standing instructions for any AI session working in this repository. The code is the source of truth wherever it
differs from this file. Continue the existing project: do not restart it, start new phases, or add unrelated features.

## Product

**ESG Integrity Intelligence** analyses corporate sustainability claims against the evidence in companies' own
disclosures and produces a transparent **ESG Integrity Score** (0–100) with a claim-by-claim audit trail.

- **Markets:** United States (SEC EDGAR 10-K filings) and Ghana (Ghana Stock Exchange annual and sustainability reports).
- **The score measures** the credibility and evidence substantiation of disclosed claims.
- **It does not measure** total ESG performance or impact. It is not proof of greenwashing, not an audit, and not
  investment advice. Keep this disclaimer visible wherever scores appear.
- **User workflow:** select a market → find a company → run an assessment → view the score → investigate claims →
  inspect evidence → read the methodology.

## Hard constraints

1. **Free only.** No paid APIs or services of any kind. OpenAI and all LLM code were deliberately removed; claim
   evaluation is deterministic and rule-based. Do not reintroduce a paid provider, even as an option.
2. **No fabricated data.** Never invent scores, statistics, reporting periods, history, trends, sources or risk
   ratings. Show only what the backend returns, and say so honestly when data is missing.
3. **Null is not zero.** Null overall or pillar scores display as "Insufficient Data". Insufficient-evidence claims
   are excluded from scoring and never shown as low scores.
4. **Out of scope unless explicitly requested:** authentication, billing, news monitoring, a second frontend app.
5. **Security:** keep the backend's SSRF protection. Render external text and quotes as plain text, never as HTML.
   Allow only http(s) links. Never commit `.env` files or secrets.
6. **Privacy:** `app/utils/config.py` and `.env.example` contain the owner's contact email in the SEC User-Agent
   (the SEC requires contact details). Do not copy that email into other files, logs or external requests.

## Repository and environment

- **GitHub:** `iggysaint/ai-corporate-greenwashing-detector`, default branch `master`.
  - Ignore the empty, misspelled `ai-corporate-greenwashing-dectector` repository.
  - Some local clones have a remote URL typo (`ai-corporate--greenwashing-detector`). Fix it with
    `git remote set-url origin https://github.com/iggysaint/ai-corporate-greenwashing-detector.git`.
- **Owner's machine:** Windows and PowerShell, Python 3.13, Node.js 20.9 or newer. The local folder name contains a
  space (`ai-corporate- greenwashing-detector`), so always quote paths. The network is slow and drops connections:
  use `npm install --fetch-retries=5 --fetch-retry-mintimeout=20000 --fetch-retry-maxtimeout=120000` and
  `pip install --retries 10 --timeout 60`.
- **One-step Windows setup:** `scripts/setup-windows.ps1` installs missing tools and dependencies and starts both servers.
- **Git:** work on a feature branch, commit with clear messages and push; the owner merges. Don't push to `master`
  unless asked.

Run locally, each in its own terminal from the repository root:

- Backend: `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`
- Frontend: `cd frontend`, then `npm run dev`, then open http://localhost:3000

## Backend (FastAPI, `app/`)

- **Pipeline:**
  1. Identify the company: SEC EDGAR, or the GSE listings API at `dev.kwayisi.org/apis/gse` (free, community-run, no SLA).
  2. Retrieve the document: the latest 10-K, or a GSE report from the curated `KNOWN_PUBLIC_REPORTS` (currently MTNGH)
     or a URL the user submits. PDF and HTML are supported.
  3. Extract sustainability claims.
  4. Retrieve evidence passages for each claim.
  5. Evaluate each claim with the rule-based engine (`app/services/llm_service.py`; the name is historical).
  6. Score claims, pillars and the overall result (`app/services/scoring_service.py`).
- **Routes** (all under `/api/v1`, except `/health`):
  - US SEC: `companies/{t}`, `/filings`, `/filings/latest`, `/filings/latest/document`, `/claims`, `/evidence`,
    `/evaluations`, `/claims/{id}/evaluation`, `/score`, `/score/breakdown`, `/score/history`.
  - Ghana GSE: `gse/companies`, `gse/companies/{t}`, `/documents`, `/analyze`, `/score`, `/score/breakdown`,
    `/score/history`. The GSE score routes accept `source_url` and `reporting_period`.
  - `gse/esg-keywords`.
- **Errors** are returned as `{detail, error}`: 400 invalid ticker; 404 not found; 422 `gse_document_source_required`
  or validation errors; 502 upstream retrieval or parsing failure; 503 SEC rate limit or connection failure;
  403 SSRF violation.
- **Scoring methodology v1.0.0** (`docs/ESG_INTEGRITY_SCORE_METHODOLOGY.md`):
  - Bands: supported 80–100, partially supported 50–70, unsubstantiated 15–35, inconsistent fixed at 0;
    insufficient-evidence claims are excluded.
  - Evidence-quality adjustment of ±10 points, applied within the band.
  - Materiality weight = claim-type weight × 1.2 if quantified × 1.3 if a sector-priority theme; low-materiality
    claims are damped to at most 25% of a pillar's weight.
  - Pillar weights: E 40%, S 35%, G 25%, with thin-pillar sufficiency scaling. At least 3 assessable claims are
    needed for an overall score.
  - Because every evaluation is rule-based, confidence is capped at **medium**; "high" is unreachable by design.
- **State:** evaluation caches and score history are in memory only and are cleared when the server restarts.
  There is no database.
- **CORS:** `CORS_ALLOW_ORIGINS` in settings; the default allows localhost:3000 and :5173.

## Frontend (`frontend/`)

- **Stack:** Next.js 16.4.5 (App Router, `cacheComponents` and `partialPrefetching` enabled), React 19, strict
  TypeScript, Tailwind CSS v4 through `@tailwindcss/turbopack` (no PostCSS config), Lucide icons, Radix Dialog, Vitest.
  **Before using any Next.js API, read `frontend/node_modules/next/dist/docs/`**: this version differs from older
  training data.
- **Next 16 behaviours that matter here:**
  - Pages that read `useSearchParams` must sit inside `<Suspense>`.
  - Up to 3 visited routes stay mounted but hidden (React `<Activity>`), and hidden pages run their effect cleanups.
    That is why long-running assessments live in the root `WorkspaceProvider`, not in a page. Browser tests must use
    `:visible` selectors.
- **Structure:**
  - `src/lib/api/`: typed client, endpoints and types that mirror the Pydantic models. Requests have timeouts
    (60 s standard, 300 s for assessments), cancellation and structured `ApiError`s.
  - `src/lib/`: validation, formatting and route helpers.
  - `src/components/`: `ui`, `charts`, `shell`, `company`, `assessment`, `claims`, `providers`.
  - `src/app/`: one folder per screen — Overview, Company Explorer, Company Profile, ESG Assessment dashboard,
    Claims & Evidence, Assessment History, Methodology.
- **Conventions:**
  - Company context lives in the URL (`?market=us_sec|gh_gse&ticker=…`).
  - Assessment results are stored in `sessionStorage` for the current tab only.
  - The claims page reuses the stored breakdown and never re-runs the analysis.
  - Design: deep ink navigation, soft neutral canvas, forest-green accent; IBM Plex Sans/Mono and Source Serif 4.
    Assessment colours always appear with a label and an icon.
- **Config:** `NEXT_PUBLIC_API_BASE_URL` (default `http://127.0.0.1:8000`) and `NEXT_PUBLIC_ANALYSIS_TIMEOUT_MS`.
  Both are compiled into the browser bundle, so never put secrets in them.

## Known limitations and open items

- **Live data is unverified.** End-to-end checks so far used real backend code with fixture data in place of SEC
  and GSE; live workflows have not yet been confirmed.
- **Per-claim confidence** is not in the score breakdown. The UI derives it from quality-adjustment reasons; for SEC
  claims the full evaluation can be loaded on demand.
- **History** is lost when the backend restarts.
- **Methodology page** copies the methodology document; keep the two in sync.
- **Tests:** 8 GSE tests need real DNS lookups and 3 live SEC integration tests need internet access. They fail in
  sandboxed environments but should pass on a normal network.

## How to work

1. **Inspect first:** the branch, the working tree, the files involved and existing patterns. Reuse components; don't
   duplicate them.
2. **Keep changes minimal and focused** on the task. Raise any decision the owner needs to make before making it.
3. **Verify before claiming done:**
   - Backend: `.\.venv\Scripts\python.exe -m pytest -q`
   - Frontend, inside `frontend/`: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`
   - Check affected screens in a browser at desktop and phone widths.
4. **Report honestly:** what changed, files touched, test results with real numbers, what was mocked versus tested
   live, and remaining issues. Never claim something was verified unless it was.
5. **Write for a Windows user:** PowerShell commands, one per code block, plain explanations.
