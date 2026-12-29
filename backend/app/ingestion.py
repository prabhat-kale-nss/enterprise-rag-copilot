"""Parse -> chunk -> embed -> store, for PDF, DOCX, Markdown and HTML including tables (R2)."""

import hashlib
import io
import re

import docx
import pdfplumber
from bs4 import BeautifulSoup
from docx.table import Table
from docx.text.paragraph import Paragraph

from .config import settings
from .security import AppError
from .vectorstore import embedder, store, to_ts

FORMATS = {".pdf": "PDF", ".docx": "DOCX", ".md": "Markdown", ".html": "HTML", ".htm": "HTML"}
MAX_WORDS = 170


def _table_text(rows: list[list]) -> str:
    """Write each table row as 'Header: value; ...' so that a row still makes sense on its own."""
    rows = [[re.sub(r"\s+", " ", str(c or "")).strip() for c in r] for r in rows if any(r)]
    if len(rows) < 2:
        return " ".join(" ".join(r) for r in rows)
    head = rows[0]
    return "\n".join("; ".join(f"{h}: {c}" for h, c in zip(head, r, strict=False)) + "." for r in rows[1:])


# Each parser returns [(section heading, text), ...]

def _parse_markdown(data: bytes) -> list[tuple[str, str]]:
    sections, heading, body, table = [], "Overview", [], []

    def flush_table():
        if table:
            rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in table]
            body.append(_table_text([r for r in rows if not all(re.fullmatch(r":?-+:?", c) for c in r)]))
            table.clear()

    for line in data.decode("utf-8", errors="replace").splitlines():
        if line.lstrip().startswith("|"):
            table.append(line)
            continue
        flush_table()
        match = re.match(r"^(#{1,6})\s+(.*)", line)
        if match:
            sections.append((heading, "\n".join(body)))
            heading, body = ("Overview" if len(match[1]) == 1 else match[2].strip()), []
        elif line.strip():
            body.append(re.sub(r"[*_`]{1,2}", "", line.strip().lstrip("-> ")))
    flush_table()
    sections.append((heading, "\n".join(body)))
    return sections


