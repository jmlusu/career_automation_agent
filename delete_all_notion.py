#!/usr/bin/env python3
"""Delete all pages from the Notion database."""

from dotenv import load_dotenv
load_dotenv()
from notion_client import Client
import os

token = os.getenv('notion_api_token') or os.getenv('NOTION_TOKEN')
NOTION_DB_ID = os.getenv('NOTION_DATABASE_ID', '41a777b9175f8059ac29dbc1ffddd5aa')

if not token:
    raise ValueError("Missing notion_api_token in .env")

notion = Client(auth=token, notion_version="2025-09-03")

# First, query all pages in the database
print("Querying database for all pages...")
db = notion.request(method="get", path=f"databases/{NOTION_DB_ID}")
pages = db.get("results", [])

print(f"Found {len(pages)} pages in the database")

# Delete each page
for i, page in enumerate(pages):
    page_id = page["id"]
    # Delete the page
    notion.pages.delete(page_id=page_id)
    print(f"Deleted page {i+1}/{len(pages)}: {page_id[:8]}...")

print(f"\nAll {len(pages)} pages have been deleted from the database.")