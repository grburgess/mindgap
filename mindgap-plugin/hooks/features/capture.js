// capture feature: collect turn answers as candidates; flush them to the graph via `mindgap ingest -`
// on /mm flush, SessionEnd and PreCompact, folded into ONE node per flush (routing.js): haiku
// session title + one line per reply, raw on fallback.
import { routingRequest, mergeSession } from './routing.js'

const BY = 'mod:capture'
const ARGV = ['mindgap', 'ingest', '--by', BY, '-']
const summarize = (text) => text.replace(/\s+/g, ' ').trim().slice(0, 80)

export function collectCandidate(shared, e) {
  if (e.agentId || e.reason !== 'answer' || !e.answer?.trim()) return
  shared.captureCandidates.push({
    id: `capture-${e.turnId}`,
    title: summarize(e.answer),
    body: e.answer,
    type: 'capture',
    confidence: 0.5,
    created_by: BY,
  })
}

// After the CLI call: requeue on failure, count on success.
function settle(shared, nodes, r) {
  if (r.exitCode !== 0) { shared.captureCandidates.unshift(...nodes); return { flushed: 0, error: r.stderr } }
  shared.counters.ingested += 1   // one session node per flush
  return { flushed: nodes.length }
}

// Empties the queue before the CLI call (idempotent); empty queue -> no call, undefined.
async function flush($, shared) {
  const raw = shared.captureCandidates.splice(0)
  if (!raw.length) return undefined
  let routed
  try { routed = await $.model.complete(routingRequest(raw)) } catch { routed = undefined }
  const { nodes, via } = mergeSession(raw, routed)
  const out = settle(shared, raw, await $.process.run(ARGV, { stdin: JSON.stringify({ nodes }) }))
  if (out.flushed) $.ui.toast(`mindmap: captured ${out.flushed} replies as 1 node`)
  return { ...out, via }
}

export function register(on, shared) {
  on('turn.complete', async ($, e, next) => { collectCandidate(shared, e); return next(e) })

  on('classic.SessionEnd', async ($, e, next) => {
    await flush($, shared)
    return next(e)
  })
  on('classic.PreCompact', async ($, e, next) => {
    await flush($, shared)
    return next(e)
  })

  on('command.run', { command: 'mm' }, async ($, e, next) => {
    if ((e.args || '').trim().split(/\s+/)[0] !== 'flush') return next(e)
    const out = await flush($, shared)
    if (!out) return { text: 'flushed: 0' }
    return { text: out.flushed ? `flushed: ${out.flushed} replies -> 1 node (${out.via})` : `flush failed: ${out.error || 'unknown'}` }
  })
}
