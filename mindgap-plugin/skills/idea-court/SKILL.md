---
name: idea-court
description: Use when research ideas, steals, or survey findings need adversarial verification ("verify these ideas", "proposer verifier", "is this actually novel"), when deciding what to build first ("have agents debate", "what model should we build"), or after any research fan-out/survey completes and its outputs must be adjudicated and staged into the mindmap as work.
---

# idea-court

Adjudicate synthesized research ideas with multi-agent fan-outs, then stage the survivors as work. Battle-tested pipeline (proven on a real research program, 2026-08): ideate → verify → gate-measure → debate → stage. A capable agent invents a plausible proposer/verifier design unaided — this skill exists to pin the **calibrated shape**, the **grading rules that keep survivors alive**, the **runtime gotchas**, and the **graph write-back** that unaided designs get wrong.

## When NOT to use
Planning a survey (use deep-research); executing one (loop-system); capturing one paper (paper-to-mindmap).

## The five stages

| Stage | Engine | Proven shape | Reference template |
|---|---|---|---|
| 1 Ideate | inline | mine_enrich + mine_connect on the new cluster; collide steals × gaps × in-house assets into `idea-*` nodes | — |
| 2 Verify | Workflow / `invoke_subagent` fan-out | 5 ideas ≈ 16 agents: proposer per idea → 2 lenses per idea → 1 synthesis | references/wf-verify-ideas.js |
| 3 Gate | inline/bq | find the SHARED unmeasured assumption across survivors; run the one cheapest query that gates several ideas at once — same session, not a ticket | — |
| 4 Debate | Workflow / `invoke_subagent` fan-out | 4 advocates → cross-exam → claim auditor → judge ≈ 10 agents | references/wf-build-debate.js |
| 5 Stage | ingest | verdicts → node appendices; ruling → `decision-*`; next steps → dependency-edged `proj-*` with gates + first-actions | references/graph-conventions.md |

Precedent-hunting fan-out (does an integrated system already solve the whole spec?): references/wf-precedent-fanout.js.

**Live view (default-on; skip on "no live view").** Before stage 2, invoke the `live-view` skill: `run start`, give the user the URL, arm the inbox watcher (`run inbox --once` in the background), and install `../live-view/references/panels/verdict-matrix.js` (labels must stay `<lens>:<claimId>`). Emit `claim` per idea/claim, `phase.start` per stage, `run bind` right after each Workflow launch, then reconciled `verdict`s, `ruling`, `decision` (go/no-go/hold), and `note`s for kill fork + dissent. A page `flag.contest` becomes a stage-2 check next round — it never flips a verdict by itself. Stage 5 ends with `run report`; link report.html from the `decision-*` node's urls.

**Advisor (when the session model is below fable):** consult a read-only fable subagent at three checkpoints per `../loop-system/references/advisor-protocol.md` — claim list fixed (before the stage-2 Workflow), the same stage failing twice, and the judge's ruling written (before stage 5 staging). STOP halts the court for the user; REVISE changes are applied or the refusal recorded. Record each call as an `Advisor:` line in the `decision-*` node body and a live-view `note`. Session model = fable → no advisor.

## Non-negotiable grading rules (each fixed a real failure)

1. **Contribution, not sufficiency.** An idea is REFUTED only if its CORE mechanism is contradicted. Every WEAKENED/REFUTED verdict MUST emit a `surviving_core` and a `next_test` — the surviving cores are what the debate later builds from (the ranked-first idea in the reference run scored 0.5 after its novelty was demolished). Refuters told to "refute unless it explains everything" kill everything; weakest-link roll-ups are the same trap.
2. **Novelty kill ≠ idea kill.** Caps verdict at VERIFIED-WITH-CAVEATS; forces a re-pitch line.
3. **Two lenses, disjoint tools.** Evidence-fidelity (web ON: open every primary source; hunt prior art with ≥3 query formulations; record the prior art's *inheritable numbers* — a borrowed threshold is worth more than the kill). Substrate-failure (web OFF: judge only against the inlined measured facts + trap list; hunt NEW failure modes).
4. **UNTESTABLE-INTERNAL is a category, not a penalty.** Internal-asset claims verifiers can't check become `open_internal_checks`, and stage 3 exists to run them.
5. **Debate: audit before judging.** A claim verifier flags MISCITED/OVERSTATED/FABRICATED/UNPRICED-DEPENDENCY across all positions; the judge discounts flagged claims and must record whether the advocates' convergence is robust to the corrections. Always include a **null advocate** ("build nothing; measure instead"). Judge must name ONE Monday-morning build, a falsifiable kill fork, and a non-strawman dissent — the dissent becomes a stage-2 check next round.
6. **Stratify gate measurements.** Never report one pooled number (pooled 2.9% hid a 24.8% stratum in the reference run); hold the algorithm/version constant across compared sides; record unfilterable-metadata caveats.

## Runtime gotchas (will burn a session if unknown)

- Workflow synthesis agents are **blocked from Write** ("return findings as text") — synthesis RETURNS fenced markdown; the orchestrator extracts and writes the file.
- Model tiers: Claude Code (`opus` for scouts/lenses, `haiku` low for mechanical, omit model + `effort:'high'` for judge/synthesis); Antigravity `invoke_subagent` (`Model: "pro"` for scouts/lenses, `"flash_lite"` for mechanical, `"inherit"` for judge/synthesis; emit `agent.start`/`agent.done` to `live-view` per agent when running via `invoke_subagent`).
- MCP servers cache auth at startup; after a gcloud re-auth use the `bq` CLI, not the BigQuery MCP.
- `mindgap_ingest` validates edges whole-payload (no partial commit); `created_by` ∈ {`loop:<name>`, `manual`, `mcp`, `skill:*`}; keep payloads out of context (generate JSON with a script, ingest via `mindgap ingest - < payload.json`).
- Read a completed workflow's truncated result from its task output file with python, not into context.

## Red flags
- A verifier verdict with no surviving core on a WEAKENED idea → re-run synthesis with rule 1.
- A "verify" design that defers every measurement to a ticket → stage 3 was skipped.
- A ruling with an empty or softened dissent, or no kill fork → reject, re-judge.
- Verdicts reported in chat but idea nodes' confidence unchanged → stage 5 was skipped.
