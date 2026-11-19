"""Render a cover letter from a plain-markdown source into DOCX and PDF.

Usage:
    python build_cover_letter.py <letter.md> [-o OUTDIR]

Source format:
    # Full Name            <- letterhead name
    contact line           <- letterhead contact
    (blank lines separate blocks: date, recipient address, subject, body, sign-off)

Bold is supported with **double asterisks**. Everything else is plain text.

Outputs, next to the source (or in OUTDIR):
    <stem>.docx   editable, ATS-friendly
    <stem>.pdf    print/send version
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INK = "16181C"
MUTED = "5C6066"
BODY = "26292E"


# ---------------------------------------------------------------- parsing
def parse(md_text: str):
    lines = md_text.splitlines()
    name = ""
    contact = ""
    rest: list[str] = []
    seen_name = False
    for line in lines:
        stripped = line.strip()
        if not seen_name and stripped.startswith("# "):
            name = stripped[2:].strip()
            seen_name = True
            continue
        if seen_name and not contact and stripped:
            contact = stripped
            continue
        rest.append(line)

    blocks: list[list[str]] = []
    current: list[str] = []
    for line in rest:
        if line.strip():
            current.append(line.strip())
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return name, contact, blocks


def runs(text: str):
    """Split a line into (text, bold) runs on ** markers."""
    parts = re.split(r"(\*\*.+?\*\*)", text)
    out = []
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            out.append((part[2:-2], True))
        else:
            out.append((part, False))
    return out


# ---------------------------------------------------------------- DOCX
def build_docx(name, contact, blocks, path: Path):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin = section.bottom_margin = Mm(18)
    section.left_margin = section.right_margin = Mm(20)

    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor.from_string(BODY)
    normal.paragraph_format.space_after = Pt(7)
    normal.paragraph_format.line_spacing = 1.15
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Arial")

    def rule(paragraph, size=6):
        pPr = paragraph._p.get_or_add_pPr()
        borders = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), str(size))
        bottom.set(qn("w:space"), "6")
        bottom.set(qn("w:color"), INK)
        borders.append(bottom)
        pPr.append(borders)

    # letterhead
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(1)
    run = p.add_run(name.upper())
    run.bold = True
    run.font.size = Pt(17)
    run.font.color.rgb = RGBColor.from_string(INK)
    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:val"), "30")
    run._r.get_or_add_rPr().append(spacing)

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(10)
    run = p.add_run(contact)
    run.font.size = Pt(8.5)
    run.font.color.rgb = RGBColor.from_string(MUTED)
    rule(p)

    for block in blocks:
        p = doc.add_paragraph()
        if len(block) == 1 and block[0].startswith("**"):
            p.paragraph_format.space_before = Pt(4)
        for i, line in enumerate(block):
            if i:
                p.add_run().add_break()
            for text, bold in runs(line):
                r = p.add_run(text)
                r.bold = bold
                if bold:
                    r.font.color.rgb = RGBColor.from_string(INK)

    doc.save(str(path))


# ---------------------------------------------------------------- HTML -> PDF
def build_html(name, contact, blocks) -> str:
    def esc(t):
        return html.escape(t, quote=False)

    body = []
    for block in blocks:
        inner = "<br>".join(
            "".join(f"<strong>{esc(t)}</strong>" if b else esc(t) for t, b in runs(line))
            for line in block
        )
        cls = ' class="subject"' if len(block) == 1 and block[0].startswith("**") else ""
        body.append(f"<p{cls}>{inner}</p>")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{esc(name)} — Cover Letter</title>
<style>
  @page {{ size: A4; margin: 18mm 20mm; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: Arial, Helvetica, sans-serif; color: #{BODY};
         font-size: 10.5pt; line-height: 1.38; }}
  .head {{ border-bottom: 1.6px solid #{INK}; padding-bottom: 3mm; margin-bottom: 7mm; }}
  .head .n {{ font-size: 17pt; font-weight: 700; letter-spacing: 3px; text-transform: uppercase;
              color: #{INK}; line-height: 1.1; }}
  .head .c {{ font-size: 8.5pt; color: #{MUTED}; margin-top: 1.5mm; }}
  p {{ margin: 0 0 3.4mm 0; }}
  p.subject {{ font-weight: 700; color: #{INK}; margin-top: 6mm; }}
  strong {{ color: #{INK}; }}
  @media print {{ body {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }} }}
</style></head>
<body>
  <div class="head">
    <div class="n">{esc(name)}</div>
    <div class="c">{esc(contact)}</div>
  </div>
  {''.join(body)}
</body></html>
"""


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    src = Path(argv[1]).resolve()
    name, contact, blocks = parse(src.read_text(encoding="utf-8"))

    outdir = Path(argv[3]).resolve() if len(argv) > 3 and argv[2] == "-o" else src.parent
    outdir.mkdir(parents=True, exist_ok=True)

    html_path = outdir / f"{src.stem}.html"
    docx_path = outdir / f"{src.stem}.docx"
    pdf_path = outdir / f"{src.stem}.pdf"

    html_path.write_text(build_html(name, contact, blocks), encoding="utf-8")
    build_docx(name, contact, blocks, docx_path)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.resolve().as_uri(), wait_until="load")
        page.emulate_media(media="print")
        page.pdf(path=str(pdf_path), format="A4", print_background=True,
                 margin={"top": "18mm", "right": "20mm", "bottom": "18mm", "left": "20mm"})
        browser.close()

    print(f"html: {html_path}")
    print(f"docx: {docx_path}")
    print(f"pdf : {pdf_path}")


if __name__ == "__main__":
    main(sys.argv)
