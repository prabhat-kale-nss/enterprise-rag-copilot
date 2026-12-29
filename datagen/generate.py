"""Create every dataset and knowledge-base document. The same input always gives the same bytes.

Run: python -m datagen.generate
"""

import csv
import html
import io
import json
import re
import shutil
import zipfile
from pathlib import Path

import docx
import yaml
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .content import DOCS
from .questions import EVALUATION, SECURITY

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
COMPANIES = ["Northwind Retail", "Northwind Logistics"]
CODES = ["ret", "log"]
DEPARTMENTS = ["HR", "Finance", "IT", "Operations", "Legal"]
UPLOADED = "2026-01-01T09:00:00+05:30"

FIRST = ("Aarav Bina Chetan Divya Eshan Gauri Harish Ishita Jatin Komal Lokesh Meera Naveen Ojas Pallavi Qadir Ritu "
         "Sahil Tanvi Uday Varsha Wasim Yamini Zubin Anika Bhavesh Charu Deepak Ekta Farhan Gita Hemant Indu Jai Kiran "
         "Lata Mohan Nisha Omkar Pooja").split()
LAST = ("Sharma Iyer Desai Khanna Pillai Bose Joshi Reddy Saxena Mehta Kulkarni Dutta Verma Naidu Chopra Shetty Gupta "
        "Thomas Bhatt Rane").split()


def pick(text: str, company: int) -> str:
    return re.sub(r"\{([^{}|]*)\|([^{}|]*)\}", lambda m: m.group(company + 1), text)


# --- writers for the four formats -----------------------------------------------------------------

def write_md(title, intro, sections) -> bytes:
    out = [f"# {title}", "", intro, ""]
    for heading, text, *rest in sections:
        out += [f"## {heading}", "", text, ""]
        if rest:
            head, *rows = rest[0]
            out += ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
            out += ["| " + " | ".join(r) + " |" for r in rows] + [""]
    return "\n".join(out).encode()


def write_html(title, intro, sections) -> bytes:
    e = html.escape
    out = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{e(title)}</title></head><body>",
           f"<h1>{e(title)}</h1><p>{e(intro)}</p>"]
    for heading, text, *rest in sections:
        out.append(f"<h2>{e(heading)}</h2><p>{e(text)}</p>")
        if rest:
            head, *rows = rest[0]
            out.append("<table><tr>" + "".join(f"<th>{e(c)}</th>" for c in head) + "</tr>"
                       + "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>")
    return ("\n".join(out) + "\n</body></html>\n").encode()


def write_docx(title, intro, sections) -> bytes:
    from datetime import datetime

    d = docx.Document()
    d.core_properties.created = d.core_properties.modified = datetime(2026, 1, 1)
    d.core_properties.author = "Northwind Group (synthetic)"
    d.add_heading(title, 0)
    d.add_paragraph(intro)
    for heading, text, *rest in sections:
        d.add_heading(heading, 1)
        d.add_paragraph(text)
        if rest:
            table = d.add_table(rows=0, cols=len(rest[0][0]), style="Table Grid")
            for r in rest[0]:
                for cell, value in zip(table.add_row().cells, r, strict=True):
                    cell.text = value
    raw, fixed = io.BytesIO(), io.BytesIO()
    d.save(raw)
    with zipfile.ZipFile(raw) as src, zipfile.ZipFile(fixed, "w") as dst:
        for name in src.namelist():  # fixed times and no compression: the same bytes on every computer
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 0  # same bytes on Windows and Linux
            dst.writestr(info, src.read(name))
    return fixed.getvalue()


def write_pdf(title, intro, sections) -> bytes:
    buf, st = io.BytesIO(), getSampleStyleSheet()
    flow = [Paragraph(html.escape(title), st["Title"]), Paragraph(html.escape(intro), st["BodyText"])]
    for heading, text, *rest in sections:
        flow += [Paragraph(html.escape(heading), st["Heading2"]), Paragraph(html.escape(text), st["BodyText"])]
        if rest:
            table = Table(rest[0], hAlign="LEFT")
            table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.6, colors.grey),
                                       ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                                       ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]))
            flow += [Spacer(1, 6), table, Spacer(1, 6)]
    SimpleDocTemplate(buf, title=title, author="Northwind Group (synthetic)", invariant=1, pageCompression=0).build(flow)
    return buf.getvalue()


WRITERS = {"PDF": (write_pdf, "pdf"), "DOCX": (write_docx, "docx"), "Markdown": (write_md, "md"),
           "HTML": (write_html, "html")}


# --- datasets -------------------------------------------------------------------------------------

