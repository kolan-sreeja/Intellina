"""Reusable RAG engine. Two separate stages used by quiz, evaluation, tutor.

Stage A  retrieve():           semantic search in ChromaDB, strictly filtered by user_id + doc_type.
Stage B  generate_grounded():  Gemini sees ONLY the retrieved chunks; the model cites chunk ids
                               (S1, S2...) and the backend resolves them to real filename/page,
                               so citations can never be invented.
"""
import json
import re
import threading
import numpy as np
import config


class GeminiNotConfigured(Exception):
    pass


class NoContextError(Exception):
    pass


class AIResponseError(Exception):
    pass


GROUNDING_RULES = (
    "You must answer using only the supplied document context. Do not use outside knowledge. "
    "If the answer is not present in the retrieved context, explicitly say that the uploaded study "
    "materials do not contain the required information. Include accurate source citations by listing "
    "the ids (e.g. S1) of the context passages you used in `source_ids`. Never invent filenames, "
    "page numbers or ids."
)

_client = None
_chroma = None
_lock = threading.Lock()


# ---------------------------------------------------------------- Gemini helpers
def get_client():
    global _client
    if not config.GEMINI_API_KEY:
        raise GeminiNotConfigured(
            "GEMINI_API_KEY is not configured. Copy .env.example to .env, add your key, and restart the backend.")
    if _client is None:
        from google import genai
        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


_embedder = None

_embed_lock = threading.Lock()


def embed_texts(texts: list[str], task: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    global _embedder

    if _embedder is None:
        with _embed_lock:
            if _embedder is None:
                from fastembed import TextEmbedding
                _embedder = TextEmbedding(
                    model_name="BAAI/bge-small-en-v1.5"
                )

    out = []
    for i in range(0, len(texts), 5):
        batch = texts[i:i + 50]
        vectors = list(_embedder.embed(batch))

        for emb in vectors:
            v = np.asarray(emb, dtype=np.float32)
            n = np.linalg.norm(v)
            out.append((v / n if n else v).tolist())

    return out


def _parse_json(text: str):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"[\[{].*[\]}]", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def call_json(prompt: str) -> dict | list:
    """Call Gemini expecting JSON. Retries once on malformed output."""
    from google.genai import types
    client = get_client()
    last = None
    for _ in range(2):
        try:
            res = client.models.generate_content(
                model=config.GEMINI_MODEL, contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2))
        except Exception as e:
            raise AIResponseError(f"Gemini request failed: {e}") from e
        try:
            return _parse_json(res.text)
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            last = e
    raise AIResponseError(f"Gemini returned malformed JSON twice ({last}).")


# ---------------------------------------------------------------- Chroma
def collection():
    global _chroma
    with _lock:
        if _chroma is None:
            import chromadb
            config.CHROMA_PATH.mkdir(parents=True, exist_ok=True)
            _chroma = chromadb.PersistentClient(path=str(config.CHROMA_PATH))
        return _chroma.get_or_create_collection("intellina_chunks_local", metadata={"hnsw:space": "cosine"})


def add_chunks(chunks: list[dict], embeddings: list[list[float]]):
    col = collection()
    for i in range(0, len(chunks), 200):
        part = chunks[i:i + 200]
        col.upsert(
            ids=[c["id"] for c in part],
            documents=[c["text"] for c in part],
            embeddings=embeddings[i:i + 200],
            metadatas=[{k: c[k] for k in ("user_id", "document_id", "filename", "doc_type",
                                          "page_number", "section_heading")} for c in part])


def delete_document_chunks(document_id: int, user_id: int):
    collection().delete(where={"$and": [{"document_id": document_id}, {"user_id": user_id}]})


# ---------------------------------------------------------------- Stage A: retrieval
def retrieve(user_id: int, query: str, doc_type: str = "study_material", top_k: int = 5,
             document_ids: list[int] | None = None, min_relevance: float | None = None) -> list[dict]:
    """Semantic search limited to ONE student's documents of ONE category."""
    min_rel = config.MIN_RELEVANCE if min_relevance is None else min_relevance
    vec = embed_texts([query], "RETRIEVAL_QUERY")[0]
    conds = [{"user_id": user_id}, {"doc_type": doc_type}]
    if document_ids:
        conds.append({"document_id": {"$in": document_ids}})
    res = collection().query(query_embeddings=[vec], n_results=top_k, where={"$and": conds},
                             include=["documents", "metadatas", "distances"])
    out = []
    for text, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        rel = round(1 - dist, 4)
        if rel < min_rel:
            continue
        out.append({"source_id": f"S{len(out) + 1}", "text": text, "filename": meta["filename"],
                    "page_number": meta["page_number"], "section_heading": meta.get("section_heading", ""),
                    "document_id": meta["document_id"], "relevance": rel})
    return out


# ---------------------------------------------------------------- Stage B: generation
def format_context(chunks: list[dict]) -> str:
    parts = []
    for c in chunks:
        loc = f"{c['filename']}, " + (f"page {c['page_number']}" if c["page_number"] else "no page numbers")
        if c.get("section_heading"):
            loc += f", section '{c['section_heading']}'"
        parts.append(f"[{c['source_id']}] ({loc})\n{c['text']}")
    return "\n\n".join(parts)


def format_citation(c: dict) -> str:
    s = c["filename"] + (f", Page {c['page_number']}" if c.get("page_number") else "")
    if c.get("section_heading"):
        s += f" — {c['section_heading']}"
    return s


def resolve_citations(source_ids, chunks: list[dict]) -> list[dict]:
    """Map model-provided ids to real chunk metadata; unknown ids are dropped."""
    by_id = {c["source_id"]: c for c in chunks}
    seen, out = set(), []
    for sid in source_ids or []:
        sid = str(sid).strip().upper()
        if sid in by_id and sid not in seen:
            seen.add(sid)
            c = by_id[sid]
            out.append({"source_id": sid, "filename": c["filename"], "page_number": c["page_number"],
                        "section_heading": c.get("section_heading", ""), "document_id": c["document_id"],
                        "label": format_citation(c)})
    return out


def generate_grounded(task: str, chunks: list[dict], schema_hint: str, history: str = "") -> dict:
    """Generate from retrieved chunks only. Raises NoContextError if there is nothing to ground on."""
    if not chunks:
        raise NoContextError("The uploaded study materials do not contain the required information.")
    prompt = (f"{GROUNDING_RULES}\n\nTASK:\n{task}\n\n"
              + (f"CONVERSATION SO FAR (for resolving references only, not a source of facts):\n{history}\n\n" if history else "")
              + f"DOCUMENT CONTEXT:\n{format_context(chunks)}\n\nReturn ONLY valid JSON of this shape:\n{schema_hint}")
    data = call_json(prompt)
    if not isinstance(data, dict):
        raise AIResponseError("Gemini returned an unexpected response shape.")
    return data
