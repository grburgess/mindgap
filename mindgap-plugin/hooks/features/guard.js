// guard feature (F6): confirm destructive mindgap MCP calls via $.ui.ask.
// project .mcp.json serves the tools as mcp__mindgap__*, the plugin as
// mcp__plugin_mindgap_mindgap__*; guard both.
const PREFIXES = ['mcp__mindgap__mindgap_', 'mcp__plugin_mindgap_mindgap__mindgap_']
const OK = 'Confirm', NO = 'Cancel'

// tool name without its server prefix, or null for a tool that is not mindgap's
const bare = tool => {
  const p = PREFIXES.find(p => tool?.startsWith(p))
  return p ? tool.slice(p.length) : null
}

export const needsConfirm = e => {
  const t = bare(e.tool)
  return t === 'remove_node' || ((t === 'ingest' || t === 'add_node') && e.replace === true)
}

export function register(on, shared) {
  on('tool.call', async ($, e, next) => {
    if (!needsConfirm(e)) return next(e)
    const what = bare(e.tool) + (e.id ? ` ${e.id}` : '')
    let answer
    try { answer = await $.ui.ask(`Allow destructive mindgap ${what}?`, [OK, NO]) } catch { answer = NO }
    return answer === OK ? next(e) : { deny: `mindgap guard: user cancelled ${what}` }
  })
}
