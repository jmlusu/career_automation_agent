# Browse Handoff Job Boards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Re-enable five disabled boards and add Google Jobs using manual Browse handoffs for CAPTCHA, bot checks, login walls, and access controls, with a reusable dedicated Chrome profile.

**Architecture:** `job_search.py` keeps its existing adapters and gains a persistent Chrome profile plus a small handoff broker in `browse_handoff.py`. When a board is challenged, its request is queued, other boards continue, the agent resolves it through OpenCode Browse, and the engine retries with configured backoff only. No automated challenge solving, proxies, or identity rotation.

**Tech Stack:** Python 3, Playwright `sync_api`, file-backed JSONL queue, OpenCode Browse MCP (`handoff`), git.

**Spec:** `docs/superpowers/specs/2026-11-30-browse-handoff-job-boards-design.md`

## Global Constraints

- `robots_txt`: `ignored_by_user_instruction`.
- User accepts accountability for access decisions.
- `challenge_handling`: `manual_browse_handoff`.
- `automated_solving`: `false`.
- `proxy_or_identity_rotation`: `false`.
- `profile_dir`: `JobSearch/.browser-profile`.
- Handoff timeout equals the board's `budget.time_budget_seconds`.
- Config must end with **21 boards / 21 enabled**.
- Only one new source file (`JobSearch/browse_handoff.py`), one ignored profile directory, and one `.gitignore` entry.
- No credentials, cookies, tokens, or form values may be read or written by the engine.
- No applications, emails, or recruiter contact.

## Review Focus

| Input / condition | Expected behavior | Owning task / test |
|---|---|---|
| Browse handoff outcome is `cancelled` or `closed` | No retry; board marked `partial` with the outcome | Task 1 inline test; Task 3 deferred-outcome branch |
| Handoff is never completed before deadline | Board marked `handoff-timeout`, not silently dropped | Task 1 `wait_for_outcome` timeout test; Task 3 timeout branch |
| Login wall appears with a password field | Handoff request created, no credential capture | Task 3 `login_wall` assertion |
| Manual solve succeeds but board is blocked again | Backoff once, then `partial`; no proxy or identity rotation | Task 3 retry branch |
| Profile holds private browser state | `.browser-profile` is gitignored and report contains no secrets | Task 1 gitignore assertion; Task 5 verification |

---

### Task 1: Add the handoff broker and ignore the profile

**Files:**
- Create: `JobSearch/browse_handoff.py`
- Modify: `.gitignore`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `HANDOFF_QUEUE: Path`
  - `request_handoff(board, unit, url, challenge_type, evidence, deadline, queue_path=HANDOFF_QUEUE) -> dict`
  - `read_pending(queue_path=HANDOFF_QUEUE) -> list[dict]`
  - `write_outcome(request_id, outcome, queue_path=HANDOFF_QUEUE) -> dict`
  - `wait_for_outcome(request_id, deadline, queue_path=HANDOFF_QUEUE, poll=0.25) -> str`
  - `OUTCOMES = {"continued", "timeout", "closed", "cancelled"}`

- [ ] **Step 1: Write the failing inline test**

Run:

```bash
python -c "import sys,tempfile,pathlib; sys.path.insert(0, r'C:\Users\jmlus\OneDrive\Documents\Career\JobSearch'); import browse_handoff as h; q=pathlib.Path(tempfile.mkdtemp())/'h.jsonl'; r=h.request_handoff('Indeed','remote','https://example.com/captcha','captcha','Verify you are human',0,q); assert r['kind']=='request'; assert h.read_pending(q)[0]['id']==r['id']; h.write_outcome(r['id'],'continued',q); assert h.read_pending(q)==[]; assert h.wait_for_outcome(r['id'],0.01,q)=='continued'; print('handoff helper ok')"
```

Expected: FAIL with `ModuleNotFoundError: No module named 'browse_handoff'`.

- [ ] **Step 2: Create `JobSearch/browse_handoff.py`**

