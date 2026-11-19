from notion_client import Client
import os

NOTION_TOKEN = os.getenv("notion_api_token") or os.getenv("NOTION_TOKEN")
NOTION_DB_ID = os.getenv("NOTION_DATABASE_ID", "41a777b9175f8059ac29dbc1ffddd5aa")

notion = Client(auth=NOTION_TOKEN, notion_version="2025-09-03")

# Get the database
db = notion.request(method="get", path=f"databases/{NOTION_DB_ID}")
print("Database properties:")
for prop_name, prop_def in db.get("properties", {}).items():
    print(f"  {prop_name}: {prop_def}")