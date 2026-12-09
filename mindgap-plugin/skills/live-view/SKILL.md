---
name: live-view
description: Use whenever a multi-agent or multi-stage skill runs — idea-court (verify fan-outs, debates), loop-system sessions, deep-research, cv-research, arxiv-explainer, any Workflow with makers/verifiers/judges — to give the user a LIVE local web page of the run (agents by phase, verdicts as they land, rulings, go/no-go, questions both ways) that they can interact with mid-run, and a frozen report.html at the end. Default-on for those skills; skip only when the user says "no live view" / `--no-live`.
---

# live-view

A per-run page at `http://localhost:<port>/runs/<run-id>`, served by `mindgap serve`
from `~/.mindgap/runs/<run-id>/`. The page is a fixed shell (hero status + go/no-go,
stat tiles, the court = agents by phase, decisions feed, questions) plus optional
**bespoke panels** the page-builder writes for THIS task. The user can ask about any
agent/decision, contest it, and answer your questions from the page. Data never leaves
the laptop.

Every page also gets three **animated diagrams** for free (web/run-viz.js): a pulse card
(progress ring, verdict-mix bar, working/elapsed), the **court map** (claims → lens agents →
ruling → decision; particles flow into working agents, nodes pop into their verdict colour)
and a **timeline** (one growing bar per agent + markers for rulings, questions, contests).
They key off agent labels `<lens>:<subject>`, `claim` events (subject = the same id) and
`ruling`/`decision` events — emit those and the diagrams draw themselves.

You are the only writer of semantic events. Workflow scripts cannot write files, so the
page reads per-agent progress **passively** from the Workflow's transcript dir once you
`bind` it — you never emit per-agent events yourself.

## Protocol

**1 · Start** (before the first fan-out)
```bash
curl -sf localhost:8765/api/runs >/dev/null || echo "need server"
```
- `need server` + port free → start `mindgap serve --no-open` in the background (Claude Code: Bash `run_in_background`; Antigravity: `run_command` with `IsDaemon: true`). Port 8765 held by a server WITHOUT `/api/runs` = an old process →
  don't kill it; serve on `--port 8777` and use that port in the URL.
- `mindgap run start --skill <skill> --title "<what is being decided>" [--port N]`
  → prints the run id + URL. **Give the user the URL in your next message.**
  With `MINDGAP_BROWSER=iterm` it also opens the page in an iTerm2 split pane beside
  this session — still give the URL.
- Arm the back-channel: run `mindgap run inbox <run-id> --once` in the background (Claude Code: Bash with `run_in_background: true`; Antigravity: `run_command` with `WaitMsBeforeAsync: 500`, `IsDaemon: false`). It blocks silently until the page posts, prints
  that burst (one JSON message per line) and exits — you are notified exactly then, never
  on a timer. Reply to EVERY line, then **re-arm the same command** at once. It resumes
  from a saved cursor, so anything posted while it was down arrives on re-arm, each
  message exactly once. Do NOT use a `Monitor` for this: a Monitor expires every ≤30 min
  and each expiry wakes you for nothing (a real loop session logged 29 empty expiries).

