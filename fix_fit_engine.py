#!/usr/bin/env python3
"""Fix fit_engine.py to use single consolidated keyword list."""

with open('fit_engine.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the function signature to remove keyword_source and keyword_format
old_sig = """def calculate_resume_fit(
    job_title: str,
    location: str = "",
    keyword_source: str = "us",
    keyword_format: str = "underscore",
    resume_path: str | None = None,
) -> float:"""

new_sig = """def calculate_resume_fit(
    job_title: str,
    location: str = "",
    resume_path: str | None = None,
) -> float:"""

content = content.replace(old_sig, new_sig)

# Replace the old keyword-list mode body with single-list mode
old_body = """    # --- Keyword-list mode: original behavior (backward compatible) --------\n    keyword_dir = os.path.join(os.path.dirname(__file__), "Keywords")\n\n    # Load the appropriate keyword list based on format\n    if keyword_format == "natural":\n        # Use natural-language keyword files\n        if keyword_source == "malawi":\n            kw_path = os.path.join(keyword_dir, "malawi_job_keywords_natural.txt")\n        else:\n            kw_path = os.path.join(keyword_dir, "us_job_keywords_natural.txt")\n    else:\n        # Underscore format: use original keyword files\n        if keyword_source == "malawi":\n            kw_path = os.path.join(keyword_dir, "malawi_job_keywords.txt")\n        else:\n            kw_path = os.path.join(keyword_dir, "us_job_keywords.txt")\n\n    with open(kw_path, "r", encoding="utf-8") as f:\n        lines = f.readlines()\n\n    keywords = []\n    for line in lines:\n        stripped = line.strip()\n        if stripped and not stripped.startswith("#"):\n            keywords.append(stripped)\n\n    text = (job_title or "").lower()\n    if location:\n        text += " " + location.lower()\n\n    # Both formats use substring matching; the format mainly controls\n    # which keyword file is loaded.\n    matches = sum(1 for kw in keywords if kw.lower() in text)\n    total = len(keywords)\n\n    if total == 0:\n        return 0.0\n\n    score = round((matches / total) * 100)\n    return min(max(score, 0), 100)"""

new_body = """    # --- Keyword-list mode: consolidated single keyword list --------\n    keyword_path = os.path.join(os.path.dirname(__file__), "Keywords", "keywords.txt")\n\n    with open(keyword_path, "r", encoding="utf-8") as f:\n        lines = f.readlines()\n\n    keywords = []\n    for line in lines:\n        stripped = line.strip()\n        if stripped and not stripped.startswith("#"):\n            keywords.append(stripped)\n\n    text = (job_title or "").lower()\n    if location:\n        text += " " + location.lower()\n\n    matches = sum(1 for kw in keywords if kw.lower() in text)\n    total = len(keywords)\n\n    if total == 0:\n        return 0.0\n\n    score = round((matches / total) * 100)\n    return min(max(score, 0), 100)"""

content = content.replace(old_body, new_body)

# Write the updated file
with open('fit_engine.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('fit_engine.py updated successfully')