import os
from dotenv import load_dotenv
load_dotenv()

from notion_client import Client

NOTION_TOKEN = os.getenv('notion_api_token') or os.getenv('NOTION_TOKEN')
NOTION_DB_ID = os.getenv('NOTION_DATABASE_ID', '41a777b9175f8059ac29dbc1ffddd5aa')

if not NOTION_TOKEN:
    raise ValueError('Missing notion_api_token')

notion = Client(auth=NOTION_TOKEN, notion_version='2025-09-03')

# First, get the data source ID from the database
try:
    _db = notion.request(method="get", path=f"databases/{NOTION_DB_ID}")
    _data_sources = _db.get("data_sources", [])
    if not _data_sources:
        raise RuntimeError("No data sources found on the database.")
    DATA_SOURCE_ID = _data_sources[0]["id"]
    print(f"Data source ID: {DATA_SOURCE_ID}")
    
    # Now list pages using the data source query endpoint
    # Use a filter on Source URL which should exist on all pages
    resp = notion.request(
        method="post",
        path=f"data_sources/{DATA_SOURCE_ID}/query",
        body={"filter": {"property": "Source URL", "url": {"equals": ""}}}
    )
    results = resp.get("results", [])
    print(f"Pages found: {len(results)}")
    
    # Synthetic companies to archive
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
    
    # Archive each synthetic company
    archived_count = 0
    for r in results:
        props = r.get('properties', {})
        company = props.get('Company', {}).get('rich_text', [{}])[0].get('text', {}).get('content', '')
        source_url = props.get('Source URL', {}).get('url', '')
        if company in synthetic_companies:
            # Update the page to set archived=True
            # The 'Archived' property may be a checkbox or multi_select;
            # we set it based on what exists in the properties.
            archived_val = props.get('Archived', {})
            if isinstance(archived_val.get('checkbox'), bool):
                # It's a checkbox property
                try:
                    notion.pages.update(
                        page_id=r['id'],
                        properties={
                            **props,
                            'Archived': {'checkbox': True}
                        }
                    )
                    archived_count += 1
                    print(f'Archived: {company} (URL: {source_url})')
                except Exception as e:
                    print(f'Failed to archive {company}: {e}')
            elif isinstance(archived_val.get('multi_select'), list):
                # It's a multi_select property - add archived option
                try:
                    existing_ms = archived_val.get('multi_select', [])
                    existing_names = {opt.get('name') for opt in existing_ms}
                    if 'Archived' not in existing_names:
                        existing_ms.append({'name': 'Archived'})
                    notion.pages.update(
                        page_id=r['id'],
                        properties={
                            **props,
                            'Archived': {'multi_select': existing_ms}
                        }
                    )
                    archived_count += 1
                    print(f'Archived: {company} (URL: {source_url})')
                except Exception as e:
                    print(f'Failed to archive {company}: {e}')
    
    print(f'\nTotal archived: {archived_count}')
    
    # Verify archival
    print('\n--- Verification ---')
    # Re-query to check archived status
    resp2 = notion.request(
        method="post",
        path=f"data_sources/{DATA_SOURCE_ID}/query",
        body={"filter": {"property": "Source URL", "url": {"equals": ""}}}
    )
    results2 = resp2.get("results", [])
    for r in results2:
        props = r.get('properties', {})
        company = props.get('Company', {}).get('rich_text', [{}])[0].get('text', {}).get('content', '')
        if company in synthetic_companies:
            # Check archived status by reading the property
            archived_prop = props.get('Archived', {}).get('checkbox', False)
            print(f'  {company}: Archived={archived_prop}')
except Exception as e:
    print(f"Error: {e}")