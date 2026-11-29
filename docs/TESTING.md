# Test cases and results

## How to run
```
# backend (TEST_DATABASE_URL must be a THROWAWAY database with schema.sql applied;
# the tests empty its tables)
cd backend
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/ragtest pytest -v
# PowerShell: $env:TEST_DATABASE_URL="postgresql://..."; pytest -v

# frontend
cd frontend
npm test
npm run build
```

## Automated results (28 November 2026)
Run on PostgreSQL 16 + pgvector 0.6.0. **Gemini and Supabase Storage are replaced by fakes**
in these tests, so they check the application logic, not model quality.

| Area | Test cases | Result |
|---|---|---|
| Chunking | size limit, no lost words, overlap, no-space text, bad settings, page numbers | Pass |
| PDF parsing | page numbers, corrupt file, no text, page limit | Pass |
| Gemini wrapper | vector normalising, retry on 429, no retry on 400, busy model falls back to the next model, stuck call abandoned after the deadline | Pass |
| Upload | processed, non-PDF 415, too large 413, duplicate 409, failure then retry, scanned PDF | Pass |
| Retrieval and answers | correct file and page, document filter, unrelated question skips LLM | Pass |
| Grounding | model says not found, invented citation, missing citation | Pass |
| Isolation | another session cannot list, open, delete or search a document | Pass |
| Other API | health, delete with cascade, history, invalid input, missing header, AI failure 502 | Pass |
| **Backend total** | **35** | 33 passed on 28 Nov; on 29 Nov 2 tests were added (fallback, deadline) and the 14 unit tests re-run: 14 passed. The 21 database-backed API tests were not re-run after this change |
| Frontend API client | session id, error text, request format, network failure | 4 passed |
| Frontend build | `vite build` | Succeeded |

A browser run (upload, ask, open passage, reload history, mobile width) also worked against the
real backend with local stand-ins for Gemini and Storage, with no console errors.

## Live results (real Gemini and Supabase)
**29 November 2026, backend running locally** against the real Supabase project (Postgres 17,
pgvector 0.8.2, private Storage bucket) and the real Gemini API (`gemini-embedding-001`,
`gemini-3.5-flash`). Command: `python scripts/smoke_test.py http://localhost:8000`

| Question | Expected | Got page(s) | Result |
|---|---|---|---|
| How many days of paid annual leave do full-time employees get? | '24', page 2 | [2] | PASS |
| How many unused leave days can be carried forward? | '8', page 2 | [2] | PASS |
| What is the daily meal allowance for domestic travel? | '800', page 3 | [3] | PASS |
| When can a new joiner start working remotely? | '3', page 4 | [4] | PASS |
| What is the company's stock price? | refused | - | PASS |
| Who won the 2011 Cricket World Cup? | refused | - | PASS |

**6/6 passed.** Re-run after adding model fallback, while `gemini-3.5-flash` was returning
429/503: 6/6 passed, with `gemini-3.5-flash-lite` answering when the main model was busy.

**29 November 2026, deployed backend on Railway**
(`https://rag-document-chatbot-production-f0a4c0dd.up.railway.app`), same Supabase project and
Gemini key. Command: `python scripts/smoke_test.py https://rag-document-chatbot-production-f0a4c0dd.up.railway.app`

| Question | Expected | Got page(s) | Result |
|---|---|---|---|
| How many days of paid annual leave do full-time employees get? | '24', page 2 | [2] | PASS |
| How many unused leave days can be carried forward? | '8', page 2 | [2] | PASS |
| What is the daily meal allowance for domestic travel? | '800', page 3 | [3] | PASS |
| When can a new joiner start working remotely? | '3', page 4 | [4] | PASS |
| What is the company's stock price? | refused | - | PASS |
| Who won the 2011 Cricket World Cup? | refused | - | PASS |

**6/6 passed.**

Issue found and fixed during deployment testing: before commit `363d77f`, a Gemini request that
never returned made `/api/chat` hang (the client timed out after 90-300 s). The fix gives each
Gemini call a hard deadline and falls back to another model when the main one is busy.

## Manual checks on the deployed app
Run on 29 November 2026 at https://pankaj-rag-chatbot.vercel.app (backend on Railway).

| Check | Result |
|---|---|
| Upload `samples/sample-handbook.pdf`; status becomes ready | Pass |
| Ask about annual leave; answer cites page 2 | Pass |
| Click the citation; PDF opens at page 2 | Pass |
| Ask something not in the PDF; it refuses | Pass |
| Upload a non-PDF (`samples/fake-document.pdf`, `samples/notes.txt`); clear error "Only PDF files are accepted." (HTTP 415) | Pass |
| Delete the document; it disappears | Pass |
