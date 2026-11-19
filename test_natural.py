from fit_engine import calculate_resume_fit

test_cases = [
    ("PEPFAR Global Health Program", "Lilongwe", "malawi", "natural", 25),
    ("Silicon Alliances Ecosystem Development Manager", "Lilongwe (Remote)", "malawi", "natural", 10),
    ("ISV Technical Alliance Manager", "Lilongwe (Remote)", "malawi", "natural", 5),
    ("Monitoring Evaluation Learning", "Lilongwe", "malawi", "natural", 20),
    ("Artificial Intelligence Strategy", "", "us", "natural", 15),
    ("Agentic AI", "", "us", "natural", 15),
    ("Multi-Agent Systems", "", "us", "natural", 15),
    ("Data Architecture", "", "us", "natural", 15),
    ("Enterprise Data Architecture", "", "us", "natural", 20),
    ("Monitoring Evaluation and Learning", "Lilongwe", "malawi", "natural", 20),
]

for title, loc, source, fmt, min_score in test_cases:
    score = calculate_resume_fit(title, loc, source, fmt)
    status = 'OK' if score >= min_score else 'low'
    print(f"{status}: '{title[:40]:40s}' | {score}% (min {min_score}%) | source={source} fmt={fmt}")