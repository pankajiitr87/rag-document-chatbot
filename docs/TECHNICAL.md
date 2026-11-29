# Technical documentation

## Architecture
```
Browser (React app on Vercel)
        |  HTTPS + X-Session-Id
        v
FastAPI (Railway) ----> Supabase Storage   (original PDFs)
        |        ----> Supabase Postgres  (documents, chunks + vectors, history)
        +------------> Gemini API         (embeddings, answers)
```

## RAG pipeline
**Ingestion** (background task after upload)
```
validate -> store PDF -> extract text per page -> chunk -> embed -> save in one transaction
```
**Question**
```
embed question -> cosine search (top 6) -> drop weak matches -> prompt with numbered sources
-> JSON answer -> check citations -> return answer + file/page
```

| Choice | Value | Reason |
|---|---|---|
| Text extraction | pypdf, page by page | Keeps the page number |
| Chunk size / overlap | 1200 / 200 characters | A few paragraphs; overlap keeps sentences that cross a boundary |
| Chunks never cross pages | yes | Every citation has exactly one page |
| Embedding model | `gemini-embedding-001`, 768 dimensions | Supports separate document and query task types |
| Vector index | HNSW, cosine distance | Fast approximate search |
| Chat model | `gemini-3.5-flash` (env setting) | Fast, supports JSON schema output; `gemini-3.8-flash` timed out (504) in testing |
| Fallback chat models | `gemini-3.5-flash-lite`, `gemini-flash-lite-latest` | Tried in order when the main model returns 429/503/504 or times out |
| Gemini call limit | 20 s per chat attempt (60 s per embedding batch), 2 attempts per model | A stuck call is abandoned, so a request cannot hang |
| Top K / minimum similarity | 6 / 0.5 | Starting values, not tuned on a benchmark |

## Guarding against wrong answers
1. If no chunk passes the similarity cutoff, the LLM is not called.
2. The prompt allows only the supplied sources.
3. The model returns JSON (`found`, `answer`, `cited_sources`).
4. Citation numbers that do not exist are dropped. An answer with no valid citation is replaced
   by "not found".
5. Document text is marked as data, to reduce prompt injection from uploaded files.

These lower the risk. They do not prove that every sentence is supported by its cited passage.

## Database schema
Full SQL: [`supabase/schema.sql`](../supabase/schema.sql).

| Table | Main columns |
|---|---|
| `documents` | id, session_id, filename, storage_path, file_hash, page_count, chunk_count, status, error |
| `chunks` | id, document_id (cascade delete), page_number, chunk_index, content, embedding `vector(768)` |
| `chat_messages` | id, session_id, question, answer, found, sources (jsonb) |

- `unique (session_id, file_hash)` stops duplicate uploads.
- Row Level Security is on with no policies, so Supabase's public API cannot read the tables.

## API
All `/api` routes need the header `X-Session-Id: <uuid>`. Interactive docs are at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Checks the API and database |
| POST | `/api/documents` | Upload a PDF (202, processed in background) |
| GET | `/api/documents` | List documents and status |
| GET | `/api/documents/{id}/url` | One-hour signed link to the PDF |
| DELETE | `/api/documents/{id}` | Delete file, record and chunks |
| POST | `/api/chat` | `{"question": "...", "document_ids": ["..."]}` |
| GET | `/api/chat/history` | Last 50 questions and answers |

Errors: 400 bad session id, 404 not found, 409 duplicate, 413 too large, 415 not a PDF,
422 invalid input, 502 AI or storage failure.

## Security
- Keys exist only on the backend, as environment variables.
- CORS allows only the configured frontend origin.
- Uploads are checked by content and size; the user's file name is never used as a storage path.
- All SQL is parameterised. Every query is filtered by session.

## Known limitations
- **No login.** The session id separates browsers but is not authentication.
- **No rate limiting.** A public URL can use up the Gemini quota.
- **No OCR.** Scanned PDFs are rejected with a message.
- **Tables and multi-column layouts** may extract in the wrong order.
- **No re-ranking** and no keyword (hybrid) search.
- **Follow-up questions** are answered on their own; earlier turns are not sent to the model.
- **Background processing runs inside the API process.** A restart interrupts it; such documents
  are marked failed at a later startup (after 15 minutes). A job queue would fix this.

## Next improvements
Login with Supabase Auth, rate limiting, a job queue, hybrid search with re-ranking, OCR,
follow-up question rewriting, and a labelled question set to tune chunking and the cutoff.
