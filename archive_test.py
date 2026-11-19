import os
from dotenv import load_dotenv
load_dotenv()

from notion_client import Client
import json

NOTION_TOKEN = os.getenv('notion_api_token') or os.getenv('NOTION_TOKEN')
NOTION_DB_ID = os.getenv('NOTION_DATABASE_ID', '41a777b9175f8059ac29dbc1ffddd5aa')

if not NOTION_TOKEN:
    raise ValueError('Missing notion_api_token')

notion = Client(auth=NOTION_TOKEN, notion_version='2025-09-03')

# First, let's see what data sources exist
_db = notion.request(method='get', path=f'databases/{NOTION_DB_ID}')
_ds = _db.get('data_sources', [])
print('Data sources:', json.dumps(_ds, indent=2))

# List all pages in the database
ds_id = _ds[0]['id']
resp = notion.request(method='post', path=f'data_sources/{ds_id}/query', body={'filter': {}})
results = resp.get('results', [])
print(f'\nTotal pages in database: {len(results)}')

# Show all pages properties
for r in results:
    props = r.get('properties', {})
    source_url = props.get('Source URL', {}).get('url', 'N/A')
    company = props.get('Company', {}).get('rich_text', [{}])[0].get('text', {}).get('content', 'N/A')
    score = props.get('Overall Score', {}).get('number', 'N/A')
    ms = props.get('Pipeline Stage', {}).get('multi_select', [])
    stage_names = [opt['name'] for opt in ms] if ms else []
    archived = r.get('archived', False)
    print(f'  URL: {source_url} | Company: {company} | Score: {score} | Stages: {stage_names} | Archived: {archived}')

# Now archive the 8 synthetic test rows
synthetic_companies = [
    'TechForward Inc.',
    'DataStream Corp.', 
    'InnovateX',
    'StartupXYZ',
    'Global Health Initiative',
    'Development Solutions',
    'Health NGO',
    'Finance Corp'
]

archived_count = 0
for r in results:
    props = r.get('properties', {})
    company = props.get('Company', {}).get('rich_text', [{}])[0].get('text', {}).get('content', '')
    if company in synthetic_companies:
        # Update the page to set archived=True
        notion.pages.update(
            page_id=r['id'],
            properties={
                **props,
                'Archived': {'checkbox': True}
            }
        )
        archived_count += 1
        page_id_short = r['id'][:8]
        print(f'Archived: {company} (page ID: {page_id_short}...)')

print(f'\nTotal archived: {archived_count}')