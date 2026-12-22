import { test, expect } from 'claude-code/testing'

const turn = (n: number) => ({ reason: 'answer', answer: `answer ${n}  text`, turnId: `t${n}`, durationMs: 1, isAborted: false }) as any

function stubs(on: any, calls: any[], { exitCode = 0, model = { isAnswered: false, reason: 'api-error' } as any } = {}) {
  on('process.run', async (_$: any, e: any) => { calls.push({ argv: [...e.argv], stdin: e.init?.stdin }); return { value: { exitCode, stdout: '', stderr: exitCode ? 'boom' : '' } } })
  on('model.complete', async () => ({ value: model }))
  on('turn.complete', async () => ({ text: '' }) as any)
  on('ui.toast', async () => ({ value: undefined }) as any)
  on('classic.SessionEnd', async () => ({}) as any)
  on('classic.PreCompact', async () => ({}) as any)
}
const ingests = (calls: any[]) => calls.filter(c => c.argv[1] === 'ingest')

test('3 turns then /mm flush ingest ONE session node; second flush makes no call', async ($, on) => {
  // 2026-12-22: one node per reply made captures 30% of the graph and 5 of 6 recall hits
  const calls: any[] = []
  stubs(on, calls)
  for (const n of [1, 2, 3]) await $.turn.complete(turn(n))
  const r: any = await $.command.run({ command: 'mm', args: 'flush' } as any)
  expect(ingests(calls).length).toBe(1)
  expect(ingests(calls)[0].argv).toEqual(['mindgap', 'ingest', '--by', 'mod:capture', '-'])
  const nodes = JSON.parse(ingests(calls)[0].stdin).nodes
  expect(nodes.length).toBe(1)
  expect(nodes[0].id).toBe('capture-t1')
  expect(nodes[0].type).toBe('capture')
  expect(nodes[0].title).toBe('answer 1 text')
  for (const n of [1, 2, 3]) expect(nodes[0].body).toContain(`- answer ${n} text`)
  expect(nodes[0].body).toContain('Last reply:\nanswer 3  text')
  expect(r.text).toBe('flushed: 3 replies -> 1 node (raw)')
  const r2: any = await $.command.run({ command: 'mm', args: 'flush' } as any)
  expect(ingests(calls).length).toBe(1)
  expect(r2.text).toBe('flushed: 0')
})

test('haiku gives the session title (line 1) and one line per reply', async ($, on) => {
  const calls: any[] = []
  stubs(on, calls, { model: { isAnswered: true, text: 'Session S\nTitle A\nTitle B\n', usage: {} } })
  await $.turn.complete(turn(1)); await $.turn.complete(turn(2))
  const r: any = await $.command.run({ command: 'mm', args: 'flush' } as any)
  const node = JSON.parse(ingests(calls)[0].stdin).nodes[0]
  expect(node.title).toBe('Session S')
  expect(node.body).toContain('- Title A\n- Title B')
  expect(r.text).toBe('flushed: 2 replies -> 1 node (haiku)')
})

test('haiku answer with the wrong line count falls back to raw', async ($, on) => {
  const calls: any[] = []
  stubs(on, calls, { model: { isAnswered: true, text: 'only one line', usage: {} } })
  await $.turn.complete(turn(1)); await $.turn.complete(turn(2))
  await $.command.run({ command: 'mm', args: 'flush' } as any)
  expect(JSON.parse(ingests(calls)[0].stdin).nodes[0].title).toBe('answer 1 text')
})

test('subagent and non-answer turns are skipped; SessionEnd with empty queue makes no call', async ($, on) => {
  const calls: any[] = []
  stubs(on, calls)
  await $.turn.complete({ ...turn(1), agentId: 'a1' })
  await $.turn.complete({ ...turn(2), reason: 'aborted' })
  await $.classic.SessionEnd({ reason: 'other' } as any)
  expect(ingests(calls)).toEqual([])
})

test('SessionEnd and PreCompact flush; failed ingest requeues', async ($, on) => {
  const calls: any[] = []
  stubs(on, calls, { exitCode: 1 })
  await $.turn.complete(turn(1))
  await $.classic.SessionEnd({ reason: 'other' } as any)
  expect(ingests(calls).length).toBe(1)
  await $.classic.PreCompact({ trigger: 'auto', custom_instructions: null } as any)
  expect(ingests(calls).length).toBe(2)
  expect(JSON.parse(ingests(calls)[1].stdin).nodes[0].id).toBe('capture-t1')
})
