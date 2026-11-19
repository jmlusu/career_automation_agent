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

# Query the database for all pages
db = notion.request(method="get", path="databases/" + NOTION_DB_ID)
pages = db.get("results", [])
print(f"Pages in dashboard: {len(pages)}")
print()

for i, page in enumerate(pages):
    props = page.get("properties", {})
    # Extract key fields
    title_val = ""
    if props.get("Job Title") and props["Job Title"].get("title"):
        title_val = props["Job Title"]["title"][0]["text"]["content"]
    
    company = ""
    if props.get("Company") and props["Company"].get("rich_text"):
        company = props["Company"]["rich_text"][0]["text"]["content"]
    
    score = ""
    if props.get("Overall Score") and isinstance(props["Overall Score"].get("number"), (int, float)):
        score = str(props["Overall Score"]["number"])
    
    stage = ""
    if props.get("Pipeline Stage") and props["Pipeline Stage"].get("multi_select"):
        stage = props["Pipeline Stage"]["multi_select"][0]["name"]
    
    eligibility = ""
    if props.get("Eligibility Status") and props["Eligibility Status"].get("multi_select"):
        eligibility = props["Eligibility Status"]["multi_select"][0]["name"]
    
    print(f"Page {i+1}:")
    print(f"  Job Title: {title_val}")
    print(f"  Company: {company}")
    print(f"  Overall Score: {score}%")
    print(f"  Pipeline Stage: {stage}")
    print(f"  Eligibility Status: {eligibility}")
    print()

if len(pages) == 0:
    print("No pages found in dashboard.")