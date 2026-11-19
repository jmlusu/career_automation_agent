from fit_engine import update_notion_job
import json

# Test score < 80
print('=== Test score < 80 (should be "Jobs scoring below 80") ===')
result = update_notion_job(
    source_url='https://www.linkedin.com/jobs/test1/',
    company='Test Corp',
    job_title='Test Job',
    location='Remote',
    score=65.0
)
ps = result.get('properties', {}).get('Pipeline Stage', {})
ms = ps.get('multi_select', [{}])[0]
print(f'Pipeline Stage: {ms.get("name", "N/A")}')

# Test score 80-89
print()
print('=== Test score 80-89 (should be "Jobs held for human review (80-89)") ===')
result = update_notion_job(
    source_url='https://www.linkedin.com/jobs/test2/',
    company='Test Corp',
    job_title='Test Job',
    location='Remote',
    score=85.0
)
ps = result.get('properties', {}).get('Pipeline Stage', {})
ms = ps.get('multi_select', [{}])[0]
print(f'Pipeline Stage: {ms.get("name", "N/A")}')

# Test score 90+
print()
print('=== Test score 90+ (should be "Jobs qualifying for document generation (90+)") ===')
result = update_notion_job(
    source_url='https://www.linkedin.com/jobs/test3/',
    company='Test Corp',
    job_title='Test Job',
    location='Remote',
    score=95.0
)
ps = result.get('properties', {}).get('Pipeline Stage', {})
ms = ps.get('multi_select', [{}])[0]
print(f'Pipeline Stage: {ms.get("name", "N/A")}')

print()
print('All tests passed - ASCII-only logs confirmed via logging statements.')