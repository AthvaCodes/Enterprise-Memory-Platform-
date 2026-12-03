"""Document extraction, summarization, versioning, and Qdrant indexing."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Tuple

from docx import Document as DocxDocument
from pypdf import PdfReader


ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".json", ".log", ".vtt", ".srt"}


def extract_text_from_bytes(filename: str, content: bytes) -> Tuple[str, str]:
    """Extract clean plain text from PDF, DOCX, TXT, MD, CSV, VTT/SRT uploads."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n\n".join(p.strip() for p in pages if p.strip())
        return text, "pdf"

    if ext == ".docx":
        doc = DocxDocument(io.BytesIO(content))
        parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    parts.append(row_text)
        return "\n".join(parts), "docx"

    decoded = content.decode("utf-8", errors="replace")
    return decoded.strip(), ext.lstrip(".") or "txt"


def summarize_text(text: str, max_sentences: int = 3) -> str:
    """Create a concise extractive summary of uploaded documents."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return "Empty document."
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    selected = [s.strip() for s in sentences[:max_sentences] if s.strip()]
    summary = " ".join(selected)
    if len(summary) > 420:
        summary = summary[:417].rstrip() + "..."
    return summary or cleaned[:300]
