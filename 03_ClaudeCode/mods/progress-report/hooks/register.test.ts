import { expect, test } from 'claude-code/testing'

const LINE = '【進捗:順調 | 経過時間：2分（00:02） | 終了:00:10 | タスク数:1/3】'
const BAND = {
  plugin: 'progress-report', component: 'AbovePrompt', requestId: 'above-prompt', surface: 'terminal',
  props: { hasSurvey: false, isCollapsed: false, isWorking: true, maxRows: 10, bodyColumns: 120, scroll: { offset: 0, bodyRows: 10 }, view: {} },
} as const

// タイマーを 1 回だけ進め、会話欄に出た行と、入力欄のすぐ上の文字を返す
const tick = async ($: any, on: any, status: string, run: () => unknown, isWorking = true) => {
  const logs: string[] = []
  let periods = 0
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('clock.every', () => (periods++ === 0 ? { value: undefined } : { deny: 'end' }))
  on('session.info', () => ({ value: { transcriptPath: '/t.jsonl', state: { status } } }))
  on('process.run', run)
  on('ui.log', (_: any, e: any) => { logs.push(e.text); return { value: undefined } })
  on('ui.render', ($: any, e: any) => h($.ui.resolve(e).Text, null, 'engine'))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await new Promise<void>(r => setTimeout(r, 50))
  const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, isWorking } })
  const band = (await ui.find({ type: 'Text' }))?.text
  await ui.unmount()
  return { logs, band }
}
const answer = (exitCode: number, stdout: string, stderr = '') => () =>
  ({ value: { exitCode, stdout, stderr, isStdoutTruncated: false, isStderrTruncated: false } })
const report = (log: boolean) => answer(0, JSON.stringify({ line: LINE, log }) + '\n')

test('間隔を超えたら、入力欄の上と会話欄の両方に出す', async ($, on) => {
  expect(await tick($, on, 'busy', report(true))).toEqual({ logs: [LINE], band: LINE })
})
test('間隔の途中でも、入力欄の上には出し続ける', async ($, on) => {
  expect(await tick($, on, 'busy', report(false))).toEqual({ logs: [], band: LINE })
})
test('作業していないときは出さない', async ($, on) => {
  expect(await tick($, on, 'idle', report(true))).toEqual({ logs: [], band: 'engine' })
})
test('作業が終わった直後に、前の行を残さない', async ($, on) => {
  expect((await tick($, on, 'busy', report(false), false)).band).toBe('engine')
})
test('判定が動かないときは黙らない', async ($, on) => {
  const { logs, band } = await tick($, on, 'busy', answer(1, '', 'boom'))
  expect(logs[0]).toMatch(/動いていない.*boom/)
  expect(band).toBe(logs[0])
})

// Bash を 1 回呼び、下へ渡った timeout を返す
const passed = async ($: any, on: any, input: object, run: () => unknown) => {
  let seen: unknown
  on('session.info', () => ({ value: { transcriptPath: '/t.jsonl' } }))
  on('process.run', run)
  on('ui.log', () => ({ value: undefined }))
  on('tool.call', { tool: 'Bash' }, (_: any, e: any) => { seen = e.timeout; return { result: '' } })
  await $.tool.call({ tool: 'Bash', command: 'true', ...input })
  return seen
}
test('コマンドの待ち時間を、報告までの残りに縮める', async ($, on) => {
  expect(await passed($, on, { timeout: 600_000 }, answer(0, '{"ms": 40000}'))).toBe(40_000)
})
test('もともと短い待ち時間は延ばさない', async ($, on) => {
  expect(await passed($, on, { timeout: 9_000 }, answer(0, '{"ms": 40000}'))).toBe(9_000)
})
test('待ち時間の指定が無く、既定の 2 分が残りに収まるなら、入力を変えない', async ($, on) => {
  expect(await passed($, on, {}, answer(0, '{"ms": 290000}'))).toBe(undefined)
})
test('待ち時間の指定が無くても、残りが 2 分より短ければ縮める', async ($, on) => {
  expect(await passed($, on, {}, answer(0, '{"ms": 95000}'))).toBe(95_000)
})
test('縮めた値での出し直しは、残りが少し減っていても変えない', async ($, on) => {
  expect(await passed($, on, { timeout: 95_000 }, answer(0, '{"ms": 80000}'))).toBe(95_000)
})
test('残り時間が分からなくても、コマンドは実行する', async ($, on) => {
  expect(await passed($, on, { timeout: 9_000 }, answer(1, '', 'boom'))).toBe(9_000)
})

// 本文を流し、報告の印を付けた回数と、画面へ流れた文字を返す
const spoken = async ($: any, on: any, pieces: string[], agentId?: string) => {
  let marks = 0
  on('session.info', () => ({ value: { transcriptPath: '/t.jsonl' } }))
  on('process.run', (_: any, e: any) => { if (/said$/.test(e.argv[2])) marks++; return answer(0, '')() })
  on('turn.step', async function* (_: any, e: any) {
    for (const text of pieces) yield { kind: 'text', index: 0, text }
    return { turnId: e.turnId, index: e.index, answer: pieces.join(''), toolUses: [], stopReason: 'end_turn', usage: null }
  })
  let shown = ''
  for await (const c of $.turn.step({ turnId: 't', index: 0, model: 'm', messageCount: 1, ...(agentId ? { agentId } : {}) })) shown += c.text
  return { marks, shown }
}
test('本文に進捗行が流れたら、報告の印を 1 回付け、本文はそのまま流す', async ($, on) => {
  expect(await spoken($, on, [LINE.slice(0, 9), LINE.slice(9), '\n続き'])).toEqual({ marks: 1, shown: LINE + '\n続き' })
})
test('進捗行でない本文には印を付けない', async ($, on) => {
  expect(await spoken($, on, ['読みます。'])).toEqual({ marks: 0, shown: '読みます。' })
})
test('委譲先が書いた進捗行は、利用者に見えないので数えない', async ($, on) => {
  expect((await spoken($, on, [LINE], 'a1')).marks).toBe(0)
})
