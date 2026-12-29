"""Turn docs/src/*.md into Word and PDF files in docs/.

Supports headings, paragraphs, bullets, numbered lists, tables, code blocks, images, **bold** and `code`.
Run: python -m scripts.make_docs
"""

import html
import re
from pathlib import Path

import docx
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, LongTable, Paragraph, Preformatted, SimpleDocTemplate, Spacer, TableStyle

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / "docs" / "src", ROOT / "docs"
ACCENT = "0B5C6B"
WIDE = {"EVALUATION_REPORT", "FINAL_CAPSTONE_COMPLETION_REPORT"}


def blocks(text: str):
    """Yield (kind, value) for each block of the Markdown text."""
    lines, i = text.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            end = next(j for j in range(i + 1, len(lines)) if lines[j].startswith("```"))
            yield "code", "\n".join(lines[i + 1:end])
            i = end + 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            yield "table", [rows[0], *rows[2:]]
        elif m := re.match(r"(#{1,3}) (.*)", line):
            yield f"h{len(m[1])}", m[2]
            i += 1
        elif m := re.match(r"!\[(.*)\]\((.*)\)", line):
            yield "image", (m[1], (SRC / m[2]).resolve())
            i += 1
        elif m := re.match(r"- (.*)", line):
            yield "bullet", m[1]
            i += 1
        elif m := re.match(r"(\d+)\. (.*)", line):
            yield "number", (m[1], m[2])
            i += 1
        else:
            if line.strip():
                yield "p", line.strip()
            i += 1


def runs(text: str):
    for part in re.split(r"(\*\*.+?\*\*|`.+?`)", text):
        if part.startswith("**"):
            yield "bold", part[2:-2]
        elif part.startswith("`"):
            yield "code", part[1:-1]
        elif part:
            yield "", part


def widths(rows, total):
    """Column widths in the unit of `total`: first room for the longest word, then the rest by amount of text."""
    unit = 1 if total < 100 else cm  # Word uses centimetres, PDF uses points
    size = 8 if len(rows[0]) > 6 else 9.5
    lowest, volume = [], []
    for c in range(len(rows[0])):
        cells = [re.sub(r"[*`]", "", r[c]) for r in rows]
        # Short values such as "Tab 1" stay on one line; very long names may break.
        longest = max(len(x) if len(x) <= 10 else min(max(map(len, x.split())), 24) for x in cells)
        lowest.append((longest * size * 0.0205 + 0.5) * unit)
        volume.append(min(max(map(len, cells)), 120) ** 0.8)
    if sum(lowest) >= total:
        return [total * w / sum(lowest) for w in lowest]
    spare = total - sum(lowest)
    return [w + spare * v / sum(volume) for w, v in zip(lowest, volume, strict=True)]

# ---------------------------------------------------------------- Word

def shade(cell, colour):
    el = OxmlElement("w:shd")
    for key, value in (("val", "clear"), ("color", "auto"), ("fill", colour)):
        el.set(qn(f"w:{key}"), value)
    cell._tc.get_or_add_tcPr().append(el)


def add_runs(p, text, size=None):
    for kind, value in runs(text):
        run = p.add_run(value)
        run.bold = kind == "bold" or None
        if kind == "code":
            run.font.name = "Consolas"
        if size:
            run.font.size = Pt(size)


def make_docx(name: str, text: str) -> None:
    d, wide = docx.Document(), name in WIDE
    s = d.sections[0]
    s.page_width, s.page_height = (Cm(29.7), Cm(21)) if wide else (Cm(21), Cm(29.7))
    s.orientation = WD_ORIENT.LANDSCAPE if wide else WD_ORIENT.PORTRAIT
    s.left_margin = s.right_margin = Cm(2)
    s.top_margin = s.bottom_margin = Cm(1.8)
    total = (s.page_width - s.left_margin - s.right_margin) / 360000
    d.styles["Normal"].font.name, d.styles["Normal"].font.size = "Calibri", Pt(10.5)
    d.styles["Normal"].paragraph_format.space_after = Pt(6)
    for level, size in ((1, 20), (2, 14), (3, 12)):
        st = d.styles[f"Heading {level}"]
        st.font.name, st.font.size, st.font.color.rgb = "Calibri", Pt(size), RGBColor.from_string(ACCENT)
    for kind, value in blocks(text):
        if kind in ("h1", "h2", "h3"):
            d.add_heading(value, int(kind[1]))
        elif kind == "p":
            add_runs(d.add_paragraph(), value)
        elif kind == "bullet":
            add_runs(d.add_paragraph(style="List Bullet"), value)
        elif kind == "number":
            p = d.add_paragraph()
            p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(0.9), Cm(-0.7)
            add_runs(p, f"{value[0]}.  {value[1]}")
        elif kind == "code":
            t = d.add_table(rows=1, cols=1, style="Table Grid")
            shade(t.cell(0, 0), "F2F5F7")
            run = t.cell(0, 0).paragraphs[0].add_run(value)
            run.font.name, run.font.size = "Consolas", Pt(9)
            d.add_paragraph().paragraph_format.space_after = Pt(2)
        elif kind == "image":
            iw, ih = ImageReader(str(value[1])).getSize()
            width = min(total, 15 * iw / ih)
            d.add_picture(str(value[1]), width=Cm(width))
            add_runs(d.add_paragraph(), value[0], 9)
        elif kind == "table":
            size = 8 if len(value[0]) > 6 else 9.5
            t = d.add_table(rows=0, cols=len(value[0]), style="Table Grid")
            t.autofit = False
            for r, row in enumerate(value):
                cells = t.add_row().cells
                for cell, content, w in zip(cells, row, widths(value, total), strict=True):
                    cell.width = Cm(w)
                    cell.paragraphs[0].paragraph_format.space_after = Pt(1)
                    add_runs(cell.paragraphs[0], f"**{content}**" if r == 0 and content else content, size)
                    if r == 0:
                        shade(cell, "E2EEF0")
            head = OxmlElement("w:tblHeader")
            t.rows[0]._tr.get_or_add_trPr().append(head)
            d.add_paragraph().paragraph_format.space_after = Pt(2)
    d.core_properties.title = name.replace("_", " ")
    d.core_properties.author = "Enterprise RAG Copilot"
    d.save(OUT / f"{name}.docx")