def _parse_html(data: bytes) -> list[tuple[str, str]]:
    soup = BeautifulSoup(data, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    sections, heading, body = [], "Overview", []
    for el in (soup.body or soup).find_all(["h1", "h2", "h3", "p", "li", "table"]):
        if el.name != "table" and el.find_parent("table"):
            continue
        if el.name in ("h1", "h2", "h3"):
            sections.append((heading, "\n".join(body)))
            heading, body = ("Overview" if el.name == "h1" else el.get_text(" ", strip=True)), []
        elif el.name == "table":
            body.append(_table_text([[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                                     for tr in el.find_all("tr")]))
        else:
            body.append(el.get_text(" ", strip=True))
    sections.append((heading, "\n".join(body)))
    return sections


def _parse_docx(data: bytes) -> list[tuple[str, str]]:
    document = docx.Document(io.BytesIO(data))
    sections, heading, body = [], "Overview", []
    for el in document.element.body.iterchildren():
        if el.tag.endswith("}p"):
            p = Paragraph(el, document)
            style = p.style.name if p.style else ""
            if style == "Title" or style.startswith("Heading"):
                sections.append((heading, "\n".join(body)))
                heading, body = ("Overview" if style == "Title" else p.text.strip()), []
            elif p.text.strip():
                body.append(p.text.strip())
        elif el.tag.endswith("}tbl"):
            body.append(_table_text([[c.text for c in row.cells] for row in Table(el, document).rows]))
    sections.append((heading, "\n".join(body)))
    return sections


def _parse_pdf(data: bytes) -> list[tuple[str, str]]:
    """Headings are recognised by font size; tables are extracted as tables, not as loose words."""
    sections, heading, body = [], "Overview", []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        sizes: dict[float, int] = {}
        for page in pdf.pages:
            for ch in page.chars:
                sizes[round(ch["size"], 1)] = sizes.get(round(ch["size"], 1), 0) + 1
        normal = max(sizes, key=sizes.get) if sizes else 10
        largest = max(sizes, default=10)
        for page in pdf.pages:
            tables = page.find_tables()
            boxes = [t.bbox for t in tables]
            items = [(t.bbox[1], "table", _table_text(t.extract())) for t in tables]
            for line in page.extract_text_lines():
                middle = (line["top"] + line["bottom"]) / 2
                if any(b[1] <= middle <= b[3] for b in boxes):
                    continue
                size = round(line["chars"][0]["size"], 1)
                kind = "title" if size == largest > normal else "heading" if size > normal + 1 else "text"
                items.append((line["top"], kind, line["text"].strip()))
            for _, kind, text in sorted(items, key=lambda i: i[0]):
                if kind in ("title", "heading"):
                    sections.append((heading, "\n".join(body)))
                    heading, body = ("Overview" if kind == "title" else text), []
                else:
                    body.append(text)
    sections.append((heading, "\n".join(body)))
    return sections


def parse(filename: str, data: bytes) -> tuple[str, list[tuple[str, str]]]:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    fmt = FORMATS.get(ext)
    if not fmt:
        raise AppError(415, "unsupported_file_type", "Only PDF, DOCX, Markdown (.md) and HTML files are allowed.")
    parser = {"PDF": _parse_pdf, "DOCX": _parse_docx, "Markdown": _parse_markdown, "HTML": _parse_html}[fmt]
    try:
        sections = [(h, t.strip()) for h, t in parser(data) if t.strip()]
    except Exception as exc:
        raise AppError(422, "unreadable_file", f"The file could not be read as {fmt}.") from exc
    if not sections:
        raise AppError(422, "empty_document", "No readable text was found in the file.")
    return fmt, sections


def content_hash(sections: list[tuple[str, str]]) -> str:
    return hashlib.sha256("\n".join(f"{h}\n{t}" for h, t in sections).encode()).hexdigest()


def _split(text: str, size: int, overlap: int = 0) -> list[str]:
    words, step = text.split(), size - overlap
    return [" ".join(words[i:i + size]) for i in range(0, max(len(words) - overlap, 1), step)]


def chunk(sections: list[tuple[str, str]], strategy: str) -> list[tuple[str, str]]:
    if strategy == "section":
        # Final version: one chunk per section, so a chunk is a complete thought with a precise citation.
        out = []
        for heading, text in sections:
            pieces = [text] if len(text.split()) <= MAX_WORDS else _split(text, MAX_WORDS, 30)
            out += [(heading, p) for p in pieces]
        return out
    # Baseline: fixed 60-word windows that ignore section boundaries.
    words = [(w, h) for h, t in sections for w in t.split()]
    return [(words[i][1], " ".join(w for w, _ in words[i:i + 60])) for i in range(0, len(words), 60)]


def index_document(meta: dict, sections: list[tuple[str, str]]) -> tuple[int, int]:
    """Embed and store one document version. Returns (chunks, new embeddings)."""
    pieces = chunk(sections, settings.chunk_strategy)
    chunks, texts = [], []
    for position, (section, text) in enumerate(pieces, start=1):
        # The final version also embeds the title and section, which carry much of the meaning.
        text_to_embed = f"{meta['title']} - {section}\n{text}" if settings.chunk_strategy == "section" else text
        chunks.append({
            "chunk_id": f"{meta['doc_id']}-v{meta['version']}-c{position:02d}",
            "doc_id": meta["doc_id"], "company": meta["company"], "department": meta["department"],
            "access_level": meta["access_level"], "title": meta["title"], "section": section,
            "version": meta["version"], "effective_from": meta["effective_from"],
            "superseded_on": meta["superseded_on"], "format": meta["format"], "position": position,
            "content_hash": hashlib.sha256(text_to_embed.encode()).hexdigest(), "text": text,
            "effective_from_ts": to_ts(meta["effective_from"]), "superseded_on_ts": to_ts(meta["superseded_on"]),
        })
        texts.append(text_to_embed)
    # Reuse vectors of passages that did not change between versions.
    known = {p.payload["content_hash"]: p.vector for p in store.doc_chunks(meta["doc_id"], with_vectors=True)}
    missing = [i for i, c in enumerate(chunks) if c["content_hash"] not in known]
    fresh = dict(zip(missing, embedder.documents([texts[i] for i in missing]), strict=True))
    store.upsert(chunks, [fresh[i] if i in fresh else known[c["content_hash"]] for i, c in enumerate(chunks)])
    return len(chunks), len(missing)