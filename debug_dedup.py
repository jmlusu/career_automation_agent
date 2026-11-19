#!/usr/bin/env python3
from pipeline.run_pipeline import dedup_key, JOB_SOURCES, discover_jobs

# Check dedup keys for each source job
print("Dedup keys for JOB_SOURCES:")
for src in JOB_SOURCES:
    dk = dedup_key(src)
    print(f'  {dk}')

print()

# Check discover_jobs output
jobs = discover_jobs()
print("Jobs from discover_jobs():")
for j in jobs:
    print(f'  {j["title"]} at {j["company"]} -> key: {j.get("_dedup_key", "MISSING")}')

print()
# Now simulate process_jobs
job_dedup_keys: set = set()
print("Simulating process_jobs dedup check:")
for j in jobs:
    dk = j.get("_dedup_key", "")
    in_set = dk in job_dedup_keys
    print(f'  {j["title"]} at {j["company"]}: key="{dk}" in set={in_set}')
    job_dedup_keys.add(dk)