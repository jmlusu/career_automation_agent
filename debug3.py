from fit_engine import _extract_resume_keywords
import re

resume_path = 'Master_Resume/Jacob Mlusu Master Resume 2026.md'
with open(resume_path, "r", encoding='utf-8') as f:
    text = f.read()

text_lower = text.lower()

# Collect raw terms (same as the function)
raw_keywords: list = []
seen_raw: set = set()

def add_raw(term):
    term = term.strip()
    if term and term not in seen_raw:
        seen_raw.add(term)
        raw_keywords.append(term)

# Bold headers
for m in re.finditer(r"\*\*([^\*]+)\*\*", text):
    header = m.group(1).strip()
    for part in header.split("|"):
        part = part.strip()
        if part:
            add_raw(part)

# Plain bullets
for m in re.finditer(r"^- (.+)$", text, re.MULTILINE):
    line = m.group(1).strip()
    if len(line) > 6 and not line.startswith("---") and not line.startswith("###"):
        add_raw(line)

# Relevant capabilities
for m in re.finditer(r"relevant capabilities[:\#]*\s*([^\n]+)", text, re.IGNORECASE):
    cap_line = m.group(1).strip()
    for part in re.split(r"[|,]", cap_line):
        part = part.strip()
        if part:
            add_raw(part)

# Inline terms
for m in re.finditer(r"[\(\[]\s*([A-Za-z0-9 _/\-]+?)\s*[\]\)]", text):
    term = m.group(1).strip()
    if len(term) > 2:
        add_raw(term)

# Skill phrases
skill_phrases = [
    "artificial intelligence", "ai strategy", "enterprise data architecture",
    "data governance", "data quality", "business intelligence",
    "executive reporting", "data modeling", "data engineering", "etl",
    "cloud architecture", "aws", "azure", "gcp", "veeva vault", "salesforce",
    "ichis", "dhis2", "merl", "monitoring evaluation learning",
    "monitoring and evaluation", "programme management", "project management",
    "stakeholder advisory", "capacity building", "global health",
    "digital health", "international development", "public-sector digital transformation",
]
for phrase in skill_phrases:
    if phrase in text_lower and phrase not in seen_raw:
        seen_raw.add(phrase)
        raw_keywords.append(phrase)

# Domain critical
domain_critical = [
    "dhis2", "ichis", "merl", "global health",
    "ai strategy", "agentic ai", "multi-agent systems",
    "enterprise data architecture", "data governance",
]
for term in domain_critical:
    if term not in seen_raw:
        seen_raw.add(term)
        raw_keywords.append(term)

print(f"Total raw keywords: {len(raw_keywords)}")
print(f"Critical terms in raw: {[t for t in domain_critical if t in raw_keywords]}")

# Now show what raw_keywords entries match the critical terms
print()
print("=== Raw keywords containing critical terms ===")
for kw in raw_keywords:
    kw_lower = kw.lower()
    for term in domain_critical:
        if term in kw_lower or kw_lower == term:
            print(f'  Raw: "{kw}" -> lower: "{kw_lower}" matches term: "{term}"')

print()
print("=== Filtering step for critical terms ===")
cleaned_keywords = []
for kw in raw_keywords:
    kw_lower = kw.lower()
    # Length check
    length_ok = 3 <= len(kw_lower) <= 35
    # No trailing colon
    no_colon = not kw_lower.endswith(":")
    # No " | " separator
    no_pipe = " | " not in kw_lower
    # Alpha check
    has_alpha = any(c.isalpha() for c in kw_lower)
    
    print(f'  "{kw}" (lower: "{kw_lower}"): length={len(kw_lower):2d} ok={length_ok}, colon={no_colon}, pipe={no_pipe}, alpha={has_alpha}', end='')
    
    if not length_ok:
        print(' -> REJECTED (length)')
        continue
    if not no_colon:
        print(' -> REJECTED (colon)')
        continue
    if not no_pipe:
        print(' -> REJECTED (pipe)')
        continue
    if not has_alpha:
        print(' -> REJECTED (no alpha)')
        continue
    
    cleaned = kw_lower.strip()
    in_seen = cleaned in seen_raw
    print(f' -> would add cleaned="{cleaned}", in_seen={in_seen}')
    
    if cleaned and cleaned not in seen_raw:
        seen_raw.add(cleaned)
        cleaned_keywords.append(cleaned)
        print('  -> ACCEPTED')
    else:
        print(f'  -> REJECTED (cleaned already in seen_raw: {cleaned in seen_raw})')

print()
print(f"Total cleaned keywords: {len(cleaned_keywords)}")
print(f"Critical terms in cleaned: {[term in cleaned_keywords for term in domain_critical]}")