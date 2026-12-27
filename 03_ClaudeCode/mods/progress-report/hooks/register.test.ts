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
