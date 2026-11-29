# Intellina: AI-Powered Diagnostic Study Assistant

Upload a syllabus, notes and past papers. Intellina maps the syllabus, finds exam weightage, writes quizzes **only from your notes**, diagnoses weak topics, and keeps a revision plan up to date.

Stack: React + Vite + Tailwind + Recharts · FastAPI + SQLAlchemy + SQLite · ChromaDB (persistent) · Google Gemini (`google-genai`) · PyMuPDF.

## 1. Setup

Requirements: Python 3.10+, Node 18+, a Gemini API key (https://aistudio.google.com/apikey).

```bash
cp .env.example .env          # then edit .env and set GEMINI_API_KEY and SECRET_KEY
```
Use a `SECRET_KEY` of 32+ characters (e.g. `python -c "import secrets;print(secrets.token_hex(32))"`). The key lives only in the backend `.env` and is never sent to the browser. Without it, AI actions return a clear configuration error (HTTP 503) and nothing is faked.

**Backend** (http://localhost:8000, docs at http://localhost:8000/docs):
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
cd backend
python seed.py                                          # optional; the server also seeds on start
uvicorn main:app --reload --port 8000
```

**Frontend** (http://localhost:5173):
```bash
cd frontend
npm install
npm run dev
```
Login: `student@demo.com` / `demo123`.

## 2. Suggested first run
1. Upload a **Syllabus** (topics are mapped automatically; or use *Topic Mapping → Generate topics*).
2. Upload **Study Material** and wait for status *ready* in *My Documents*.
3. Upload **Past Papers**, then *Topic Mapping → Analyze past papers*.
4. *Diagnostic Quiz* → submit → *Gap Report*.
5. *Revision Plan* → create a plan. Take another quiz and the plan is regenerated automatically (old plans stay in history).

## 3. How it works
- **Ingestion** (`ingestion.py`): PyMuPDF per page (page numbers, heading detection by font size/bold), TXT split by headings; 600-char chunks with 100 overlap; metadata `user_id, document_id, filename, doc_type, page_number, section_heading`; embeddings (FastEmbed using `BAAI/bge-small-en-v1.5`, 384-d) stored in one persistent Chroma collection with cosine distance.
- **RAG engine** (`rag_engine.py`): *Stage A* `retrieve()` filters by `user_id` + `doc_type`, returns text, filename, page, heading, relevance (chunks under `MIN_RELEVANCE` are dropped). *Stage B* `generate_grounded()` gives Gemini only those chunks. The model cites by chunk id (S1, S2…); the backend maps ids to real filename/page and discards unknown ids, so references cannot be invented. No chunks → `NoContextError`, never a general-knowledge answer. Quiz generation, short-answer grading and the tutor all use it.
- **Gap report** (`diagnostic.py`): accuracy = correct / answered (all submitted attempts). Weak < 50%, Medium 50–<80%, Strong ≥ 80%. `priority = (1 − accuracy) × (1 + exam_frequency × 0.2)`. Topics with no answers are **unassessed**, not zero; unassessed topics that appear in past papers are flagged *needs attention*.
- **Revision planner** (`revision_planner.py`): backend allocates 30-minute slots in proportion to priority; Gemini arranges them into days; backend validates (days, daily hours, every topic present, per-topic minutes). After two rejected attempts it uses a deterministic scheduler, labelled `algorithm_fallback` in the UI. Unassessed topics are planned with a neutral assumed accuracy of 50% (shown in the plan).
- **Adaptivity**: `POST /api/quiz/submit` re-plans the active plan for the remaining days; previous plans are kept.

## 4. API (full interactive docs at `/docs`)
All endpoints except login and `/api/system/status` need `Authorization: Bearer <token>`.

| Area | Endpoints |
|---|---|
| Auth | `POST /api/auth/login` · `POST /api/auth/logout` · `GET /api/auth/me` |
| Documents | `POST /api/documents/upload` (multipart `file`, `doc_type` = syllabus / study_material / past_paper) · `GET /api/documents` · `GET /api/documents/{id}/status` · `POST /api/documents/{id}/reprocess` · `DELETE /api/documents/{id}` |
| Topics | `POST /api/topics/generate` · `GET /api/topics` · `GET /api/topics/{id}` |
| Past papers | `POST /api/past-papers/analyze` · `GET /api/past-papers/weightage` |
| Quiz | `POST /api/quiz/generate` `{topic_ids|null, questions_per_topic 2–3}` · `POST /api/quiz/submit` · `GET /api/quiz/history` · `GET /api/quiz/attempts/{id}` |
| Gap report | `GET /api/diagnostics/report` |
| Revision | `POST /api/revision/generate` `{days_remaining, hours_per_day, start_date?}` · `GET /api/revision/current` · `GET /api/revision/history` |
| Tutor | `POST /api/tutor/chat` · `GET /api/tutor/history` |
| Dashboard | `GET /api/dashboard/summary` · `GET /api/dashboard/progress` |
| System | `GET /api/system/status` (is a Gemini key configured) |

Errors: 401 unauthenticated · 404 not found or not yours · 409 quiz already submitted · 422 no relevant study material · 502 AI/malformed output · 503 Gemini key missing.

## 5. Tests
```bash
cd backend && pytest -q
```
17 automated tests cover: classification thresholds, priority formula, chunking, time allocation, plan validation, fallback scheduler, citation validation, login/logout/protected routes, upload validation, ingestion → Chroma retrieval, **user isolation** and doc-type filtering, cross-user document access (404), missing-key error, and **plan adaptation after a new quiz**. Embeddings are replaced by a deterministic offline stub *in tests only*.

## 6. Limitations
- **- Live Gemini features have been tested, including quiz generation and grading. AI features depend on Gemini API availability and quota limits. Embeddings run locally using FastEmbed, so they do not consume Gemini embedding quota.** The code paths are written against the `google-genai` SDK and guarded by validation, but expect to tune prompts or model names on first real run (`GEMINI_MODEL`, `EMBEDDING_MODEL` in `.env`).
- Past-paper matching uses cosine similarity with `TOPIC_MATCH_THRESHOLD=0.55`; adjust if too many questions come out unclassified or mis-mapped.
- Scanned/image-only PDFs have no OCR and are reported as failed.
- Logout revokes the token in memory only (cleared on server restart); JWT is kept in `localStorage`. Fine for a local project, not hardened for production.
- Tutor "follow-ups" use the last few messages to rewrite short queries; conversation is never used as a source of facts.
- TXT files have no page numbers; citations show filename and section heading.
- Accuracy is cumulative over all attempts, so improvement shows gradually.
- Document processing runs in FastAPI background tasks (single process), not a job queue.
