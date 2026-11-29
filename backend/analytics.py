"""Dashboard + progress analytics, computed only from saved database rows."""
from datetime import date
from sqlalchemy.orm import Session
import diagnostic
from models import Document, QuizAttempt, RevisionPlan, StudentAnswer, Topic


def _upcoming(db: Session, user_id: int) -> list[dict]:
    p = db.query(RevisionPlan).filter(RevisionPlan.user_id == user_id, RevisionPlan.is_active == True).first()  # noqa: E712
    if not p:
        return []
    today = date.today().isoformat()
    return [d for d in p.plan["days"] if d["date"] >= today][:3]


def score_history(db: Session, user_id: int) -> list[dict]:
    rows = db.query(QuizAttempt).filter(QuizAttempt.user_id == user_id, QuizAttempt.status == "submitted") \
        .order_by(QuizAttempt.submitted_at).all()
    return [{"attempt_id": a.id, "date": a.submitted_at.strftime("%d %b %H:%M"), "mode": a.mode,
             "correct": int(a.score), "total": a.total,
             "percent": round(100 * a.score / a.total, 1) if a.total else 0} for a in rows]


def summary(db: Session, user) -> dict:
    report = diagnostic.build_report(db, user.id)
    hist = score_history(db, user.id)
    return {
        "name": user.name,
        "documents": db.query(Document).filter(Document.user_id == user.id).count(),
        "topics": len(report["topics"]),
        "quiz_attempts": len(hist),
        "overall_accuracy": report["overall_accuracy"],
        "counts": report["counts"],
        "upcoming": _upcoming(db, user.id),
        "recent_quizzes": hist[-5:][::-1],
        "score_history": hist,
    }


def progress(db: Session, user_id: int) -> dict:
    report = diagnostic.build_report(db, user_id)
    answers = db.query(StudentAnswer).filter(StudentAnswer.user_id == user_id).order_by(StudentAnswer.attempt_id).all()
    per: dict[int, dict[int, list[bool]]] = {}
    for a in answers:
        per.setdefault(a.topic_id, {}).setdefault(a.attempt_id, []).append(a.is_correct)
    names = {t["topic_id"]: t["topic"] for t in report["topics"]}
    cur = {t["topic_id"]: t["status"] for t in report["topics"]}
    improved, maintained = [], []
    for tid, attempts in per.items():
        if tid not in names or len(attempts) < 2:
            continue
        accs = [100 * sum(v) / len(v) for _, v in sorted(attempts.items())]
        row = {"topic_id": tid, "topic": names[tid], "first": round(accs[0], 1), "latest": round(accs[-1], 1),
               "change": round(accs[-1] - accs[0], 1), "attempts": len(accs)}
        if diagnostic.classify(accs[0] / 100) == "weak":
            improved.append(row)
        if cur[tid] == "strong" and diagnostic.classify(accs[0] / 100) == "strong":
            maintained.append(row)
    return {"overall_accuracy": report["overall_accuracy"], "score_history": score_history(db, user_id),
            "topic_performance": [{"topic": t["topic"], "accuracy": t["accuracy"], "attempted": t["attempted"],
                                   "status": t["status"]} for t in report["topics"] if t["accuracy"] is not None],
            "distribution": [{"name": k.capitalize(), "key": k, "value": v} for k, v in report["counts"].items()],
            "weak_improvement": sorted(improved, key=lambda r: -r["change"]), "strong_maintained": maintained}
