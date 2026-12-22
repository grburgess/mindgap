// F7 routing: pure helpers that fold a flush's replies into ONE session capture node,
// titled by in-mod haiku (called inline in capture.js), raw on fallback.
export const PROMPT = 'Below are numbered assistant replies from one coding session. Output, one per line, no numbering: first a short title (max 80 chars) for the whole session, then one short title (max 80 chars) per reply, same order.\n\n'

export const routingRequest = (nodes) => ({
  model: 'haiku',
  prompt: PROMPT + nodes.map((n, i) => `${i + 1}. ${n.body}`).join('\n'),
  effort: 'low',
  timeoutMs: 20000,
})

const LAST_REPLY_MAX = 1500

// One node per flush (2026-12-22: one per reply made captures 30% of the graph and
// crowded recall). Haiku titles when answered with exactly 1 + one line per reply.
export function mergeSession(raw, r) {
  const lines = r?.isAnswered ? r.text.split('\n').map(s => s.trim()).filter(Boolean) : []
  const via = lines.length === raw.length + 1 ? 'haiku' : 'raw'
  const title = via === 'haiku' ? lines[0] : raw[0].title
  const turns = via === 'haiku' ? lines.slice(1) : raw.map(n => n.title)
  const last = raw[raw.length - 1].body
  const node = {
    ...raw[0],
    title: title.slice(0, 80),
    body: `Session capture, ${raw.length} replies:\n${turns.map(t => `- ${t.slice(0, 80)}`).join('\n')}\n\nLast reply:\n${last.slice(0, LAST_REPLY_MAX)}`,
  }
  return { nodes: [node], via }
}

export function register(on, shared) {}
