#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()
from notion_client import Client
import os
from datetime import date

token = os.getenv('notion_api_token') or os.getenv('NOTION_TOKEN')
NOTION_DB_ID = os.getenv('NOTION_DATABASE_ID', '41a777b9175f8059ac29dbc1ffddd5aa')

if not token:
    raise ValueError("Missing notion_api_token")

notion = Client(auth=token, notion_version="2025-09-03")

# Get database pages
db = notion.request(method="get", path="databases/" + NOTION_DB_ID)
pages = db.get("results", [])

today = date.today().isoformat()
print(f"Today's date: {today}")
print(f"Pages in database: {len(pages)}")
print()

for i, page in enumerate(pages):
    props = page.get("properties", {})
    search_date_prop = props.get("Search Date", {})
    if search_date_prop:
        sd = search_date_prop.get("date", {})
        sd_content = sd.get("start", "")
        print(f"Page {i+1}: Search Date = '{sd_content}'")
    else:
        print(f"Page {i+1}: Search Date - (not set)")
    
    # Also print job title
    title_prop = props.get("Job Title", {})
    if title_prop and title_prop.get("title"):
        title = title_prop["title"][0]["text"]["content"]
    else:
        title = "(no title)"
    print(f"  Job: {title}")
    print()

if len(pages) == 0:
    print("No pages found in dashboard.")