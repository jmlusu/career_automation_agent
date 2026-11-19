#!/usr/bin/env python3
"""Update notion_setup.py to add new properties to target_props dict."""

with open('notion_setup.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The new properties to add after "Pipeline Stage" in target_props
new_props_block = '''    # New properties for agnostic pipeline (added alongside existing ones)
    "Eligibility Status": {"multi_select": {"options": [{"name": opt} for opt in ELIGIBILITY_OPTIONS]}},
    "Industry Sector": {"multi_select": {"options": [{"name": opt} for opt in INDUSTRY_SECTOR_OPTIONS]}},
    "Subsector": {"rich_text": {}},
    "Job Function": {"rich_text": {}},
    "Seniority": {"rich_text": {}},
    "Classification Confidence": {"number": {"format": "percent"}},
    "Classification Evidence": {"rich_text": {}},
'''

# Find the Pipeline Stage property and add new properties after it
# Look for the pattern: "Pipeline Stage": {"multi_select": {"options": pipeline_options}},
# Then find the closing }} and insert new properties before it

pipe_stage_marker = '"Pipeline Stage": {"multi_select": {"options": pipeline_options}}'

if pipe_stage_marker in content:
    print("Found Pipeline Stage marker in target_props")
    
    # Find the position of the marker
    pos = content.find(pipe_stage_marker)
    
    # Now find the closing }} for this property
    # Search forward from pos for }}
    search_start = pos + len(pipe_stage_marker)
    segment = content[search_start:search_start + 100]
    
    # Find }} in this segment
    close_idx = segment.find('}}')
    if close_idx >= 0:
        actual_close_pos = search_start + close_idx + 2  # +2 for the }} characters
        
        # Check what comes after }}
        after_close = content[actual_close_pos:actual_close_pos + 5]
        print(f"After Pipeline Stage }}: {repr(after_close)}")
        
        # Insert new properties after }} and before whatever comes after
        # The new block should go after }} and before the closing } of target_props
        # Or, if there's a comma after }}, insert after }} 
        
        # Let me check if there's a comma after }}
        if after_close.strip().startswith(','):
            # Insert after }}, 
            insert_pos = actual_close_pos + 1  # after the comma
            new_content = content[:insert_pos] + new_props_block + content[insert_pos:]
            # Actually, we need to insert after }} not after the comma
            # Let me reconsider
            
            # Better approach: insert new properties BETWEEN the Pipeline Stage }} and the closing } of target_props
            # Find the final closing } of target_props
            
            # Let me just find the last }} in the file that's part of target_props
            # Actually, let me take a completely different approach
            
            print("Taking alternative approach...")
        else:
            print(f"Unexpected after-close content: {after_close}")
    else:
        print("Could not find closing }} for Pipeline Stage")
else:
    print("Pipeline Stage marker NOT found in target_props")
    # Let me just see what's in target_props
    import re
    match = re.search(r'target_props\s*=\s*\{(.*?)\}', content, re.DOTALL)
    if match:
        print("target_props content (first 500 chars):")
        print(match.group()[:500])