```python
"""File-backed handoff queue for manual Browse challenge resolution.

The engine records only request metadata and outcomes. It never reads or
writes credentials, cookies, tokens, or form values.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

PROFILE_DIR = Path(__file__).with_name(".browser-profile")
HANDOFF_QUEUE = PROFILE_DIR / "handoffs.jsonl"
OUTCOMES = {"continued", "timeout", "closed", "cancelled"}


def _append(record: dict, queue_path: Path) -> dict:
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    with queue_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def _records(queue_path: Path) -> list[dict]:
    if not queue_path.exists():
        return []
    out = []
    for line in queue_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def request_handoff(board, unit, url, challenge_type, evidence, deadline,
                    queue_path=HANDOFF_QUEUE):
    """Append a request and return the persisted record."""
    return _append({
        "kind": "request",
        "id": uuid.uuid4().hex,
        "board": str(board),
        "unit": str(unit),
        "url": str(url),
        "challenge_type": str(challenge_type),
        "evidence": str(evidence)[:240],
        "created_at": time.time(),
        "deadline": float(deadline),
    }, Path(queue_path))


def read_pending(queue_path=HANDOFF_QUEUE):
    """Return requests with no outcome record yet."""
    records = _records(Path(queue_path))
    answered = {r["id"] for r in records if r.get("kind") == "outcome"}
    return [r for r in records
            if r.get("kind") == "request" and r.get("id") not in answered]


def write_outcome(request_id, outcome, queue_path=HANDOFF_QUEUE):
    """Append an outcome for a previously written request."""
    if outcome not in OUTCOMES:
        raise ValueError(f"unknown handoff outcome: {outcome}")
    return _append({
        "kind": "outcome",
        "id": str(request_id),
        "outcome": outcome,
        "recorded_at": time.time(),
    }, Path(queue_path))


def wait_for_outcome(request_id, deadline, queue_path=HANDOFF_QUEUE, poll=0.25):
    """Wait until an outcome is recorded or the deadline passes."""
    queue_path = Path(queue_path)
    while True:
        for rec in _records(queue_path):
            if rec.get("kind") == "outcome" and rec.get("id") == str(request_id):
                return rec["outcome"]
        if time.time() >= float(deadline):
            return "timeout"
        time.sleep(max(0.01, float(poll)))
```

- [ ] **Step 3: Add the ignore entry**

Add to `.gitignore` under the secrets section:

```gitignore
# --- Job search browser profile: contains private browser state ---
JobSearch/.browser-profile/
```

- [ ] **Step 4: Run the passing inline test**

Run the Step 1 command again.

Expected: `handoff helper ok`.

- [ ] **Step 5: Verify the profile is ignored**

```bash
git check-ignore JobSearch/.browser-profile
```

Expected: prints `JobSearch/.browser-profile`.

- [ ] **Step 6: Commit**

```bash
git add JobSearch/browse_handoff.py .gitignore
git commit -m "feat(jobsearch): add manual handoff queue and ignore browser profile"
```

---

### Task 2: Update config policy and board scope

**Files:**
- Modify: `JobSearch/job_search.md`

**Interfaces:**
- Consumes: `browse_handoff.OUTCOMES` is unrelated; this task only changes config data.
- Produces: config with `access_policy`, six newly active boards, and 21/21 enabled counts.

- [ ] **Step 1: Write the failing inline config assertion**

```bash
python -c "import json,re,pathlib; p=pathlib.Path(r'C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\job_search.md'); t=p.read_text(encoding='utf-8'); c=json.loads(re.search(r'```json\n(.*?)\n```',t,re.S).group(1)); assert c['access_policy']['robots_txt']=='ignored_by_user_instruction'; assert len(c['boards'])==21; assert sum(1 for b in c['boards'] if b.get('enabled'))==21; print('config ok')"
```

Expected: FAIL with `KeyError: 'access_policy'`.

- [ ] **Step 2: Apply the config rewrite**

Run this Python script:

