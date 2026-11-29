"""Extract questions from past papers (Gemini), match each to a syllabus topic by embedding similarity.
Questions below the similarity threshold are stored as 'unclassified' instead of forcing a mapping."""
import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session
import config
import ingestion
import rag_engine
from models import Document, PastPaperQuestion, Topic, User

PROMPT = """Below is text from a past exam paper. Extract each individual question (treat lettered sub-parts of one
question as part of that question unless they are clearly independent). Copy the question text faithfully; do not invent
questions and ignore instructions/headers. Return JSON: {"questions": [{"number": "string", "text": "string", "marks": number or null}]}

PAPER TEXT:
"""


def _windows(pages: list[dict], limit: int = 8000) -> list[str]:
    out, cur = [], ""
    for p in pages:
        piece = f"\n[Page {p['page_number']}]\n{p['text']}"
        if cur and len(cur) + len(piece) > limit:
            out.append(cur); cur = ""
        cur += piece
    if cur.strip():
        out.append(cur)
    return out


def match_topics(q_vecs: np.ndarray, t_vecs: np.ndarray, threshold: float) -> list[tuple[int | None, float]]:
    """Return (topic_index or None, best_similarity) per question. Pure function, unit-tested."""
    sims = q_vecs @ t_vecs.T
    out = []
    for row in sims:
        j = int(np.argmax(row)); best = float(row[j])
        out.append((j if best >= threshold else None, best))
    return out


def analyze(db: Session, user: User) -> dict:
    papers = db.query(Document).filter(Document.user_id == user.id, Document.doc_type == "past_paper").all()
    if not papers:
        raise ValueError("Upload documents categorised as Past Papers first.")
    topics = db.query(Topic).filter(Topic.user_id == user.id, Topic.kind == "topic", Topic.is_active == True).all()  # noqa: E712
    if not topics:
        raise ValueError("Generate syllabus topics first (Topic Mapping page).")
    units = {t.id: t.name for t in db.query(Topic).filter(Topic.user_id == user.id, Topic.kind == "unit")}

    extracted = []  # (doc, text, marks)
    for d in papers:
        seen = set()
        for w in _windows(ingestion.extract_pages(d.stored_path)):
            data = rag_engine.call_json(PROMPT + w)
            for q in (data.get("questions") if isinstance(data, dict) else []) or []:
                text = str(q.get("text", "")).strip() if isinstance(q, dict) else ""
                key = " ".join(text.lower().split())[:200]
                if len(text) < 10 or key in seen:
                    continue
                seen.add(key)
                marks = q.get("marks")
                extracted.append((d, text, float(marks) if isinstance(marks, (int, float)) else None))
    if not extracted:
        raise rag_engine.AIResponseError("No questions could be extracted from the past papers.")

    t_texts = [f"{units.get(t.parent_id, '')}: {t.name}. {t.description or ''}" for t in topics]
    t_vecs = np.array(rag_engine.embed_texts(t_texts, "SEMANTIC_SIMILARITY"))
    q_vecs = np.array(rag_engine.embed_texts([e[1] for e in extracted], "SEMANTIC_SIMILARITY"))
    matches = match_topics(q_vecs, t_vecs, config.TOPIC_MATCH_THRESHOLD)

    db.query(PastPaperQuestion).filter(PastPaperQuestion.user_id == user.id,
                                       PastPaperQuestion.document_id.in_([d.id for d in papers])).delete(synchronize_session=False)
    mapped = 0
    for (d, text, marks), (j, sim) in zip(extracted, matches):
        db.add(PastPaperQuestion(user_id=user.id, document_id=d.id, question_text=text, marks=marks,
                                 topic_id=topics[j].id if j is not None else None, similarity=round(sim, 4),
                                 status="mapped" if j is not None else "unclassified"))
        mapped += j is not None
    db.commit()
    return {"questions_extracted": len(extracted), "mapped": mapped, "unclassified": len(extracted) - mapped}


def frequencies(db: Session, user_id: int) -> dict[int, int]:
    rows = (db.query(PastPaperQuestion.topic_id, func.count()).filter(
        PastPaperQuestion.user_id == user_id, PastPaperQuestion.status == "mapped")
        .group_by(PastPaperQuestion.topic_id).all())
    return {tid: n for tid, n in rows}


def weightage(db: Session, user_id: int) -> dict:
    freq = frequencies(db, user_id)
    total_q = db.query(PastPaperQuestion).filter(PastPaperQuestion.user_id == user_id).count()
    unclassified = db.query(PastPaperQuestion).filter(PastPaperQuestion.user_id == user_id,
                                                      PastPaperQuestion.status == "unclassified").count()
    topics = db.query(Topic).filter(Topic.user_id == user_id, Topic.kind == "topic", Topic.is_active == True).all()  # noqa: E712
    mapped_total = sum(freq.values()) or 1
    rows = [{"topic_id": t.id, "topic": t.name, "frequency": freq.get(t.id, 0),
             "share_percent": round(100 * freq.get(t.id, 0) / mapped_total, 1)} for t in topics]
    rows.sort(key=lambda r: -r["frequency"])
    return {"rows": rows, "total_questions": total_q, "unclassified": unclassified}
