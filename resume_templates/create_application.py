"""Prepare an on-demand application folder from a generation brief.

Usage:
    python create_application.py <BRIEF.md> [--render]

Prepares, in artifacts/<date>_<company>_<role>/:
    data.json                    copy of the canonical base resume data
    cover-letter-<slug>.md       cover-letter skeleton
    MATCH-NOTES.md               score, evidence, gaps and tailoring log

With --render, the existing build_resume.py and build_cover_letter.py render the
PDF/DOCX/TXT/HTML outputs into that same folder. No LLM is called here; the
writing step fills in the tailored text before rendering.
"""

from __future__ import annotations

import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = HERE / "artifacts" / "_base" / "data.json"
OUT_ROOT = ROOT / "artifacts"


def field(brief: str, label: str) -> str:
    m = re.search(rf"^{re.escape(label)}:\s*(.+)$", brief, re.M)
    return m.group(1).strip() if m else ""


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "role"


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python create_application.py <BRIEF.md> [--render]")
    brief_path = Path(sys.argv[1]).resolve()
    brief = brief_path.read_text(encoding="utf-8")
    role = field(brief, "Job") or "Role"
    company = field(brief, "Company") or "Company"
    score = field(brief, "Match score") or "unknown"
    folder_name = f"{datetime.date.today().isoformat()}_{slug(company)}_{slug(role)}"
    folder = OUT_ROOT / folder_name
    folder.mkdir(parents=True, exist_ok=True)

    shutil.copyfile(BASE, folder / "data.json")
    letter = folder / f"cover-letter-{slug(company)}-{slug(role)}.md"
    name = json.loads(BASE.read_text(encoding="utf-8"))["name"]
    if not letter.exists():
        letter.write_text("\n\n".join([
            f"# {name}",
            "jmlusu@gmail.com | (+265) 0980016004 | Lilongwe, Malawi",
            datetime.date.today().strftime("%d %B %Y"),
            f"Hiring Team, {company}",
            f"Re: {role}",
            "Write a 250-word maximum letter here. Answer why this role, why you, and why now.",
            "Use only facts from the master resume and the job description in the brief.",
            "Yours sincerely,\nJacob Mlusu",
        ]) + "\n", encoding="utf-8")

    notes = folder / "MATCH-NOTES.md"
    if not notes.exists():
        notes.write_text("\n\n".join([
            f"# Match notes: {role} at {company}",
            f"Discovery match score: {score}",
            "ATS-style score of the tailored resume: to be completed by the writing step.",
            "",
            "## Evidence used",
            "Record exact resume facts used in the tailored resume.",
            "",
            "## Gaps and unverified items",
            "Record gaps from the brief. Do not treat them as disqualifiers.",
            "",
            "## Tailoring log",
            "Record which sections were reordered or reframed, and why.",
            "",
            "## 90+ deliverables",
            "1. ATS-style score of the tailored resume with reasoning.",
            "2. Rationale for resume and cover-letter fit.",
            "3. 30-second talking-point script.",
        ]) + "\n", encoding="utf-8")

    print(f"Prepared {folder}")
    if "--render" in sys.argv:
        for cmd in (
            [sys.executable, str(HERE / "build_resume.py"), str(folder / "data.json"), "-o", str(folder)],
            [sys.executable, str(HERE / "build_cover_letter.py"), str(letter), "-o", str(folder)],
        ):
            subprocess.run(cmd, check=True, cwd=HERE)
        print("Rendered resume and letter outputs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
