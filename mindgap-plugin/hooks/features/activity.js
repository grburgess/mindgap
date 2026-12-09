// activity feature: spinner suffix with graph counters + toast on MCP ingest/add_node.
// (capture flush and /todo toast inline where they ingest.)
import { shared as state } from '../shared.js'

// project .mcp.json serves the tools as mcp__mindgap__*, the plugin as
// mcp__plugin_mindgap_mindgap__*; count both.
const PREFIXES = ['mcp__mindgap__mindgap_', 'mcp__plugin_mindgap_mindgap__mindgap_']

export const activityText = () =>
  ` · mindmap: ${state.counters.recalled} recalled · ${state.counters.ingested} ingested`

export function register(on, shared) {
  on('ui.render', { component: 'Spinner' }, ($, e, next) =>
    next({ ...e, props: { ...e.props, suffix: activityText() } }))

  for (const p of PREFIXES) for (const t of ['ingest', 'add_node']) {
    on('tool.call', { tool: p + t }, async ($, e, next) => {
      const r = await next(e)
      if (!r?.isError) {
        state.counters.ingested += 1
        $.ui.toast(`mindmap: ingested (${state.counters.ingested} this session)`)
      }
      return r
    })
  }
}
