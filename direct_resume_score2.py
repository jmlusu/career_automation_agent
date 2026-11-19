from fit_engine import calculate_resume_fit

# Test with job DESCRIPTIONS (longer text = more matches = higher scores)
# These are descriptions that include many of the user's critical terms

descriptions_to_test = [
    # Basic description
    "DHIS2 Monitoring & Evaluation Specialist - Malawi, Lilongwe",
    # Good description with multiple critical terms
    "PEPFAR Global Health Programme Manager - Lilongwe, DHIS2, iCHIS, MERL, Monitoring Evaluation Learning",
    # Strong description with many terms
    "Global Health Digital Health Strategist - PEPFAR, WHO, USAID, DHIS2, iCHIS, MERL, Lilongwe, AI Strategy, Agentic AI, Multi-Agent Systems, Data Governance, Enterprise Data Architecture",
    # Enterprise data architecture role
    "Enterprise Data Architecture & DHIS2 Integration Specialist - Malawi, Monitoring Evaluation Learning, Lilongwe",
    # AI strategy role
    "AI Strategy and Agentic AI Lead - Multi-Agent Systems, Generative AI, Data Governance, Technology Strategy",
]

resume_path = "Master_Resume/Jacob Mlusu Master Resume 2026.md"

print("=" * 70)
print("RESUME-BASED SCORING WITH JOB DESCRIPTIONS")
print("=" * 70)
print(f"Master Resume: {resume_path}")
print()

for desc in descriptions_to_test:
    score = calculate_resume_fit(
        desc,
        "",  # no location
        "malawi",
        "natural",
        resume_path=resume_path
    )
    print(f"  {score}% - {desc[:60]}...")

print()
print("=" * 70)
print("SUMMARY")
print("=" * 70)
scores = [calculate_resume_fit(d, "", "malawi", "natural", resume_path=resume_path) for d in descriptions_to_test]
print(f"  Highest: {max(scores)}%")
print(f"  Lowest: {min(scores)}%")
print(f"  Average: {sum(scores)/len(scores):.1f}%")