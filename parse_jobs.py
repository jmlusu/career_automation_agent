body_text = """Project Coordinator
ADVANCE®AI
United Kingdom (Remote)
Posted 25 minutes ago

Solution Architect - AI
Advancing Analytics
United Kingdom (Remote)
80K GBP/yr - 110K GBP/yr
Posted 3 minutes ago

Manager, Project Management
Remote
United Kingdom (Remote)
69.6K EUR/yr - 78.4K EUR/yr
Posted 4 hours ago

Executive Advisor – AI & Digital Transformation
Impel-Consultants
United Kingdom (Remote)
225K GBP/yr
Posted 6 hours ago

Project Manager
Landmark Information Group
United Kingdom (Remote)
Posted 4 hours ago

Product Manager
Pulse Group
United Kingdom (Remote)
65K GBP/yr - 75K GBP/yr
Posted 31 minutes ago

Head of Artificial Intelligence
Primus Connect
United Kingdom (Remote)
180K GBP/yr + Bonus
Posted 3 hours ago

Strategy Lead (Remote, UK/EU - £60-65k)
Ellipsis®
United Kingdom (Remote)
60K GBP/yr - 65K GBP/yr
Posted 8 hours ago

Data Modeler
Haven
United Kingdom (Remote)
Posted 23 hours ago

Head of Product & Technology
Intec Select
United Kingdom (Remote)
100K GBP/yr - 120K GBP/yr
Posted 47 minutes ago

Associate
Virtusa
United Kingdom (Remote)
Posted 22 hours ago

Technical Lead
Archer
United Kingdom (Remote)
Posted 5 hours ago

Data Governance Lead
VC Talent
United Kingdom (Remote)
65K GBP/yr
Posted 5 hours ago

Proposal Manager - Commercial
Signant Health
United Kingdom (Remote)
Posted 23 hours ago

Process Operations Manager (AI Automation)
Revolut
United Kingdom (Remote)
Posted 4 hours ago

Adobe Project Manager
Infinity Quest
United Kingdom (Remote)
Posted 7 hours ago

Project Coordinator
Fortrea
United Kingdom (Remote)
Posted 22 hours ago

UK Business Development Manager
Viasat
United Kingdom (Remote)
Posted 17 hours ago

Solutions Implementation Consultant
PTC
United Kingdom (Remote)
Actively reviewing applicants
Posted 4 hours ago

AI Agent Deployment @ Eloquent AI (YC X25)
Eloquent AI
United Kingdom (Remote)
75K GBP/yr - 160K GBP/yr
Actively reviewing applicants
Posted 7 hours ago

Product Owner
Avidity Careers
United Kingdom (Remote)
Posted 5 hours ago

Account Director
Prince Resourcing Group
United Kingdom (Remote)
Posted 6 hours ago

IT Partnerships Manager – SaaS / Software Solutions
Chapman Tate Associates
United Kingdom (Remote)
45K GBP/yr - 50K GBP/yr
Posted 9 minutes ago

Project Analyst & Senior Project Analyst, Customer Experience
Sage
United Kingdom (Remote)
50K GBP/yr - 54K GBP/yr
Posted 12 hours ago

Strategy Consultant
Exadel
United Kingdom (Remote)
Posted 1 hour ago"""

# Extract job titles (every first line of each job block)
lines = body_text.strip().split('\n')
jobs = []
i = 0
while i < len(lines) - 1:
    title = lines[i].strip()
    company = lines[i+1].strip() if i+1 < len(lines) else ''
    location = lines[i+2].strip() if i+2 < len(lines) else ''
    if title and len(title) > 3 and len(title) < 80 and not title.startswith('Posted') and not title.startswith('How') and not title.startswith('Be an') and not title.startswith('Your') and not title.startswith('See') and not title.startswith('Your'):
        jobs.append(f'{title} at {company}')
    i += 3  # Each job block appears to be 3 lines

print(f'Extracted {len(jobs)} jobs')
for job in jobs[:25]:
    print(f'  {job}')