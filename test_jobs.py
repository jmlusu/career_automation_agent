from fit_engine import calculate_resume_fit

resume_path = 'Master_Resume/Jacob Mlusu Master Resume 2026.md'

# Test more job titles from the LinkedIn search
jobs = [
    'Project Coordinator',
    'Solution Architect - AI',
    'Manager, Project Management',
    'Executive Advisor – AI & Digital Transformation',
    'Product Manager',
    'Head of Artificial Intelligence',
    'Strategy Lead (Remote, UK/EU - £60-65k)',
    'Data Governance Lead',
    'Process Operations Manager (AI Automation)',
    'AI Agent Deployment @ Eloquent AI (YC X25)',
    'Product Owner',
    'Strategy Consultant',
]

print('Job ATS Scores (resume-based):')
for job in jobs:
    score = calculate_resume_fit(job, '', resume_path=resume_path)
    print(f'  {score}% - {job}')