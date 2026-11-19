#!/usr/bin/env python3
"""Check Notion database properties after setup."""

from dotenv import load_dotenv
load_dotenv()
from notion_client import Client
import os

token = os.getenv('notion_api_token') or os.getenv('NOTION_TOKEN')
NOTION_DB_ID = os.getenv('NOTION_DATABASE_ID', '41a777b9175f8059ac29dbc1ffddd5aa')

if not token:
    raise ValueError("Missing notion_api_token in .env")

notion = Client(auth=token, notion_version="2025-09-03")

# Get data source properties
db = notion.request(method="get", path="databases/" + NOTION_DB_ID)
ds = db.get("data_sources", [])
if not ds:
    print("No data sources found")
    exit(1)

ds_id = ds[0]["id"]
props = notion.request(method="get", path="data_sources/" + ds_id).get("properties", {})

print("All properties in data source:")
for p in sorted(props.keys()):
    prop_info = props[p]
    t = prop_info.get("type", "unknown")
    print(f"  {p}: type={t}")
    if t == "multi_select":
        options = prop_info.get("multi_select", {}).get("options", [])
        option_names = [o.get("name", "") for o in options]
        print(f"    options: {option_names}")
    elif t == "rich_text":
        print(f"    rich_text")
    elif t == "number":
        nf = prop_info.get("number", {}).get("format", "none")
        print(f"    number, format: {nf}")