"""Reads knowledge-base files and splits them along their own headings."""

import hashlib
import re
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from .schemas import Chunk

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf"}
CHUNK_SIZE = 900
CHUNK_OVERLAP = 100

Page = tuple[int | None, str]  # page number (PDF only), text

MARKDOWN_HEADING = re.compile(r"(#{1,6})\s+(.+?)\s*#*")
NUMBERED_HEADING = re.compile(r"(\d{1,2}(?:\.\d{1,2})+|\d{1,2}\.)\s+(\S.{0,98})")
NUMBERED_LINE = re.compile(r"\s*\d{1,2}[.)]\s")


class UnreadableDocument(ValueError):
    """The file is damaged, empty or not in the format its extension claims."""


def load_pages(path: Path) -> list[Page]:
    if path.suffix.lower() == ".pdf":
        try:
            pages = [(number, page.extract_text() or "") for number, page in enumerate(PdfReader(path).pages, 1)]
        except Exception as exc:  # pypdf raises many unrelated types for damaged files
            raise UnreadableDocument("The PDF is damaged or password-protected.") from exc
    else:
        try:
            pages = [(None, path.read_text(encoding="utf-8-sig"))]
        except UnicodeDecodeError as exc:
            raise UnreadableDocument("The file is not UTF-8 text.") from exc

    pages = [(number, text) for number, text in pages if text.strip()]
    if not pages:
        raise UnreadableDocument("The file contains no readable text.")
    if any("\x00" in text for _, text in pages):
        raise UnreadableDocument("The file contains binary data.")
    return pages


def _heading(lines: list[str], index: int) -> tuple[int, str] | None:
    """Return (level, title) if this line is a heading."""
    line = lines[index].strip()
    if match := MARKDOWN_HEADING.fullmatch(line):
        return len(match[1]), match[2]

    match = NUMBERED_HEADING.fullmatch(line)
    if not match or match[2].endswith((".", ";", ",")):
        return None
    number = match[1].rstrip(".")
    if "." not in number:
        # "1. Something" may be a list item: list items have numbered neighbours.
        neighbours = lines[max(index - 1, 0) : index] + lines[index + 1 : index + 2]
        if any(NUMBERED_LINE.match(neighbour) for neighbour in neighbours):
            return None
    parts = [part for part in number.split(".") if int(part) != 0]
    return max(len(parts), 1), match[2]


def _sections(text: str) -> list[tuple[str, str]]:
    """Split text into (section path, body) pairs."""
    lines = text.splitlines()
    path: list[tuple[int, str]] = []
    result: list[tuple[str, list[str]]] = [("", [])]
    in_code_block = False
    for index, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_code_block = not in_code_block
        heading = None if in_code_block else _heading(lines, index)
        if heading is None:
            result[-1][1].append(line)
            continue
        level, title = heading
        path = [entry for entry in path if entry[0] < level] + [(level, title)]
        result.append((" > ".join(title for _, title in path), []))
    return [(section, "\n".join(body).strip()) for section, body in result if "".join(body).strip()]


def chunk_document(pages: list[Page], document: str, key: str | None = None) -> list[Chunk]:
    """Chunk a document. The key identifies the file; it defaults to the display name."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    chunks = []
    for page, text in pages:
        for section, body in _sections(text):
            for part in splitter.split_text(body):
                identity = f"{key or document}|{len(chunks)}|{section}|{part}"
                chunk_id = hashlib.sha256(identity.encode()).hexdigest()[:32]
                chunks.append(Chunk(id=chunk_id, text=part, document=document, section=section, page=page))
    return chunks
