# Loop patterns — engine choice + shapes

## Decision rule

**Fan-out workflow / parallel subagents is the DEFAULT engine.**
- **Claude Code:** Dynamic `Workflow` (JS `pipeline` / `agent()`) is the default.
- **Antigravity:** Parallel `invoke_subagent` fan-out (`Workspace: "share"` or `"branch"`, reactive wakeup when subagents report back) is the default.

Fall back to Shape 1 sequential subagent loop only for (a) a single artifact refined in place (N=1, no parallelism), or (b) a runtime with no workflow engine and no isolated parallel subagent support.

Capability check (at INIT engine choice): if the runtime exposes neither `Workflow` nor `invoke_subagent` with `Workspace: "share"|"branch"`, use Shape 1 and achieve isolation manually — `git worktree add` per maker in a git repo, or sequential makers otherwise.

Non-git project → no worktrees → no parallel file-writing makers → run sequentially (Shape 1 mechanics, or single-lane workflow phases with no `isolation`).

## Shape 1 · Subagent loop

Main agent is the orchestrator. Per iteration:

1. Spawn the maker via the subagent tool (`Task` on Claude Code, `invoke_subagent` on Antigravity); in a git repo, isolate it first (`Workspace: "share"` on Antigravity `invoke_subagent`, or `git worktree add` on Claude Code) — worktree only when the maker writes files.
2. Spawn the verifier via the subagent tool (model per GOAL.md §6; on Antigravity, use `TypeName: "research"` or `define_subagent` with `EnableWriteTools: false` so the verifier is read-only) — input is ONLY artifact + criteria + rubric (see `verifier-protocol.md`).
3. Verdict gaps → folded into next maker prompt.
4. Update STATE.md Iteration log after each verdict.

Best for: one artifact refined sequentially — a file, a fix, a doc, a single UI.

## Shape 2 · Fan-out with per-item verification

Use when N items can be made and verified independently. Fan-out makers route per the GOAL.md §6 router: tag each item `hard`/`normal`/`bulk`, same as a Shape 1 maker.

### 2A · Claude Code Dynamic Workflow

```javascript
export const meta = {
  name: 'loop-fanout',
  description: 'Make + adversarially verify N items per GOAL.md',
  phases: [{ title: 'Make' }, { title: 'Verify' }],
}
// args: { items: [{spec, outPath}, ...], criteria: '<done-criteria text>', makerModel, verifierModel }
// makerModel is left undefined for `hard` items → agent() inherits the session model (the ceiling);
// set it to a named cheaper alias only for normal/bulk items. verifierModel = the §6 check tier.
const results = await pipeline(
  args.items,
  item => agent(`Produce: ${item.spec}. Write output to ${item.outPath}.`,
    { phase: 'Make', model: args.makerModel, isolation: 'worktree' }),
  (_makerReturn, item) => agent(
    // artifact = contents of ${item.outPath}, NOT the maker's return value
    `You are an independent verifier. You see ONLY this artifact and these criteria.
     Artifact: ${read(item.outPath)}
     Criteria: ${args.criteria}
     Return verdict.`,
    { phase: 'Verify', model: args.verifierModel,
      schema: { type: 'object',
        properties: { pass: {type:'boolean'},
                      gaps: {type:'array', items:{type:'string'}},
                      evidence: {type:'string'} },
        required: ['pass','gaps','evidence'] } })
    .then(v => ({ item, verdict: v }))
)
return results.filter(Boolean)
```

### 2B · Antigravity Subagent Fan-Out

On Antigravity (`invoke_subagent` + `define_subagent` + `manage_subagents`):

1. **Define a read-only verifier once per session** via `define_subagent(Name="loop-verifier", EnableWriteTools=false, ...)` (or use `TypeName: "research"` when no shell command execution is needed).
2. **Fan-out Make phase:** invoke `invoke_subagent` in parallel across the batch of N items:
   - `TypeName: "self"`
   - `Role: "Maker: <item-slug>"`
   - `Model`: `"inherit"` for `hard`, `"flash"` for `normal`, `"flash_lite"` for `bulk`
   - `Workspace`: `"share"` (git worktree-equivalent sharing object store) when makers write repo files in parallel; `"inherit"` when makers write to disjoint paths or the mindgap DB
   - End your turn to wait for reactive wakeup notifications as makers complete (never poll in a loop).
