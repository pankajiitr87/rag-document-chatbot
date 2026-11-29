# Demo video script (about 4 minutes)

| Time | Show | Say |
|---|---|---|
| 0:00 | App home page | "A chatbot that answers only from uploaded PDFs, with page references." |
| 0:20 | Upload the sample PDF | "The file goes to Supabase Storage. The backend extracts text page by page, chunks it, embeds it and stores vectors in pgvector." |
| 1:00 | Ask about annual leave | "The question is embedded, the closest chunks are retrieved, and Gemini answers from them." |
| 1:30 | Click the citation | "Each citation opens the original page." |
| 1:50 | Ask about the stock price | "It says it cannot find this instead of guessing." |
| 2:15 | Supabase: tables, a chunk row, storage bucket | "Here are the chunks with page numbers and vectors." |
| 2:45 | Railway `/docs` and `answer_question` and `ingest` in `rag.py` | "The pipeline is in this one file." |
| 3:30 | `docs/TESTING.md` | "35 backend and 4 frontend tests, plus a 6-question smoke test that passed 6/6 against the live Railway backend. If Gemini is busy, the backend falls back to a lighter model." |
| 3:50 | Limitations | "No login, no OCR, no re-ranking yet." |

Do not show the Variables or API keys pages while recording.
