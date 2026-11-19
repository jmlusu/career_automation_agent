from fit_engine import calculate_resume_fit, _extract_resume_keywords

# Test keyword extraction first
print('=== Keyword extraction (with domain critical) ===')
keywords = _extract_resume_keywords('Master_Resume/Jacob Mlusu Master Resume 2026.md')
print(f'Extracted {len(keywords)} cleaned resume keywords')

# Check for key terms
for term in ['dhis2', 'ichis', 'merl', 'global health', 'ai strategy', 'agentic ai', 'multi-agent systems']:
    found = term in keywords
    print(f'  "{term}" in keywords: {found}')

print()

# Test 1: Resume-based matching with full description
print('=== Test 1: Resume-based matching (resume_path) ===')
score = calculate_resume_fit(
    'PEPFAR Global Health Program - PEPFAR, Global Fund, WHO, USAID, DHIS2, iCHIS, MERL, Monitoring & Evaluation, Lilongwe',
    '',
    'malawi',
    'natural',
    resume_path='Master_Resume/Jacob Mlusu Master Resume 2026.md'
)
print(f'PEPFAR Global Health Program description: {score}% match')

# Test 2: M&E description
score2 = calculate_resume_fit(
    'Monitoring Evaluation Learning Specialist - DHIS2, iCHIS, MERL, Global Health, Lilongwe',
    '',
    'malawi',
    'natural',
    resume_path='Master_Resume/Jacob Mlusu Master Resume 2026.md'
)
print(f'M&E Learning Specialist: {score2}% match')

# Test 3: Canonical job with resume matching
score3 = calculate_resume_fit(
    'Silicon Alliances Ecosystem Development Manager - Canonical - Lilongwe (Remote)',
    '',
    'malawi',
    'natural',
    resume_path='Master_Resume/Jacob Mlusu Master Resume 2026.md'
)
print(f'Canonical SEAD Manager: {score3}% match')

# Test 4: Compare modes
print()
print('=== Test 2: Compare modes ===')
score_underscore = calculate_resume_fit(
    'Silicon Alliances Ecosystem Development Manager',
    'Lilongwe (Remote)',
    'malawi',
    'underscore'
)
print(f'Underscore format (keyword-list): {score_underscore}%')

score_natural = calculate_resume_fit(
    'Silicon Alliances Ecosystem Development Manager',
    'Lilongwe (Remote)',
    'malawi',
    'natural'
)
print(f'Natural format (keyword-list): {score_natural}%')

score_resume = calculate_resume_fit(
    'Silicon Alliances Ecosystem Development Manager',
    'Lilongwe (Remote)',
    'malawi',
    'natural',
    resume_path='Master_Resume/Jacob Mlusu Master Resume 2026.md'
)
print(f'Resume format (resume-based): {score_resume}%')

# Test 5: More resume descriptions
print()
print('=== Test 3: More resume descriptions ===')
descriptions = [
    'DHIS2 Data Specialist - Malawi, Lilongwe',
    'PEPFAR Program Manager - Global Health, Monitoring Evaluation Learning',
    'Data Governance Consultant - Enterprise Data Architecture, DHIS2',
    'iCHIS System Administrator - Malawi Community Health',
    'MERL Monitoring & Evaluation Officer - International Development',
    'Global Health Digital Health Strategist - PEPFAR, WHO, USAID',
    'Data Quality Assurance - DHIS2, Monitoring Evaluation',
    'Programme Manager - Global Health, MERL, Malawi',
]
for desc in descriptions:
    score = calculate_resume_fit(desc, '', 'malawi', 'natural', resume_path='Master_Resume/Jacob Mlusu Master Resume 2026.md')
    print(f'  {score}% - {desc[:50]}')