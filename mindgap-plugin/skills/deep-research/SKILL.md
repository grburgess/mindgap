---
name: deep-research
description: Use for research-shaped asks — "plan research into X", "should we investigate X", "what's the right approach to study/compare/evaluate X", "deep dive on X", or explicit "use deep research" — to produce a GROUNDED research plan: second-brain retrieval + graph mining surface what is known and where the gaps are, the brainstorming dialogue refines direction with evidence-cited questions, and the output is a research-plan doc with measurable done-criteria, registered in the graph, with an optional loop-system handoff. Not for build-shaped asks ("build X", "add feature Y") — plain brainstorming owns those and may escalate here mid-flight when an ask proves research-shaped. Not inside a loop-system session — loops own their own memory protocol.
---

# deep-research

Deep-think research **planning**. Brainstorming asks good questions;
second-brain knows what's already known; the mining modes know what isn't.
This skill wires them: plans are grounded in graph evidence and shaped by
real gaps, not naive clarifiers. It plans — it never executes the research.

## Dispatch

- **Inside a loop-system session → stop** (loops own their own protocol).
- **Build-shaped ask → hand back to superpowers:brainstorming.** The reverse
  entry is expected: brainstorming escalates HERE when an ask proves
  research-shaped ("we don't know enough to design this").
- Otherwise run the phases: GROUND → GAP → DIVERGE → [DEEP THINK] →
  CONVERGE → PAY BACK. Full protocol: `references/phases.md`.

**Live view (default-on; skip on "no live view").** At GROUND invoke `mindgap:live-view`
(`run start --skill deep-research`), give the user the URL, arm the inbox watcher (`run inbox --once` in the background). Emit
`phase.start` per phase, `claim` per gap (`G<n>`) — every DIVERGE question and its answer is
mirrored by the askuser hook (the page shows how long each waited on the user) — `run bind` for a DEEP THINK Workflow, and at CONVERGE a `verdict` per gap —
`ADDRESSED` (`text` names the RQ), `COVERED` (by evidence), `DEFERRED`, or `STRUCK` — plus
`artifact` for the plan doc. PAY BACK: `decision` go (approved) / hold (revise), `run.end`,
`run report`, and add report.html to the research-plan node's `urls`. A page
`flag.contest` on a gap reopens it as a DIVERGE question.

## The phases, one line each

1. **GROUND** — second-brain RETRIEVE on the topic (enrich subgraph is the
   centerpiece).
2. **GAP** — mine `learn` + loop open-failures + contradictions → an
   evidence-cited gap list, shown to the user as the agenda.
3. **DIVERGE** — brainstorming dialogue (`AskUserQuestion` on Claude Code, `ask_question` on Antigravity); every question cites
   evidence or a gap item.
4. **DEEP THINK** — *offer only*, when directions are contested or evidence
   thin: read-only scout fan-out (`Workflow` on Claude Code, or parallel `invoke_subagent` with `TypeName: "research"` on Antigravity) + judge panel. Never auto-fired.
5. **CONVERGE** — `<project>/docs/research/YYYY-MM-DD-<topic>.md`: questions,
   hypotheses, method, evidence, measurable done-criteria, loop-shaped
   verdict. Approval-gated.
6. **PAY BACK** — register the plan in the graph (always), distill learnings,
   and if loop-shaped, offer loop-system INIT with §1–§2 pasted in.

## Boundaries

- Plans, never executes — execution is loop-system (multi-session) or a
  normal second-brain-wrapped task (one-shot).
- No new stores, no state files. Outputs: the plan doc + graph nodes only. (The
  `live-view` run log is the one exception: display + report only, never read back as
  memory.)
- DEEP THINK scouts are read-only; the Workflow opt-in rule is absolute.
- Loop handoff PASTES goal + done-criteria candidates into the INIT
  conversation; it never writes loop files — loop-system owns them.
