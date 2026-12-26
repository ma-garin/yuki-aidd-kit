import type { Register } from 'claude-code'

// 判定と行の組み立ては hook と同じスクリプトに任せる（二重に出さない仕組みもそちらにある）
const REPORT = ['/bin/sh', '-c', 'exec python3 "$HOME/.claude/hooks/progress_report_gate.py"']

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    let lastError = ''
    $.clock.every(10_000, async () => {
      try {
        const { state, transcriptPath } = await $.session.info()
        if (state?.status !== 'busy' || !transcriptPath) return
        const { exitCode, stdout, stderr } = await $.process.run(REPORT, {
          stdin: JSON.stringify({ transcript_path: transcriptPath }),
        })
        if (exitCode !== 0) throw new Error(stderr.trim().split('\n').pop())
        lastError = ''
        if (stdout.trim()) $.ui.log(stdout.trim())
      } catch (err) {
        // 黙って止まらない。同じ失敗は 1 回だけ出す
        const text = `[progress-report] 自動の中間報告が動いていない: ${err}`
        if (text !== lastError) $.ui.log(text)
        lastError = text
      }
    })
    return next(e)
  })
}
