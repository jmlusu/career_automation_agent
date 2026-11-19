#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()
from notion_client import Client
import os

token = os.getenv('notion_api_token') or os.getenv('NOTION_TOKEN')
NOTION_DB_ID = os.getenv('NOTION_DATABASE_ID', '41a777b9175f8059ac29dbc1ffddd5aa')

if not token:
    raise ValueError('Missing notion_api_token')

notion = Client(auth=token, notion_version='2025-09-03')

db = notion.request(method='get', path='databases/' + NOTION_DB_ID)
pages = db.get('results', [])
ds = db.get('data_sources', [])

print(f'Pages in database: {len(pages)}')
print(f'Data sources: {len(ds)}')
if ds:
    ds_id = ds[0]['id']
    props = notion.request(method='get', path='data_sources/' + ds_id).get('properties', {})
    print(f'Properties: {list(props.keys())}')
    for p in sorted(props.keys()):
        prop_info = props[p]
        t = prop_info.get('type', 'unknown')
        print(f'  {p}: type={t}')