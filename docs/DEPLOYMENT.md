# Deployment

Never put keys in the code or commit a `.env` file.

## 1. Supabase
1. Create a project and save the database password.
2. SQL Editor: run `supabase/schema.sql`, then `supabase/storage.sql`.
3. Copy:
   - **Connect > Session pooler** connection string -> `DATABASE_URL` (put your password in it).
     Use the pooler: the direct connection is IPv6-only on most plans.
   - Project URL -> `SUPABASE_URL`
   - **Settings > API keys**, secret (or service_role) key -> `SUPABASE_SERVICE_KEY`

## 2. Gemini
Create a key in Google AI Studio -> `GEMINI_API_KEY`.

## 3. GitHub
Create an empty repository, then in the project folder:
```
git init
git add .
git status        # check that no .env file is listed
git commit -m "RAG document chatbot"
git branch -M main
git remote add origin https://github.com/YOUR_NAME/rag-document-chatbot.git
git push -u origin main
```

## 4. Railway (backend)
1. New Project > Deploy from GitHub repo.
2. Service Settings: **Root Directory** = `/backend`; **Config file path** = `/backend/railway.json`.
3. Variables: `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_BUCKET=documents`,
   `GEMINI_API_KEY`, `ALLOWED_ORIGINS=http://localhost:3000` (changed in step 6).
4. Settings > Networking > Generate Domain. Open `<domain>/health`; expect `{"status":"ok"}`.

## 5. Vercel (frontend)
1. Add New Project > import the repository.
2. **Root Directory** = `frontend`; framework preset **Vite**.
3. Environment variable `VITE_API_URL` = the Railway URL (with `https://`).
4. Deploy.

## 6. Connect them
In Railway set `ALLOWED_ORIGINS` to the Vercel URL, with no trailing slash. Redeploy.

## 7. Verify
```
pip install httpx
python scripts/smoke_test.py https://YOUR-BACKEND.up.railway.app
```

## Troubleshooting
| Symptom | Check |
|---|---|
| "Cannot reach the server" in the app | `VITE_API_URL` (redeploy Vercel after changing) and `ALLOWED_ORIGINS` |
| Backend will not start | `DATABASE_URL` is the Session pooler string; password characters like `@` are URL-encoded |
| "File storage failed" | `SUPABASE_URL`, secret key, and that `storage.sql` was run |
| Document fails with "AI service failed" | Railway logs: key, quota, or model name |
| Gemini 404 or 400 errors | Check `GEMINI_CHAT_MODEL` is available to your key; the API version is set in `backend/app/ai.py` |
| Everything answers "not found" | Lower `MIN_SIMILARITY`, for example to 0.4 |
| Slow answers, logs show `trying the next model` | The main Gemini model is busy (429/503); the fallback in `GEMINI_FALLBACK_MODELS` answered. No action needed |
| `ValidationError ... Field required` in Deploy Logs | Variables were not added to the service (service > Variables tab), or not deployed |
