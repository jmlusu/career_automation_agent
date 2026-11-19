#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()
from notion_client import Client
import os
import time

token = os.getenv('notion_api_token') or os.getenv('NOTION_TOKEN')
NOTION_DB_ID = os.getenv('NOTION_DATABASE_ID', '41a777b9175f8059ac29dbc1ffddd5aa')

if not token:
    raise ValueError('Missing notion_api_token')

notion = Client(auth=token, notion_version='2025-09-03')

# Query the database
db = notion.request(method='get', path='databases/' + NOTION_DB_ID)
pages = db.get('results', [])
print(f'Pages immediately after: {len(pages)}')

# Wait a moment and query again
time.sleep(2)
db2 = notion.request(method='get', path='databases/' + NOTION_DB_ID)
pages2 = db2.get('results', [])
print(f'Pages after 2s delay: {len(pages2)}')

for i, page in enumerate(pages2):
    props = page.get('properties', {})
    title = props.get('Job Title', {}).get('title', [{}])[0].get('text', {}).get('content', 'N/A')
    sd = props.get('Search Date', {}).get('date', {}).get('start', 'N/A')
    print(f'  Page {i+1}: {title} - Search Date: {sd}')