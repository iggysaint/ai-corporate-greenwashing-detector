# CLAUDE.md — Substantia

Standing instructions for any AI session working in this repository. The code is the source of truth wherever it
differs from this file. Continue the existing project: do not restart it, start new phases, or add unrelated features.

## Product

**Substantia** (formerly "AI Corporate Greenwashing Detector" / "ESG Integrity Intelligence"; the GitHub repository keeps the old
name) reads one company report, picks out its sustainability claims, and shows each beside the evidence in the same report. It
gives an **ESG Integrity Score** (0–100). Markets: Ghana Stock Exchange and US SEC filings.

The score measures how well claims are backed by the document. It is not an ESG rating, proof of greenwashing, an audit, or
investment advice; keep that visible wherever scores appear. See `README.md`, `SECURITY.md` and `docs/`.

## Hard constraints

1. **Free only.** No paid APIs or services of any kind. OpenAI and all LLM code were deliberately removed; claim
   evaluation is deterministic and rule-based. Do not reintroduce a paid provider, even as an option.
2. **No fabricated data.** Never invent scores, statistics, reporting periods, history, trends, sources or risk
   ratings. Show only what the backend returns, and say so honestly when data is missing.
3. **Null is not zero.** Null overall or pillar scores display as "Insufficient Data". Insufficient-evidence claims
   are excluded from scoring and never shown as low scores.
4. **Out of scope unless explicitly requested:** authentication, billing, news monitoring, a second frontend app.
5. **Security:** keep every protection listed in `SECURITY.md`. Reports are downloaded only through `safe_download_document`. Render external text and quotes as plain text, never as HTML.
   Allow only http(s) links. Never commit `.env` files or secrets.
6. **Privacy:** personal contact details never go in the repository. `SEC_USER_AGENT` is set in `.env` and sent only to the SEC.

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

- **Pipeline:** company (`sec_service`, `gse_service`) → document → claims (`claims_service`) → evidence (`evidence_service`) →
  verdict (`llm_service`; the name is historical, it is rule-based) → score (`scoring_service`).
- **Rules that must not regress** (`tests/test_engine_quality.py`, `tests/test_hardening.py`):
  - A claim is never evidence for itself or a near-copy of itself.
  - A claim with a figure needs a matching figure; percentages must be comparable before they conflict.
  - One general statement never backs another: without a figure in the claim, the passage needs a concrete amount.
  - Disclaimers, world forecasts and other bodies' goals (`DISCLAIMER` in `app/utils/text.py`) are neither claims nor evidence. A company's doubt
    about its own goal is not a claim, but stays available as a caveat, and so does a regulator's fine or notice against it.
  - Notices that securities rules require (`LEGAL_NOTICE`: where a code is published, waivers, "incorporated by reference") are neither, and who a
    policy "applies to" doesn't show that it is used.
  - Titles, tables of contents, flattened tables, career histories and the auditor's own statement are neither claims nor evidence.
  - 10-K sections come from real headings only (`_item_headings` in `document_service.py`), not from mentions such as "refer to Item 1A", and no
    long stretch of text is dropped.
  - Document identity includes the source URL. Results from user-submitted links are never shared through the cache or history.
  - Split text with `app/utils/text.py`. GSE PDFs become one section per page (`page_12`), so evidence cites pages.
- **Method 1.7.0:** `docs/ESG_INTEGRITY_SCORE_METHODOLOGY.md`. Any rule change needs a version bump, a "Changes in" entry there, and
  matching text in `frontend/src/app/methodology/page.tsx`. No overall score below 3 checkable claims or 50% evidence coverage.
  Confidence never exceeds medium.
- **State** is in memory in one process: run one worker.
- **Errors** are `{detail, error}` with generic text.

## Frontend (`frontend/`)

See `frontend/README.md` for pages and design rules, and `frontend/AGENTS.md` before using a Next.js API.

- Pages that read `useSearchParams` sit inside `<Suspense>`. Next.js keeps left pages mounted but hidden and runs their effect
  clean-ups, so assessments run in `src/components/workspace.tsx`, not in a page.
- `src/lib/api/types.ts` mirrors the Pydantic models. Change both together.

## Open items

- Scores from versions before method 1.7.0 are not comparable.
- Accuracy has not been measured against human reviewers.
- `app/services/gse_reports.py` has checked reports for 27 of 29 Ghana companies. Missing: ALW and GCB (MarketScreener refuses the app and AfricanFinancials uses a captcha). `gse.com.gh`,
  `unileverghana.com` and `gcbbank.com.gh` refuse the app; don't disguise it to get round that. Access Bank's own site sends an incomplete
  certificate chain; never turn off certificate checks.
- When a new holding company takes over a US ticker, the SEC doesn't link it to the old registrant. Add the pair to `PREDECESSOR_CIKS` in
  `sec_service.py` only after confirming it in the Form 8-K12B.
- UNIL and ACCESS are scans: `scan_text` entries read once by `scripts/read_scan.py` into `app/scans/`, used only when the download's SHA-256
  matches, and labelled in the app (`scanned`). Compare every quoted figure with the page images before adding another, and again after
  any rule change that alters what is quoted from them.

## How to work

1. **Inspect first:** the branch, the working tree, the files involved and existing patterns. Reuse components; don't
   duplicate them.
2. **Keep changes minimal and focused** on the task. Raise any decision the owner needs to make before making it.
3. **Verify before claiming done:**
   - Backend: `.\.venv\Scripts\python.exe -m pytest -q -m "not integration"` (offline; without `-m` it also calls the live SEC)
   - Frontend, inside `frontend/`: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`
   - Check affected screens in a browser at desktop and phone widths.
4. **Report honestly:** what changed, files touched, test results with real numbers, what was mocked versus tested
   live, and remaining issues. Never claim something was verified unless it was.
5. **Write for a Windows user:** PowerShell commands, one per code block, plain explanations.
