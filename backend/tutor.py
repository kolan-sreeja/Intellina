"""Grounded tutor chat using the shared RAG engine."""
import config
from fastapi import HTTPException
from sqlalchemy.orm import Session

import rag_engine
from models import ChatMessage, User

NOT_FOUND = "The uploaded study materials do not contain the required information to answer that."
HINT = '{"found": true|false, "answer": "string", "source_ids": ["S1"]}'



def chat(db: Session, user: User, message: str) -> dict:
    if not config.GEMINI_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="GEMINI_API_KEY is not configured."
        )

    prior = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == user.id)
        .order_by(ChatMessage.id.desc())
        .limit(6)
        .all()[::-1]
    )

    prev_user = [m.content for m in prior if m.role == "user"][-2:]
    query = " ".join(prev_user + [message]) if len(message.split()) < 8 else message
    history = "\n".join(f"{m.role}: {m.content[:400]}" for m in prior)

    chunks = rag_engine.retrieve(user.id, query, "study_material", top_k=5)

    db.add(ChatMessage(user_id=user.id, role="user", content=message))
    grounded, citations = False, []

    if not chunks:
        answer = NOT_FOUND
    else:
        task = (
            f"You are Intellina, a study tutor. Answer the student's question: '{message}'. "
            "Explain clearly and simply, using examples only if they appear in the context. "
            "If the context does not answer it, set found=false."
        )

        data = rag_engine.generate_grounded(task, chunks, HINT, history)
        citations = rag_engine.resolve_citations(data.get("source_ids"), chunks)
        ans = str(data.get("answer", "")).strip()

        if data.get("found") is False or not ans or not citations:
            answer, citations = NOT_FOUND, []
        else:
            answer, grounded = ans, True

    db.add(
        ChatMessage(
            user_id=user.id,
            role="assistant",
            content=answer,
            citations=citations,
            grounded=grounded
        )
    )
    db.commit()

    return {
        "answer": answer,
        "citations": citations,
        "grounded": grounded
    }


def history(db: Session, user_id: int) -> list[dict]:
    rows = db.query(ChatMessage).filter(ChatMessage.user_id == user_id).order_by(ChatMessage.id).all()
    return [{"id": m.id, "role": m.role, "content": m.content, "citations": m.citations or [],
             "grounded": m.grounded, "created_at": m.created_at.isoformat()} for m in rows]
