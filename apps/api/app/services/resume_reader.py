"""Extract CV text with source positions, without writing an intermediate copy."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TextBlock:
    text: str
    page: int | None = None
    paragraph: int | None = None


def read_resume(path: Path) -> list[TextBlock]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        return [TextBlock(text=text.strip(), page=i) for i, page in enumerate(PdfReader(path).pages, 1)
                if (text := page.extract_text()).strip()]
    if suffix == ".docx":
        from docx import Document

        return [TextBlock(text=text, paragraph=i) for i, paragraph in enumerate(Document(path).paragraphs, 1)
                if (text := paragraph.text.strip())]
    if suffix == ".txt":
        return blocks_from_text(path.read_text(encoding="utf-8"))
    raise ValueError("Unsupported CV format; use PDF, DOCX, or TXT")


def blocks_from_text(text: str) -> list[TextBlock]:
    return [TextBlock(text=line.strip(), paragraph=i) for i, line in enumerate(text.splitlines(), 1) if line.strip()]
