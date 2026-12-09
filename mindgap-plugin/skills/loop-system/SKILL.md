---
name: loop-system
description: Orchestrate a self-improving maker/verifier loop system for any project. Use when the user says "build a loop system to do X", "set up a self-improving system", "create a maker/verifier loop", "continue the loop", "resume the loop", "keep iterating on <goal>", or describes a goal they want worked toward autonomously across multiple manually-restarted sessions with persistent markdown memory. Handles init (interview → hard-gated GOAL.md → scaffold self-learning-loop/<name>/ → run session 1) and resume (read STATE.md, run next session, no re-interview). Builds and maintains the memory system (GOAL.md, STATE.md, artifacts/) and compounds lessons back into skills. Also fits iterative autonomous work toward a measurable end state when the user doesn't say "loop", and continuing prior work in a project that has a self-learning-loop/ directory (any */STATE.md).
---

# Loop System

<!-- Mutable state lives at $MINDGAP_HOME/learning/loop-system/. If a ledger file
     is missing, create it from templates/<name>.stub.md. -->

Goal-driven loops: an independent verifier grades a maker's work against
hard criteria, memory persists across manually-restarted sessions in
markdown, lessons compound into skills. The model is stateless; this
system isn't.

State lives at `$MINDGAP_HOME/learning/loop-system/`. If a file is missing, create it
from `templates/<name>.stub.md` — a fresh install starts with empty ledgers.

## Dispatch — do this first

Scan `self-learning-loop/*/STATE.md` under the project root:

- **None found → INIT.**
- **Exactly one →** resume it — unless the user's prompt states a goal
  that does not match that loop's GOAL.md section 1; then INIT a new
  loop alongside it.
- **Several →** resume the one named in the user's prompt. Ambiguous →
  list each loop (name + its `Last session` line) and ask which.

## INIT

