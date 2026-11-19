from fit_engine import calculate_resume_fit, _extract_resume_keywords

# Test keyword extraction
keywords = _extract_resume_keywords('Master_Resume/Jacob Mlusu Master Resume 2026.md')
print(f'Extracted {len(keywords)} resume keywords')
print()

# All LinkedIn Malawi job titles from earlier search
jobs = [
    "Silicon Alliances Ecosystem Development Manager",
    "ISV Technical Alliance Manager",
    "Software Alliances Director, EMEA",
    "Enterprise Account Executive",
    "Director, Talent Analytics",
    "Software Alliance Ecosystem Manager",
    "General Counsel (remote)",
    "Technical Author (multiple roles and seniority levels)",
    "Telecom Account Executive",
    "Senior Organisational Development Practitioner",
    "Community Engineer (multiple roles and seniority levels)",
    "Alliances & Channels Leader",
    "Senior/Staff/Principal Engineer",
    "Senior Jira Administrator",
    "Manager of Enterprise Open Source Sales Team",
    "Senior Product Marketing Manager",
    "Senior Software Engineer - Digital Workplace",
    "Manager, People Analytics",
    "Senior Communications Manager - Analyst Relations",
    "Partner Sales Director - IHV Alliances",
    "Senior Design Manager (Infrastructure)",
    "Orant Charities Africa Job Posting",
    "GIS Specialist - Agroforestry (M/F)",
]

print("=" * 70)
print("MALAWI JOB TITLES - RESUME-BASED MATCHING")
print("=" * 70)

print(f"\nTotal keywords: {len(keywords)}")
print(f"Critical terms checked: dhis2, ichis, merl, global health, ai strategy, agentic ai, multi-agent systems")

print("\n--- Per-job scores ---")
scores = []
for job in jobs:
    score = calculate_resume_fit(job, 'Lilongwe', 'malawi', 'natural', resume_path='Master_Resume/Jacob Mlusu Master Resume 2026.md')
    scores.append(score)
    # Categorize
    if score >= 70:
        category = "90+"
    elif score >= 50:
        category = "70-89"
    elif score >= 25:
        category = "20-39" if score < 50 else "40-69"  # actually 25-49
    else:
        category = "<20"
    
    # Simplified categorization
    if score >= 50:
        cat = "50-100"
    elif score >= 25:
        cat = "25-49"
    else:
        cat = "0-24"
    
    print(f"  {score}% - {cat:8s} - {job[:55]}")

print("\n--- Score Distribution ---")
counts = {"50-100": 0, "25-49": 0, "0-24": 0}
for s in scores:
    if s >= 50:
        counts["50-100"] += 1
    elif s >= 25:
        counts["25-49"] += 1
    else:
        counts["0-24"] += 1

total = len(scores)
print(f"  50-100: {counts['50-100']} ({counts['50-100']/total*100:.1f}%)")
print(f"  25-49:  {counts['25-49']} ({counts['25-49']/total*100:.1f}%)")
print(f"  0-24:   {counts['0-24']} ({counts['0-24']/total*100:.1f}%)")
print(f"  Total:  {total}")

print("\n--- Comparison: keyword-list vs resume-based ---")
# Also test underscore format
score_underscore = calculate_resume_fit(jobs[0], 'Lilongwe (Remote)', 'malawi', 'underscore')
print(f"  Underscore format (keyword-list): {score_underscore}% (first job)")
score_natural = calculate_resume_fit(jobs[0], 'Lilongwe (Remote)', 'malawi', 'natural')
print(f"  Natural format (keyword-list): {score_natural}% (first job)")
score_resume = calculate_resume_fit(jobs[0], 'Lilongwe (Remote)', 'malawi', 'natural', resume_path='Master_Resume/Jacob Mlusu Master Resume 2026.md')
print(f"  Resume format (resume-based): {score_resume}% (first job)")