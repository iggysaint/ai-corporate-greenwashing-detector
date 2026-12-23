# Security

## Reporting a problem

Use **Security > Report a vulnerability** on the GitHub repository. Please don't open a public issue.

## What is protected, and how

| Risk | Protection | Code |
| --- | --- | --- |
| A submitted link used to reach internal systems (SSRF) | Only public web addresses on ports 80 and 443. Every redirect is re-checked, and the connection goes to the exact address that was checked | `app/utils/security.py` |
| Huge, slow or disguised files | 50 MB, 120 s download, 600 pages, 150 s reading time; content type and file signature checked | `app/utils/security.py`, `app/services/gse_service.py` |
| Overload | Per-visitor limits and a queue for analyses; bounded caches | `app/utils/http_security.py`, `app/utils/cache.py` |
| One visitor's report shown to others as a company's result | Results from submitted links go only to the person who asked | `app/services/scoring_service.py` |
| Hostile text in a report | Always shown as plain text; the site's content policy blocks other hosts and framing | `frontend/next.config.ts` |
| Leaked details | Generic error messages; API docs off in production; no secrets in browser code | `app/main.py` |
| Vulnerable packages | Pinned versions, weekly update proposals, audits on every pull request | `.github/` |

## Known gaps

- There are no accounts. Anyone who can reach the API can use it within the limits.
- Limits and caches live in one process. On Vercel, busy periods can start several copies, each with its own limits.
- The site's script policy allows inline scripts, because its pages are prerendered.
- Reading a malicious PDF is time-limited between pages, not sandboxed.
