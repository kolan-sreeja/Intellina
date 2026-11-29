"""Answer evaluation. MCQ is exact; short answers are graded by Gemini against the stored source passages (same RAG stage B)."""
from datetime import datetime
from sqlalchemy.orm import Session
import rag_engine
from models import QuizAttempt, StudentAnswer, User, Topic

GRADE_HINT = '{"verdict":"correct|incorrect","feedback":"1-3 sentences","source_ids":["S1"]}'


def grade_short(question, student_answer: str) -> tuple[bool, str]:
    chunks = question.source_context or []
    task = (f"Grade a student's short answer using ONLY the context.\nQuestion: {question.question}\n"
            f"Model answer: {question.correct_answer}\nStudent answer: {student_answer}\n\n"
            "Rubric: mark 'correct' if the student's answer expresses the key concept(s) of the model answer as supported by "
            "the context, even if worded differently. Do not penalise paraphrasing, spelling, or extra harmless detail. "
            "Mark 'incorrect' if key ideas are missing, wrong, or contradict the context. Explain briefly why, referring to the context.")
    data = rag_engine.generate_grounded(task, chunks, GRADE_HINT)
    verdict = str(data.get("verdict", "")).lower().strip()
    if verdict not in ("correct", "incorrect"):
        raise rag_engine.AIResponseError("Grader returned an invalid verdict.")
    return verdict == "correct", str(data.get("feedback", "")).strip()


def _norm(s): return " ".join((s or "").lower().split())


def submit_attempt(db: Session, user: User, attempt_id: int, answers: dict[int, str]) -> dict:
    attempt = db.query(QuizAttempt).filter(QuizAttempt.id == attempt_id, QuizAttempt.user_id == user.id).first()
    if not attempt:
        raise LookupError("Quiz attempt not found.")
    if attempt.status == "submitted":
        raise PermissionError("This quiz was already submitted.")
    graded = []
    for q in attempt.questions:  # grade everything first; a grader failure leaves the attempt untouched
        ans = (answers.get(q.id) or "").strip()
        if q.question_type == "multiple_choice":
            ok, fb = _norm(ans) == _norm(q.correct_answer), q.explanation or ""
        elif not ans:
            ok, fb = False, "No answer given."
        else:
            ok, fb = grade_short(q, ans)
        graded.append((q, ans, ok, fb))
    for q, ans, ok, fb in graded:
        db.add(StudentAnswer(attempt_id=attempt.id, question_id=q.id, user_id=user.id, topic_id=q.topic_id,
                             answer=ans, is_correct=ok, feedback=fb))
    attempt.score = sum(1 for g in graded if g[2])
    attempt.total = len(graded)
    attempt.status, attempt.submitted_at = "submitted", datetime.utcnow()
    db.commit()
    return review(db, attempt)


def review(db: Session, attempt: QuizAttempt) -> dict:
    ans = {a.question_id: a for a in db.query(StudentAnswer).filter(StudentAnswer.attempt_id == attempt.id)}
    topics: dict[int, dict] = {}
    rows = []
    for q in attempt.questions:
        a = ans.get(q.id)
        t = topics.setdefault(q.topic_id, {"topic_id": q.topic_id, "name": q.topic.name, "correct": 0, "total": 0})
        t["total"] += 1; t["correct"] += 1 if a and a.is_correct else 0
        rows.append({"question_id": q.id, "topic_name": q.topic.name, "question": q.question,
                     "question_type": q.question_type, "options": q.options,
                     "your_answer": a.answer if a else "", "is_correct": bool(a and a.is_correct),
                     "correct_answer": q.correct_answer, "explanation": q.explanation,
                     "feedback": a.feedback if a else "", "citation": q.citation})
    for t in topics.values():
        t["percent"] = round(100 * t["correct"] / t["total"], 1)
    pct = round(100 * attempt.score / attempt.total, 1) if attempt.total else 0
    return {"attempt_id": attempt.id, "score": attempt.score, "total": attempt.total, "percent": pct,
            "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
            "topic_performance": list(topics.values()), "review": rows}