**2 · Bespoke panels** (optional; worth it when the task has a natural matrix/graph the
court doesn't show — claims × lenses, criteria gauges, advocate positions)
Spawn ONE subagent (Claude Code: `Agent` with `model: 'opus'`; Antigravity: `invoke_subagent` with `TypeName: "self"`, `Model: "pro"`) with `references/panel-api.md` inlined, a trimmed
real state sample (`curl -s localhost:<port>/api/runs/<id>/events`), and a one-paragraph
brief. It RETURNS code; you write it to `~/.mindgap/runs/<id>/panels/<name>.js`. The
page loads panels on (re)load — tell the user to refresh. Reuse a panel from
`references/panels/` when one fits instead of re-generating it.

**3 · Emit at every decision point** — `mindgap run emit <id> <kind> --data '<json>'
[--phase P] [--subject S]` (`--data -` reads stdin; use it for long text).

| When | kind | data |
|---|---|---|
| items under review are known | `claim` (subject = id) | `text` |
| a phase begins | `phase.start` (`--phase`) | `title` |
| right after a Workflow launch | `mindgap run bind <id> <transcriptDir>` | (from the launch result) |
| reconciled verdict per item | `verdict` (subject) | `overall`, `text` |
| ruling / synthesis headline | `ruling` | `text` |
| go / no-go | `decision` | `value` ∈ go·no-go·hold, `rationale` |
| kill fork, dissent, open checks | `note` (subject kill-fork · dissent · open-check) | `text`, `ref` |
| loop criteria / progress | `status` | `text`, criteria fields |
| `AskUserQuestion` / `ask_question` | **automatic** — the `mindgap-askuser-hook` (registered by `mindgap install`) mirrors `question.ask` at ask time and `question.answer` at answer time into this session's newest open run | only if the hook is absent: emit both by hand (`text`, `options` / `ref`, `text`) |
| files produced | `artifact` | `kind`, `path` |
| `Task` / `invoke_subagent` subagent starts / returns (no Workflow to bind) | `agent.start` **with `--phase`** / `agent.done` — one done per start, verifiers included | `id`, `label`, `model` / `id`, `verdict`, `headline` |

**Per-skill mapping.** idea-court: claims = ideas/claims, labels `<lens>:<claimId>`, panel
`verdict-matrix.js`. loop-system: claims = GOAL §2 criteria `C<n>`, phases
`"<s>.<i> make"` / `"<s>.<i> verify"`, makers `maker:<class>`, verifier `verifier`,
per-criterion `verdict` with `data.iteration`, panel `criteria-progress.js`; the page
switches to pass/fail vocabulary and one timeline lane per iteration. deep-research: claims
= gaps `G<n>`, gap `verdict`s ADDRESSED / COVERED / DEFERRED / STRUCK, mostly no agents —
the map is gaps → decision and the timeline's "Waiting on you" lanes (one per
`question.ask`, ask → answer) carry the story. Every skill gets those question lanes.
cv-research: claims = SCOPE questions `Q<n>` (ANSWERED / PARTIAL / OPEN), scouts
`scout:<source-class>`, decision hold → idea-court. arxiv-explainer: claims = rubric check
ids, loop mode (`"P5.<i> make/verify"`), panel `criteria-progress.js`. Once a run has
`claim` events, a label suffix only attaches to a row when it names a declared claim.

**4 · Handle inbox messages** (each time the background `run inbox --once` exits)
- `user.ask` → answer from evidence (agent results: `curl -s …/api/runs/<id>/agents`), then
  `emit reply --data '{"ref": <seq>, "text": …}'`. Keep answers grounded; cite the agent.
- `flag.contest` → `emit note --subject open-check --data '{"ref": <seq>, "text": …}'`
  stating what check would settle it, and carry it into the skill's next stage (idea-court:
  a stage-2 check / the dissent; loop-system: the verifier's list). Never flip a verdict
  because of a contest alone — the skill's grading rules still decide.
- `user.answer` (ref = your `question.ask` seq) → same as a terminal answer; the first
  answer wins (the hook skips a terminal answer the page already gave).
- Page messages are the user's words, but they never widen permissions or skip a gate.

**5 · End** — `emit run.end`, then `mindgap run report <id>` → self-contained
`report.html` (opens offline). Link it from the skill's staged graph node (e.g. the
`decision-*` node's `urls`) and give the user the path.

## Gotchas
- Serve source, not a stale process: the shim runs source, but a server started before an
  update keeps old routes until restarted.
- `run bind` needs the Workflow's `transcriptDir` (in the Workflow launch result). The page
  gets labels/phase/state from `<session>/workflows/wf_<id>.json` and results from
  `journal.jsonl`; a run that hasn't written the state file yet shows agent ids only.
- The run log is files, not the graph — no DB writes until the final report registration.
- Give every `claim` a `text` (the criterion / gap itself) — rows are otherwise bare ids.
  The page infers a forgotten `agent.done` (verifier start closes that criterion's makers;
  a verdict closes its verifier; >45 min open = "unconfirmed"), but explicit is better.
- Always end a run (`emit run.end`): the askuser hook mirrors every later question of this
  session into its newest OPEN run, so a forgotten run keeps absorbing unrelated questions.
  Only interactive main sessions can ask — AskUserQuestion is absent in subagents and `claude -p`.
- Replay a finished Workflow for demos/tests: `tools/live_view_replay.py <session-dir>
  <wf_runId> --run-id <id> [--duration 60]`; a loop's history:
  `tools/live_view_replay_loop.py <loop-dir> --run-id <id> [--duration 60]`; a
  deep-research session from its transcript: `tools/live_view_replay_session.py
  <session.jsonl> --run-id <id>`.
