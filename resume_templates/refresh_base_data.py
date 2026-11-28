"""Rebuild the canonical base resume data.json from the master resume.

Usage:
    python refresh_base_data.py

Output:
    artifacts/_base/data.json

The master resume is read only. Template HTML and CSS are never touched.
Per-job artifacts copy this file; they are never overwritten by a refresh.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESUME = HERE.parent / "master_resume" / "Jacob Mlusu Master Resume 2026.md"
OUT_DIR = HERE / "artifacts" / "_base"
OUT = OUT_DIR / "data.json"


def clean(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def section(lines: list[str], heading: str) -> list[str]:
    try:
        start = next(i for i, line in enumerate(lines)
                     if line.strip().lower() == heading.lower())
    except StopIteration:
        return []
    out = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        out.append(line)
    return out


def parse_experience(lines: list[str]):
    try:
        start = next(i for i, line in enumerate(lines)
                     if line.strip().lower() == "## professional experience")
    except StopIteration:
        return [], []
    roles = []
    current = None
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        if line.startswith("### "):
            if current:
                roles.append(current)
            current = {"title": clean(line[4:]), "company": "", "dates": "", "bullets": []}
            continue
        if current is None:
            continue
        if line.startswith("**") and "|" in line and not current["company"]:
            bits = [clean(b) for b in line.strip("* \n").split("|")]
            current["company"] = bits[0]
            current["dates"] = bits[-1] if len(bits) > 2 else ""
            continue
        if line.lstrip().startswith("- "):
            bullet = clean(line.lstrip()[2:]).strip("*")
            bullet = re.sub(r"\*\*", "", bullet)
            if bullet:
                current["bullets"].append(bullet)
    if current:
        roles.append(current)
    main = [{"t": r["title"], "c": r["company"], "d": r["dates"],
             "bullets": r["bullets"][:8]} for r in roles[:3]]
    earlier = [{"t": r["title"], "c": r["company"], "d": r["dates"],
                "bullets": r["bullets"][:5]} for r in roles[3:]]
    return main, earlier


def parse_education(lines: list[str]):
    out = []
    chunk = section(lines, "## EDUCATION")
    school = ""
    for line in chunk:
        if line.startswith("**") and line.endswith("**") and "|" not in line:
            school = clean(line.strip("*"))
        elif line.startswith("**") and "|" in line:
            bits = [clean(b) for b in line.strip("* \n").split("|")]
            out.append({"a": bits[0], "b": school, "d": bits[-1] if len(bits) > 1 else ""})
    return out


def parse_certifications(lines: list[str]):
    out = []
    for line in section(lines, "## CERTIFICATIONS & PROFESSIONAL DEVELOPMENT"):
        if not line.startswith("|") or "---" in line:
            continue
        bits = [clean(b) for b in line.strip("|").split("|")]
        if len(bits) < 2 or bits[0].lower().startswith("certification"):
            continue
        out.append({"a": bits[0], "b": " · ".join(bits[1:])})
    return out


def parse_skills(lines: list[str]):
    skills, expertise = [], []
    for line in section(lines, "## TECHNICAL SKILLS"):
        if not line.startswith("|") or "---" in line:
            continue
        bits = [clean(b) for b in line.strip("|").split("|")]
        if len(bits) < 2 or bits[0].lower().startswith("category"):
            continue
        skills.append({"label": bits[0], "value": 80})
    for line in section(lines, "## CORE COMPETENCIES"):
        if line.startswith("**") and line.endswith("**"):
            expertise.append({"label": clean(line.strip("*")), "value": 80})
    return skills, expertise


def parse_simple(label: str, source: str):
    out = []
    for line in section([source], label):
        pass
    return out


def main() -> int:
    text = RESUME.read_text(encoding="utf-8")
    lines = text.splitlines()
    head = lines[:10]
    name = clean(head[0].lstrip("# ")) if head else "JACOB RAYMOND MLUSU"
    title = clean(next((l.strip("* ") for l in head if l.startswith("**")), ""))
    contacts = []
    for line in head:
        if "gmail.com" in line or "linkedin.com" in line or line.startswith("Lilongwe"):
            for part in re.split(r"\s{2,}|\|", line):
                part = clean(part)
                if not part:
                    continue
                if "@" in part:
                    contacts.append({"k": "Email", "v": part})
                elif part.startswith("LinkedIn:"):
                    contacts.append({"k": "LinkedIn", "v": part.split(":", 1)[1].strip()})
                elif part.startswith("Portfolio:"):
                    contacts.append({"k": "Portfolio", "v": part.split(":", 1)[1].strip()})
                elif re.search(r"\(\+\d{3}\)|\+265", part):
                    contacts.append({"k": "Phone", "v": part})
                elif "Malawi" in part or "Washington" in part:
                    contacts.append({"k": "Location", "v": part})

    about = [clean(l) for l in section(lines, "## EXECUTIVE PROFILE") if len(clean(l)) > 40]
    experience, earlier = parse_experience(lines)
    education = parse_education(lines)
    certifications = parse_certifications(lines)
    skills, expertise = parse_skills(lines)

    languages = []
    for line in section(lines, "## LANGUAGES"):
        item = line.lstrip()
        if not item.startswith("- "):
            continue
        # Keep the whole bullet as factual text; the renderer shows text-only
        # language rows and needs no invented proficiency percentage.
        languages.append({"label": clean(item[2:]), "value": ""})
    awards = []
    for line in section(lines, "## AWARDS & RECOGNITION"):
        if line.lstrip().startswith("- "):
            awards.append({"a": clean(line.lstrip()[2:]), "b": ""})
    interests = [clean(line.lstrip()[2:]) for line in
                 section(lines, "## PROFESSIONAL AFFILIATIONS")
                 if line.lstrip().startswith("- ")]

    data = {
        "name": name,
        "title": title,
        "contacts": contacts,
        "awards": awards,
        "skills": skills,
        "about": about,
        "education": education,
        "experience": experience,
        "certifications": certifications,
        "languages": languages,
        "expertise": expertise,
        "earlier": earlier,
        "interests": interests,
        "references": [{"a": "Available upon request", "b": ""}],
        "_source": str(RESUME.relative_to(HERE.parent)),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}")
    print(f"contacts={len(contacts)} about={len(about)} skills={len(skills)} "
          f"experience={len(experience)} earlier={len(earlier)} education={len(education)} "
          f"certifications={len(certifications)} languages={len(languages)} "
          f"expertise={len(expertise)} awards={len(awards)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
