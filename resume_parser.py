"""
resume_parser.py
-----------------
Extracts plain text (and a light-weight skills guess) from an uploaded
resume so the interviewer can tailor questions to it. Supports PDF, DOCX,
and plain text. Never raises -- always returns a ParsedResume, with
`.text == ""` and a warning if parsing failed, so the rest of the app can
keep running with a generic question bank.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field


@dataclass
class ParsedResume:
    text: str = ""
    skills: list[str] = field(default_factory=list)
    warning: str | None = None

    @property
    def available(self) -> bool:
        return bool(self.text.strip())


# A small, extensible keyword list used to surface likely skills/tools from
# free-text resumes without needing an LLM call. This is intentionally not
# exhaustive -- it's a helper signal, not a source of truth.
_SKILL_KEYWORDS = [
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust",
    "sql", "nosql", "react", "node", "django", "flask", "fastapi",
    "tensorflow", "pytorch", "scikit-learn", "pandas", "numpy",
    "machine learning", "deep learning", "nlp", "computer vision",
    "aws", "azure", "gcp", "docker", "kubernetes", "terraform",
    "spark", "hadoop", "airflow", "kafka", "redis", "postgresql", "mongodb",
    "logistic regression", "random forest", "xgboost", "tf-idf",
    "rest api", "graphql", "microservices", "ci/cd", "git",
]


def _extract_skills(text: str) -> list[str]:
    lowered = text.lower()
    found = [kw for kw in _SKILL_KEYWORDS if kw in lowered]
    # Preserve nicer casing for display
    return sorted(set(found))


def parse_resume(uploaded_file) -> ParsedResume:
    """`uploaded_file` is a Streamlit UploadedFile (has .name and .read())."""
    if uploaded_file is None:
        return ParsedResume()

    name = (uploaded_file.name or "").lower()
    raw = uploaded_file.read()

    try:
        if name.endswith(".pdf"):
            text = _extract_pdf_text(raw)
        elif name.endswith(".docx"):
            text = _extract_docx_text(raw)
        elif name.endswith(".txt") or name.endswith(".md"):
            text = raw.decode("utf-8", errors="ignore")
        else:
            return ParsedResume(
                warning=f"Unsupported resume format '{name}'. Please upload PDF, DOCX, or TXT."
            )
    except Exception as exc:  # noqa: BLE001
        return ParsedResume(warning=f"Could not parse resume ({exc}). Continuing without it.")

    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ParsedResume(warning="Resume appears to be empty or scanned/unreadable (no extractable text).")

    return ParsedResume(text=text[:12000], skills=_extract_skills(text))


def _extract_pdf_text(raw: bytes) -> str:
    from pypdf import PdfReader  # local import so app still boots if pypdf isn't installed

    reader = PdfReader(io.BytesIO(raw))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _extract_docx_text(raw: bytes) -> str:
    import docx  # python-docx

    document = docx.Document(io.BytesIO(raw))
    return "\n".join(p.text for p in document.paragraphs)