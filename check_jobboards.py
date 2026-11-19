#!/usr/bin/env python3
with open('malawi_international_job_boards_automation.md', 'r', encoding='utf-8') as f:
    content = f.read()

# Find section headers (### or ## or #)
import re
headers = re.findall(r'^#{1,3}\s+(.+)$', content, re.MULTILINE)
print(f'Total section headers: {len(headers)}')
print()
print('First 30 section headers:')
for h in headers[:30]:
    print(f'  {h}')

print()
print('Last 10 section headers:')
for h in headers[-10:]:
    print(f'  {h}')