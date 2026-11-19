#!/usr/bin/env python3
"""Create Keywords/keywords.txt from consolidated list."""

with open('Keywords/keywords_consolidated.txt', 'r', encoding='utf-8') as f:
    lines = f.readlines()

keywords = []
for line in lines:
    line = line.strip()
    if not line or line.startswith('#'):
        continue
    line = line.replace('|', '').strip()
    if 3 <= len(line) <= 35 and any(c.isalpha() for c in line):
        keywords.append(line)

print('Total keywords: {}'.format(len(keywords)))

with open('Keywords/keywords.txt', 'w', encoding='utf-8') as f:
    f.write('# Consolidated keyword list for agnostic ATS resume-fit scoring\n')
    f.write('# Merged from: us_job_keywords.txt + malawi_job_keywords.txt + professional_industry_sector_taxonomy.md\n')
    f.write('# Format: one keyword per line, no hashtags\n')
    f.write('# Keywords are 3-35 characters, no trailing colons, no | separators\n')
    f.write('# These keywords are used by calculate_resume_fit() with single-mode (no keyword_source)\n')
    for term in sorted(keywords):
        f.write(term + '\n')

print('Saved to Keywords/keywords.txt')