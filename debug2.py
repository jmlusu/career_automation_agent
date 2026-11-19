from fit_engine import _extract_resume_keywords
import re

# Manually trace the extraction

resume_path = 'Master_Resume/Jacob Mlusu Master Resume 2026.md'
with open(resume_path, "r", encoding="utf-8") as f:
    text = f.read()

text_lower = text.lower()

# Domain critical terms
domain_critical = [
    "dhis2", "ichis", "merl", "global health",
    "ai strategy", "agentic ai", "multi-agent systems",
    "enterprise data architecture", "data governance",
]

# Step 1: Collect raw terms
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

# Check what raw keywords we have for the critical terms
print("=== Checking raw keyword capture ===")
for term in ["dhis2", "ichis", "merl", "global health"]:
    # Check if it's in the raw text
    print(f'"{term}" in text_lower: {term in text_lower}')
    # Check if it was captured raw
    found = any(term in kw.lower() or kw.lower() == term for kw in raw_keywords)
    print(f'  Captured in raw: {found}')
    # Check seen_raw
    print(f'  In seen_raw: {term in seen_raw}')

print()

# Now add domain critical terms
for term in domain_critical:
    if term not in seen_raw:
        seen_raw.add(term)
        raw_keywords.append(term)
        print(f'Added domain critical: {term}')
    else:
        print(f'Already in seen_raw: {term}')

print()
print(f"Total raw keywords: {len(raw_keywords)}")
print(f"seen_raw sample: {list(seen_raw)[:20]}")

# Now filter
cleaned_keywords = []
for kw in raw_keywords:
    kw_lower = kw.lower()
    if not (3 <= len(kw_lower) <= 35):
        continue
        print(f'  REJECTED (length): {kw}')
    if kw_lower.endswith(":"):
        continue
        print(f'  REJECTED (colon): {kw}')
    if " | " in kw_lower:
        continue
        print(f'  REJECTED (pipe): {kw}')
    if not any(c.isalpha() for c in kw_lower):
        continue
        print(f'  REJECTED (no alpha): {kw}')
    cleaned = kw_lower.strip()
    if cleaned and cleaned not in seen_raw:
        seen_raw.add(cleaned)
        cleaned_keywords.append(cleaned)
        print(f'  ACCEPTED: {kw} -> {cleaned}')

print()
print(f"Total cleaned keywords: {len(cleaned_keywords)}")
print(f"Critical terms in cleaned: {['dhis2' in cleaned_keywords, 'ichis' in cleaned_keywords, 'merl' in cleaned_keywords, 'global health' in cleaned_keywords]}")