# ---------------------------------------------------------------- PDF

def fonts() -> tuple[str, str, str]:
    folder = Path("C:/Windows/Fonts")
    if (folder / "calibri.ttf").exists():
        for font, file in (("Body", "calibri.ttf"), ("Body-Bold", "calibrib.ttf"), ("Mono", "consola.ttf")):
            pdfmetrics.registerFont(TTFont(font, str(folder / file)))
        return "Body", "Body-Bold", "Mono"
    return "Helvetica", "Helvetica-Bold", "Courier"


def make_pdf(name: str, text: str) -> None:
    body, bold, mono = fonts()
    size = landscape(A4) if name in WIDE else A4
    total = size[0] - 4 * cm
    base = ParagraphStyle("base", fontName=body, fontSize=10.5, leading=14, spaceAfter=6, alignment=TA_LEFT)
    head = {f"h{n}": ParagraphStyle(f"h{n}", parent=base, fontName=bold, fontSize=s, leading=s * 1.25, spaceBefore=b, spaceAfter=5,
                                    textColor=colors.HexColor(f"#{ACCENT}"), keepWithNext=1) for n, s, b in ((1, 20, 0), (2, 14, 10), (3, 12, 8))}
    lists = ParagraphStyle("list", parent=base, leftIndent=16, bulletIndent=2, spaceAfter=3)
    code = ParagraphStyle("code", parent=base, fontName=mono, fontSize=8.8, leading=11.5, backColor=colors.HexColor("#F2F5F7"),
                          borderPadding=6, spaceBefore=6, spaceAfter=12, leftIndent=6)

    def mark(value):
        return "".join({"bold": f'<font name="{bold}">{html.escape(v)}</font>', "code": f'<font name="{mono}" size="90%">{html.escape(v)}</font>'}
                       .get(k, html.escape(v)) for k, v in runs(value)).replace('size="90%"', "")

    flow = []
    for kind, value in blocks(text):
        if kind in head:
            flow.append(Paragraph(mark(value), head[kind]))
        elif kind == "p":
            flow.append(Paragraph(mark(value), base))
        elif kind == "bullet":
            flow.append(Paragraph(mark(value), lists, bulletText="\u2022"))
        elif kind == "number":
            flow.append(Paragraph(mark(value[1]), ParagraphStyle("n", parent=lists, leftIndent=20), bulletText=f"{value[0]}."))
        elif kind == "code":
            wrapped = "\n".join(piece for line in value.split("\n") for piece in (
                [line[i:i + 100] for i in range(0, len(line), 100)] or [""]))
            flow.append(Preformatted(wrapped, code))
        elif kind == "image":
            iw, ih = ImageReader(str(value[1])).getSize()
            w = min(total, 15 * cm * iw / ih)
            flow.append(KeepTogether([Image(str(value[1]), w, w * ih / iw), Paragraph(mark(value[0]), base)]))
        elif kind == "table":
            fs = 7.8 if len(value[0]) > 6 else 9.2
            cell = ParagraphStyle("cell", parent=base, fontSize=fs, leading=fs * 1.25, spaceAfter=0)
            top = ParagraphStyle("top", parent=cell, fontName=bold)
            t = LongTable([[Paragraph(mark(c), top if r == 0 else cell) for c in row] for r, row in enumerate(value)],
                          colWidths=widths(value, total), repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#C5CED6")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2EEF0")), ("LEFTPADDING", (0, 0), (-1, -1), 5),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            flow += [t, Spacer(1, 10)]

    def number(canvas, doc):
        canvas.setFont(body, 9)
        canvas.setFillColor(colors.HexColor("#5A6775"))
        canvas.drawRightString(size[0] - 2 * cm, 1.1 * cm, f"Page {doc.page}")

    SimpleDocTemplate(str(OUT / f"{name}.pdf"), pagesize=size, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                      bottomMargin=1.8 * cm, title=name.replace("_", " "), author="Enterprise RAG Copilot",
                      ).build(flow, onFirstPage=number, onLaterPages=number)


if __name__ == "__main__":
    for path in sorted(SRC.glob("*.md")):
        source = path.read_text(encoding="utf-8")
        make_docx(path.stem, source)
        make_pdf(path.stem, source)
        print("created", path.stem)