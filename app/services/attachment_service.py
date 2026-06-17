"""Local attachment text extraction for estimator prompts."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from pypdf import PdfReader
from docx import Document

SUPPORTED_EXTENSIONS = {".pdf", ".docx"}
MAX_ATTACHMENT_CHARS = 60000


async def extract_attachments_text(attachments: list[UploadFile] | None) -> str:
    if not attachments:
        return ""

    sections: list[str] = []
    remaining_chars = MAX_ATTACHMENT_CHARS
    for attachment in attachments:
        if remaining_chars <= 0:
            break
        if not attachment.filename:
            continue

        suffix = Path(attachment.filename).suffix.lower()
        content = await attachment.read()
        if suffix == ".pdf":
            text = _extract_pdf_text(content)
        elif suffix == ".docx":
            text = _extract_docx_text(content)
        else:
            raise ValueError(
                f"Tipo de adjunto no soportado: {attachment.filename}. "
                "Usa PDF o DOCX."
            )

        text = text.strip()
        if len(text) > remaining_chars:
            text = text[:remaining_chars].rstrip() + "\n[contenido truncado]"
        remaining_chars -= len(text)
        sections.append(f"--- attachment: {attachment.filename} ---\n{text}")

    return "\n\n".join(sections)


def enrich_transcript_with_attachments(transcript: str, attachments_text: str) -> str:
    if not attachments_text.strip():
        return transcript
    return f"{transcript.strip()}\n\n{attachments_text.strip()}"


def _extract_pdf_text(content: bytes) -> str:
    reader = PdfReader(BytesIO(content))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(page for page in pages if page.strip())


def _extract_docx_text(content: bytes) -> str:
    document = Document(BytesIO(content))
    paragraphs = [paragraph.text for paragraph in document.paragraphs if paragraph.text]
    return "\n".join(paragraphs)
