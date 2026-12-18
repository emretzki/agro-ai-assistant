import hashlib
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Chunk:
    id: str
    source: str
    title: str
    content: str


def read_document(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    return path.read_text(encoding="utf-8")


def split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(current) + len(paragraph) + 1 <= chunk_size:
            current = f"{current}\n{paragraph}".strip()
            continue
        if current:
            chunks.append(current)
            current = current[-overlap:] + "\n" + paragraph if overlap else paragraph
        else:
            current = paragraph
        while len(current) > chunk_size:
            chunks.append(current[:chunk_size])
            current = current[chunk_size - overlap:]
    if current:
        chunks.append(current)
    return chunks


def chunk_document(path: Path, chunk_size: int, overlap: int) -> list[Chunk]:
    text = read_document(path)
    first_line = text.strip().splitlines()[0] if text.strip() else path.stem
    title = first_line.lstrip("# ").strip()
    result = []
    for index, piece in enumerate(split_text(text, chunk_size, overlap)):
        chunk_id = hashlib.sha1(f"{path.name}-{index}".encode()).hexdigest()
        result.append(Chunk(id=chunk_id, source=path.name, title=title, content=piece))
    return result


def chunk_folder(folder: Path, chunk_size: int, overlap: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in {".md", ".txt", ".pdf"}:
            chunks.extend(chunk_document(path, chunk_size, overlap))
    return chunks
