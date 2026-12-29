# Project learnings · mindgap

First distilled 2026-12-29 (`loop-distill`). Authoritative project layer:
global learnings sit above this file, per-loop STATE.md below it. Rows
carry `used:<n> last:<YYYY-MM-DD>`; usage — not recency — drives
prune/promote. Nothing here is ever a pass/fail gate on a loop.

## 1 Project state as-is
<!-- what this project is, what exists, where it stands. Regenerated each
     run from loop STATEs + git log. Keep it short. -->
mindgap: stdlib-Python SQLite knowledge graph + CLI + MCP server + Claude Code plugin (hooks, 12 skills). Released v0.3.4 on main 2026-12-22 (recall skips capture nodes; capture mod writes one node per session flush). Open: PR #31 `mindgap_sql` (read-only SQL tool, replaces `mindgap_stats`), awaiting review. Graph: 6544 nodes, of which 1616 per-reply `mod:capture` notes predating v0.3.4. No loop is open in this repo (org-roam-import escalated, migrate-db-obsidian deleted, 2026-12-29); recent work was direct sessions plus one idea court (§8).

## 2 Loop registry + health

| loop | sessions | criteria | status | last touched | flags |
|---|---|---|---|---|---|
| org-roam-import | 1 of 3 | 6/8 | escalated | 2026-12-29 | closed by the user 2026-12-29, nothing ingested; restart needs a fresh snapshot + full dedup |
<!-- one row per self-learning-loop/*/ and meta-training/*/ run — status:
     running | complete | escalated | orphan | live -->

## 3 Cross-loop verified facts
<!-- <fact> · verified via <method> · <YYYY-MM-DD> · source:<loop> ·
     used:<n> last:<YYYY-MM-DD> -->
- `[[id]]` wiki-links auto-create a `mentions` edge and a stub when the target is missing, while `mindgap_link` hard-fails; an unresolved wiki-link silently creates a stub · verified via AGENTS.md rule 4 · 2026-12-29 · source:org-roam-import · used:0 last:2026-12-29
- Title-token similarity does not settle near-duplication: a confirmed same-work pair scored Jaccard 0.20, unrelated pairs up to 0.5 · verified via org-roam-import 1.2 scan · 2026-07-20 · source:org-roam-import · used:0 last:2026-12-29

## 4 Cross-loop rules
<!-- pattern verified in ≥2 loops, or ≥2× in one loop and project-scoped.
     Same usage suffix. -->
- none: no pattern is verified in two loops yet (one loop ran a single session).

## 5 Loop-system project notes
<!-- meta: running loops IN THIS PROJECT — engine choice, worktree
     viability, permission set, model tiers that work here. -->
- Evaluate prompt or protocol changes on DB copies: point `MINDGAP_DB`/`MINDGAP_HOME` at per-run copies so agents can ingest freely; the real graph stays untouched (C1 eval, 2026-12-09) · used:1 last:2026-12-09
- Sonnet-only idea courts work for prompt-edit reviews (13 + 10 agents, wf_19a78957-16f); the kill-fork replay is re-run with the production advisor model · used:1 last:2026-12-09
- Plugin changes reach installed copies only with a version bump: see `gl-2026-12-29-claude-plugin-cache-keyed-by-version` · used:1 last:2026-12-29
- Subagent dedup fan-outs can die en masse on an API session limit, and the failures cluster on the slowest (hardest) items; check the failure set before trusting partial verdicts (org-roam-import 1.5) · used:1 last:2026-07-20

## 6 Stale / dangling / open
<!-- <YYYY-MM-DD> · flag:<orphan|stuck|unclosed|halted|dead-ref|dead-map|
     stale|contradiction|dangling-promotion> · <item> · evidence:<proof> -->
- 2026-12-29 · flag:orphan · org-roam-import · evidence:Last session 2026-07-20, today 2026-12-29 (162d)
- 2026-12-29 · flag:dead-ref · org-roam-import Open failures resume command · evidence:`find ~/.claude/projects -name org-roam-dedup-wf_04eb4ae4-992.js` returns nothing
- 2026-12-29 · flag:stale · org-roam-import pre-import ground truth · evidence:artifacts/pre-snapshot.json = 3510 nodes; graph now 6544, so the dedup candidates were built against a graph half its current size
- 2026-12-29 · flag:orphan · migrate-db-obsidian · evidence:created 2026-07-21, no session, today 2026-12-29
- 2026-12-29 · flag:dead-ref · migrate-db-obsidian GOAL §1 · evidence:`ls ~/Documents/db/migrate_demo ~/Documents/Obsidian/mindgap-bench`: no such file or directory

## 7 Promotion ledger
<!-- <YYYY-MM-DD> · <item> · → CLAUDE.md | global-learnings |
     mindmap:<node-id> · verdict:HOLDS · status:<proposed|applied|withheld>
     proposed = gated write awaiting a human; the run recorded it and
       returned rather than blocking.
     applied  = the write landed.
     withheld = verified but deliberately NOT promoted (e.g. UNPROVABLE
       for want of a verifier subagent). A real third state — without it a
       run invents a value.
     MACHINE-AUDITABLE: `status:` appears EXACTLY ONCE per row, as that
     row's FINAL field, and the token never appears in prose narration
     anywhere in this ledger. Phase 7 enumerates open proposals by
     counting rows whose status field is the proposed value, so a status
     token in prose over-reports them. Narrate with words ("proposed,
     awaiting approval"), not the token. -->
- 2026-12-29 · retire migrate-db-obsidian: dir deleted, user-approved · → loop dir · verdict:n/a-gated-retire · status:applied
- 2026-12-29 · org-roam-import: closed as escalated, user-approved · → loop dir · verdict:n/a-gated-retire · status:applied

## 8 Ideation
<!-- mindmap frontier, cross-loop convergence, candidate next loops -->
- 2026-12-09 idea court on PR #23 (unhobbling prompt edits) → `decision-pr23-unhobble-court`: merge C1–C3 with fixes, keep the advisor done gate on `complete`. Both follow-up todos closed (`fact-pr23-followup-measurements`).
- Mined links (2026-12-29, not ingested): topic-gamma-ray-burst↔topic-gravity-waves (12 common), topic-gamma-ray-burst↔topic-populations (15), grburgess↔topic-statistics (21), grburgess↔topic-burst-monitor (16), topic-neutron-optics↔topic-x-ray-group (21), topic-cosmology↔topic-supernova (17). Ingested: grburgess↔topic-gamma-ray-burst (80 common).
- Candidate loop: consolidate the 1616 pre-v0.3.4 `mod:capture` notes into per-session nodes or real knowledge; the recall hooks skip them meanwhile.
- No graph node exists for the diffuse_muse repo, so sessions there recall only its films.

## 9 Run log
<!-- <YYYY-MM-DD> · loops:<n> · flags:<n> · promoted:<n> · gated:<n> ·
     fixes:<what was auto-fixed, or none> -->
- 2026-12-29 · loops:2 · flags:5 · promoted:0 · gated:2 · fixes:none
- 2026-12-29 · gated proposals applied: migrate-db-obsidian deleted, org-roam-import escalated
