
"""Intellina API. Business logic lives in the feature modules; this file wires HTTP to them."""
import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

import analytics, auth, config, diagnostic, evaluator, ingestion, past_paper_analyzer, quiz_generator
import rag_engine, revision_planner, topic_mapper, tutor
from database import get_db, init_db
from models import Document, QuizAttempt, RevisionPlan, Topic, User
from schemas import ChatRequest, LoginRequest, QuizGenerateRequest, QuizSubmitRequest, RevisionRequest
from seed import seed_demo

logging.basicConfig(level=logging.INFO)
DOC_TYPES = {"syllabus", "study_material", "past_paper"}


@asynccontextmanager
async def lifespan(_):
    init_db()
    seed_demo()
    yield

app = FastAPI(
    title="Intellina API",
    version="1.0.0",
    lifespan=lifespan
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


@app.exception_handler(rag_engine.GeminiNotConfigured)
async def _h1(_, e):
    return JSONResponse({"detail": str(e), "code": "gemini_not_configured"}, 503)


@app.exception_handler(rag_engine.NoContextError)
async def _h2(_, e):
    return JSONResponse({"detail": str(e), "code": "no_context"}, 422)


@app.exception_handler(rag_engine.AIResponseError)
async def _h3(_, e):
    return JSONResponse({"detail": f"AI service problem: {e}", "code": "ai_error"}, 502)


@app.exception_handler(ValueError)
async def _h4(_, e):
    return JSONResponse({"detail": str(e)}, 400)


CurrentUser = Depends(auth.get_current_user)


def doc_dict(d: Document) -> dict:
    return {
        "id": d.id,
        "filename": d.filename,
        "doc_type": d.doc_type,
        "size_bytes": d.size_bytes,
        "status": d.status,
        "error": d.error,
        "page_count": d.page_count,
        "chunk_count": d.chunk_count,
        "created_at": d.created_at.isoformat()
    }


def own_doc(db: Session, user: User, doc_id: int) -> Document:
    d = db.query(Document).filter(
        Document.id == doc_id,
        Document.user_id == user.id
    ).first()

    if not d:
        raise HTTPException(404, "Document not found.")

    return d


# ------------------------------------------------------------------ system
@app.get("/api/system/status")
def system_status():
    return {
        "gemini_configured": bool(config.GEMINI_API_KEY),
        "model": config.GEMINI_MODEL,
        "embedding_model": config.EMBEDDING_MODEL
    }


# ------------------------------------------------------------------ auth
@app.post("/api/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(
        User.email == body.email.strip().lower()
    ).first()

    if not user or not auth.verify_password(body.password, user.hashed_password):
        raise HTTPException(401, "Incorrect email or password.")

    return {
        "access_token": auth.create_access_token(user.id),
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email
        }
    }


@app.post("/api/auth/logout")
def logout(
    creds: HTTPAuthorizationCredentials = Depends(auth.bearer),
    user: User = CurrentUser
):
    auth.revoke(creds.credentials)
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: User = CurrentUser):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "created_at": user.created_at.isoformat()
    }


