"""Adaptive revision planner. Backend computes priority-weighted time allocation (30-min slots), Gemini arranges it
into days, and the backend validates the result. If Gemini fails twice, a deterministic scheduler is used and the plan
is labelled generated_by='algorithm_fallback'."""
import logging
from datetime import date, timedelta
from sqlalchemy.orm import Session
import diagnostic
import rag_engine
from models import RevisionPlan, User

log = logging.getLogger("intellina.planner")
SLOT = 30
ACTIVITIES = ["Review notes", "Practice questions", "Mock test", "Weak-point revision", "Final review"]
ASSUMED_ACCURACY = 0.5  # unassessed topics get a neutral weight for planning only; flagged in the output


def topic_weights(report_topics: list[dict]) -> list[dict]:
    out = []
    for t in report_topics:
        assumed = t["accuracy"] is None
        acc = ASSUMED_ACCURACY if assumed else t["accuracy"] / 100
        out.append({"topic_id": t["topic_id"], "name": t["topic"], "status": t["status"], "assumed": assumed,
                    "priority": diagnostic.priority_score(acc, t["exam_frequency"])})
    return out


def allocate(weights: list[dict], total_slots: int) -> dict[int, int]:
    """Slots per topic proportional to priority; every topic gets >=1 slot when capacity allows."""
    if not weights or total_slots <= 0:
        return {}
    ranked = sorted(weights, key=lambda w: -w["priority"])
    if total_slots <= len(ranked):
        return {w["topic_id"]: 1 for w in ranked[:total_slots]}
    alloc = {w["topic_id"]: 1 for w in ranked}
    spare = total_slots - len(ranked)
    tot = sum(max(w["priority"], 0.01) for w in ranked)
    raw = {w["topic_id"]: spare * max(w["priority"], 0.01) / tot for w in ranked}
    for k, v in raw.items():
        alloc[k] += int(v)
    left = total_slots - sum(alloc.values())
    for k in sorted(raw, key=lambda k: -(raw[k] - int(raw[k])))[:left]:
        alloc[k] += 1
    return alloc


def validate_plan(plan, days: int, hours: float, allocation_min: dict[int, int]) -> str | None:
    """Return an error string, or None if the plan is valid."""
    if not isinstance(plan, dict) or not isinstance(plan.get("days"), list) or not plan["days"]:
        return "plan.days missing"
    if len(plan["days"]) > days:
        return f"plan has {len(plan['days'])} days but only {days} are available"
    totals: dict[int, int] = {}
    for d in plan["days"]:
        mins = 0
        for s in d.get("sessions") or []:
            m, tid = s.get("minutes"), s.get("topic_id")
            if not isinstance(m, (int, float)) or m <= 0 or tid not in allocation_min:
                return f"invalid session {s}"
            mins += m; totals[tid] = totals.get(tid, 0) + m
        if mins > hours * 60 + 1e-6:
            return f"day {d.get('day')} schedules {mins} min, over the {hours * 60:.0f} min limit"
    for tid, want in allocation_min.items():
        if abs(totals.get(tid, 0) - want) > SLOT:
            return f"topic {tid} scheduled {totals.get(tid, 0)} min but should be about {want}"
    return None


