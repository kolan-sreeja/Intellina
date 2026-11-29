import hashlib, re
import numpy as np
import pytest
import config
from fastapi.testclient import TestClient

import rag_engine, diagnostic, revision_planner, ingestion, quiz_generator
from main import app
from database import SessionLocal
from models import (Document, Topic, User, QuizAttempt, QuizQuestion, StudentAnswer, RevisionPlan)
from auth import hash_password


def fake_embed(texts, task="RETRIEVAL_DOCUMENT"):
    """Test-only deterministic bag-of-words embedding so Chroma behaviour can be tested offline."""
    out = []
    for t in texts:
        v = np.zeros(128)
        for w in re.findall(r"[a-z]+", t.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 128] += 1
        n = np.linalg.norm(v)
        out.append((v / n if n else v).tolist())
    return out


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers(client):
    r = client.post("/api/auth/login", json={"email": "student@demo.com", "password": "demo123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------------------------------------------------------------- pure calculations
@pytest.mark.parametrize("acc,expected", [(0.0, "weak"), (0.49, "weak"), (0.5, "medium"), (0.79, "medium"),
                                          (0.8, "strong"), (1.0, "strong")])
def test_classification_thresholds(acc, expected):
    assert diagnostic.classify(acc) == expected


def test_priority_formula():
    assert diagnostic.priority_score(0.4, 5) == pytest.approx(0.6 * 2.0)
    assert diagnostic.priority_score(1.0, 10) == 0
    assert diagnostic.priority_score(0.0, 0) == 1


def test_chunking_size_overlap_and_coverage():
    text = " ".join(f"word{i}" for i in range(400))
    chunks = ingestion.chunk_text(text)
    assert len(chunks) > 3 and all(len(c) <= 600 for c in chunks)
    assert chunks[0].split()[-1] in chunks[1]  # overlap carries text forward
    assert set(text.split()) <= set(" ".join(chunks).split())


def test_allocation_respects_capacity_and_priority():
    w = [{"topic_id": 1, "priority": 1.0, "name": "a", "status": "weak", "assumed": False},
         {"topic_id": 2, "priority": 0.1, "name": "b", "status": "strong", "assumed": False}]
    a = revision_planner.allocate(w, 10)
    assert sum(a.values()) == 10 and a[1] > a[2] >= 1
    assert revision_planner.allocate(w, 1) == {1: 1}


def test_plan_validation_catches_overload_and_missing_topics():
    alloc = {1: 60, 2: 60}
    good = {"days": [{"day": 1, "sessions": [{"topic_id": 1, "minutes": 60}, {"topic_id": 2, "minutes": 60}]}]}
    assert revision_planner.validate_plan(good, 1, 2, alloc) is None
    assert "over" in revision_planner.validate_plan(good, 1, 1.5, alloc)
    assert revision_planner.validate_plan({"days": good["days"] * 3}, 2, 2, alloc)
    missing = {"days": [{"day": 1, "sessions": [{"topic_id": 1, "minutes": 60}]}]}
    assert revision_planner.validate_plan(missing, 1, 2, alloc)


def test_fallback_schedule_is_valid():
    order = [{"topic_id": i, "priority": 3 - i} for i in (1, 2, 3)]
    alloc = {1: 4, 2: 3, 3: 1}
    days = revision_planner.fallback_schedule(order, alloc, 4, 1)
    assert revision_planner.validate_plan({"days": days}, 4, 1, {k: v * 30 for k, v in alloc.items()}) is None


def test_question_validation_rejects_invented_citations():
    chunks = [{"source_id": "S1", "text": "t", "filename": "a.pdf", "page_number": 3, "section_heading": "", "document_id": 1}]
    base = {"question": "Q?", "question_type": "multiple_choice", "options": ["a", "b", "c", "d"],
            "correct_answer": "B", "explanation": "e"}
    ok = quiz_generator.validate_questions({"questions": [{**base, "source_ids": ["S1"]}]}, chunks, 2)
    assert ok[0]["correct_answer"] == "b" and ok[0]["citation"][0]["page_number"] == 3
    assert quiz_generator.validate_questions({"questions": [{**base, "source_ids": ["S9"]}]}, chunks, 2) == []
    assert quiz_generator.validate_questions({"questions": [{**base, "correct_answer": "zzz", "source_ids": ["S1"]}]}, chunks, 2) == []


# ---------------------------------------------------------------- API behaviour
def test_login_and_protected_routes(client, auth_headers):
    assert client.post("/api/auth/login", json={"email": "student@demo.com", "password": "nope"}).status_code == 401
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/auth/me", headers=auth_headers).json()["email"] == "student@demo.com"
    assert client.post("/api/auth/logout", headers=auth_headers).status_code == 200
    assert client.get("/api/auth/me", headers=auth_headers).status_code == 401  # token revoked


def test_missing_api_key_gives_clear_error(client, auth_headers, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")

    r = client.post(
        "/api/tutor/chat",
        json={"message": "hello there"},
        headers=auth_headers
    )

    assert r.status_code == 503
    assert "GEMINI_API_KEY" in r.json()["detail"]


def test_upload_validation(client, auth_headers):
    bad = client.post("/api/documents/upload", files={"file": ("x.exe", b"abc")}, data={"doc_type": "syllabus"}, headers=auth_headers)
    assert bad.status_code == 415
    fake_pdf = client.post("/api/documents/upload", files={"file": ("x.pdf", b"not a pdf")}, data={"doc_type": "syllabus"}, headers=auth_headers)
    assert fake_pdf.status_code == 400


def test_ingestion_retrieval_isolation_and_filters(client, auth_headers, monkeypatch):
    monkeypatch.setattr(rag_engine, "embed_texts", fake_embed)
    txt = b"UNIT 1 THERMODYNAMICS\nThe first law of thermodynamics states energy is conserved in heat and work exchange.\n"
    r = client.post("/api/documents/upload", files={"file": ("phys.txt", txt)}, data={"doc_type": "study_material"}, headers=auth_headers)
    assert r.status_code == 201
    doc_id = r.json()["id"]
    st = client.get(f"/api/documents/{doc_id}/status", headers=auth_headers).json()
    assert st["status"] == "ready" and st["chunk_count"] >= 1

    db = SessionLocal()
    me = db.query(User).filter_by(email="student@demo.com").one()
    other = User(email="other@x.com", name="Other", hashed_password=hash_password("pw")); db.add(other); db.commit()
    hits = rag_engine.retrieve(me.id, "first law of thermodynamics energy", "study_material", 3, min_relevance=0.1)
    assert hits and hits[0]["filename"] == "phys.txt" and hits[0]["section_heading"].startswith("UNIT 1")
    assert rag_engine.retrieve(other.id, "first law of thermodynamics energy", "study_material", 3, min_relevance=0.1) == []  # user isolation
    assert rag_engine.retrieve(me.id, "first law of thermodynamics energy", "past_paper", 3, min_relevance=0.1) == []  # type filter

    foreign = Document(user_id=other.id, filename="secret.txt", stored_path="/nonexistent", doc_type="syllabus"); db.add(foreign); db.commit()
    assert client.delete(f"/api/documents/{foreign.id}", headers=auth_headers).status_code == 404
    assert client.get(f"/api/documents/{foreign.id}/status", headers=auth_headers).status_code == 404
    db.close()
    assert client.delete(f"/api/documents/{doc_id}", headers=auth_headers).status_code == 200
    db2 = SessionLocal()
    assert rag_engine.retrieve(me.id, "first law of thermodynamics", "study_material", 3, min_relevance=0.0) == []  # chunks removed
    db2.close()


# ---------------------------------------------------------------- adaptive behaviour
def _answers(db, user, topic, attempt, flags):
    for ok in flags:
        q = QuizQuestion(attempt_id=attempt.id, user_id=user.id, topic_id=topic.id, question="Q?", question_type="short_answer",
                         correct_answer="a", citation=[{"filename": "n.pdf", "page_number": 1}])
        db.add(q); db.flush()
        db.add(StudentAnswer(attempt_id=attempt.id, question_id=q.id, user_id=user.id, topic_id=topic.id, answer="x", is_correct=ok))
    db.commit()


def test_plan_adapts_after_new_quiz(monkeypatch):
    monkeypatch.setattr(rag_engine, "call_json", lambda p: (_ for _ in ()).throw(rag_engine.AIResponseError("stub: model unavailable")))
    db = SessionLocal()
    u = User(email="adapt@x.com", name="A", hashed_password="x"); db.add(u); db.commit()
    unit = Topic(user_id=u.id, kind="unit", name="U"); db.add(unit); db.commit()
    a = Topic(user_id=u.id, parent_id=unit.id, kind="topic", name="Alpha"); b = Topic(user_id=u.id, parent_id=unit.id, kind="topic", name="Beta")
    db.add_all([a, b]); db.commit()
    att = QuizAttempt(user_id=u.id, status="submitted"); db.add(att); db.commit()
    _answers(db, u, a, att, [False] * 5); _answers(db, u, b, att, [True] * 5)
    p1 = revision_planner.generate_plan(db, u, 5, 2, None)
    m1 = {x["name"]: x["minutes"] for x in p1.plan["allocation"]}
    assert m1["Alpha"] > m1["Beta"] and p1.generated_by == "algorithm_fallback"
    assert all(d["total_minutes"] <= 120 for d in p1.plan["days"]) and len(p1.plan["days"]) <= 5

    att2 = QuizAttempt(user_id=u.id, status="submitted"); db.add(att2); db.commit()
    _answers(db, u, a, att2, [True] * 15); _answers(db, u, b, att2, [False] * 15)
    p2 = revision_planner.refresh_active_plan(db, u)
    m2 = {x["name"]: x["minutes"] for x in p2.plan["allocation"]}
    assert m2["Beta"] > m2["Alpha"] and p2.trigger == "quiz_update"
    assert db.query(RevisionPlan).filter_by(user_id=u.id).count() == 2  # history preserved
    assert db.query(RevisionPlan).filter_by(user_id=u.id, is_active=True).count() == 1
    rep = diagnostic.build_report(db, u.id)
    assert {t["topic"]: t["status"] for t in rep["topics"]} == {"Alpha": "medium", "Beta": "weak"}
    db.close()
