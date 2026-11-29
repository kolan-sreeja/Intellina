"""Gap report: accuracy, Weak/Medium/Strong classification, priority score, explanations."""
from sqlalchemy.orm import Session
from models import QuizQuestion, StudentAnswer, Topic
import past_paper_analyzer

WEAK_BELOW, STRONG_FROM = 0.5, 0.8


def classify(accuracy: float) -> str:
    if accuracy < WEAK_BELOW:
        return "weak"
    if accuracy < STRONG_FROM:
        return "medium"
    return "strong"


def priority_score(accuracy: float, exam_frequency: int) -> float:
    return round((1 - accuracy) * (1 + exam_frequency * 0.2), 4)


def _explain(name: str, correct: int, total: int, missed: list[StudentAnswer]) -> str:
    wrong = total - correct
    text = f"You answered {wrong} out of {total} question{'s' if total != 1 else ''} incorrectly in {name}."
    if missed:
        stems = "; ".join(f"“{m.question.question[:110]}”" for m in missed[:3])
        text += f" Missed: {stems}."
    return text


def _action(status: str, name: str, freq: int, sources: list[str]) -> str:
    src = f" Re-read {', '.join(sources[:2])}." if sources else ""
    if status == "weak":
        return f"Revise {name} first, then retake its quiz.{src}"
    if status == "medium":
        return f"Practise the questions you missed in {name}.{src}"
    if status == "strong":
        return f"Maintain {name} with a brief review before the exam."
    return (f"{name} appears {freq} time(s) in past papers but is unassessed. Take a quiz on it soon."
            if freq else f"Take a diagnostic quiz on {name} to assess it.")


def build_report(db: Session, user_id: int) -> dict:
    topics = db.query(Topic).filter(Topic.user_id == user_id, Topic.kind == "topic", Topic.is_active == True).all()  # noqa: E712
    freq = past_paper_analyzer.frequencies(db, user_id)
    answers = db.query(StudentAnswer).filter(StudentAnswer.user_id == user_id).all()
    by_topic: dict[int, list[StudentAnswer]] = {}
    for a in answers:
        by_topic.setdefault(a.topic_id, []).append(a)

    items = []
    for t in topics:
        ans = by_topic.get(t.id, [])
        f = freq.get(t.id, 0)
        total = len(ans)
        correct = sum(1 for a in ans if a.is_correct)
        if total:
            acc = correct / total
            status = classify(acc)
            missed = [a for a in ans if not a.is_correct]
            sources = sorted({c["filename"] for a in missed for c in (a.question.citation or [])})
            item = {"accuracy": round(acc * 100, 1), "status": status, "priority": priority_score(acc, f),
                    "explanation": _explain(t.name, correct, total, missed),
                    "action": _action(status, t.name, f, sources)}
        else:
            item = {"accuracy": None, "status": "unassessed", "priority": None,
                    "explanation": "No quiz answers yet, so this topic is unassessed (not scored as zero).",
                    "action": _action("unassessed", t.name, f, [])}
        item.update({"topic_id": t.id, "topic": t.name, "exam_frequency": f, "correct": correct,
                     "incorrect": total - correct, "attempted": total,
                     "needs_attention": total == 0 and f > 0})
        items.append(item)

    def rank(i):
        grp = {"weak": 0, "unassessed": 1 if i["needs_attention"] else 3, "medium": 2, "strong": 4}[i["status"]]
        return (grp, -(i["priority"] if i["priority"] is not None else 0), -i["exam_frequency"], i["topic"])
    items.sort(key=rank)
    for n, i in enumerate(items, 1):
        i["rank"] = n
    counts = {s: sum(1 for i in items if i["status"] == s) for s in ("weak", "medium", "strong", "unassessed")}
    tot = sum(i["attempted"] for i in items)
    cor = sum(i["correct"] for i in items)
    return {"topics": items, "counts": counts,
            "overall_accuracy": round(100 * cor / tot, 1) if tot else None}