# ------------------------------------------------------------------ documents
@app.post("/api/documents/upload", status_code=201)
async def upload(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    if doc_type not in DOC_TYPES:
        raise HTTPException(
            422,
            "doc_type must be syllabus, study_material or past_paper."
        )

    ext = Path(file.filename or "").suffix.lower()

    if ext not in (".pdf", ".txt"):
        raise HTTPException(415, "Only PDF and TXT files are supported.")

    safe = re.sub(
        r"[^A-Za-z0-9._-]",
        "_",
        Path(file.filename).name
    )

    folder = config.UPLOAD_DIR / str(user.id)
    folder.mkdir(parents=True, exist_ok=True)

    path = folder / f"{uuid.uuid4().hex[:8]}_{safe}"

    size = 0
    first_chunk = b""

    try:
        with path.open("wb") as out:
            while True:
                chunk = await file.read(64 * 1024)

                if not chunk:
                    break

                if not first_chunk:
                    first_chunk = chunk[:5]

                size += len(chunk)

                if size > config.MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(
                        413,
                        f"File exceeds {config.MAX_UPLOAD_MB} MB."
                    )

                out.write(chunk)

        if size == 0:
            raise HTTPException(400, "The file is empty.")

        if ext == ".pdf" and not first_chunk.startswith(b"%PDF"):
            raise HTTPException(400, "This file is not a valid PDF.")

    except Exception:
        path.unlink(missing_ok=True)
        raise

    finally:
        await file.close()

    doc = Document(
        user_id=user.id,
        filename=Path(file.filename).name,
        stored_path=str(path),
        doc_type=doc_type,
        size_bytes=size,
        status="pending"
    )

    db.add(doc)
    db.commit()
    db.refresh(doc)

    background.add_task(ingestion.process_document, doc.id)

    return doc_dict(doc)


@app.get("/api/documents")
def list_documents(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    rows = db.query(Document).filter(
        Document.user_id == user.id
    ).order_by(Document.created_at.desc()).all()

    return [doc_dict(d) for d in rows]


@app.get("/api/documents/{document_id}/status")
def document_status(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    d = own_doc(db, user, document_id)

    return {
        "id": d.id,
        "status": d.status,
        "error": d.error,
        "chunk_count": d.chunk_count
    }


@app.post("/api/documents/{document_id}/reprocess")
def reprocess(
    document_id: int,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    d = own_doc(db, user, document_id)

    d.status, d.error = "pending", None
    db.commit()

    background.add_task(ingestion.process_document, d.id)

    return doc_dict(d)


@app.delete("/api/documents/{document_id}")
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    d = own_doc(db, user, document_id)

    try:
        rag_engine.delete_document_chunks(d.id, user.id)
    except Exception as e:
        logging.warning("Chroma cleanup failed: %s", e)

    Path(d.stored_path).unlink(missing_ok=True)

    db.delete(d)
    db.commit()

    return {"ok": True}


# ------------------------------------------------------------------ topics & past papers
@app.post("/api/topics/generate")
def generate_topics(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return topic_mapper.generate_topics(db, user)


@app.get("/api/topics")
def get_topics(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return topic_mapper.topic_tree(
        db,
        user.id,
        past_paper_analyzer.frequencies(db, user.id)
    )


@app.get("/api/topics/{topic_id}")
def get_topic(
    topic_id: int,
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    t = db.query(Topic).filter(
        Topic.id == topic_id,
        Topic.user_id == user.id
    ).first()

    if not t:
        raise HTTPException(404, "Topic not found.")

    subs = db.query(Topic).filter(
        Topic.parent_id == t.id,
        Topic.is_active == True
    ).order_by(Topic.position).all()  # noqa: E712

    return {
        "id": t.id,
        "name": t.name,
        "kind": t.kind,
        "description": t.description,
        "subtopics": [s.name for s in subs],
        "exam_frequency": past_paper_analyzer.frequencies(
            db, user.id
        ).get(t.id, 0)
    }


@app.post("/api/past-papers/analyze")
def analyze_papers(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return past_paper_analyzer.analyze(db, user)


@app.get("/api/past-papers/weightage")
def weightage(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return past_paper_analyzer.weightage(db, user.id)


# ------------------------------------------------------------------ quiz
@app.post("/api/quiz/generate")
def quiz_generate(
    body: QuizGenerateRequest,
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return quiz_generator.generate_quiz(
        db,
        user,
        body.topic_ids,
        body.questions_per_topic
    )


@app.post("/api/quiz/submit")
def quiz_submit(
    body: QuizSubmitRequest,
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    try:
        result = evaluator.submit_attempt(
            db,
            user,
            body.attempt_id,
            {a.question_id: a.answer for a in body.answers}
        )
    except LookupError as e:
        raise HTTPException(404, str(e))
    except PermissionError as e:
        raise HTTPException(409, str(e))

    result["plan_updated"], result["plan_message"] = False, None

    try:
        plan = revision_planner.refresh_active_plan(db, user)

        if plan:
            result["plan_updated"] = True
            result["plan_message"] = (
                "Your revision plan was updated using these results."
            )

    except Exception as e:
        logging.warning("Plan refresh failed: %s", e)
        result["plan_message"] = (
            "Quiz saved, but the revision plan could not be updated "
            "automatically. Regenerate it on the Revision Plan page."
        )

    return result


@app.get("/api/quiz/history")
def quiz_history(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return analytics.score_history(db, user.id)[::-1]


@app.get("/api/quiz/attempts/{attempt_id}")
def quiz_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    a = db.query(QuizAttempt).filter(
        QuizAttempt.id == attempt_id,
        QuizAttempt.user_id == user.id,
        QuizAttempt.status == "submitted"
    ).first()

    if not a:
        raise HTTPException(404, "Quiz attempt not found.")

    return evaluator.review(db, a)


# ------------------------------------------------------------------ diagnostics, revision
@app.get("/api/diagnostics/report")
def gap_report(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return diagnostic.build_report(db, user.id)


@app.post("/api/revision/generate")
def revision_generate(
    body: RevisionRequest,
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return revision_planner.plan_dict(
        revision_planner.generate_plan(
            db,
            user,
            body.days_remaining,
            body.hours_per_day,
            body.start_date
        )
    )


@app.get("/api/revision/current")
def revision_current(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    p = db.query(RevisionPlan).filter(
        RevisionPlan.user_id == user.id,
        RevisionPlan.is_active == True
    ).first()  # noqa: E712

    return revision_planner.plan_dict(p) if p else None


@app.get("/api/revision/history")
def revision_history(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    rows = db.query(RevisionPlan).filter(
        RevisionPlan.user_id == user.id
    ).order_by(RevisionPlan.id.desc()).all()

    return [revision_planner.plan_dict(p) for p in rows]


# ------------------------------------------------------------------ tutor
@app.post("/api/tutor/chat")
def tutor_chat(
    body: ChatRequest,
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return tutor.chat(db, user, body.message.strip())


@app.get("/api/tutor/history")
def tutor_history(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return tutor.history(db, user.id)


# ------------------------------------------------------------------ dashboard
@app.get("/api/dashboard/summary")
def dashboard_summary(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return analytics.summary(db, user)


@app.get("/api/dashboard/progress")
def dashboard_progress(
    db: Session = Depends(get_db),
    user: User = CurrentUser
):
    return analytics.progress(db, user.id)
