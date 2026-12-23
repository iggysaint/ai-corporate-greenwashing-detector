# Substantia website

Next.js 16 (App Router), React 19, strict TypeScript and Tailwind CSS 4. The browser calls the API directly and shows its results unchanged.

| Address | Page |
| --- | --- |
| `/` | Find a company |
| `/company?market=&ticker=` | One workspace per company: choose a report, see the score, read claims beside evidence. `doc`, `view` and `claim` in the address say what is open |
| `/saved` | Results saved in this browser |
| `/methodology` | How the score works |

## Settings

| Variable | Default | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://127.0.0.1:8000` | Address of the API |
| `NEXT_PUBLIC_ANALYSIS_TIMEOUT_MS` | `300000` | How long to wait for an assessment (at least 60000) |

Both are built into the browser code. Never put a secret in them, and rebuild after changing them.

## Design rules

- **Serif is the company speaking; sans is Substantia speaking.** Use `.doc` for anything quoted from a document.
- **Yellow means evidence**, and nothing else.
- **Every verdict has a shape and a word** as well as a colour.
- **Missing is never zero.** A null score is shown in words.
- Text from documents is rendered as plain text only.

## Where things are

- `src/lib/api/`: typed client and types that mirror the API's models
- `src/lib/library.ts`: saved results; `src/lib/highlight.ts`: shared-word highlighting
- `src/components/workspace.tsx`: running assessments. They live above the pages because Next.js hides pages you leave and runs their clean-up code
- `src/components/ruler.tsx`, `claim-pair.tsx`: the two signature views

Read `AGENTS.md` before using a Next.js API: this version differs from older ones.