def fallback_schedule(order: list[dict], alloc: dict[int, int], days: int, hours: float) -> list[dict]:
    per_day = max(1, int(hours * 60 // SLOT))
    queue, left = [], dict(alloc)
    while any(v > 0 for v in left.values()):  # interleave topics by priority
        for w in order:
            if left.get(w["topic_id"], 0) > 0:
                queue.append(w); left[w["topic_id"]] -= 1
    plan = []
    for d in range(days):
        chunk = queue[d * per_day:(d + 1) * per_day]
        if not chunk:
            break
        sessions: list[dict] = []
        for w in chunk:
            if sessions and sessions[-1]["topic_id"] == w["topic_id"]:
                sessions[-1]["minutes"] += SLOT
            else:
                seen_before = any(s["topic_id"] == w["topic_id"] for dd in plan for s in dd["sessions"]) or \
                              any(s["topic_id"] == w["topic_id"] for s in sessions)
                sessions.append({"topic_id": w["topic_id"], "minutes": SLOT,
                                 "activity": "Practice questions" if seen_before else "Review notes"})
        plan.append({"day": d + 1, "sessions": sessions})
    return plan


def _ask_gemini(allocation, days, hours, error: str | None):
    prompt = (f"Arrange a student's revision into a daily schedule.\nDays available: {days}. Max hours per day: {hours} "
              f"({int(hours * 60)} minutes).\nTopics with REQUIRED total minutes (higher-priority topics need more time and "
              f"should appear earlier and more often; do not change totals):\n{allocation}\n"
              f"Rules: every topic must appear; no day may exceed {int(hours * 60)} minutes; session minutes are multiples of "
              f"{SLOT // 2}; each topic's minutes across all days must equal its required total; use days 1..{days} (fewer is fine); "
              f"activity must be one of {ACTIVITIES}.\n"
              + (f"Your previous attempt was rejected: {error}. Fix it.\n" if error else "")
              + 'Return JSON: {"summary":"1-2 sentences","days":[{"day":1,"sessions":[{"topic_id":1,"minutes":60,"activity":"Review notes"}]}]}')
    return rag_engine.call_json(prompt)


def _decorate(plan_days: list[dict], names: dict[int, str], status: dict[int, str], start: date) -> list[dict]:
    out = []
    for d in plan_days:
        out.append({"day": d["day"], "date": (start + timedelta(days=d["day"] - 1)).isoformat(),
                    "total_minutes": sum(s["minutes"] for s in d["sessions"]),
                    "sessions": [{"topic_id": s["topic_id"], "topic": names[s["topic_id"]], "minutes": int(s["minutes"]),
                                  "activity": s.get("activity") if s.get("activity") in ACTIVITIES else "Review notes",
                                  "status": status[s["topic_id"]]} for s in d["sessions"]]})
    return out


def generate_plan(db: Session, user: User, days: int, hours: float, start: date | None,
                  trigger: str = "manual") -> RevisionPlan:
    report = diagnostic.build_report(db, user.id)
    if not report["topics"]:
        raise ValueError("No syllabus topics yet. Generate topics before planning revision.")
    weights = topic_weights(report["topics"])
    total_slots = int(days * hours * 60 // SLOT)
    alloc = allocate(weights, total_slots)
    if not alloc:
        raise ValueError("Not enough study time to schedule anything. Increase hours per day or days.")
    names = {w["topic_id"]: w["name"] for w in weights}
    status = {w["topic_id"]: w["status"] for w in weights}
    alloc_min = {k: v * SLOT for k, v in alloc.items()}
    order = sorted([w for w in weights if w["topic_id"] in alloc], key=lambda w: -w["priority"])
    allocation = [{"topic_id": w["topic_id"], "name": w["name"], "status": w["status"],
                   "priority": w["priority"], "minutes": alloc_min[w["topic_id"]]} for w in order]
    start = start or date.today()

    plan_days, summary, by, err = None, None, "gemini", None
    for _ in range(2):
        try:
            data = _ask_gemini([{k: a[k] for k in ("topic_id", "name", "status", "minutes")} for a in allocation], days, hours, err)
            err = validate_plan(data, days, hours, alloc_min)
            if err is None:
                plan_days, summary = data["days"], data.get("summary")
                break
        except rag_engine.GeminiNotConfigured:
            raise
        except rag_engine.AIResponseError as e:
            err = str(e)
    if plan_days is None:
        log.warning("Gemini plan rejected (%s); using algorithmic scheduler", err)
        plan_days, by = fallback_schedule(order, alloc, days, hours), "algorithm_fallback"
        summary = "Schedule built by the priority algorithm because the AI plan did not pass validation."
    for d in plan_days:
        d["day"] = int(d["day"])
    payload = {"days": _decorate(plan_days, names, status, start), "allocation": allocation,
               "assumptions": [w["name"] for w in weights if w["assumed"]]}
    db.query(RevisionPlan).filter(RevisionPlan.user_id == user.id, RevisionPlan.is_active == True).update({"is_active": False})  # noqa: E712
    plan = RevisionPlan(user_id=user.id, days=days, hours_per_day=hours, start_date=start, plan=payload,
                        summary=summary, generated_by=by, trigger=trigger)
    db.add(plan); db.commit(); db.refresh(plan)
    return plan


def refresh_active_plan(db: Session, user: User) -> RevisionPlan | None:
    """Called after every quiz submission: regenerate the plan from the new diagnostics for the remaining days."""
    cur = db.query(RevisionPlan).filter(RevisionPlan.user_id == user.id, RevisionPlan.is_active == True).first()  # noqa: E712
    if not cur:
        return None
    elapsed = max(0, (date.today() - cur.start_date).days)
    remaining = max(1, cur.days - elapsed)
    start = max(cur.start_date, date.today())
    return generate_plan(db, user, remaining, cur.hours_per_day, start, trigger="quiz_update")


def plan_dict(p: RevisionPlan) -> dict:
    return {"id": p.id, "days_total": p.days, "hours_per_day": p.hours_per_day, "start_date": p.start_date.isoformat(),
            "summary": p.summary, "generated_by": p.generated_by, "trigger": p.trigger, "is_active": p.is_active,
            "created_at": p.created_at.isoformat(), **p.plan}
