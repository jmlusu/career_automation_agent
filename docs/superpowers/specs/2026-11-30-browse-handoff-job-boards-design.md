# Design: Browse handoff for challenged job boards

Date: 2026-11-30  
Status: approved design; implementation plan not yet written

## Goal

Re-enable job boards that were previously disabled because of bot checks, login walls, unavailable deployments, or robots.txt restrictions, and add Google Jobs back into scope. Challenges are completed manually by the user in OpenCode Browse; the engine never solves CAPTCHA, signs in autonomously, rotates identities, or uses proxies.

## Decisions

1. **Browse role:** escalation only. Normal discovery continues through the existing Playwright adapters.
2. **Pause behavior:** when a board is challenged, defer that board, keep running other boards, then retry the deferred board after the user completes the Browse handoff.
3. **Credentials:** use a dedicated persistent Chrome profile at `JobSearch/.browser-profile`. The engine never reads, writes, or logs passwords, cookies, or tokens.
4. **Profile location:** `JobSearch/.browser-profile/`, excluded from git. The Browse extension must be installed and paired in that profile.
5. **Handoff timeout:** wait up to the board's configured time budget. If the user does not continue in time, mark the board `partial` and record the challenge reason.
6. **Access boundary:** after a manual solve, the engine may retry that unit with the board's configured backoff. No proxies, user-agent rotation, automated CAPTCHA solving, or identity rotation.
7. **Scope:** re-enable Mimus Jobs Malawi, Job Centre Malawi, Malawi Living Hub, Indeed, Glassdoor, and add Google Jobs. No other directory-only boards are wired in this change.
8. **File footprint:** one new helper module, one ignored profile directory, and one `.gitignore` entry. Keep config, adapters, and report in existing files.
9. **robots.txt:** not consulted, by explicit user instruction. The user accepts accountability for access decisions. The report and config must state this plainly.

## Files

| File | Change |
|---|---|
| `JobSearch/job_search.md` | Replace the absolute four-file rule with “minimize new files.” Replace robots.txt and “never solve/challenge” rules with the manual handoff policy. Re-enable five boards, add Google Jobs, add per-board access/handoff metadata. |
| `JobSearch/job_search.py` | Use a persistent Playwright context backed by `JobSearch/.browser-profile`. Extend challenge detection, defer challenged boards, emit handoff requests, retry after handoff, and report new statuses. |
| `JobSearch/browse_handoff.py` | New helper defining `HandoffRequest`, a file-backed handoff queue inside the ignored profile directory, and wait/poll logic for `continued`, `timeout`, `closed`, and `cancelled` outcomes. No credential access. |
| `JobSearch/.browser-profile/` | Persistent Chrome profile. Added to `.gitignore`. |
| `.gitignore` | Add `JobSearch/.browser-profile/`. |

`resources/jobboards.csv` remains a 69-row research inventory and is not converted into adapters.

## Architecture and data flow

### Normal path

1. `main()` loads config and units.
2. A headed persistent Chrome context is opened with `user_data_dir=JobSearch/.browser-profile` and `channel="chrome"`.
3. Existing adapters run as today for all enabled boards.

### Challenge detection

Sources:

- Existing `restriction_signal(page, budget)` text/URL matching.
- Existing `response_restriction(resp, budget)` status matching.
- New login-wall detection: sign-in URL, password input, or explicit “sign in required” text with no job listings.

On detection:

1. Build a `HandoffRequest(board, unit, url, challenge_type, evidence, deadline)`.
2. Save outputs immediately so partial discoveries survive.
3. Mark the board `handoff_pending`.
4. Write the request to the handoff queue inside `JobSearch/.browser-profile/`.
5. Continue with the next board.

### Agent-side handoff

The helper writes JSON Lines to `JobSearch/.browser-profile/handoffs.jsonl`; each request has an `id`, `board`, `unit`, `url`, `challenge_type`, `evidence`, `created_at`, and `deadline`. The agent reads pending requests from that queue, opens the exact URL in Browse, and calls `browse.handoff` with a message such as:

> Solve the CAPTCHA / sign in / access check for `<board>` in this tab, then click Continue. Do not paste credentials into chat.

Only an outcome record is appended back to the queue with the same `id` and one of `continued`, `timeout`, `closed`, or `cancelled`. Form values, cookies, and tokens are never recorded.

### Retry behavior

1. On `continued`, re-read the page and retry the same unit once.
2. If still blocked, apply the board's configured backoff once.
3. If blocked again, mark the board `partial` with the challenge reason and continue.
4. On `timeout`, `closed`, or `cancelled`, mark the board `partial` without retry.

No automated solving, proxies, user-agent rotation, or identity rotation.

## Config contract

Add top-level policy fields:

```json
"access_policy": {
  "robots_txt": "ignored_by_user_instruction",
  "accountability": "User accepts responsibility for access decisions.",
  "challenge_handling": "manual_browse_handoff",
  "automated_solving": false,
  "proxy_or_identity_rotation": false,
  "profile_dir": "JobSearch/.browser-profile"
}
```

Per board, add:

- `access`: one of `public`, `login_required`, `challenge_prone`.
- `handoff_enabled`: boolean.
- Existing `budget.time_budget_seconds` remains the handoff deadline.

Board scope after implementation:

- 21 configured boards.
- 21 enabled boards.
- The six newly active boards are Mimus Jobs Malawi, Job Centre Malawi, Malawi Living Hub, Indeed, Glassdoor, Google Jobs.

Google Jobs:

- `catalogue: true`.
- Uses search-unit location text to build a live Google Jobs query.
- `access: challenge_prone`, `handoff_enabled: true`.
- Detail extraction comes only from live result text; nothing is fabricated.

## Report contract

Board status values include:

- `ok`
- `partial`
- `handoff-ok`
- `handoff-timeout`
- `login-required`

Report rows record challenge type and outcome only. Limitations section states:

- robots.txt is ignored by explicit user instruction;
- the user is accountable for access decisions;
- challenges are completed manually in Browse;
- no credentials are stored or logged by the engine;
- no applications, emails, or recruiter contact are sent.

## Security

- `JobSearch/.browser-profile/` is gitignored and must never be committed or shared.
- The engine does not read browser storage, cookie jars, password managers, or form values.
- Browse network capture redaction remains in force; the engine does not request credential-bearing bodies.
- Handoff queue entries contain URLs, board names, challenge types, evidence snippets, and outcomes only.

## Verification

1. `python -m py_compile JobSearch/job_search.py JobSearch/browse_handoff.py`.
2. Config load asserts 21 boards, 21 enabled, five units, and access/handoff fields present.
3. Helper tests simulate `continued`, `timeout`, `cancelled`, and `closed` outcomes.
4. Live smoke test on one challenged board, with the user completing the Browse handoff.
5. Full engine run; inspect `latest_report.md` for new statuses and update counts.
6. Confirm no credentials or cookies appear in logs or report.
7. `git check-ignore JobSearch/.browser-profile` confirms exclusion.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| Browse extension is offline | Setup step: install/pair extension in dedicated profile; live handoff test blocked until connected. |
| Google Jobs markup changes | Prefer stable text/URL patterns over brittle deep selectors; fall back to honest `partial`. |
| Handoff consumes board time budget | Deadline is explicit and recorded; board marked `partial` if not completed in time. |
| Persistent profile contains private state | Gitignored, documented as sensitive, never committed or read by the engine. |
