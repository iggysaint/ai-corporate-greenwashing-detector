# Substantia

**Is there proof behind the promise?** Substantia reads a company's published report, picks out its sustainability claims, and puts each one beside what the same report shows.

- **Markets:** Ghana Stock Exchange companies (annual and sustainability reports) and US-listed companies (SEC 10-K filings).
- **Result:** an ESG Integrity Score from 0 to 100, with every claim, passage, page and weight behind it.
- **Cost:** free. No paid APIs, no AI provider, no account.

The score measures how well claims are backed by the document they appear in. It is not an ESG performance rating, proof of greenwashing, an audit, or investment advice.

## Run it on Windows

Paste this into PowerShell in the folder where you want the project. It installs what's missing, then starts both parts:

```powershell
irm https://raw.githubusercontent.com/iggysaint/ai-corporate-greenwashing-detector/master/scripts/setup-windows.ps1 | iex
```

Or start the two parts yourself, each in its own window from the project folder:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
cd frontend; npm run dev
```

Then open http://localhost:3000.

**Set your contact details first.** The SEC requires automated tools to identify themselves. In `.env`, set `SEC_USER_AGENT` to your own name and email. They are sent only to the SEC.

## How it works

1. **Find the company** through SEC EDGAR, or the free community listings API for Ghana.
2. **Read one document:** the latest 10-K, a report from the checked catalogue, or a public link you supply.
3. **Pick out claims:** results, targets, figures, policies and general statements about environmental, social and governance topics.
4. **Look for evidence** in the rest of the document. A claim is never evidence for itself, and a claim with a figure needs a matching figure.
5. **Give a verdict and a score** using fixed, published rules. The same document always gives the same score.

The rules are in [docs/ESG_INTEGRITY_SCORE_METHODOLOGY.md](docs/ESG_INTEGRITY_SCORE_METHODOLOGY.md) (version 1.3.0) and on the site's Method page.

| Folder | What's in it |
| --- | --- |
| `app/` | The API (Python, FastAPI): retrieval, claims, evidence, verdicts, scoring |
| `frontend/` | The website (Next.js, TypeScript). See [frontend/README.md](frontend/README.md) |
| `tests/` | API tests |
| `docs/` | [Method](docs/ESG_INTEGRITY_SCORE_METHODOLOGY.md) and [deployment](docs/DEPLOYMENT.md) |
| `scripts/` | Windows setup and live-source checks |

While the API runs locally, its interactive reference is at http://127.0.0.1:8000/docs.

## Check your changes

API, from the project folder:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

```powershell
.\.venv\Scripts\python.exe -m pytest -q -m "not integration"
```

Leave out `-m "not integration"` to also run three tests against the live SEC service.

Website, from `frontend`: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`.

The same checks run on GitHub for every pull request.

## Known limits

- One document is read at a time. Evidence published elsewhere isn't considered.
- Verdicts come from word, figure and date rules, not human reading. Accuracy hasn't been measured against expert reviewers.
- Scanned PDFs without selectable text can't be read, except three checked ones for Unilever Ghana and Access Bank (Ghana). Their text was
  read once with the free tool Tesseract and stored in `app/scans/`. It can contain misread words and figures, so those results carry a warning.
- Checked reports are on file for 27 of the 29 Ghana companies, the newest from 2023 to 2025 except for Produce Buying Company and Cocoa Processing Company (2022).
  The rest need a link. The exchange's own site, gse.com.gh, refuses downloads from the hosted API.
- Results are saved in the browser. The API keeps nothing after a restart.

Security notes are in [SECURITY.md](SECURITY.md).