3. **Orchestrator pre-checks:** run the artifact-existence and reference-resolution checks below on each completed item, merging isolated workspace outputs if `Workspace: "share"` or `"branch"` was used.
4. **Fan-out Verify phase:** for each item that passed pre-checks, invoke `invoke_subagent(TypeName="loop-verifier", Model=verifierModel, Prompt=<artifact + criteria + rubric only>)` in parallel.

Failed items (`pass: false`) get a second maker pass with the gaps; still failing → STATE.md Open failures.

## Shape 3 · Loop until dry (discovery goals)

For "find all X" goals where the count is unknown: keep spawning finder agents until 2 consecutive rounds return nothing new; verify every fresh finding with an independent verifier before counting it. Dedup against everything seen, not just confirmed items, or the loop never converges.

## Maker & Pre-Verifier Checks

Four checks, each from an observed failure (cited in it). Apply each when its situation arises — a maker launching a long job, a maker prompt, a reported write, output that references existing entities — across Shapes 1, 2, and 3. Checks 2 and 3 come up on every iteration:

1. **Orchestrator-owned completion watch:** whenever a maker launches a long remote job (cluster/COW, CI, a queue) or reports "monitor armed / waiting on background work", the ORCHESTRATOR arms its own background completion check at once: an until-loop on the job state or output files that exits on success AND on every failure signature (job failed, per-item FAIL marker, auth expired). Never rely on the maker's self-armed watcher. Background makers park on those watchers and are not re-woken (lessons.md 2026-07-14, 2026-09-17, 2026-09-29: 6 parks in one session). Silence from a parked maker looks exactly like "still running".
2. **Context diet (every maker prompt):** the orchestrator INLINES the spec excerpts, signatures, and prior-artifact facts the maker needs; it does not tell the maker to read the spec, CLAUDE.md/AGENTS.md, or large reference docs. Makers read only the files they will edit and pipe command output through `tail`. Read-heavy makers overrun their context and autocompact-thrash, returning null over work that often did land (lessons.md 2026-07-02). The same diet binds every design, critique, or review panel the skill spawns for its own meta-work: inline the brief, FORBID file reads, cap tool calls, and prefer a mid tier at medium effort.
3. **Artifact-existence check (before the verifier):** confirm the files the maker reported writing actually exist (`ls`/`wc -l` what it claims to have written). Makers and repair agents both misreport writes that never landed — an absent artifact silently burns a full verifier round. Missing → re-run the maker (or have it write the claimed files) before spending the verifier.
4. **Reference-resolution check (before the verifier / before commit):** when the maker's output references entities that must already exist in ground truth — foreign keys / graph-node ids, file paths, imported symbols, API endpoints, citation keys, cross-doc links — resolve EACH one mechanically against the authoritative state (a pre-state snapshot, the DB, a symbol/index lookup, the filesystem) before acting on it. A verifier's "I confirmed X exists" is glance-based and unreliable (see `verifier-protocol.md` and lessons.md 2026-06-12); the orchestrator's own parse is the trustworthy gate. Unresolved → fix or re-run the maker before spending the verifier.

## Cross-shape rules

- The maker is never the verifier. No exceptions (a model grading its own output favors conclusions consistent with what it wrote — see `verifier-protocol.md`).
- Every verdict logs one STATE.md line before the next iteration starts.
- Non-git project: no worktrees → no parallel file-writing makers → Shape 1 only.
- Extra/auto sessions of an already-complete or resumed loop: re-scan current ground truth (id/title/path sweep on the focus keywords) before dispatching makers — a prior-session proposed focus can be stale (lessons.md 2026-07-01). Re-scope if the gap has closed or collided.

## Maker tooling notes

- Web-discovery makers: `WebSearch` (Claude Code) or `search_web` (Antigravity) is available for general web queries, though `WebSearch` was reported to error from inside subagents across two research-discovery sessions. The verified-reliable fallback for academic-paper discovery is the arXiv export API via `WebFetch` / `curl`:
  `http://export.arxiv.org/api/query?search_query=all:<terms>&max_results=N`
  returned usable results every time. Give discovery makers both `WebSearch`/`search_web` and the export-API path in their prompt so a search failure doesn't stall the maker.
