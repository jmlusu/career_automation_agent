# Location-first job discovery report

Generated: 2026-12-01 15:54 UTC

## Search units

| Unit | Location | Workplace | Malawi eligibility filter |
|---|---|---|---|
| Lilongwe, Malawi | Lilongwe, Malawi | onsite | yes |
| Blantyre, Malawi | Blantyre, Malawi | onsite | yes |
| Remote | Remote | remote | yes |
| Hybrid + Malawi | Malawi | hybrid | yes |
| Remote, any location | Remote | remote | no |

## Boards

| Board | Status | Details |
|---|---|---|
| LinkedIn Jobs | partial | 0 listings, 0 new, 0 details, 0 pending detail; ['[\'["[\\\'restriction signal captcha: board stopped\\\'"\''] |
| ReliefWeb Jobs | ok | 20 listings, 0 new, 0 details, 0 pending detail |
| UN Careers | ok | 20 API listings, 0 new, 1 descriptions, 0 pending detail |
| Job Search Malawi | ok | 20 listings, 0 new, 1 details, 0 pending detail |
| Careers Malawi | ok | 73 listings, 0 new, 4 details, 0 pending detail |
| Aganyu | ok | 30 API listings, 0 new, 6 descriptions |
| CareerAd Malawi | ok | 30 listings, 4 new, 5 details, 0 pending detail |
| Mthandizi | ok | 12 listings, 0 new, 3 details, 0 pending detail |
| Malawi Jobs | ok | 10 listings, 0 new, 0 details, 0 pending detail |
| Malawi24 Marketplace | ok | 72 listings, 0 new, 15 details, 0 pending detail |
| Mimus Jobs Malawi | partial | handoff-timeout; ['[\'["[\\\'restriction signal http 403: board stopped\\\'"\''] |
| CareerNova | ok | 20 cards, 0 new, 7 details, 0 pending detail |
| UN & NGO Jobs | ok | 7 listings, 0 new, 0 details, 0 pending detail |
| NGO Jobs in Africa | partial | 0 listings, 0 new, 0 details, 0 pending detail; ['[\'["[\\\'restriction signal password field: board stopped\\\'"\''] |
| Impactpool Jobs | ok | 20 listings, 11 new, 12 details, 3 pending detail |
| UNjobs.org | partial | 0 listings, 0 new, 0 details, 0 pending detail; ['[\'["[\\\'restriction signal http 403: board stopped\\\'"\''] |
| Job Centre Malawi | ok | 0 listings, 0 new, 0 details, 0 pending detail |
| Malawi Living Hub | ok | 0 listings, 0 new, 0 details, 0 pending detail |
| Indeed | partial | handoff-timeout; ['[\'["[\\\'restriction signal http 403: board stopped\\\'"\''] |
| Glassdoor | partial | handoff-timeout; ['[\'["[\\\'restriction signal http 403: board stopped\\\'"\''] |
| Google Jobs | partial | handoff-timeout; ['[\'["[\\\'restriction signal captcha: board stopped\\\'"\''] |

## Results

- Listings discovered: 334
- Duplicate sightings: 232
- Unique vacancies in jobs.csv: 475
- Bands: poor 411; fair 64; review 0; strong 0
- Generation briefs written: 0 (strong roles only)
- Drafts generated automatically: 0

## Scoring model

- `match_score` is a deterministic requirement-gated reality score based on exact resume facts.
- Mandatory gaps cap the score at 69; an unmet degree field or core domain years caps at 49; two or more mandatory gaps cap at 39.
- `keyword_coverage` is report-only overlap and never adds fit points or affects bands or briefs.
- No LLM provider is used in the engine; scores are reproducible from the stored descriptions and master resume.

## Top matches

- No strong matches yet.

## Limitations

- Scores are deterministic requirement-gated reality scores, not official ATS scores.
- No keyword search or rotation is used. Locations come from each board's filter or from real vacancy text; zero results are reported as zero.
- robots.txt is ignored by explicit user instruction; the user accepts accountability for access decisions.
- CAPTCHA, login, and access checks are completed manually in Browse; the engine never automates solving and uses no proxies or identity rotation.
- The persistent profile at JobSearch/.browser-profile is gitignored. No credentials, cookies, or form values are logged.
- No resume or cover-letter draft is generated during discovery. Briefs are written only for strong roles and drafts are produced on request.
- No applications, emails or recruiter contact are sent.
