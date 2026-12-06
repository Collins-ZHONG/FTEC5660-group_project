"""Extract CV text with source positions, without writing an intermediate copy."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path


@dataclass(frozen=True)
class TextBlock:
    text: str
    page: int | None = None
    paragraph: int | None = None


def read_resume(path: Path) -> list[TextBlock]:
    if path.suffix.lower() not in {".pdf", ".docx", ".txt"}:
        raise ValueError("Unsupported CV format; use PDF, DOCX, or TXT")
    try:
        content = path.read_bytes()
    except OSError as exc:
        raise ValueError("Could not read CV file") from exc
    return read_resume_bytes(path.name, content)


def read_resume_bytes(filename: str, content: bytes) -> list[TextBlock]:
    """Read an uploaded CV from memory without creating an intermediate file."""
    suffix = Path(filename).suffix.lower()
    if not content:
        raise ValueError("The CV file is empty")
    if suffix == ".pdf":
        from pypdfium2 import PdfDocument

        try:
            blocks = []
            with PdfDocument(content) as document:
                for i in range(len(document)):
                    page = document[i]
                    try:
                        text = page.get_textpage().get_text_bounded().replace('\r\n', '\n').strip()
                    finally:
                        page.close()
                    if text:
                        blocks.append(TextBlock(text=text, page=i + 1))
            return blocks
        except Exception:  # noqa: BLE001 - parser exceptions may contain uploaded CV excerpts
            raise ValueError("Could not parse CV file") from None
    if suffix == ".docx":
        from docx import Document

        try:
            return [TextBlock(text=text, paragraph=i) for i, paragraph in enumerate(Document(BytesIO(content)).paragraphs, 1)
                    if (text := paragraph.text.strip())]
        except Exception:  # noqa: BLE001 - parser exceptions may contain uploaded CV excerpts
            raise ValueError("Could not parse CV file") from None
    if suffix == ".txt":
        try:
            return blocks_from_text(content.decode("utf-8-sig"))
        except UnicodeDecodeError as exc:
            raise ValueError("The CV text must use UTF-8 encoding") from exc
    raise ValueError("Unsupported CV format; use PDF, DOCX, or TXT")


def blocks_from_text(text: str) -> list[TextBlock]:
    return [TextBlock(text=line.strip(), paragraph=i) for i, line in enumerate(text.splitlines(), 1) if line.strip()]
