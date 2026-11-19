from fit_engine import update_notion_job

# Test upserting a job to Notion
result = update_notion_job(
    source_url="",
    company="Test Company",
    job_title="Test Job Title",
    location="Test Location",
    score=25,
    stage_name="Jobs scoring below 80"
)
print("Notion upsert result:")
print(result)