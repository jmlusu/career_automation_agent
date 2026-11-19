#!/usr/bin/env python3
with open('malawi_international_job_boards_automation.md', 'r', encoding='utf-8') as f:
    content = f.read()

# Extract Section 7: Eligibility gate
import re
# Find Section 7
idx7 = content.find('7. Eligibility gate')
if idx7 >= 0:
    # Get next 2000 chars
    segment = content[idx7:idx7+2000]
    # Find the next section
    next_section = re.search(r'^\d+\.|^\w+\.', segment, re.MULTILINE)
    if next_section:
        segment = segment[:next_section.start()]
    print("=" * 70)
    print("SECTION 7: ELIGIBILITY GATE")
    print("=" * 70)
    print(segment)
else:
    print("Section 7 not found")