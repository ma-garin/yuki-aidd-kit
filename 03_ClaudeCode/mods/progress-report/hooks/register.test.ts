import { expect, test } from 'claude-code/testing'

const LINE = '【進捗:順調 | 経過時間：2分（00:02） | 終了:00:10 | タスク数:1/3】'

// タイマーを 1 回だけ進め、会話欄に出た行を返す
const tick = async ($: any, on: any, status: string, run: () => unknown) => {
  const logs: string[] = []
  let periods = 0
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('clock.every', () => (periods++ === 0 ? { value: undefined } : { deny: 'end' }))
  on('session.info', () => ({ value: { transcriptPath: '/t.jsonl', state: { status } } }))
  on('process.run', run)
  on('ui.log', (_: any, e: any) => { logs.push(e.text); return { value: undefined } })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await new Promise<void>(r => setTimeout(r, 50))
  return logs
}
const answer = (exitCode: number, stdout: string, stderr = '') => () =>
  ({ value: { exitCode, stdout, stderr, isStdoutTruncated: false, isStderrTruncated: false } })

test('作業中に途切れたら会話欄に出す', async ($, on) => {
  expect(await tick($, on, 'busy', answer(0, LINE + '\n'))).toEqual([LINE])
})
test('作業していないときは出さない', async ($, on) => {
  expect(await tick($, on, 'idle', answer(0, LINE + '\n'))).toEqual([])
})
test('判定が動かないときは黙らない', async ($, on) => {
  expect((await tick($, on, 'busy', answer(1, '', 'boom')))[0]).toMatch(/動いていない.*boom/)
})
