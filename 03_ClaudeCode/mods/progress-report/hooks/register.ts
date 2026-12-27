import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

// 判定と行の文面は progress_report_gate.py だけが持つ。ここは作業中 10 秒ごとに呼んで見える場所に出すだけ
const REPORT = ['/bin/sh', '-c', 'exec python3 "$HOME/.claude/hooks/progress_report_gate.py" band']
const CAP = [...REPORT.slice(0, 2), REPORT[2]!.replace(/band$/, 'cap')]
const SAID = [...REPORT.slice(0, 2), REPORT[2]!.replace(/band$/, 'said')]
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

  // 会話の記録は数秒遅れるので、担当の本文に進捗行が流れた時点で印を付ける。無いと、書いた直後のツールまで止まる
  on('turn.step', async function* ($, e, next) {
    if (e.agentId) return yield* next(e)
    let text = ''
    const stream = next(e)
    for (;;) {
      const step = await stream.next()
      if (step.done) return step.value
      if (step.value.kind === 'text') {
        text += step.value.text
        if (/【進捗:[^】]*】/.test(text)) {
          text = ''
          try {
            const { transcriptPath } = await $.session.info()
            const { exitCode, stderr } = await $.process.run(SAID, { stdin: JSON.stringify({ transcript_path: transcriptPath }) })
            if (exitCode !== 0) throw new Error(stderr.trim().split('\n').pop())
          } catch (err) {
            $.ui.log(`[progress-report] 報告した時刻を控えられない: ${err}`)
          }
        }
      }
      yield step.value
    }
  })

  // 1 つのコマンドが報告の間隔をまたがないよう、待つ時間を残り時間までにする。超えた分は Claude Code が裏で続ける
  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    if (e.agentId || e.run_in_background) return next(e)
    let ms: number | null = null
    try {
      const { transcriptPath } = await $.session.info()
      const { exitCode, stdout, stderr } = await $.process.run(CAP, { stdin: JSON.stringify({ transcript_path: transcriptPath }) })
      if (exitCode !== 0) throw new Error(stderr.trim().split('\n').pop())
      ms = (JSON.parse(stdout) as { ms: number | null }).ms
    } catch (err) {
      $.ui.log(`[progress-report] コマンドの待ち時間を区切れなかった: ${err}`)
    }
    // 入力を変えると auto モードの審査が 1 回やり直しになり、出し直しでまた変えると拒否が確定する。20 秒以内の超過は変えずに通す
    return next(ms === null || (e.timeout ?? 120_000) <= ms + 20_000 ? e : { ...e, timeout: ms })
  })

  // ツール実行の行は折りたたまれて中の知らせが見えないので、折りたたまれない入力欄のすぐ上に出す
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const text = await read($, line)
    if (e.props.hasSurvey || !e.props.isWorking || text === null) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    return h(Box, null, h(Text, { bold: true }, text))
  })
}
