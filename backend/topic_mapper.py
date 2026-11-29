"""Syllabus -> structured hierarchy (unit > topic > subtopic) via Gemini, validated and upserted."""
from sqlalchemy.orm import Session
from models import Document, Topic, User
import ingestion
import rag_engine
from rag_engine import AIResponseError

PROMPT = """You are analysing a student's syllabus. Extract its structure using ONLY what is written below.
Do not invent units or topics. Group items into units (or chapters/sections), topics, and optional subtopics.
Return JSON exactly like:
{"subject": "string", "units": [{"name": "string", "topics": [{"name": "string", "subtopics": ["string"]}]}]}

SYLLABUS TEXT:
"""


def _norm(s: str) -> str:
    return " ".join(str(s).lower().split())


def validate_structure(data) -> list[dict]:
    if not isinstance(data, dict) or not isinstance(data.get("units"), list) or not data["units"]:
        raise AIResponseError("Syllabus structure was empty or malformed. Try regenerating.")
    units = []
    for u in data["units"]:
        name = str(u.get("name", "")).strip() if isinstance(u, dict) else ""
        if not name:
            continue
        topics = []
        for t in u.get("topics") or []:
            tname = str(t.get("name", "")).strip() if isinstance(t, dict) else str(t).strip()
            if not tname:
                continue
            subs = [str(s).strip() for s in (t.get("subtopics") or [] if isinstance(t, dict) else []) if str(s).strip()]
            topics.append({"name": tname[:250], "subtopics": subs[:20]})
        if not topics:  # flat syllabus: the unit itself becomes a topic
            topics = [{"name": name[:250], "subtopics": []}]
        units.append({"name": name[:250], "topics": topics})
    if not units:
        raise AIResponseError("No valid units found in syllabus structure.")
    return units


def generate_topics(db: Session, user: User) -> dict:
    docs = db.query(Document).filter(Document.user_id == user.id, Document.doc_type == "syllabus").all()
    if not docs:
        raise ValueError("Upload a document categorised as Syllabus first.")
    text = ""
    for d in docs:
        for pg in ingestion.extract_pages(d.stored_path):
            text += pg["text"] + "\n"
    if not text.strip():
        raise ValueError("The syllabus has no extractable text.")
    units = validate_structure(rag_engine.call_json(PROMPT + text[:40000]))

    existing = db.query(Topic).filter(Topic.user_id == user.id).all()
    index = {(t.kind, t.parent_id, _norm(t.name)): t for t in existing}
    seen, created = set(), 0

    def upsert(kind, parent_id, name, pos, desc=None):
        nonlocal created
        t = index.get((kind, parent_id, _norm(name)))
        if t is None:
            t = Topic(user_id=user.id, kind=kind, parent_id=parent_id, name=name, position=pos, description=desc)
            db.add(t); db.flush(); created += 1
            index[(kind, parent_id, _norm(name))] = t
        else:
            t.position, t.description, t.is_active = pos, desc, True
        seen.add(t.id)
        return t

    for ui, u in enumerate(units):
        unit = upsert("unit", None, u["name"], ui)
        for ti, t in enumerate(u["topics"]):
            topic = upsert("topic", unit.id, t["name"], ti, ", ".join(t["subtopics"]) or None)
            for si, s in enumerate(t["subtopics"]):
                upsert("subtopic", topic.id, s, si)
    deactivated = 0
    for t in existing:
        if t.id not in seen and t.is_active:
            t.is_active = False; deactivated += 1
    db.commit()
    return {"created": created, "deactivated": deactivated, "units": len(units)}


def topic_tree(db: Session, user_id: int, freq: dict[int, int] | None = None) -> list[dict]:
    rows = db.query(Topic).filter(Topic.user_id == user_id, Topic.is_active == True).order_by(Topic.position).all()  # noqa: E712
    kids: dict = {}
    for t in rows:
        kids.setdefault(t.parent_id, []).append(t)
    def node(t):
        d = {"id": t.id, "name": t.name, "kind": t.kind, "description": t.description,
             "exam_frequency": (freq or {}).get(t.id, 0) if t.kind == "topic" else None}
        d["children"] = [node(c) for c in kids.get(t.id, [])]
        return d
    return [node(u) for u in kids.get(None, [])]
