with open('Master_Resume/Jacob Mlusu Master Resume 2026.md', 'r', encoding='utf-8') as f:
    text = f.read()

# Check if key terms appear in the text
for term in ['dhis2', 'ichis', 'merl', 'global health', 'pepfar', 'who', 'usaid']:
    found = term in text.lower()
    print(f'"{term}" in resume text: {found}')

print()

# Check for 'monitoring evaluation learning'
for term in ['monitoring evaluation learning', 'monitoring and evaluation', 'merl']:
    found = term in text.lower()
    print(f'"{term}" in resume text: {found}')

print()

# Find 'DHIS2' occurrences
import re
for m in re.finditer(r'DHIS[^,\n]*', text, re.IGNORECASE):
    print(f'DHIS match: {m.group()}')

print()
# Find 'iCHIS' occurrences  
for m in re.finditer(r'iCHIS[^,\n]*', text, re.IGNORECASE):
    print(f'iCHIS match: {m.group()}')

print()
# Find 'MERL' occurrences
for m in re.finditer(r'MERL[^,\n]*', text, re.IGNORECASE):
    print(f'MERL match: {m.group()}')

print()
# Find 'PEPFAR' occurrences
for m in re.finditer(r'PEPFAR[^,\n]*', text, re.IGNORECASE):
    print(f'PEPFAR match: {m.group()}')