```python
from pathlib import Path
import json, re

p = Path(r"C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\job_search.md")
t = p.read_text(encoding="utf-8")
m = re.search(r"(```json\n)(.*?)(\n```)", t, re.S)
cfg = json.loads(m.group(2))

cfg["access_policy"] = {
    "robots_txt": "ignored_by_user_instruction",
    "accountability": "User accepts responsibility for access decisions.",
    "challenge_handling": "manual_browse_handoff",
    "automated_solving": False,
    "proxy_or_identity_rotation": False,
    "profile_dir": "JobSearch/.browser-profile",
}

budget = {
    "max_searches": 5,
    "max_pages_per_search": 1,
    "max_listings": 20,
    "max_details": 10,
    "delay_seconds": 1.5,
    "timeout_seconds": 35,
    "retries": 1,
    "backoff_seconds": 5,
    "priority": 4,
    "time_budget_seconds": 300,
    "query_mode": "unit",
    "restriction_signals": [
        "captcha", "verification", "access denied", "http 403", "http 429"
    ],
}

handoff_note = (
    "robots.txt is ignored by explicit user instruction; the user accepts accountability. "
    "CAPTCHA, login, and access checks are completed manually in Browse; the engine "
    "never automates solving and uses no proxies or identity rotation."
)

by_name = {b["name"]: b for b in cfg["boards"]}
for name in ("Mimus Jobs Malawi", "Job Centre Malawi", "Malawi Living Hub",
             "Indeed", "Glassdoor"):
    b = by_name[name]
    b["enabled"] = True
    b["access"] = ("login_required" if name in ("Job Centre Malawi", "Glassdoor")
                   else "challenge_prone")
    b["handoff_enabled"] = True
    b["method"] = "live public/login board; challenge or login handoff via Browse"
    b["limitations"] = handoff_note
    b["budget"] = dict(budget)

google = {
    "name": "Google Jobs",
    "enabled": True,
    "url": "https://www.google.com/search?ibp=htl;jobs",
    "method": "public Google Jobs module; unit text supplied as q; live result cards only",
    "limitations": handoff_note + " Markup is volatile; unreadable cards yield honest zero or partial results.",
    "access": "challenge_prone",
    "handoff_enabled": True,
    "catalogue": True,
    "units": ["lilongwe", "blantyre", "remote", "hybrid_malawi", "remote_any"],
    "budget": dict(budget),
}
if "Google Jobs" not in by_name:
    cfg["boards"].append(google)

new_text = t[:m.start(2)] + json.dumps(cfg, indent=2, ensure_ascii=False) + t[m.end(2):]
p.write_text(new_text, encoding="utf-8")
print(f"wrote {len(cfg['boards'])} boards; "
      f"{sum(1 for b in cfg['boards'] if b.get('enabled'))} enabled")
```

Expected: `wrote 21 boards; 21 enabled`.

- [ ] **Step 3: Update the operating rules text**

Replace the two bullets in `## Browser execution` that say no login and never solve checks with:

```markdown
- Enabled boards may be public or login-required. Login is completed manually in Browse during a handoff; the engine never signs in autonomously.
- CAPTCHA, bot checks, and access controls are completed manually by the user in Browse. The engine never solves them automatically and never uses proxies or identity rotation.
- robots.txt is not consulted. This is an explicit user instruction; the user accepts accountability for access decisions.
```

Replace the `## Operational notes` bullet that says “Only four files” with:

```markdown
- Keep the engine small: config/instructions, `job_search.py`, `jobs.csv`, `latest_report.md`, one handoff helper, and the ignored browser profile. Avoid unnecessary extra files.
```

- [ ] **Step 4: Run the passing inline config assertion**

Run the Step 1 command again.

Expected: `config ok`.

- [ ] **Step 5: Commit**

```bash
git add JobSearch/job_search.md
git commit -m "feat(jobsearch): re-enable challenged boards and add Google Jobs config"
```

---

### Task 3: Wire persistent context and handoff into the engine

**Files:**
- Modify: `JobSearch/job_search.py`

**Interfaces:**
- Consumes:
  - `browse_handoff.request_handoff`, `read_pending`, `write_outcome`, `wait_for_outcome`, `HANDOFF_QUEUE`
  - config `access_policy` and per-board `handoff_enabled`
- Produces:
  - `login_wall(page) -> str`
  - `challenge_from_run(name, meta, stats, page) -> str`
  - `meta["handoff"]: dict`
  - deferred-board retry path in `main()`

- [ ] **Step 1: Write the failing inline test**

```bash
python -c "import sys; sys.path.insert(0, r'C:\Users\jmlus\OneDrive\Documents\Career\JobSearch'); import job_search as j; assert hasattr(j,'login_wall'); assert hasattr(j,'challenge_from_run'); print('engine handoff seam ok')"
```

Expected: FAIL with `AssertionError`.

- [ ] **Step 2: Add imports and constants**

Near the existing imports after `from pathlib import Path`, add:

```python
import browse_handoff as bh
```

After `REPORT_FILE = ROOT / "latest_report.md"`, add:

```python
PROFILE_DIR = ROOT / ".browser-profile"
HANDOFF_QUEUE = PROFILE_DIR / "handoffs.jsonl"
```

- [ ] **Step 3: Add detection helpers after `response_restriction()`**

```python
def login_wall(page):
    """Return a reason when a page is a login wall, without reading credentials."""
    try:
        url = (page.url or "").lower()
        body = (page.content() or "")[:20000].lower()
        has_password = page.locator('input[type="password"]').count() > 0
    except Exception:
        return ""
    if any(s in url for s in ("/login", "/signin", "/sign-in", "/auth")):
        return "login wall"
    if has_password:
        return "password field"
    if "sign in to" in body and "job" not in body:
        return "sign-in required"
    return ""


def challenge_from_run(name, meta, stats, page):
    """Return the first challenge reason recorded by an adapter, or a login wall."""
    for err in meta["errors"].get(name, []):
        low = err.lower()
        if "restriction signal" in low or "captcha" in low or "verification" in low:
            return err[:180]
    if stats.get("restriction_stops"):
        return "restriction stop"
    return login_wall(page)
```

- [ ] **Step 4: Use a persistent Chrome context**

Replace the `with sync_playwright() as pw:` browser setup block in `main()` with:

```python
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        try:
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR), channel="chrome", headless=False,
                user_agent=UA, locale="en-US")
        except Exception:
            log("Chrome persistent context unavailable; falling back to bundled Chromium")
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR), headless=False,
                user_agent=UA, locale="en-US")
```

Replace `browser.close()` at the end with `ctx.close()`.

- [ ] **Step 5: Initialise handoff metadata and deferred list**

In `meta = {...}` add `"handoff": {}`.

Immediately before the `with sync_playwright()` block add:

```python
    deferred = []
```

- [ ] **Step 6: Defer challenged handoff-enabled boards**

Inside the board loop, after the adapter `try/except` block and before `meta["discovered"] = ...`, insert:

```python
            if budget.get("handoff_enabled"):
                challenge = challenge_from_run(name, meta, stats, page)
                if challenge:
                    evidence = (meta["errors"].get(name) or [challenge])[0]
                    deadline_s = time.time() + float(
                        budget.get("time_budget_seconds") or 300)
                    req = bh.request_handoff(
                        name, q.get("id", ""), page.url, challenge, evidence,
                        deadline_s, HANDOFF_QUEUE)
                    meta["handoff"][name] = {"id": req["id"], "challenge": challenge}
                    meta["boards"][name] = "handoff_pending"
                    deferred.append((b, req, scheduled))
                    save_outputs(records, cfg, meta)
                    page.close()
                    break
```

- [ ] **Step 7: Retry deferred boards after the main loop**

Before `ctx.close()`, insert:

```python
        for b, req, scheduled in deferred:
            name = b["name"]
            outcome = bh.wait_for_outcome(req["id"], req["deadline"], HANDOFF_QUEUE)
            if outcome != "continued":
                meta["boards"][name] = f"handoff-{outcome}"
                meta["errors"].setdefault(name, []).append(f"handoff {outcome}")
                save_outputs(records, cfg, meta)
                continue
            page = ctx.new_page()
            budget = board_budget(cfg, name)
            stats = new_board_stats(budget, len(units[name]), len(scheduled))
            cap = float(budget.get("time_budget_seconds") or 0)
            board_deadline = (min(deadline, time.monotonic() + cap)
                              if cap > 0 else deadline)
            discovered_before = meta["discovered"]
            try:
                for q in scheduled:
                    CURRENT_UNIT.update(q)
                    CURRENT_UNIT["catalogue"] = bool(b.get("catalogue"))
                    adapters[name](ctx, page, cfg, [q], records, by_id, by_url,
                                   meta, budget, stats, board_deadline)
                meta["boards"][name] = "handoff-ok"
            except Exception as e:
                msg = f"{type(e).__name__}: {str(e)[:180]}"
                meta["errors"].setdefault(name, []).append(msg)
                meta["boards"][name] = "partial after handoff"
            meta["discovered"] = discovered_before + stats["listings"]
            save_outputs(records, cfg, meta)
            page.close()
```

- [ ] **Step 8: Run compile and assertion checks**

```bash
python -m py_compile "C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\job_search.py" "C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\browse_handoff.py"
python -c "import sys; sys.path.insert(0, r'C:\Users\jmlus\OneDrive\Documents\Career\JobSearch'); import job_search as j; assert hasattr(j,'login_wall'); assert hasattr(j,'challenge_from_run'); print('engine handoff seam ok')"
```

Expected: compile succeeds; `engine handoff seam ok`.

- [ ] **Step 9: Commit**

```bash
git add JobSearch/job_search.py
git commit -m "feat(jobsearch): add persistent profile and Browse handoff seam"
```

---

### Task 4: Add the Google Jobs adapter

**Files:**
- Modify: `JobSearch/job_search.py`

**Interfaces:**
- Consumes: `search_html_catalogue`, `catalogue_listing_rec`, `budget_left`, `note_skip`, `urllib.parse.quote`.
- Produces: `search_google(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats, deadline=None)`.

- [ ] **Step 1: Write the failing inline test**

```bash
python -c "import sys; sys.path.insert(0, r'C:\Users\jmlus\OneDrive\Documents\Career\JobSearch'); import job_search as j; assert callable(j.search_google); print('google adapter ok')"
```

Expected: FAIL with `AttributeError: module 'job_search' has no attribute 'search_google'`.

- [ ] **Step 2: Add the adapter before the `adapters` map in `main()`**

```python
def search_google(ctx, page, cfg, queries, records, by_id, by_url, meta, budget,
                  stats, deadline=None):
    """Read live Google Jobs cards only; challenges are handled centrally."""
    spec = {
        "board": "Google Jobs",
        "prefix": "gjl",
        "location": "(Google Jobs module)",
        "url": lambda q: ("https://www.google.com/search?ibp=htl;jobs&q="
                          + urllib.parse.quote(q.get("label", "") + " jobs")),
        "card_selector": 'div[role="listitem"]',
        "card_js": """els => els.map(a => {
          const text = (a.innerText || '').trim();
          const link = a.querySelector('a[href]');
          const lines = text.split('\\n').map(s => s.trim()).filter(Boolean);
          return {
            id: '',
            href: link ? link.href : '',
            title: lines[0] || '',
            company: lines[1] || '',
            location: lines[2] || '',
            posted: '',
            closing: '',
            type: ''
          };
        }).filter(c => c.href && c.title)""",
        "detail_js": """() => {
          const text = (document.body.innerText || '').trim();
          const m = text.match(/(?:Requirements|Qualifications)([\\s\\S]{0,3000})/i);
          return {
            desc: text.slice(0, 12000),
            title: (document.title || '').split(' - ')[0],
            company: '',
            location: '',
            posted: '',
            closing: '',
            type: '',
            requirements: m ? m[1] : ''
          };
        }""",
    }
    search_html_catalogue(ctx, page, cfg, queries, records, by_id, by_url, meta,
                          budget, stats, spec, deadline)
```

- [ ] **Step 3: Register it in the adapters map**

Add to the `adapters = {...}` literal:

```python
    "Google Jobs": search_google,
```

- [ ] **Step 4: Run the passing inline test**

Run the Step 1 command again.

Expected: `google adapter ok`.

- [ ] **Step 5: Commit**

```bash
git add JobSearch/job_search.py
git commit -m "feat(jobsearch): add Google Jobs catalogue adapter"
```

---

### Task 5: Update reporting and verify end to end

**Files:**
- Modify: `JobSearch/job_search.py`

**Interfaces:**
- Consumes: `meta["handoff"]`, `meta["boards"]`, config `access_policy`.
- Produces: updated `## Limitations` section and verified run artefacts.

- [ ] **Step 1: Write the failing inline assertion**

```bash
python -c "import pathlib; p=pathlib.Path(r'C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\job_search.py'); t=p.read_text(encoding='utf-8'); assert 'robots.txt is ignored by explicit user instruction' in t; assert 'handoff' in t.lower(); print('report text ok')"
```

Expected: FAIL with `AssertionError`.

- [ ] **Step 2: Replace the limitations block in `write_report()`**

Find this existing block:

```python
    lines += ["", "## Limitations", "",
              "- Scores are transparent evidence-based heuristics, not official ATS scores.",
              "- No keyword search or rotation is used. Locations come from each board's filter "
              "or from real vacancy text; zero results are reported as zero.",
              "- No resume or cover-letter draft is generated during discovery. Briefs are "
              "written only for strong roles and drafts are produced on request.",
              "- No applications, emails or recruiter contact are sent.", ""]
```

Replace with:

```python
    lines += ["", "## Limitations", "",
              "- Scores are transparent evidence-based heuristics, not official ATS scores.",
              "- No keyword search or rotation is used. Locations come from each board's filter "
              "or from real vacancy text; zero results are reported as zero.",
              "- robots.txt is ignored by explicit user instruction; the user accepts "
              "accountability for access decisions.",
              "- CAPTCHA, login, and access checks are completed manually in Browse; the "
              "engine never automates solving and uses no proxies or identity rotation.",
              "- The persistent profile at JobSearch/.browser-profile is gitignored. No "
              "credentials, cookies, or form values are logged.",
              "- No resume or cover-letter draft is generated during discovery. Briefs are "
              "written only for strong roles and drafts are produced on request.",
              "- No applications, emails or recruiter contact are sent.", ""]
```

- [ ] **Step 3: Run static and config verification**

```bash
python -m py_compile "C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\job_search.py" "C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\browse_handoff.py"
python -c "import json,re,pathlib; p=pathlib.Path(r'C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\job_search.md'); c=json.loads(re.search(r'```json\n(.*?)\n```',p.read_text(encoding='utf-8'),re.S).group(1)); assert len(c['boards'])==21; assert sum(1 for b in c['boards'] if b.get('enabled'))==21; assert all(b.get('units') for b in c['boards']); print('21 boards, 21 enabled')"
git check-ignore JobSearch/.browser-profile
```

Expected: compile succeeds; `21 boards, 21 enabled`; profile path printed.

- [ ] **Step 4: Run the passing report assertion**

Run the Step 1 command again.

Expected: `report text ok`.

- [ ] **Step 5: Live smoke with manual handoff**

1. Open the paired Chrome profile so the Browse extension connects. Confirm with `browse.status` that `connected` is `true`.
2. Run the engine:

```bash
python "C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\job_search.py"
```

3. When a handoff request is queued in `JobSearch/.browser-profile/handoffs.jsonl`, open the recorded URL in Browse and call `browse.handoff` with: “Solve the CAPTCHA / sign in / access check for `<board>` in this tab, then click Continue. Do not paste credentials into chat.”
4. After you click Continue, append the outcome using the helper:

```bash
python -c "import sys,json; sys.path.insert(0, r'C:\Users\jmlus\OneDrive\Documents\Career\JobSearch'); import browse_handoff as h; p=h.HANDOFF_QUEUE; req=h.read_pending(p)[0]; h.write_outcome(req['id'],'continued',p); print(req['id'])"
```

5. Confirm the run retries that board and `latest_report.md` shows `handoff-ok`, or `handoff-timeout` if you did not complete it in time.

- [ ] **Step 6: Full verification**

```bash
python "C:\Users\jmlus\OneDrive\Documents\Career\JobSearch\job_search.py"
```

Inspect `JobSearch/latest_report.md`:

- 21 board rows.
- No `disabled` rows.
- Challenged boards show `handoff-ok`, `handoff-timeout`, or an honest `partial`.
- Limitations section contains the four new policy lines.
- No credentials, cookies, or form values appear.

- [ ] **Step 7: Commit**

```bash
git add JobSearch/job_search.py JobSearch/latest_report.md
git commit -m "docs(jobsearch): verify manual handoff run and report"
```

Note: if `latest_report.md` is intentionally untracked in this branch, skip adding it and commit only the source change with:

```bash
git add JobSearch/job_search.py
git commit -m "docs(jobsearch): update handoff report policy"
```
