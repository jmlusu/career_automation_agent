#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()
from notion_client import Client
import os

token = os.getenv('notion_api_token') or os.getenv('NOTION_TOKEN')
NOTION_DB_ID = os.getenv('NOTION_DATABASE_ID', '41a777b9175f8059ac29dbc1ffddd5aa')

if not token:
    raise ValueError("Missing notion_api_token in .env")

notion = Client(auth=token, notion_version="2025-09-03")

# Get database details including title
db = notion.request(method="get", path="databases/" + NOTION_DB_ID)
print("Database response keys:", list(db.keys()))
if "title" in db:
    print("Database title:", db.get("title"))
else:
    print("No top-level title found")
    # Try to extract from the first property if it's a title
    props = db.get("properties", {})
    print("Properties:", list(props.keys())[:10])