"""Render a Naukri Executive Pro resume from a JSON data file.

Usage:
    python build_resume.py <data.json> [-o OUTDIR]

Produces, in OUTDIR (default: ./artifacts/<slug>/):
    <slug>.html   print-ready styled resume
    <slug>.pdf    A4 PDF (Chromium print-to-pdf)
    <slug>.txt    plain-text ATS-safe version of the same content

Requires: playwright (python) with chromium installed.
    pip install playwright && playwright install chromium
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "naukri-executive-pro" / "template.html"


def esc(value: str) -> str:
    return html.escape(str(value), quote=False)


# ---------------------------------------------------------------- block builders
def build_contacts(items):
    out = []
    for item in items:
        out.append(
            '<div class="row">'
            f'<span class="k">{esc(item["k"])}</span>'
            f'<span class="v">{esc(item["v"])}</span>'
            "</div>"
        )
    return "\n        ".join(out)


def build_bars(items):
    out = []
    for item in items:
        raw = item.get("value", 80)
        try:
            pct = max(0, min(100, int(raw)))
        except (TypeError, ValueError):
            # Text-only entries (e.g. language proficiency) have no numeric
            # gauge. Show the factual text without inventing a percentage.
            label = item.get("label") or str(raw)
            out.append(f'<div class="bar"><div class="lab">{esc(label)}</div></div>')
            continue
        out.append(
            '<div class="bar">'
            f'<div class="lab">{esc(item["label"])}</div>'
            f'<div class="track"><div class="fill" style="width:{pct}%"></div></div>'
            "</div>"
        )
    return "\n          ".join(out)


def build_jobs(items):
    out = []
    for job in items:
        bullets = "".join(f"<li>{esc(b)}</li>" for b in job.get("bullets", []))
        out.append(
            '<div class="job">'
            '<div class="line">'
            f'<span class="t">{esc(job["t"])}</span>'
            f'<span class="d">{esc(job.get("d", ""))}</span>'
            "</div>"
            f'<div class="c">{esc(job.get("c", ""))}</div>'
            f"<ul>{bullets}</ul>"
            "</div>"
        )
    return "\n        ".join(out)


def build_stack(items):
    out = []
    for item in items:
        out.append(
            '<div class="item">'
            f'<div class="a">{esc(item["a"])}</div>'
            f'<div class="b">{esc(item.get("b", ""))}</div>'
            "</div>"
        )
    return "\n        ".join(out)


def build_education(items):
    out = []
    for item in items:
        out.append(
            '<div class="job" style="margin-bottom:3.4mm">'
            '<div class="line">'
            f'<span class="t">{esc(item["a"])}</span>'
            f'<span class="d">{esc(item.get("d", ""))}</span>'
            "</div>"
            f'<div class="c">{esc(item.get("b", ""))}</div>'
            "</div>"
        )
    return "\n        ".join(out)


def build_paragraphs(items):
    if isinstance(items, str):
        items = [items]
    return "\n        ".join(f"<p>{esc(p)}</p>" for p in items)


def build_simple_list(items):
    return "\n          ".join(f"<li>{esc(i)}</li>" for i in items)


def build_refs(items):
    cards = []
    for item in items:
        cards.append(
            '<div class="ref">'
            f'<div class="a">{esc(item["a"])}</div>'
            f'<div class="b">{esc(item.get("b", ""))}</div>'
            "</div>"
        )
    return f'<div class="refs">{"".join(cards)}</div>'


# ---------------------------------------------------------------- ATS plain text
def build_ats(data):
    lines = [data["name"].upper(), data["title"], ""]
    for c in data.get("contacts", []):
        lines.append(f'{c["k"]}: {c["v"]}')
    lines += ["", "PROFESSIONAL SUMMARY", *[f"- {p}" for p in _as_list(data.get("about", []))]]
    lines += ["", "CORE SKILLS", ", ".join(s["label"] for s in data.get("skills", []))]
    lines += ["", "EXPERTISE", ", ".join(s["label"] for s in data.get("expertise", []))]
    lines += ["", "PROFESSIONAL EXPERIENCE"]
    for job in data.get("experience", []) + data.get("earlier", []):
        lines.append("")
        lines.append(f'{job["t"]} | {job.get("c", "")} | {job.get("d", "")}')
        lines += [f"- {b}" for b in job.get("bullets", [])]
    lines += ["", "EDUCATION"]
    for e in data.get("education", []):
        lines.append(" | ".join(x for x in (e["a"], e.get("b", ""), e.get("d", "")) if x))
    lines += ["", "CERTIFICATIONS"]
    lines += [" | ".join(x for x in (c["a"], c.get("b", "")) if x) for c in data.get("certifications", [])]
    lines += ["", "LANGUAGES", ", ".join(f'{l["label"]}' for l in data.get("languages", []))]
    lines += ["", "AWARDS"]
    lines += [" | ".join(x for x in (a["a"], a.get("b", "")) if x) for a in data.get("awards", [])]
    return "\n".join(lines) + "\n"


def _as_list(value):
    return [value] if isinstance(value, str) else list(value)


# ---------------------------------------------------------------- rendering
def render_html(data):
    template = TEMPLATE.read_text(encoding="utf-8")
    replacements = {
        "{{NAME}}": esc(data["name"]),
        "{{TITLE}}": esc(data["title"]),
        "{{CONTACTS}}": build_contacts(data.get("contacts", [])),
        "{{ABOUT}}": build_paragraphs(data.get("about", [])),
        "{{EDUCATION}}": build_education(data.get("education", [])),
        "{{EXPERIENCE}}": build_jobs(data.get("experience", [])),
        "{{EARLIER}}": build_jobs(data.get("earlier", [])),
        "{{CERTIFICATIONS}}": build_stack(data.get("certifications", [])),
        "{{SKILLS_BARS}}": build_bars(data.get("skills", [])),
        "{{LANGUAGE_BARS}}": build_bars(data.get("languages", [])),
        "{{EXPERTISE_BARS}}": build_bars(data.get("expertise", [])),
        "{{AWARDS}}": build_stack(data.get("awards", [])),
        "{{INTERESTS}}": build_simple_list(data.get("interests", [])),
        "{{REFERENCES}}": build_refs(data.get("references", [])),
    }
    for token, value in replacements.items():
        template = template.replace(token, value)
    leftover = [t for t in ("{{", "}}") if t in template]
    if leftover:
        raise SystemExit("Unreplaced template tokens remain: " + ", ".join(leftover))
    return template


def render_pdf(html_path: Path, pdf_path: Path):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.resolve().as_uri(), wait_until="load")
        page.emulate_media(media="print")
        page.pdf(
            path=str(pdf_path),
            format="A4",
            print_background=True,
            margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
        )
        browser.close()


# ---------------------------------------------------------------- DOCX export
INK = "16181C"      # header band / rules
BODY = "33363B"
MUTED = "5C6066"


def render_docx(data, path: Path):
    """Single-column, ATS-parseable DOCX with the same content as the PDF.

    The three-column bar-gauge design cannot survive Word conversion, so the DOCX
    trades the bars for plain text lists while keeping the dark letterhead band,
    the section rules and the contact block.
    """
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    def shade(element_pr, fill):
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), fill)
        element_pr.append(shd)

    def color(run, hexcolor):
        run.font.color.rgb = RGBColor.from_string(hexcolor)

    def rule(paragraph, size=8):
        pPr = paragraph._p.get_or_add_pPr()
        borders = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), str(size))
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), INK)
        borders.append(bottom)
        pPr.append(borders)

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin = section.bottom_margin = Mm(12)
    section.left_margin = section.right_margin = Mm(16)
    usable = Mm(178)

    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(9.5)
    normal.font.color.rgb = RGBColor.from_string(BODY)
    normal.paragraph_format.space_after = Pt(2.5)
    normal.paragraph_format.line_spacing = 1.08
    rpr = normal.element.get_or_add_rPr().get_or_add_rFonts()
    rpr.set(qn("w:eastAsia"), "Arial")

    def heading(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(9)
        p.paragraph_format.space_after = Pt(4)
        run = p.add_run(text.upper())
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor.from_string(INK)
        rule(p)
        return p

    def body(text, size=9.5, italic=False, color_hex=BODY, bold=False):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.font.size = Pt(size)
        run.italic = italic
        run.bold = bold
        color(run, color_hex)
        return p

    def bullets(items):
        for item in items:
            p = doc.add_paragraph()
            pf = p.paragraph_format
            pf.left_indent = Mm(4)
            pf.first_line_indent = Mm(-4)
            pf.space_after = Pt(2)
            run = p.add_run("•  " + item)
            run.font.size = Pt(9.5)

    def role(job):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.tab_stops.add_tab_stop(usable, WD_TAB_ALIGNMENT.RIGHT)
        run = p.add_run(job["t"])
        run.bold = True
        run.font.size = Pt(10)
        color(run, INK)
        run2 = p.add_run("\t" + job.get("d", ""))
        run2.bold = True
        run2.font.size = Pt(9)
        color(run2, INK)
        meta = doc.add_paragraph()
        meta.paragraph_format.space_after = Pt(2)
        run3 = meta.add_run(job.get("c", ""))
        run3.font.size = Pt(9)
        run3.italic = True
        color(run3, MUTED)
        bullets(job.get("bullets", []))

    # ---- letterhead band -------------------------------------------------
    band = doc.add_table(rows=1, cols=1)
    band.autofit = False
    cell = band.cell(0, 0)
    cell.width = usable
    tcPr = cell._tc.get_or_add_tcPr()
    shade(tcPr, INK)
    margins = OxmlElement("w:tcMar")
    for side, value in (("top", "170"), ("start", "220"), ("bottom", "170"), ("end", "220")):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), value)
        node.set(qn("w:type"), "dxa")
        margins.append(node)
    tcPr.append(margins)

    name_p = cell.paragraphs[0]
    name_p.paragraph_format.space_after = Pt(2)
    name_run = name_p.add_run(data["name"].upper())
    name_run.bold = True
    name_run.font.size = Pt(22)
    name_run.font.color.rgb = RGBColor.from_string("FFFFFF")
    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:val"), "40")
    name_run._r.get_or_add_rPr().append(spacing)

    title_p = cell.add_paragraph()
    title_p.paragraph_format.space_after = Pt(0)
    title_run = title_p.add_run(data["title"].upper())
    title_run.font.size = Pt(8.5)
    title_run.font.color.rgb = RGBColor.from_string("C9CCD1")

    # ---- contact line ----------------------------------------------------
    contact_line = "  ·  ".join(f'{c["k"]}: {c["v"]}' for c in data.get("contacts", []))
    p = body(contact_line, size=9, color_hex=MUTED)
    p.paragraph_format.space_before = Pt(6)

    # ---- body ------------------------------------------------------------
    heading("About Me")
    for para in _as_list(data.get("about", [])):
        body(para)

    heading("Core Skills")
    body(", ".join(s["label"] for s in data.get("skills", [])))
    body(", ".join(s["label"] for s in data.get("expertise", [])), color_hex=MUTED, size=9.5)

    heading("Professional Experience")
    for job in data.get("experience", []):
        role(job)

    if data.get("earlier"):
        heading("Earlier Experience")
        for job in data["earlier"]:
            role(job)

    heading("Education")
    for edu in data.get("education", []):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.tab_stops.add_tab_stop(usable, WD_TAB_ALIGNMENT.RIGHT)
        run = p.add_run(edu["a"])
        run.bold = True
        run.font.size = Pt(10)
        color(run, INK)
        run2 = p.add_run("\t" + edu.get("d", ""))
        run2.font.size = Pt(9)
        color(run2, INK)
        body(edu.get("b", ""), size=9, italic=True, color_hex=MUTED)

    heading("Certifications")
    for cert in data.get("certifications", []):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(1)
        run = p.add_run(cert["a"])
        run.font.size = Pt(9.5)
        if cert.get("b"):
            run2 = p.add_run(" | " + cert["b"])
            run2.font.size = Pt(9)
            color(run2, MUTED)

    heading("Languages")
    body(", ".join(l["label"] for l in data.get("languages", [])))

    heading("Awards")
    for award in data.get("awards", []):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(1)
        run = p.add_run(award["a"])
        run.font.size = Pt(9.5)
        if award.get("b"):
            run2 = p.add_run(" | " + award["b"])
            run2.font.size = Pt(9)
            color(run2, MUTED)

    heading("Interests")
    body(", ".join(data.get("interests", [])))

    heading("References")
    body(" ".join(f'{r["a"]}: {r.get("b", "")}'.strip() for r in data.get("references", [])))

    doc.save(str(path))



def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    data_path = Path(argv[1]).resolve()
    data = json.loads(data_path.read_text(encoding="utf-8"))
    slug = data.get("slug") or data_path.stem

    outdir = Path(argv[3]).resolve() if len(argv) > 3 and argv[2] == "-o" else HERE / "artifacts" / slug
    outdir.mkdir(parents=True, exist_ok=True)

    html_path = outdir / f"{slug}.html"
    pdf_path = outdir / f"{slug}.pdf"
    txt_path = outdir / f"{slug}.txt"
    docx_path = outdir / f"{slug}.docx"

    html_path.write_text(render_html(data), encoding="utf-8")
    txt_path.write_text(build_ats(data), encoding="utf-8")
    render_pdf(html_path, pdf_path)
    render_docx(data, docx_path)

    print(f"html: {html_path}")
    print(f"pdf : {pdf_path}")
    print(f"docx: {docx_path}")
    print(f"txt : {txt_path}")


if __name__ == "__main__":
    main(sys.argv)
