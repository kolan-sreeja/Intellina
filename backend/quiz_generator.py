"""Grounded quiz generation: per topic, retrieve study-material chunks (Stage A) then generate (Stage B)."""
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy.orm import Session
import rag_engine
from rag_engine import AIResponseError, NoContextError
from models import QuizAttempt, QuizQuestion, Topic, User

HINT = ('{"questions":[{"question":"string","question_type":"multiple_choice|short_answer",'
        '"options":["4 option texts without letter prefixes, only for multiple_choice"],'
        '"correct_answer":"for multiple_choice: exactly one of the options; for short_answer: a concise model answer",'
        '"explanation":"why, based only on the context","source_ids":["S1"]}]}')


def validate_questions(data: dict, chunks: list[dict], n: int) -> list[dict]:
    out = []
    for q in (data.get("questions") or [])[: n + 1]:
        if not isinstance(q, dict):
            continue
        text, qtype = str(q.get("question", "")).strip(), q.get("question_type")
        answer, expl = str(q.get("correct_answer", "")).strip(), str(q.get("explanation", "")).strip()
        cites = rag_engine.resolve_citations(q.get("source_ids"), chunks)
        if not text or not answer or not cites or qtype not in ("multiple_choice", "short_answer"):
            continue
        options = None
        if qtype == "multiple_choice":
            options = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()]
            if len(options) != 4 or len(set(o.lower() for o in options)) != 4:
                continue
            if len(answer) == 1 and answer.upper() in "ABCD":  # model returned a letter
                answer = options["ABCD".index(answer.upper())]
            match = [o for o in options if o.lower() == answer.lower()]
            if not match:
                continue
            answer = match[0]
        ids = {c["source_id"] for c in cites}
        ctx = [{k: c[k] for k in ("source_id", "filename", "page_number", "section_heading", "document_id", "text")}
               for c in chunks if c["source_id"] in ids]
        out.append({"question": text, "question_type": qtype, "options": options, "correct_answer": answer,
                    "explanation": expl, "citation": cites, "source_context": ctx})
    return out[:n]


def _for_topic(user_id: int, tp: dict, n: int):
    chunks = rag_engine.retrieve(user_id, f"{tp['name']}. {tp['description'] or ''}", "study_material", top_k=5)
    if not chunks:
        return tp, [], "no relevant study material found"
    task = (f"Write exactly {n} diagnostic quiz questions on the topic '{tp['name']}'. Mix multiple_choice and "
            f"short_answer (at least one multiple_choice). Each question must be answerable purely from the context, "
            f"test understanding, and cite the passages it relies on.")
    data = rag_engine.generate_grounded(task, chunks, HINT)
    qs = validate_questions(data, chunks, n)
    return tp, qs, None if qs else "model produced no valid grounded questions"


def public_question(q: QuizQuestion) -> dict:
    return {"id": q.id, "topic_id": q.topic_id, "topic_name": q.topic.name, "question": q.question,
            "question_type": q.question_type, "options": q.options, "citation": q.citation}


def generate_quiz(db: Session, user: User, topic_ids: list[int] | None, per_topic: int) -> dict:
    q = db.query(Topic).filter(Topic.user_id == user.id, Topic.kind == "topic", Topic.is_active == True)  # noqa: E712
    if topic_ids:
        q = q.filter(Topic.id.in_(topic_ids))
    topics = q.all()
    if not topics:
        raise ValueError("No syllabus topics found. Upload a syllabus and generate topics first.")
    plain = [{"id": t.id, "name": t.name, "description": t.description} for t in topics]
    rag_engine.get_client()  # fail fast with a clear message if the key is missing
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda tp: _for_topic(user.id, tp, per_topic), plain))
    skipped = [{"topic": tp["name"], "reason": why} for tp, qs, why in results if not qs]
    if all(not qs for _, qs, _ in results):
        raise NoContextError("No quiz could be generated: the uploaded study materials do not contain enough "
                             "relevant content for the selected topics. Upload Study Material and try again.")
    attempt = QuizAttempt(user_id=user.id, mode="topic" if topic_ids else "full")
    db.add(attempt); db.flush()
    for tp, qs, _ in results:
        for x in qs:
            db.add(QuizQuestion(attempt_id=attempt.id, user_id=user.id, topic_id=tp["id"], **x))
    db.commit()
    db.refresh(attempt)
    attempt.total = len(attempt.questions)
    db.commit()
    return {"attempt_id": attempt.id, "mode": attempt.mode,
            "questions": [public_question(x) for x in attempt.questions], "skipped_topics": skipped}
