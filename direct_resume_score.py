from fit_engine import calculate_resume_fit

# Test with some representative job titles that would match the resume
# These are roles that align with the user's expertise areas

jobs_to_test = [
    # AI/Automation roles
    "AI Strategy Director",
    "Head of AI and Automation", 
    "Chief AI Officer",
    # Data Architecture roles
    "Enterprise Data Architect",
    "Director of Data Management",
    "Chief Data Officer",
    # MERL/Monitoring roles
    "Monitoring Evaluation Learning Director",
    "MEL Manager",
    "Global MEL Lead",
    # Global Health roles
    "Global Health Program Director",
    "Digital Health Strategy Lead",
    "Chief Medical Officer",
    # Executive Advisory roles
    "Executive Vice President",
    "Senior Advisor",
    "Transformation Lead",
    # Programme Management roles
    "Director of Programmes",
    "Chief of Party",
    "Senior Technical Director",
]

# Master resume path
resume_path = "Master_Resume/Jacob Mlusu Master Resume 2026.md"

print("=" * 70)
print("DIRECT RESUME-BASED ATS SCORING")
print("=" * 70)
print(f"Master Resume: {resume_path}")
print(f"Keywords extracted: {len(__import__('fit_engine')._extract_resume_keywords(resume_path))} terms")
print()

all_scores = []
for job_title in jobs_to_test:
    score = calculate_resume_fit(
        job_title,
        "",  # no location filter for now
        "malawi",  # keyword_source still needed for format
        "natural",  # natural format
        resume_path=resume_path
    )
    all_scores.append((job_title, score))
    print(f"  {score}% - {job_title}")

print()
print("=" * 70)
print("SCORE SUMMARY")
print("=" * 70)
scores = [s for _, s in all_scores]
print(f"  Highest score: {max(scores)}%")
print(f"  Lowest score: {min(scores)}%")
print(f"  Average score: {sum(scores)/len(scores):.1f}%")
print(f"  Scores >= 50%: {sum(1 for s in scores if s >= 50)} ({sum(1 for s in scores if s >= 50)/len(scores)*100:.1f}%)")
print(f"  Scores >= 25%: {sum(1 for s in scores if s >= 25)} ({sum(1 for s in scores if s >= 25)/len(scores)*100:.1f}%)")
print(f"  Scores < 25%: {sum(1 for s in scores if s < 25)} ({sum(1 for s in scores if s < 25)/len(scores)*100:.1f}%)")