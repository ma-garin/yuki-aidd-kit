import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

// 判定と行の文面は progress_report_gate.py だけが持つ。ここは作業中 10 秒ごとに呼んで見える場所に出すだけ
const REPORT = ['/bin/sh', '-c', 'exec python3 "$HOME/.claude/hooks/progress_report_gate.py" band']
const line = atom({ plugin: 'progress-report', key: 'line' } as const, null)

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    let lastError = ''
    $.clock.every(10_000, async () => {
      try {
        const { state, transcriptPath } = await $.session.info()
        if (state?.status !== 'busy' || !transcriptPath) {
          await update($, line, () => null)
          return
        }
        const { exitCode, stdout, stderr } = await $.process.run(REPORT, { stdin: JSON.stringify({ transcript_path: transcriptPath }) })
        if (exitCode !== 0) throw new Error(stderr.trim().split('\n').pop())
        const report = JSON.parse(stdout) as { line: string; log: boolean }
        lastError = ''
        if (report.log) $.ui.log(report.line)
        await update($, line, () => report.line || null)
      } catch (err) {
        const text = `[progress-report] 自動の中間報告が動いていない: ${err}`
        if (text !== lastError) $.ui.log(text)
        lastError = text
        await update($, line, () => text)
      }
    })
    return next(e)
  })

  // ツール実行の行は折りたたまれて中の知らせが見えないので、折りたたまれない入力欄のすぐ上に出す
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const text = await read($, line)
    if (e.props.hasSurvey || !e.props.isWorking || text === null) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    return h(Box, null, h(Text, { bold: true }, text))
  })
}