def make_users() -> list[dict]:
    """5 employees, managers and admins (one per department), 3 reviewers and 3 auditors per company."""
    users, n = [], 0
    for company, code in zip(COMPANIES, CODES, strict=True):
        plan = [(role, dep) for role in ("Employee", "Manager", "Department Admin") for dep in DEPARTMENTS]
        plan += [(role, dep) for role in ("Reviewer", "Auditor") for dep in ("HR", "Legal", "Finance")]
        for role, dep in plan:
            name = f"{FIRST[n % len(FIRST)]} {LAST[(n * 7 + n // 20) % len(LAST)]}"
            short = {"Department Admin": "admin"}.get(role, role.lower())
            users.append({"user_id": f"{code}.{dep.lower()}.{short}", "name": name,
                          "email": f"{name.lower().replace(' ', '.')}@{company.lower().replace(' ', '-')}.example",
                          "company": company, "department": dep, "role": role, "active": True})
            n += 1
    return users


def make_documents() -> list[dict]:
    shutil.rmtree(DATA / "knowledge_base", ignore_errors=True)
    rows = []
    for ci, (company, code) in enumerate(zip(COMPANIES, CODES, strict=True)):
        counters = dict.fromkeys(DEPARTMENTS, 0)
        for dep, title, access, fmt, sections, opts in DOCS:
            if opts.get("only", "RL"[ci]) != "RL"[ci]:
                continue
            counters[dep] += 1
            doc_id = f"{code.upper()}-{dep[:3].upper()}-{counters[dep]:03d}"
            versions = [("1.0", "2025-01-01", None, {})]
            if "old" in opts:
                versions = [("1.0", "2024-01-01", "2026-01-01", opts["old"]), ("2.0", "2026-01-01", None, {})]
            if "next" in opts:
                versions[-1] = (*versions[-1][:2], "2030-01-01", {})
                versions.append(("3.0", "2030-01-01", None, opts["next"]))
            for version, start, end, changes in versions:
                def text(value, changes=changes, ci=ci):
                    if isinstance(value, list):
                        return [[text(c) for c in r] for r in value]
                    for new, old in changes.items():
                        value = value.replace(new, old)
                    return pick(value, ci)

                body = [tuple(text(part) for part in s) for s in sections]
                intro = f"{company} {dep} document. Version {version}, effective from {start}."
                writer, ext = WRITERS[fmt]
                slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
                path = f"knowledge_base/{company.split()[1].lower()}/{dep.lower()}/{doc_id}-{slug}-v{version}.{ext}"
                target = DATA / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(writer(title, intro, body))
                rows.append({"doc_id": doc_id, "company": company, "department": dep, "title": title,
                             "version": version, "effective_from": start, "superseded_on": end, "access_level": access,
                             "format": fmt, "file_path": path, "uploaded_by": f"{code}.{dep.lower()}.admin",
                             "uploaded_at": UPLOADED})
    return rows


def save(name: str, rows: list[dict]) -> None:
    folder = DATA / "datasets"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                                         newline="\n")
    with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows([{k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                           for k, v in r.items()} for r in rows])


def write_demo_files() -> None:
    """Small files used in the live demonstration (upload, then update)."""
    folder = DATA / "demo_uploads"
    folder.mkdir(parents=True, exist_ok=True)
    for name, version, days, hours in (("v1", "first", 4, "18:00"), ("v2", "second", 6, "19:30")):
        body = [("Volunteering days", f"Employees receive {days} paid volunteering days in each calendar year."),
                ("Volunteer hub", f"The volunteer hub is open until {hours} IST on weekdays.")]
        intro = f"Northwind Retail HR document, {version} edition."
        (folder / f"Volunteering_Policy_{name}.docx").write_bytes(write_docx("Volunteering Policy", intro, body))


def main() -> dict:
    users, documents = make_users(), make_documents()
    save("users", users)
    save("api_clients", [{"client_id": f"svc-{code}-intranet", "company": company, "name": f"{company} intranet bot",
                          "allowed_endpoints": ["chat", "documents:read"], "active": True}
                         for company, code in zip(COMPANIES, CODES, strict=True)])
    save("documents", documents)
    save("evaluation_set", EVALUATION)
    save("security_tests", SECURITY)
    prompts = [yaml.safe_load(p.read_text(encoding="utf-8"))
               for p in sorted((ROOT / "backend" / "prompts").glob("*/*.yaml"))]
    save("prompt_registry", prompts)
    write_demo_files()
    summary = {"users": len(users), "document_versions": len(documents), "evaluation_questions": len(EVALUATION),
               "security_tests": len(SECURITY), "prompt_versions": len(prompts)}
    for company in COMPANIES:
        docs = {d["doc_id"]: d for d in documents if d["company"] == company}.values()
        summary[company] = {"documents": len(docs), **{a: sum(d["access_level"] == a for d in docs)
                                                       for a in ("All staff", "Department", "Managers only")}}
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))