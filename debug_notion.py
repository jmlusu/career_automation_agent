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

# Test creating a page
print("Testing Notion page creation...")

# First, query the database to see current state
db = notion.request(method="get", path="databases/" + NOTION_DB_ID)
pages = db.get("results", [])
print(f"Pages before creation: {len(pages)}")

# Try creating a test page
test_properties = {
    "Source URL": {"url": "https://test.example.com/job"},
    "Company": {"rich_text": [{"text": {"content": "Test Company"}}]},
    "Job Title": {"title": [{"text": {"content": "Test Job"}}]},
    "Location": {"rich_text": [{"text": {"content": "Test Location"}}]},
    "Overall Score": {"number": 50},
    "Eligibility Status": {"multi_select": [{"name": "ELIGIBILITY_UNCLEAR"}]},
    "Industry Sector": {"multi_select": [{"name": "International Development and Humanitarian Services"}]},
    "Classification Confidence": {"number": 15},
    "Classification Evidence": {"rich_text": [{"text": {"content": "test"}}]},
    "Search Date": {"date": {"start": date.today().isoformat()}},
    "Pipeline Stage": {"multi_select": [{"name": "Jobs scoring below 80"}]},
}

try:
    result = notion.pages.create(
        parent={"database_id": NOTION_DB_ID},
        properties=test_properties
    )
    page_id = result.get("id")
    print(f"Created test page with ID: {page_id}")
    print(f"Full response: {result}")
    
    # Now query the database again
    db2 = notion.request(method="get", path="databases/" + NOTION_DB_ID)
    pages2 = db2.get("results", [])
    print(f"Pages after creation: {len(pages2)}")
    
    # Check if our test page is in the list
    for p in pages2:
        source_url = p.get("properties", {}).get("Source URL", {}).get("url", "")
        print(f"  Page: {source_url}")
except Exception as e:
    print(f"Error creating page: {e}")
    import traceback
    traceback.print_exc()