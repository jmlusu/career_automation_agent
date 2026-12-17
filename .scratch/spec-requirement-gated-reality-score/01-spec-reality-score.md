# Spec: Requirement-Gated Reality Score and Durable Regression Checks

## Status: ready-for-agent

## Problem Statement
After the scoring engine was replaced from overlap-based match scores to deterministic requirement-gated reality scores, the new rules are verified only by throwaway checks outside the project. There is no permanent regression protection, no live 90+ brief has been human-reviewed since the change, and the regenerated results are not yet committed to version control.

## Solution
Add durable automated checks for the requirement-gated score thresholds, keep brief generation gated on 90+ reality score with all mandatory requirements met, and record the regenerated outputs in version control once a live strong role is reviewed.

## User Stories

1. As the job-search owner, I want permanent checks for the cap thresholds, so that a future edit cannot silently over-score a role with gaps.
2. As the job-search owner, I want band boundaries checked at 39, 49, 69, 70 and 90, so that reporting bands stay consistent.
3. As the job-search owner, I want a synthetic fully-evidenced role to reach 90+, so that strong matches remain achievable.
4. As the job-search owner, I want the retired CARE sample held at its cap, so that its old scores cannot be quoted as fit.
5. As the job-search owner, I want every mandatory gap to show real evidence text, so that "none identified" is never reported when facts are missing.
6. As the job-search owner, I want keyword coverage checked as report-only, so that it never inflates a score or triggers a brief.
7. As the job-search owner, I want brief generation checked in isolation, so that only strong, fully-evidenced roles get a brief.
8. As the job-search owner, I want no drafts created during discovery, so that nothing is drafted without a deliberate writing step.
9. As the job-search owner, I want the configuration rules parsed on load, so that scoring cannot silently run with empty rules.
10. As the job-search owner, I want the stored records to carry the new scoring fields, so that reports remain auditable.
11. As the job-search owner, I want the offline rescore to be reproducible, so that results do not depend on a live network run.
12. As the writer, I want a live 90+ brief to appear when such a role exists, so that I can produce a tailored resume and letter.
13. As the reviewer, I want to human-review that brief before drafting, so that weak evidence is caught early.
14. As the owner, I want the regenerated results committed, so that the recalibration is preserved in history.
15. As the owner, I want commit to happen only on explicit approval, so that no unrequested history changes occur.
16. As the owner, I want the resume template and styling left untouched, so that content rules stay intact.
17. As the owner, I want the tailored resume and letter content left untouched, so that only scoring records change.
18. As the owner, I want no LLM provider inside the engine, so that scores stay deterministic.
19. As the owner, I want no applications, emails or recruiter contact, so that nothing is sent accidentally.
20. As the owner, I want the documentation aligned with requirement-gated scoring, so that future agents follow the same rules.
21. As the owner, I want the optional AI narrative layer installed separately, so that writing help never changes the reality score.

## Implementation Decisions
- Add a single regression test module for the scoring engine; reuse existing scoring entry points rather than testing private helpers.
- Keep the configuration document as the single source of rule weights, caps, aliases and markers; no hardcoded scoring thresholds elsewhere.
- Preserve the status vocabulary of met, partial, unmet and unverified, and the exact cap reason strings.
- Keep brief gating as two conditions: strong band and all mandatory requirements met.
- Keep keyword overlap strictly as reporting metadata.
- Do not add a scoring provider, network call or draft generator.
- Do not edit the resume template or styling, and do not change tailored resume or letter content.
- Commit only after explicit user approval; treat unrelated working-tree deletions as user work.
- **Add optional AI enhancement layer** as a report-only post-scoring addition (see AI Enhancement Layer section below).

## Work item: AI Enhancement Layer (ready-for-agent, optional, report-only)

Status: enabled in `JobSearch/job_search.md` CONFIG; reversible by setting `ai_enhancement.enabled` back to `false`.

The deterministic reality score remains the authoritative, reproducible foundation. The AI enhancement layer is an opt-in, post-scoring addition that operates exclusively during the on-demand writing step (via `write_briefs`), never during discovery, rescore, or board runs.

When enabled (`ai_enhancement.enabled = true` in `job_search.md` CONFIG): adds an `## AI-Generated Narrative (report-only)` section to generation briefs for 90+ strong jobs with all mandatory requirements met. This section includes placeholders for AI-generated resume narrative, talking points, and cover-letter draft skeletons, all clearly labeled as AI-generated and not part of the reality score.

When disabled (`ai_enhancement.enabled = false`): the workflow is fully manual; no AI involvement, no narrative generation, and the reality score, bands and caps are unaffected.

Prompt templates are provided in the code (`JobSearch/job_search.py`) as JSON-embedded prompts that the user can pass to their LLM (e.g., through opencode). The prompts reference only exact resume facts and job requirements; keyword overlap is explicitly excluded.

User control: a global preference in `job_search.md` toggles the layer on/off for all roles. Per-role override is not currently supported but can be added.

Auditability: the reality score, band, cap, and cap reason strings remain unchanged and fully auditable. The AI narrative is a separate artifact that the user can inspect, edit, or discard without affecting the score.

Regression safety: all existing boundary checks (39/49/69/70/90 caps, CARE at 39, "none identified" prohibition) continue to apply to the deterministic score only. The AI layer has its own separate test concern and does not alter the core scoring regression suite.

This layer is installed and enabled in the shipped config. It stays a separate, reversible work item: setting `ai_enhancement.enabled` back to `false` restores the fully manual workflow without touching the scoring rules.

## Further Notes

- The CARE sample currently scores 39, poor, with eight mandatory gaps and report-only keyword coverage of 17/964 terms; its former 89 and 73 scores are retired.
- There are currently zero strong roles, so the live-brief story is blocked until one appears.
- Three of the five listed next steps already have session evidence; the spec's durable value is converting them into committed regression checks.