1. **Interview for the hard gate.** Skim `$MINDGAP_HOME/learning/loop-system/lessons.md` and
   `$MINDGAP_HOME/learning/loop-system/global-learnings.md` for recorded misfires + cross-project
   rules first (mindgap MCP available → also `mindgap_find`
   the goal's keywords with tag `global-learning`). `GOAL.md` (`templates/GOAL.md`) has 7
   required fields. Derive everything you can from the user's prompt
   first; ask one question at a time only for what's missing. The loop
   does not start until all 7 fields are filled — an unmeasurable
   gate means the verifier can never return PASS and the loop burns
   budget without converging.
   - Done-criteria must be measurable and checkable by a verifier that
     sees only the artifact. "Make it better" is not a criterion.
   - **Satisfiability:** a criterion must be able to PASS when the work is
     done well, not only fail when it isn't. When a criterion bounds a rate
     over simulated or sampled data (divergence-free fraction, coverage,
     acceptance rate), pilot it on ≥ 5 prior/simulated draws before the gate
     closes, or mark it provisional in GOAL §2 until the first pilot.
   - **Executability:** when the artifact must run against an external
     system (SQL, an API request, a shell command), add a criterion that
     actually exercises it cheaply — a BigQuery `dry_run`, a request-schema
     validation, a `--dry-run`/`-n` parse — not only substring or mocked
     asserts. An all-offline PASS is proxy-complete, never final, until the
     artifact has run for real (lessons.md 2026-07-02).
   - If the user can't supply a measurable criterion, propose a proxy:
     a verifier checklist of N observable properties. If they decline
     proxies too, refuse to loop — do the task one-shot and say why.
2. **Pick the engine** per `references/loop-patterns.md` — default is
   **workflow / parallel fan-out** (Claude `Workflow` JS fan-out, or Antigravity
   parallel `invoke_subagent` fan-out with `Workspace: "share"|"branch"`); use Shape 1
   only for a single artifact refined in place (N=1) or a runtime without
   parallel subagents/workflows. Record choice + reason in GOAL.md §7.
   Non-git project → note "no worktrees, sequential makers" in GOAL.md §7.
3. **Scaffold** `self-learning-loop/<loop-name>/` in the project root:
   - `<loop-name>` = short kebab-case slug from the goal; offer the
     user the chance to rename.
   - Copy `templates/GOAL.md` and `templates/STATE.md`, fill every
     `{{field}}`. Zero `{{...}}` may survive scaffolding.
   - **Resolve §6 routing:** ceiling = the current session model
     (auto-detected from session context, never asked);
     alias ladder follows the active harness (`haiku < sonnet < opus < fable` on Claude Code; `flash_lite < flash < pro` with `inherit` on Antigravity `invoke_subagent`);
     classifier-block sibling = opus when ceiling is fable, else none;
     seed the task-class list with kebab labels derived from §2 done-criteria.
     Advisor = `fable-subagent` (or `pro-subagent` on Antigravity when session model is below `pro`) when ceiling is below the top tier and the alias spawns, else `none` (`references/advisor-protocol.md`).
   - **Fill §4 auto-mode defaults (auto mode is ON by default):** write
     `Auto mode: on`, `Total budget ceiling` = Max sessions × Max
     iterations per session, and the standard Stop-and-notify trigger set.
     A `manual mode` loop sets `Auto mode: off`. Seed STATE.md § Auto mode
     (status = §4 value; `budget spent: 0 / <ceiling>`; everything else `none`/`no`).
     Print ONE line to the user: "Auto mode ON (default): self-continues up to <ceiling> total iterations, halts+notifies on <triggers>; say 'manual mode' to disable."
   - **Optional retrieval-policy artifact:** if the loop tunes a
     selection/retrieval policy across sessions (discovery, mining, or scan
     loop), copy `templates/STRATEGY.md`, seed §1–§2 from the goal, and add it
     to STATE.md `## Consult` (`references/structure-pass.md`).
   - Create empty `artifacts/` dir.
   - **Seed the project ledger:** if `<project>/.claude/PROJECT-LEARNINGS.md`
     is absent (shared path across Claude Code and Antigravity), create it from
     `../loop-distill/templates/PROJECT-LEARNINGS.md`, filling `{{project-name}}`
     and replacing the header line with "Seeded by `loop-system` INIT <today's date> — not yet distilled." Zero `{{...}}` may survive. Register this loop in §2.
4. **Optional project skill:** if lessons will be procedural and
   project-scoped, offer to create `<project>/.claude/skills/<loop-name>-lessons/SKILL.md`
   (and `<project>/.agents/skills/<loop-name>-lessons/SKILL.md` for Antigravity)
   from `templates/project-skill.md`. Only with user approval.
5. **Permissions (with user approval):** unattended sessions stall on
   permission prompts. On Claude Code, offer to write `<project>/.claude/settings.local.json`
   allowing Edit/Write plus the specific Bash commands from GOAL.md's checks and build/test commands (never `Bash(*)`; merge into existing `allow`). On Antigravity, sandboxed `run_command` calls auto-run by default (or use `--mode auto` / `--dangerously-skip-permissions` for headless runs).
   Caveat to state once: in-session self-continuation (`ScheduleWakeup` on Claude Code, `schedule` tool on Antigravity) lives only as long as this session; a cold restart resumes via "continue the loop" or OS cron.
6. **Advisor plan gate:** if §6 `Advisor` is active (`fable-subagent` or `pro-subagent`), consult it on GOAL.md before session 1 (`references/advisor-protocol.md`).
7. **Run session 1** (below).

## RESUME

1. Skim `$MINDGAP_HOME/learning/loop-system/lessons.md` AND `$MINDGAP_HOME/learning/loop-system/global-learnings.md`
   first; when mindgap MCP is available, ALSO query `mindgap_find` on the
   goal's keywords plus tag `global-learning` (`global-learnings.md` § Mindmap mirror). Read `GOAL.md` and
   `STATE.md` fully (including § Auto mode) — with ONE exception: skip
   `## Superseded`, which holds retracted lines kept only for provenance.
   Read everything `STATE.md` lists under `## Consult`, plus `<project>/.claude/PROJECT-LEARNINGS.md` when present.
   Bump `used:`/`last:` on any global-learnings, Consult, or project-ledger row that informs a decision this session.
   If `STATE.md` `Last session` ≥ `GOAL.md` `Max sessions before forced escalation`, do not iterate — apply the escalation rule instead.
   If the loop would benefit from a tuned retrieval/selection policy (discovery/mining/scan) and has no `STRATEGY.md`, offer (never require) to create one from `templates/STRATEGY.md`.
2. Do NOT re-interview — `GOAL.md` is the gated source of truth; re-asking invites criteria drift between sessions.
3. Missing/corrupt loop files → reconstruct from `artifacts/` + git log, show the reconstruction to the user, get confirmation before iterating. **Re-read STATE fresh before writing any reconstruction (L6):** if a concurrent session finalized while you were reading, discard your reconstruction and trust on-disk STATE.
   - **Pre-existing format migrations** (legacy §6 table, effort/advisor columns, auto-mode block, `Loop status:` line, `## Superseded` memory-ladder): apply per `references/migrations.md` at session start only (never mid-session), showing the user any semantic migration for confirmation first.
4. On Claude Code, if `<project>/.claude/settings.local.json` has no allow-list for the loop's commands, offer to add one (INIT step 5).
5. **Before running the next session:**
   - **Concurrent-session guard:** if STATE § Auto mode shows `session-in-progress: yes`, test liveness first: the lock is **stale** only when the newest file under the loop dir AND its maker worktrees is > 2 h old AND no matching process (pytest/python/build in the project or its worktrees) is alive. Live → do NOT double-run; notify user and stop. Stale → log in `Open failures` (dates, last commit, what the dead session left) and resume the interrupted iteration (verify any maker output left in a worktree before re-running). Otherwise set `session-in-progress: yes <ISO timestamp>`.
   - **Extra/auto-session focus re-scan (L10):** if following a focus proposed by a prior STATE note, re-scan current ground truth (id/title/path sweep on focus keywords) BEFORE dispatching makers; re-scope if the gap has closed/collided.
   - **Live view:** start it now (SESSION § Live view) and give the user the URL before the first maker, unless the user said "no live view".
   - Run the next session.

## SESSION

Iteration budget: `Max iterations per session` from GOAL.md (default 5).

**Auto-mode halt-check (every iteration, before the maker):** if auto mode
is on, HALT + notify user the moment any GOAL §4 stop-and-notify
trigger fires — cumulative iterations ≥ §4 ceiling, session count ≥
cap, 2× no substantive progress, a required irreversible/outward
action (publish/delete/submit/send — NEVER fire unattended), a
classifier-block with no §6 sibling, a subagent null-twice, repeated
maker thrash, or an advisor STOP. A halt writes `halt reason` in STATE § Auto mode and
schedules NO wakeup. Auto-continuation keys ONLY on GOAL §2 criteria + §4 ceiling.

**Director picks go through a pick page.** When a loop halts or asks for the director's pick among generated
candidates (stills, clips, looks, variants, shrine/crab designs), the director chooses on a page rather than in chat
or by browsing a folder, because a page shows the candidates side by side and records the pick. Build a selectable web page and publish it with the Artifact tool (capability `db`; the
`artifact-capabilities` skill has the call shapes): every candidate as a labelled card (stills as images, clips as
looping muted `<video>` published through `files`, the measured scores beside each), click to select (multi-select with
a role per pick when a combination makes sense), a notes box, and a Save button that writes one doc under
`choices/<name>`. Give the URL in the halt message. After "saved", read the pick back with `ArtifactData` (get
`choices/<name>`); the pick and the director's note are the decision. Record both in STATE and act on the note too.
Also reveal the contact sheet in Finder. Missing this cost the director a reminder (crab-shrine-film 2026-12-05).

**Live view (default-on; skip on "no live view").** At session start invoke
`mindgap:live-view`: `run start --skill loop-system --title "<loop> · session <N>"`, give
the user the URL, arm the inbox watcher (`run inbox --once` in background), install
`../live-view/references/panels/criteria-progress.js`, and emit one `claim` per GOAL §2
criterion (subject `C<n>`, `text` = criterion) plus a `verdict` ONLY for criteria that
already have a real verifier result in STATE (`data.iteration` = that session's iteration;
never seed unverified criteria as FAIL). Per iteration: `phase.start "<s>.<i> make"` → maker (`Workflow` engine:
`run bind` transcriptDir; `Task`/`invoke_subagent` engine: `agent.start`/`agent.done` with
`label "maker:<class>"`) → `phase.start "<s>.<i> verify"` → verifier the same way
(`agent.done` `verdict` PASS/FAIL, `headline` = gaps) → one `verdict` per criterion graded
(`data.iteration`). A page `flag.contest` joins the next maker's gap list; it never
overrides the verifier. SESSION END: `decision` go (complete) / hold (running) / no-go
(escalated), `run.end`, `run report`.

Each iteration (default engine = workflow / parallel subagent fan-out per `references/loop-patterns.md` Shape 2/3):

1. **Maker** does the next work item. Tag it (difficulty + task class),
   then route: consult STATE.md § Routing overrides first; absent an
   override, apply the GOAL.md §6 router — `hard` omits the model arg
   (or passes `Model: "inherit"` on Antigravity) to inherit the ceiling, `normal`/`bulk` name the
   cheaper tier (`sonnet`/`haiku` on Claude Code; `flash`/`flash_lite` on Antigravity). Spawn via the subagent tool (`Task` on Claude Code, `invoke_subagent` on Antigravity); if the maker
   writes files in a git repo, isolate it (`Workspace: "share"` or `"branch"` on Antigravity `invoke_subagent`, or `git worktree add`). Non-git project → makers run sequentially only.
   Apply the four maker & pre-verifier checks from `references/loop-patterns.md` (§ Maker & Pre-Verifier Checks) when their situation arises — each comes from an observed failure. The context diet and the artifact-existence check come up on every iteration (every iteration writes a maker prompt and gets a reported write):
   - **Orchestrator-owned completion watch:** if a maker launches a long/remote job or reports waiting on background work, the orchestrator arms its own background check on job state/output files (exiting on both success and failure signatures) — never rely on a maker's self-armed watcher.
   - **Context diet (every maker prompt):** inline the spec excerpts, signatures, and prior-artifact facts; do not tell makers to read specs, CLAUDE.md/AGENTS.md, or large docs. Makers read only files they edit and pipe output through `tail`. Review/critique panels must also forbid file reads and cap tool calls.
   - **Artifact-existence check (before the verifier):** verify claimed output files actually exist (`ls`/`wc -l`) before spending a verifier round; re-run or fix missing writes first.
   - **Reference-resolution check (before the verifier / before commit):** mechanically resolve every referenced entity (node IDs, foreign keys, file paths, symbols, URLs/citations) against authoritative state before acting on or verifying it.
2. **Verifier** — an independent subagent that receives ONLY the
   artifact + GOAL.md sections 2–3 (done-criteria + rubric). Never the maker's
   reasoning, chat, or this conversation. On Antigravity, use a read-only subagent (`TypeName: "research"` or `define_subagent` with `EnableWriteTools: false`). Protocol, verdict schema,
   and vision-verify variant: `references/verifier-protocol.md`.
   - **Staged-goal guard (auto mode):** if this iteration intentionally
     does NOT produce the final artifact §2 criteria key on (research/de-risk stage), do NOT spend a verifier on a predetermined all-gaps verdict — log "artifact absent → gaps unchanged (per verdict <k>)" and continue.
3. **Log** one `Iteration log` line to STATE.md immediately after
   every verdict — a killed session may lose at most one iteration.
4. **All criteria pass → loop complete → SESSION END.** Otherwise the
   verifier's gaps are the next maker's input.

Stop and escalate (per GOAL.md escalation rule) when: budget hit, OR
no progress for 2 consecutive iterations — orchestrator judges the
gap sets substantively unchanged (same criteria failing for the same
reasons) — OR current session number (`STATE.md` `Last session`) ≥
`GOAL.md` `Max sessions before forced escalation` → forced escalation.

**Advisor checkpoints** (only when §6 `Advisor` is active; protocol in
`references/advisor-protocol.md`): the FIRST time the same failure
recurs (same criterion, same reason) consult it before the next maker;
a second recurrence in the session escalates without re-consulting.
Before writing `complete` or `escalated` at SESSION END, consult it with
the final verifier results. Log every call to STATE § Advisor log.

## SESSION END — never skip, runs even on escalation or failure

1. **Update STATE.md:** rewrite `Last session` AND `Loop status` —
   `running` while still iterating, `complete <YYYY-MM-DD>` when every GOAL §2 criterion passes, `escalated <YYYY-MM-DD>` on forced escalation. Write it on every session end (`loop-distill` keys on `Loop status: complete`).
   **Edit STATE/GOAL only via `templates/state_edit.py`** (`replace_section`, `append_to_section`, `replace_once`; `sys.path.insert` the templates dir) — never hand-rolled `s.index("## X")` slices.
   Then promote memory: open failure → investigated → verifier-confirmed → `Verified facts` (with method + date); pattern seen ≥2× → `General rules`.
   - **Retract superseded facts (the ladder's only downward move).**
     `Verified facts` is current state, not history. **Two facts contradict only when both cannot be true NOW, of the same thing, at the same scope and version.** Never retract on: a baseline vs result measured against it, a scope-split (2D vs 3D), a version-split (v1 vs v2), a general rule beside its special case, or a causal diagnosis beside the fix it drove. **When unsure (default) — KEEP BOTH**, add a scope/date qualifier, and flag for the structure pass (`references/structure-pass.md` §3). **When certain:** delete the old line only if the loop dir is git-tracked AND committed; otherwise MOVE it under `## Superseded` below `Verified facts`, carry its VERBATIM text into this iteration's `Iteration log` entry, and name every retraction in the session's `## Memory check` line. Same rules for `General rules` and `Routing overrides`; never annotate in place.
   - **Auto-mode bookkeeping:** update STATE § Auto mode — `status`, `budget spent` vs §4 ceiling, `last wakeup`, `halt reason`; set `session-in-progress: no`.
   - **Routing promotion (self-tuning):** any task class that failed verification ≥2× at its tier → write/raise a `Routing overrides` row at the next tier up. A class already at the ceiling that still fails → do NOT promote; log to `Open failures` and escalate. Apply inline mid-session too when a class hits ≥2 failures.
2. **Distill:**
   - Project-scoped lessons → project skill (if it exists) or STATE.md `General rules`.
   - Cross-project lessons → **auto-append a candidate row** (dedup first) to `$MINDGAP_HOME/learning/loop-system/global-learnings.md` with `· used:0 last:<date>` — AND, when mindgap MCP is available, mirror into the map: `mindgap_ingest` one `learning` node, id `gl-<YYYY-MM-DD>-<slug>`, tag `global-learning`, `created_by loop:<loop-name>`, body = rule + evidence, with a `relates_to` edge to ≥1 existing concept found via `mindgap_find` (fallback anchor: `loop-system-global-learnings`), appending `· map:<node-id>` to the md row (`global-learnings.md` § Mindmap mirror). Promoting a candidate into a skill (`~/.claude/skills/**`, `.agents/skills/**`, or `mindgap-plugin/skills/**`) stays approval-gated.
   - Meta-lessons (this skill misfired) → append `$MINDGAP_HOME/learning/loop-system/lessons.md`. Same lesson recorded twice → propose editing this `SKILL.md` with user approval.
3. **Memory maintenance** (AutoMem arXiv:2607.01224):
   - **Metamemory self-check (advisory, never a gate):** run the quick self-check in `references/structure-pass.md` on THIS session's memory writes and record one `## Memory check` line in STATE.md.
   - **Structure pass (periodic):** if the loop has completed ≥3 sessions AND (session count % 3 == 0 OR this session escalated), run the trajectory-level structure pass per `references/structure-pass.md` (read-only, proposal-only, approval-gated).
   - **Project distill (cross-loop):** if this session COMPLETED the loop or hit forced escalation, invoke `mindgap:loop-distill` to reconcile every loop into `<project>/.claude/PROJECT-LEARNINGS.md`.
4. **Auto-continue or hand off:** if Auto mode is on AND not complete AND not halted AND cumulative iterations < §4 ceiling AND session count < cap → schedule the next pass via `ScheduleWakeup("continue the loop <loop-name>", delay)` (Claude Code) or `schedule(DurationSeconds=delay, Prompt="continue the loop <loop-name>")` (Antigravity) — delay adaptive in [60s, 3600s] — and notify the user. Otherwise keep the manual path. State once that in-session scheduling is session-lifetime only.
5. **Summary to user**, one short paragraph: iterations run, criteria n/m passing, blockers, exact next action ("continue the loop"). When the project holds ≥2 loops, add the age of the last `loop-distill` run (ledger §9).

## Errors

- **Classifier-blocked subtask:** log to STATE.md `Open failures` as `blocked: classifier`, re-route to the classifier-block sibling resolved in GOAL.md §6; if none, surface to the user.
- **Subagent dies / returns null:** retry once with the same input; second failure → `Open failures` entry, then continue or escalate per GOAL.md.
- **Subagent spawning unavailable** (e.g. inside a subagent where nesting is disabled): do NOT fake verification in-context. Write the blocker to STATE.md `Open failures` and ask the user to re-run from a top-level session.
- **Auto mode — scheduler died / cold restart:** in-memory scheduling (`ScheduleWakeup` / `schedule`) does not survive a session exit. Resume manually with "continue the loop <name>" (or opt-in OS cron).
- **Irreversible/outward action under auto mode:** any publish/delete/submit/send must HALT + notify the user for a human hand-off — never fire unattended.
