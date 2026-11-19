#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()
from notion_client import Client
import os

token = os.getenv('notion_api_token') or os.getenv('NOTION_TOKEN')

if not token:
    raise ValueError('Missing notion_api_token')

notion = Client(auth=token, notion_version='2025-09-03')

# Try to get the page we created earlier
page_id = '41d777b9-175f-81f9-92b8-c2ed660772c2'
try:
    page = notion.pages.retrieve(page_id=page_id)
    print(f'Retrieved page: {page.get("id")}')
    props = page.get('properties', {})
    title = props.get('Job Title', {}).get('title', [{}])[0].get('text', {}).get('content', 'N/A')
    sd = props.get('Search Date', {}).get('date', {}).get('start', 'N/A')
    print(f'  Title: {title}')
    print(f'  Search Date: {sd}')
except Exception as e:
    print(f'Error retrieving page: {e}')