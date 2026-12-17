"""PDF validation and raw text extraction (pdfplumber)."""
from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field

import pdfplumber

from ..errors import ExtractionError, FileTooLargeError, InvalidFileError

log = logging.getLogger(__name__)

# Glyphs that various resume templates use for list bullets.
_CID = re.compile(r"\(cid:\d+\)")
_LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl"}


@dataclass
class ExtractedResume:
    text: str
    lines: list[str]
    links: list[str] = field(default_factory=list)
    page_count: int = 0


def validate_pdf_bytes(data: bytes, filename: str, max_bytes: int) -> None:
    if not data:
        raise InvalidFileError("The uploaded file is empty.")
    if len(data) > max_bytes:
        raise FileTooLargeError(f"File is larger than {max_bytes // (1024 * 1024)} MB.")
    if not filename.lower().endswith(".pdf"):
        raise InvalidFileError("Only PDF files are supported. Please upload a .pdf resume.")
    # Check the magic number, not just the extension: a renamed .docx is rejected here.
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        raise InvalidFileError("This file is not a valid PDF (its contents don't match the PDF format).")


def extract_pdf(data: bytes, max_pages: int) -> ExtractedResume:
    try:
        pdf = pdfplumber.open(io.BytesIO(data))
    except Exception as exc:  # corrupt, truncated or password-protected
        log.info("pdf open failed: %s", exc)
        raise InvalidFileError("The PDF could not be opened. It may be corrupted or password-protected.") from exc

    with pdf:
        if len(pdf.pages) == 0:
            raise InvalidFileError("The PDF has no pages.")
        if len(pdf.pages) > max_pages:
            raise InvalidFileError(
                f"The PDF has {len(pdf.pages)} pages; resumes longer than {max_pages} pages are not supported.")

        page_texts: list[str] = []
        links: list[str] = []
        try:
            for page in pdf.pages:
                page_texts.append(_page_text(page))
                for link in page.hyperlinks or []:
                    uri = (link.get("uri") or "").strip()
                    if uri and uri not in links:
                        links.append(uri)
        except Exception as exc:
            log.exception("pdf text extraction failed")
            raise ExtractionError("Something went wrong while reading the PDF's text.") from exc

        text = normalise_text("\n".join(page_texts))
        lines = [ln for ln in (l.strip() for l in text.splitlines()) if ln]

        if len(re.sub(r"\W", "", text)) < 40:
            raise ExtractionError(
                "No readable text was found in this PDF. It looks like a scanned image; "
                "please upload a text-based PDF (e.g. exported from Word or Google Docs).")

        return ExtractedResume(text=text, lines=lines, links=links, page_count=len(pdf.pages))


def _page_text(page) -> str:
    """Rebuild lines from word positions, marking wide horizontal gaps with " | ".

    Resumes often right-align dates and locations ("Acme Corp ........ Pune, India").
    Plain text extraction glues those together; the gap marker keeps them separate
    so the parser can tell the organisation from the location.
    """
    words = page.extract_words(x_tolerance=1.5, y_tolerance=3, keep_blank_chars=False, use_text_flow=False)
    if not words:
        return page.extract_text() or ""
    words.sort(key=lambda w: (round(w["top"]), w["x0"]))
    lines: list[list[dict]] = []
    for w in words:
        if lines and abs(w["top"] - lines[-1][0]["top"]) <= 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    out = []
    for line in lines:
        line.sort(key=lambda w: w["x0"])
        parts = [line[0]["text"]]
        for prev, cur in zip(line, line[1:]):
            size = max(cur["bottom"] - cur["top"], 6)
            gap = cur["x0"] - prev["x1"]
            is_bullet = len(prev["text"]) == 1 and not prev["text"].isalnum()
            parts.append(" | " if gap > 2.2 * size and not is_bullet else " ")
            parts.append(cur["text"])
        out.append("".join(parts))
    return "\n".join(out)


def normalise_text(text: str) -> str:
    for lig, rep in _LIGATURES.items():
        text = text.replace(lig, rep)
    text = _CID.sub("•", text)
    text = text.replace("\u00a0", " ").replace("\u2013", "–").replace("\u2014", "—")
    # Common private-use / icon-font bullets rendered by resume templates
    text = re.sub(r"[\uf0b7\uf0a7\uf076\uf0d8\uf0fc\u25aa\u25cf\u25e6\u2023\u2043\u27a2\u2219\u25a0\u2022]", "•", text)
    return text
