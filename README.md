# RAG Document Chatbot

Upload PDFs, ask questions, and get answers taken from those PDFs, with file and page references.

| Part | Technology | Hosted on |
|---|---|---|
| Frontend | React (Vite) | Vercel |
| Backend | Python / FastAPI | Railway |
| Database | PostgreSQL + pgvector | Supabase |
| File storage | Supabase Storage (private bucket) | Supabase |
| LLM and embeddings | Google Gemini API | Google |

**Why React with Vite rather than Next.js:** the brief allows "Next.js / React". All server work
(upload, RAG, keys) is in the FastAPI backend, so the frontend is a client-side app with no server
code of its own. Vite builds it to static files that Vercel serves directly. Next.js would add a
second server layer that this design does not need.

**Live links** (fill in after deployment)
- App: https://pankaj-rag-chatbot.vercel.app
- API: https://rag-document-chatbot-production-f0a4c0dd.up.railway.app (interactive docs at `/docs`)
- Demo video:

## Features
- PDF upload with processing status, delete, and duplicate detection
- Answers with citations (file name, page, passage); a citation opens the PDF at that page
- Search all documents or only the ticked ones
- Says "I could not find this in your documents" instead of guessing
- Chat history per browser

## Run locally
1. Create the database: run `supabase/schema.sql` and `supabase/storage.sql` in the Supabase SQL editor.
2. Backend:
   ```
   cd backend
   python -m venv .venv
   .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
   pip install -r requirements-dev.txt
   copy .env.example .env          # macOS/Linux: cp .env.example .env
   uvicorn app.main:app --reload
   ```
3. Frontend:
   ```
   cd frontend
   npm install
   copy .env.example .env.local    # macOS/Linux: cp .env.example .env.local
   # Needs Node.js 22.12 or newer
   npm run dev
   ```
4. Open http://localhost:3000. A sample PDF is in `samples/`.

## Documentation
- [Technical documentation](docs/TECHNICAL.md): architecture, RAG pipeline, schema, API, limitations
- [Deployment](docs/DEPLOYMENT.md)
- [Test cases and results](docs/TESTING.md)
