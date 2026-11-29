"""Document ingestion: extract -> chunk (600/100) -> embed -> ChromaDB. Page numbers and headings are preserved."""
import logging
import re
import statistics
from pathlib import Path
from database import SessionLocal
from models import Document
import rag_engine

log = logging.getLogger("intellina.ingestion")
CHUNK_SIZE, CHUNK_OVERLAP = 600, 100
_TXT_HEADING = re.compile(r"^(#{1,4}\s+.+|(unit|chapter|section|topic|module)\s+[\w.]+.*|[A-Z][A-Z0-9 \-:&,]{3,60})$", re.I)


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = re.sub(r"[ \t]+", " ", text).strip()
    chunks, start, n = [], 0, len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            ws = text.rfind(" ", start + size // 2, end)
            if ws > start:
                end = ws
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def _pdf_heading(page, carry: str) -> str:
    lines = []
    for b in page.get_text("dict").get("blocks", []):
        for l in b.get("lines", []):
            spans = l.get("spans", [])
            t = "".join(s["text"] for s in spans).strip()
            if t and spans:
                lines.append((t, max(s["size"] for s in spans), any(s["flags"] & 16 for s in spans)))
    if not lines:
        return carry
    med = statistics.median(sz for _, sz, _ in lines)
    cands = [t for t, sz, bold in lines if len(t) <= 100 and (sz >= med * 1.2 or (bold and sz >= med and len(t) < 60))]
    return cands[0] if cands else carry


def extract_pages(path: str) -> list[dict]:
    """Return [{page_number, heading, text}]. TXT files have page_number 0 (no pages) and are split by headings."""
    p = Path(path)
    pages = []
    if p.suffix.lower() == ".pdf":
        import fitz
        heading = ""
        with fitz.open(p) as pdf:
            for i, page in enumerate(pdf, start=1):
                text = page.get_text("text").strip()
                heading = _pdf_heading(page, heading)
                if text:
                    pages.append({"page_number": i, "heading": heading, "text": text})
    else:
        raw = p.read_text(encoding="utf-8", errors="ignore")
        heading, buf = "", []
        def flush():
            if "".join(buf).strip():
                pages.append({"page_number": 0, "heading": heading, "text": "\n".join(buf)})
        for line in raw.splitlines():
            s = line.strip()
            if s and len(s) <= 80 and _TXT_HEADING.match(s):
                flush(); buf = []
                heading = s.lstrip("# ").strip()
            buf.append(line)
        flush()
    return pages


def process_document(document_id: int):
    """Background job. Never raises; failures are stored on the document row."""
    db = SessionLocal()
    doc = db.get(Document, document_id)
    if not doc:
        db.close(); return
    try:
        doc.status, doc.error = "processing", None
        db.commit()
        pages = extract_pages(doc.stored_path)
        if not pages:
            raise ValueError("No extractable text found (scanned/image-only PDF or empty file).")
        chunks = []
        for pg in pages:
            for i, piece in enumerate(chunk_text(pg["text"])):
                chunks.append({"id": f"d{doc.id}-p{pg['page_number']}-c{len(chunks)}", "text": piece,
                               "user_id": doc.user_id, "document_id": doc.id, "filename": doc.filename,
                               "doc_type": doc.doc_type, "page_number": pg["page_number"],
                               "section_heading": (pg["heading"] or "")[:200]})
        rag_engine.delete_document_chunks(doc.id, doc.user_id)
        embeddings = rag_engine.embed_texts([c["text"] for c in chunks])
        rag_engine.add_chunks(chunks, embeddings)
        doc.page_count, doc.chunk_count, doc.status = len(pages), len(chunks), "ready"
        db.commit()
        if doc.doc_type == "syllabus":  # auto topic mapping; failures are non-fatal
            try:
                import topic_mapper
                from models import User
                topic_mapper.generate_topics(db, db.get(User, doc.user_id))
            except Exception as e:
                log.warning("Auto topic mapping skipped: %s", e)
    except Exception as e:
        log.exception("Ingestion failed for document %s", document_id)
        db.rollback()
        doc = db.get(Document, document_id)
        doc.status, doc.error = "failed", str(e)[:500]
        db.commit()
    finally:
        db.close()
