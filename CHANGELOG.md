# CHANGELOG — yuki-aidd-kit

版の真実源は `VERSION`（git tag `vX.Y.Z` と対応）。新しい版が上。README には版歴を置かない（7.0.0 で分離）。
各版の作業台帳は `05_プロジェクト管理/ロードマップ.md`（マイルストーン M1〜）、残課題は `06_保守者向け/01_内部仕様/09_指摘事項.md`。

## 未リリース

- **fix: 推測で書いた進捗行を報告に数えない（2026-12-27）**: 担当が時刻を推測して書いた 3 本が、どれも本文の報告に数えられていた。`metering.py` か hook が出した行の写しで、時刻も 1 分以内で合うものだけを数える。あわせて、計測が無いときの自動の行は、見積を始めた時刻か閉じた時刻から数える（前の作業の 21 分が次の作業の経過時間として出ていた）
- **feat: 進捗の 1 行に見積時間を出す（2026-12-27 利用者の指示）**: 【進捗:…】の経過時間の次に「見積時間：N分」を足した。`metering.py mid` の行と、計測が無いときの自動の行の両方。見積が読めないときは「未計測」
- **fix: 長いコマンドを、報告を書く時間を残して区切る（2026-12-27）**: 待ち時間を上限の 5 秒前まで使わせていたため、裏に回してから担当が書くまでの間に上限 120 秒を 10 秒超えた（実際の会話で計測）。25 秒前に区切る。待ち時間を変える必要が無いコマンドの入力は変えない（変えると auto モードの審査がやり直しになり、push などが 1 回拒否されていた）
- **fix: 経過の起点を会話ごとに分ける（2026-12-27）**: `tool-timer.py` の記録は同じ置き場の全会話で 1 ファイルだったため、別の会話の発言で経過が 0 に戻り、12 分の作業を 1 分・過大見積と判定して見積の補正値まで下げていた。起点・実行中のツールは `state/tool-time-<会話 id>.json` に分け、予実の履歴だけ `tool-time.json` に残す。記録を直接読む `constitution-gate.py` も合わせた。回帰 2 件を追加
- **fix: 本文に中間報告を書くまで、次のツールを始めさせない（2026-12-27 利用者の指示）**: 書く行を渡すだけでは、担当が書かずに先へ進めた。本文の報告から間隔の 2/3 を過ぎたら `tool-timer.py pre` がツールを始めさせず、書く行を渡す。1 行書けば再開する。会話の記録は数秒遅れるので、本文に行が流れた時点で mod が印を付け、20 秒だけ報告とみなす（要約に変わった行は、その後で数えなくなる）。1 つのコマンドが間隔をまたがないよう、mod「progress-report」が Bash の待ち時間を残り時間までに縮める（超えた分は Claude Code が裏で続け、途中で切れない）。委譲先・裏で走らせるコマンドは対象外
- **fix: 本文の中間報告が途切れる前に、担当へ書く行を渡す（2026-12-27 利用者の指示）**: 自動の行は画面にだけ出て担当（モデル）に届かず、担当自身の報告が間隔を超えていた。ツールが終わるたびに本文の報告からの経過を測り、間隔の半分を過ぎたら `tool-timer.py post` が進捗行を `additionalContext` で担当へ渡す。委譲先には渡さない
- **fix: 本文だけに書いた見積でも、長い会話で報告間隔を保つ（2026-12-27）**: 見積の行が読む範囲（記録の末尾 4 MB）の外へ流れると、`metering.py` に登録していない会話は間隔が 300 秒に戻っていた。`progress_report_gate.py` が読めた見積を会話ごとに控え、終了行が出るまで使う
- **fix: 中間報告を入力欄のすぐ上に出し続ける（2026-12-27 重大インシデント）**: 進捗行を hook の `systemMessage` で出していたが、ツール実行の行ごと折りたたまれて利用者には見えていなかった。しかも記録に残るだけで「報告済み」と数え、見える経路（タイマー）の補いまで止めていた。mod「progress-report」が作業中は入力欄のすぐ上に最新の行を出し続け、間隔ごとに会話欄にも残す。間隔は経路ごとに数え、本文・ツール出力・hook の記録は報告に数えない。タイマーが動いていない会話は、次の発言のときに画面で知らせる。引数なしの `metering.py mid` は状態を保存しない（同時に走る `begin`・`end` を古い値で上書きしない）
- **fix: 見積が見つからなくても作業を止めず、画面に出す（2026-12-26 利用者の指示）**: 作業途中の本文は会話の記録で要約に変わるため、見積を書いても `instruction-guard.py` が見つけられず、止め続けていた。deny をやめ、指示ごとに 1 回「見積が未提示です」を `systemMessage` で出す。読み直しの待ち（最大 1.5 秒）も初回だけにした
- **fix: 中間報告は「画面に出した行」だけを数え、見張りが書き換わったら画面で知らせる（2026-12-26 重大インシデントの恒久対応の続き）**: ツールの出力に行があるだけで報告済みに数える例外が、2026-12-20 に導入先のファイルだけへ足され、6 日間気づけなかった。`progress_report_gate.py` は hook が画面に出した記録だけを報告に数える。`install.sh` が見張り 4 ファイルの控え（`~/.claude/progress-report.pin`）を作り、控えとの違い・配線の欠けを、発言のたびと自動の行で画面に出す。待ちの間のタイマーが動いていない会話でも、そのことを出す。長い会話で見積の行が読む範囲（記録の末尾 4 MB。実測で約 18 分ぶん）から流れても、`metering.py` が保存した見積で間隔を決める
- **fix: 中間報告が途切れたら、止めずに進捗行を自動で画面へ出す（2026-12-26 重大インシデントの恒久対応）**: 作業途中の本文は会話の記録で要約に変わり【進捗:】行が消えるため、報告が画面に出ないまま作業が続いていた。ツールの deny をやめ、間隔を超えたら `progress_report_gate.py` が行を作って `systemMessage` で出す。長いコマンド・待ちの最中は `03_ClaudeCode/mods/progress-report` のタイマーが同じ判定を呼ぶ。計測が始まっていない会話でも経過時間を出す。`metering.py` は状態をセッションごとに分け（別の会話の終了で進捗行が出なくなっていた）、`reest` と、最後のタスク番号を使う引数なしの `mid` を追加
- **feat: ステータスラインの 5 行目以降に稼働中の担当を 1 本 1 行で出す（2026-11-14 利用者の指定）**: `担当 opus·medium 回帰全体 19:09〜 見積6分 経過2分 2/5` の形で起動の早い順。effort・名前・見積は担当票 `[担当票 name=.. effort=.. 見積=N分]`、進捗は最後の `【担当進捗 k/n`。1 行目の `担当 opus1 sonnet2` は廃止。稼働中＝最終更新 120 秒以内、または最後が未完了の tool_use で 30 分以内。1 行目は `モデル effort ｜ 作業フォルダ名 ｜ 〜HH:MM ｜ 文脈 N万 ｜ 今日 ¥x｜本件 ¥y ｜ guard×n` に固定（フォルダ名を戻し、cache を削除、文脈は常時。25 万以上は `☆文脈 N万 → /clear`）。回帰を追加・置換
- **fix: 無報告ゲートの上限に下限 60 秒を付けた（2026-11-14 利用者の指定）**: 上限は「最初の見積の分×60÷5 秒」のままだが、60 秒を下回らない（見積 1 分→12 秒、3 分→36 秒では 1 回のツール実行より短く、守れない停止になるため）。見積 5 分以上は従来どおり 1/5。回帰 4 件を追加
- **fix: 見積の書式「見積：N分（HH:MM）」と中間報告の間隔（見積の分×60÷5 秒）に hook と規約を合わせた（2026-11-14 利用者の指定）**: instruction-guard が新書式を完了予定つきとして受ける（全角半角・従来2書式も可。時刻なしは従来どおり deny）。prompt-priority の注入文、constitution-gate の無報告上限（見積なしは従来の 180 秒）、A-2・A-2a・H-0・CLAUDE.md・配布用 AGENTS.md を更新
- **feat: ステータスライン 1 行目に信号を追加（2026-11-14 利用者の指定）**: 完了予定 `〜HH:MM`（超過時 `超過+N分`）・稼働中の担当のモデル内訳・同じ hook の停止 2 回以上・文脈 25 万以上の `/clear` 促し。料金は `今日 ¥x｜本件 ¥y` に変更（$・直近を廃止）。会話記録は末尾 256KB だけ読む
- **fix: ステータスラインから作業フォルダ名を外し、statusline.sh を bash 3.2 で動くようにした（2026-11-14 利用者の指定）**: `printf '%(%s)T'`（bash 4.2 以降専用）を `date +%s` に置き換え、macOS 標準の bash で 1 行目が空になる不具合を解消。statusline.py の代替表示もフォルダ名を出さない。回帰テストを追加
- **docs: スキル棚卸し（2026-11-14）**: done-gate・test-automation・e2e-cycle・qa-review-standards・test-strategy・code-doc-search の description に「どれをいつ使うか」を追記。sdd-ecc-workflow の description を YAML として正しく読める形（クォート）に修正
- **chore: kit 版 handoff スキルの配布を停止**（外部版 mattpocock/skills の handoff を使う。install の cp で上書きされるのを防ぐ）。Codex 用スキルを再生成
- **feat: kit 外のグローバルスキル 54 件を `00_導入/01_インストール/external-skills.json` に登録**（出所・導入コマンド・sha256・置き場・退役名）
- **feat: `doctor.py` に D9「外部スキルの一致」を追加**（未登録・欠落・改変・退役名の残存・リンク切れを WARN。件数「検査 n／マニフェスト m」を表示。`--home` で差し替え可）

## Ver.8.7.0（2026-11-10）— kit の自己強化（誤判定の解消と CI 全収録・M25）

- **fix: instruction-guard の誤 deny を解消**（2026-11-10）: 主因は見積の正規表現が A-2a の開始計測行（`【見積：N分 | 開始:… | 終了:HH:MM | …】`）を受けなかったこと。計測行も見積として受ける。加えて、本文が PreToolUse 時点で transcript に未反映の競合に備え、estimate で deny する前に最大 1.5 秒の再読込をしてから判定する。分だけの見積・終了時刻の無い計測行・見積なしは従来どおり deny
- **fix: constitution-gate の Bash 誤判定**（2026-11-10）: 保護名を含むコマンドは、既知の読み取り専用コマンドを `;` `&&` `||` `|` で並べただけと構文的に確定したときだけ許可（許可リスト方式）。リダイレクト全種（`>!` 等）・展開・`rg --pre`・`git --output`・`find -fprint*` 等は判別不能として deny。origin/main の判定と同じ入力群で突き合わせ、deny→allow の逆転は意図した誤検知 3 件のみ
- **fix: macOS で赤だった既存回帰テスト**（2026-11-10）: bash 3.2 が `$VAR（` の全角文字を変数名に含める問題（security-scan.sh・テスト 2 本を `${VAR}` に）、pw-spec-lint.py の docstring の無効エスケープ警告、BSD sed の `-i`、plugin.json の版、Codex スキル生成物の更新漏れ
- **ci: 回帰テストを `run-all.sh` 経由で全 29 本実行**（2026-11-10）: `06_保守者向け/03_回帰テスト/run-all.sh` が glob で全本を走らせ「実行本数／発見本数」を出力。check-docs に「CI 未収録の回帰テスト」検査を追加
- **chore: 版を 8.7.0 に揃えた**（2026-11-10）: VERSION・CHANGELOG 見出し。CHANGELOG 冒頭の旧パスを現行に修正
- **docs: `学んだこと.md` の Try 更新**（2026-11-10）: 2026-11-03 インシデントの Try を機械化済み／ロードマップ送りに仕分け
- **docs: ロードマップに次マイルストーン M25 を追加**（2026-11-10）


- **fix: 完了予定の無い見積を instruction-guard が deny**（2026-11-07）: `見積：N分` だけの応答では作業を止める。`見積：N分（完了予定 HH:MM）`／`見積: N分（HH:MM 完了予定）` のみ通す。従来の notify（注入のみ）では守られなかったため deny に変更
- **fix: ステータスラインに他セッションの進捗が混入する**（2026-11-07）: `progress.json` が全セッション共有のため、`done` を呼ばずに終わった作業の ⏱ が無関係なセッションに出続けた。`progress.py start` が `session` を記録し、`statusline.py` は入力の `session_id` と一致するときだけ進捗を出す。speed-harness H-8・04_コマンドとフック.md を更新
- **憲法ゲート `hooks/constitution-gate.py`**（2026-11-03 の最悪インシデント: 見積欠落 3 回・無報告 7〜11 分 2 回への恒久対策。「指示」でなく「制御」）: PreToolUse（配列の先頭）で、コーディング指示後に `見積：N分` 行が無い／最後の報告から 180 秒超／停止 file への操作 を deny し、違反 1 回で `.claude/constitution-stop` を書いて全ツール停止。Stop で委譲先の走行中・区間未了の離席を block。解除は保守者が端末で file を消し `学んだこと.md` に記録するまで不可（解除の環境変数は無い）。時刻は hook の壁時計、入力不正・例外は deny。回帰テスト 47 ケース（ミューテーション 6 種検出）。リポジトリ直下に `CLAUDE.md`（憲法と hook 未導入環境の規約）。ADR: `06_保守者向け/02_設計判断の根拠/constitution-gate.md`
- **見積・計測表示の規約を A-2/A-2a に一本化**（保守者が B 書式を選択 2026-11-03）: 3 系統あった書式（`見積: N分（HH:MM 完了予定）`／`見積：N分`＋【見積|実測|開始|終了|記録】／計測 3 行）のうち B を真実源にし、speed-harness・AGENTS.md.template・work-metering・運用モード・INDEX・hook 3 本（prompt-priority・instruction-guard・reply-language）を参照に置換。H-0 の「途中報告しない」を A-2a（中間行で 3 分以上の無報告を作らない）に合わせた。ADR: `06_保守者向け/02_設計判断の根拠/estimate-format-single-source.md`
- **ハッカソン水準への引き上げ（第1波）**: README 冒頭を価値命題＋差別化4点＋30秒導入に書き換え、`README.en.md`・`LICENSE`（MIT）・`CONTRIBUTING.md` を追加。`.claude-plugin/`（plugin.json・marketplace.json・hooks.json）で `/plugin marketplace add ma-garin/yuki-aidd-kit` → `/plugin install` の1コマンド導入（`claude plugin validate` 合格。statusLine・env は plugin では配れないので install.sh は併存）。`02_共通/ツール/evidence.py` が見積校正・est.py 精度・hook 判定（override÷(deny+warn)＝誤検知率の目安）・E2E 通過率を1つの Markdown に出す。回帰テスト test-hooks.sh の既存 FAIL 18 件を解消（深い入れ子 JSON が Python 3.13 で素通りしていた実装バグ 6 件、`.git/config` へのリダイレクト素通り 1 件、pre-commit の `KNOWN=` 形式の読み漏れ、statusline の環境依存 3 件、Σ・ctx・5h・7d 表示は 2026-10-06 保守者指定の「出さない」に test を合わせた）
- **文書整合検査 NG 92 → 0**: 構成品目目録の行数 27 件を実測に更新し目録漏れ 50 件を追記、INDEX の参照コスト・参照切れ・ケース数を実態に、work-metering／work-report-html に「使わない場面」「次に渡す先」、新規 rules 2 本に `paths` を付与。常時読込の合計が 108 行 > 100 だったため speed-harness H-2 の環境チートシート本体を `02_共通/ひな形/環境チートシート.md` へ分離（66 → 49 行。規律の文言は変えていない）
- **note 連載「AIDD × QA メモ」1〜5 の提案を組み込み（第2波）**: `rules/quality-decision.md`（品質制御ループ6段階・停止/再開条件を対で・保留条件・AI の報告への3質問・自律レベル L0〜L5 と止め方・指示と制御の使い分け・hook の素通りは「合格」ではない）、`rules/evidence-citation.md`（根拠3種類・引用前の4確認・数字は条件ごと）、`ひな形/品質判断カード.md`＋`/quality-card`。`oracle-lint.py`（実装を写した期待値 NG・要求ID無し／境界値±1無し WARN）・`mutate-quick.py`（境界・定数±1・==/!=・条件反転の簡易ミューテーション。必ず復元）・`passk.py`（k 回実行の pass@k / pass^k と揺れたテスト）。hook `config-snapshot.py`（モデル・指示ファイル・settings の構成を記録し、変わったら「確認セットを通し直す」を注入）・`block-deps.py`（新規依存の追加は承認が要る。`AIDD_DEPS_OK=1`。配線差分は `06_保守者向け/01_内部仕様/settings-patch-config-deps.md`、適用は保守者）。`evidence.py --acceptance` で検収証跡3点（ゲート結果・構成の記録・実行の証跡）。回帰テスト 4 本（evidence 39・oracle-tools 22・config-deps 29・plugin-manifest 106）を kit-ci.yml に追加
- **応答ルール検査 `hooks/reply_rules.py` を追加**（保守者の応答規約の機械判定）: R1 判定調の締め（構いません・十分です・大丈夫です等）／R2 結論・要約ラベル／R3 開いた質問（どうしますか等）／R4 Before/After 表の無い変更報告／R5 タメ口。コードブロック・引用は対象外。`reply-language.py` が Stop で R1・R2・R3・R5 を差し戻す（R4 は完了報告での誤検知が多いため既定は集計のみ。`AIDD_REPLY_LINT_RULES` で変更、`AIDD_REPLY_LINT_OK=1` で解除し hook-decisions.log に残す）。`reply_rules.py stats <transcript.jsonl>…` で規則別の違反率を集計（QA4AI の評価素材）。`test-hooks.sh` に 12 ケース
- **`est.py weekly [日数]` を追加**: 直近N日（既定7）の種別別 件数・比の中央値・範囲外件数と、範囲外の各件（日時・種別・見積・実測・比・過大/過小）を出す。判定は spec §0 と同じ（5分以上は 0.67〜1.5、5分未満は ±1分）。`AIDD_EST_DIR` で記録先を差し替え可（回帰テスト用）。`test-hooks.sh` に 4 ケース
- `work-metering` スキルを追加（03_ClaudeCode・04_Codex）。見積・中間・完了の計測行と予実の校正を Codex でも同じ書式で出す。`scripts/metering.py` は tool-timer.py の履歴を共有
- `block-protected.py` を撤去（保守者の指示。利用者の意図した設定変更まで止めていた）
- `statusline.py` から 1 応答あたり出力（`出力…/t`）と連動する ⚠ を削除
- **外部リポジトリ照合からの取り込み（t3code・openrig・mattpocock/skills）**: `block-destructive.py` が `pkill`・`killall`・`pgrep … | kill`・`kill $(pgrep …)` を deny（名前・パス一致は他セッションと自分自身を巻き込む。代替は記録した PID かポート）。`functional-integrity.md` に「入口をすべて踏む・足したら戻す手段も作る」、`work-order.md` に返却時の状態 4 行（状態／閉じる条件／次の担当／証跡）、`CURRENT_STATE.md` に「再開できるか」節、`context-compression` に区切りの決定木（続ける／clear／引き継ぎ／サブエージェント／compact）、`gate-agent.md` に各役のレビュー前提 5 行（確信度 60 未満は判定しない）。`test-hooks.sh` に 9 ケース追加
- **外部リポジトリ照合からの取り込み 第2弾（動画の10リポジトリ全件）**: 照合済み4件の残りと未照合6件（hyperframes・openGym・Agent-Reach・AnyPS5・cursor/plugins・text-to-cad）から採用分を一括で取り込み。不採用分は `06_保守者向け/02_設計判断の根拠/out-of-scope/` に理由つきで記録
  - hook: 観測1行の記録と圧縮・再開時の再注入（`observe.py`・`session-context.py`）、同一ファイル再読の警告（`pre-read-guard.py`）、完了条件まで反復する `ralph-stop.py`＋`/ralph`・`/cancel-ralph`、`session-summary.sh` の要約項目
  - ツール: `check-handoff.py`・`pack-context.py`・`check-version.py`・`doctor.py`・skill 定義検査・`llms-txt.py`・`check-layers.py`、`build_codex_skills.py` の manifest 照合
  - スキル・コマンド: handoff・skill-guide・ai-trend-research・advisor、`/grill`・`/wait-what`・`/agent-ready`、retro に「学び→編集先」の段
  - 規則・ひな形: 根拠の出所・外部テキストは信頼しない・本番データは複製して試験・実物で確かめる・文章と文書の型・設計原則・介入の段階・レビューの釣り合いと証跡の基準・テスト規約・PR 規約・暫定スタブ一覧・用語集・トリアージ票・スコープ判断

## Ver.8.6.0（2026-09-24）— 文脈と記録・デザイン検査の a11y・テストの検出力（M30）

hook の deny・警告が誤検知かどうかを測る手段が無く、圧縮・再開の直後に `CURRENT_STATE.md` の制約が読まれず要約から落ちたまま戻らなかった。`adr-to-rules.py`・`cite-check.py` は生成先の paths が0件一致でも参照切れでも気づかず、statusline は文脈量・5時間/7日の使用率を見る手段が無かった（B-29）。デザイン検査は alt・label・`lang`・コントラスト比を見ておらず、AI にありがちな装飾グラデーション・絵文字アイコンを通していた。74観点にキーボード・支援技術の観点が0件だった（B-30）。E2E は回をまたぐ揺れ（flaky）と前回からの回帰が見えず、生成テストは固定待ちやCSS/XPathセレクタを防ぐ手段が無く、assertの削除やskipの追加でテストが緑のまま弱体化しても検知できなかった（B-31）。全件走査の採用テーマから3塊を並列実装し統合した。

- **hook の deny・警告を `.claude/hook-decisions.log` に記録**: `secret_patterns.py` に共通関数 `log_decision` を追加し、block-destructive・block-protected・pre-read-guard・pre-write-check・skill-scan・reply-language の deny/block/warn のたびに時刻・hook・理由（40字）・対象（60字。**秘密値は伏字**）を JSONL へ追記。書けなくても止めない（fail-open）。`token_report.py --hooks` で hook 別の deny/warn 件数と `AIDD_*_OK` 等で解除した回数（誤検知の目安）を集計
- **新規 `hooks/session-context.py`（SessionStart。matcher `compact|resume` のみ、`startup` は対象外）**: `CURRENT_STATE.md`（無ければ `.claude/CURRENT_STATE.md`）の「現在の作業」「制約」「次の一手」節から合計12行以内を additionalContext で再注入。最終更新から30日超は「古い（日付）」を先頭に付ける。ファイル無しは無出力。配線3経路（`hooks/settings.json`・`export-project.sh` ヒアドキュメント・キット自身の `.claude/settings.json` はパッチを別途保守者が適用）
- **`verify.sh` に導入先の参照検査を追加**: `.claude/rules/*.md` の frontmatter `paths:` の各 glob が0件一致なら WARN、`CLAUDE.md`・`AGENTS.md` 内の `@path`／`` `path` `` 参照が実在しなければ NG（新しいツールは作らず既存を拡張。重複段落・MEMORY.md は対象外）
- **`statusline.py` に文脈量と使用率**: 入力 JSON に `context_window`・`rate_limits` があれば「ctx 38%」「5h 72%（14:20）」を末尾に付ける（**無ければ何も足さない**。合成しない）。5時間の使用率が80%以上で `⚠` を付ける（止めない）
- **`check_design.py` に a11y（D20〜D25）と AI 既定意匠 WARN（D26・D27）**: D20 `alt` 抜け（`alt=""` は許可）／D21 入力欄のラベル無し／D22 `<html lang="ja">` 抜け／D23 空のボタン・リンク／D24 見出しレベルの飛びを WARN／D25 文字色×背景色のコントラスト比不足（本文4.5:1・大きい文字/UI部品3:1未満で NG、ライト・ダーク両方）。新規 `02_共通/ひな形/ui/contrast-pairs.md` に対の表（`--color-text`×`--color-bg` 等）。D26 装飾グラデーション・D27 絵文字アイコンは WARN（`--baseline` 対象外）。全新規則とも出荷物（`02_共通/ひな形/ui`）・`01_利用者向け資料/90_サンプル/図書貸出/` は NG=0 のまま
- **`uiux_review/references/viewpoints.md` に観点6件を追加（74→80、新設カテゴリ「キーボードと支援技術」）**: Tab順・フォーカスの可視・Esc で閉じる・矢印でリスト移動・スクリーンリーダの読み上げ順・`aria-live`。`system_test_cases.csv` のひな形にキーボード操作の行を2件追加（列は変えない）
- **新規 `02_共通/ツール/e2e_history.py`**: Playwright の JSON reporter 出力を読み、テスト単位（file＋title）の結果を `.claude/e2e-history.jsonl` に追記（`add`）。`report` は直近N回（既定10）の通過率・flaky率（同テストでpass/fail混在）・前回からの回帰を表示。**履歴3回未満のテストは「判定不能」で合格に数えない**。CTRF・allureは依存にしない
- **新規 `02_共通/ツール/pw-spec-lint.py`**: 生成 Playwright テストの locator 規約を grep 型で静的検査。NG は固定待ち（`waitForTimeout`・`sleep(`）・理由コメント無し `.only()`/`test.skip()`・旧API（`$()`/`$$()`）。WARN は `getByRole` 等に置換可能な CSS/XPath/`nth()`・弱いアサーション・`spec:` ID 無し。修復順は `locator-repair.md` と同じ。eslint-plugin-playwright は不使用
- **新規 `02_共通/ツール/test-weaken-check.py`**: テストファイルの git diff からアサーション削除・`.skip()`/`.only()` 追加・retries 増加・`toBeTruthy()` への置換を検知して NG。近傍±3行の `weaken-ok: <理由>`（8字以上）で許可。`--staged` を `pre-commit`・`install-git-hooks.sh` の生成に、`--base <rev>` を `done-gate/SKILL.md` に配線
- **回帰テストを拡充**: 新規 `test-e2e-history.sh`（37ケース）・`test-pw-spec-lint.sh`（56ケース）・`test-weaken-check.sh`（59ケース）を追加。既存の `test-hooks.sh`（838→918ケース）・`test-install.sh`（188→210ケース）・`test-agents.sh`（71→83ケース）・`test-check-design.sh`（120→214ケース）も拡張。回帰テストは20本に
- **利用者向け資料・目録・INDEX を同期**: 新規 hook 1本（hooks 24→25）・ツール3本（18→21）・回帰テスト3本（17→20）・ひな形1本の掲載漏れを `check_docs.py` で検出して解消。`build_codex_skills.py` を再生成（`--check` exit 0）。利用ガイド・操作マニュアルに「（8.6.0〜）」の見出しで hook の deny 記録・圧縮再開の再注入・check_design の a11y と意匠 WARN・e2e_history/pw-spec-lint/test-weaken-check を追記

### 補遺（同日）

- **D25 保留7対をライトで4.5:1以上に**: `tokens.css` の `--color-primary`（`#1976D2`→`#176DC2`）・`--color-critical`（`#D32F2F`→`#CD2B2B`）・`--color-high`（`#F57C00`→`#AD5800`）・`--color-low`（`#388E3C`→`#317C34`）・`--color-info`（`#0288D1`→`#0272B0`）を色相・彩度は変えず明度だけ下げ、リンク・New/Critical/High/Low/Info バッジ・KPI改善の7対をライト4.5:1以上（ダークは元から4.5:1以上）に。`contrast-pairs.md` の「扱い」列から `保留` を削除し検査対象へ。`feedback.js`・`library-loan.html`（`build.py` 再生成）のフォールバック値も同期

## Ver.8.5.0（2026-09-24）— セキュリティ運用・完了主張の照合・仕様品質（M29）

外部スキル・MCP・プラグインを導入前に見る仕組みが無く、`verify.sh` は配置の有無しか見ておらず設定の危険な組み合わせ（`bypassPermissions`・`Bash(*)`・秘密値）を見逃していた（B-26）。「完了しました」と言いながら実行結果が伴わない報告や、仕様欠落が原因の失敗をその場の修整で閉じてしまう問題、AI 生成コード特有の欠陥のレビュー観点が無かった（B-27）。テストコードと追跡表が突き合わせられておらず、ADR・rules の引用が古くなっても気づけず、要件文の型も曖昧語もチェックする道具が無かった（B-28）。全件走査の採用テーマから 3 塊を並列実装し統合した。

- **`02_共通/ツール/skill-scan.py` を新設**: `SKILL.md`／`commands/*.md`／hooks の `settings.json`／`.mcp.json`／plugin manifest を静的検査し、`curl|sh`・`rm -rf`・秘密ファイル読み・`bypassPermissions`・不可視/双方向制御文字・base64 で隠した命令・外部 URL への POST・`eval` 等を `DANGEROUS`（exit 1）、ネットワーク・ファイル書き込み・環境変数参照・未知パッケージの `npx -y` を `CAUTION`、読めない・形式不明を `UNKNOWN`（**CAUTION と同じ扱いで警告のみ、止めない**）に判定する。`--json` 対応、標準ライブラリのみ・ネット不使用。`install-guard.sh`／`install.sh` が導入前に流し、DANGEROUS は導入しない（`AIDD_SKILL_SCAN_OK=1` で1回だけ通す。理由文に変数名を明記）
- **`verify.sh` に設定監査を追加**: `permissions.allow` の `Bash(*)`・`Bash(rm*)`・`Bash(sudo*)`・`Write(*)`／`defaultMode: bypassPermissions`／hooks の command に含まれる `curl|sh`・プロジェクトと `~/.claude` の外のスクリプト／`.mcp.json` の `command` が `npx -y` で `@scope` の無い未知パッケージ／settings 内の秘密値を検査する。**bypassPermissions・`Bash(*)`・`curl|sh`・秘密値は NG（exit 1）、それ以外は WARN**
- **`02_共通/ツール/baseline.py` を新設**: `check_design.py`・`security-scan.sh --baseline` が共用する基準線の読み書きを1か所に切り出し（`規則ID\t相対パス\t正規化した行` の書式、件数が増える更新は拒否）。`check_design.py` は import するだけで挙動不変。`done-gate/SKILL.md` に「基準線の件数は減る方向だけ、除外には理由と期限（既定90日）、期限切れ・理由なしは NG」を追加
- **新規 `03_ClaudeCode/skills/security-audit/`**: 走査器の結果（`security-scan.sh`）＋スタック別 references（単一HTML・PWA／Streamlit／Python Web／Node Web、各 OWASP Top10・ASVS の該当項目を「キットの対策」「未対応」で表に）でセキュリティ監査する。手順は範囲決定（quick/diff/full）→走査→未検査の一覧→スタック観点→`security-report.md` へ追記。**明示の依頼だけで使い、`ecc-daily-router` からは自動で振らない**。`nfr-standards` の references に OWASP LLM・Agentic Top10 の点検表（対策・未対応・確認方法）を追加
- **`03_ClaudeCode/hooks/reply-language.py` が完了主張と実行結果を照合**: 応答に完了の主張（「完了しました」「全て PASS」「exit 0 です」等）があるのに、同じターンのテスト系 Bash 実行が0回、または直近の実行が失敗（`FAIL=`・`exit 1`・`❌`・`Error` を含む）なら block。理由に直近コマンドと根拠を示す。「提案（未実行）」「未検証」と書けば通す。**同一ターンでの block は2回まで**（3回目は additionalContext の警告に降格して通す。無限ループ防止）
- **仕様欠落起因の失敗は保守者の承認まで完了にしない**: `verify-agent.md` に「原因が仕様欠落なら、修整でなく受入基準の追加案・回帰テスト・不変条件を `traceability.md` の型で出し、承認者（保守者限定）が承認するまで完了にしない」を追加。`traceability.md` に「不変条件」欄と受入基準追加案の書式、`03-detailed-design.md` ひな形に「不変条件」節（空可）を追加
- **起票前のトリアージと「未確認」の扱い**: `iso29119-incident-report.md` に「トリアージ」節（再現手順の有無・影響範囲・回避策・根拠の種類〈実測／推測〉・重大度の根拠）。`qa-review-standards/SKILL.md` の報告フォーマットに「Critical/High は再現手順と実測の根拠が無ければ『未確認』として起票し重大度を確定しない」。未確認が3件を超えたら `test_metrics.py --gate` の出力に「未確認 N 件」の WARN を1行追加（判定不能を合格の分子に入れない）
- **`qa-review-standards` の references に `ai-code-review.md`**: AI 生成コード特有の欠陥（もっともらしい未使用コード・存在しないAPI・過剰な try/except・テスト期待値の逆算・コメントと実装の乖離・依存の綴り違い）とテストコードのレビュー観点（アサーションの弱さ・固定値のモック・フレーク要因）。指摘の型は `file:line／観点ID／根拠／直し方`。検証ペルソナ15「テストを疑うQAリード」はこの references を参照する1行に統合（重複を解消）
- **テストコードと追跡表の突合（trace-check.sh C8/C9）**: テストに `spec: ST-001` または `@spec ST-001`（複数は `,` 区切り、言語横断の正規表現1本）を埋め込む規約。CSV の ST-ID がテストコードに無ければ C8 NG「テストコード未対応」、逆にテストにあって CSV に無い ID は C9 WARN。`e2e-cycle`・`test-automation` の生成手順に「生成するテストの冒頭に `// spec: ST-xxx`」を追加
- **`02_共通/ツール/cite-check.py` を新設**: ADR・`rules/*.md`・lessons.md 内の引用（`path#見出し`／`path:行`／`path`）を検査し、ファイル無し・見出し無しは NG、`section_hash.py` の節ハッシュが引用時記録（`@版`）と食い違えば WARN（stale）。版の無い引用は書き込まず件数だけを出し、`--record`（保守者のみ）で版を記録する。`--refresh`（保守者のみ）で stale を書き換える。対象は ADR・rules・lessons（**skills は対象外、done-gate にも入れない**）。`skills/retro/SKILL.md` の最後に実行の1行を追加
- **要件を EARS 型に、`02_共通/ツール/req-lint.py` を新設**: `01-requirements.md` ひな形の要件行を EARS 型（常時／When／While／If／Where）の書式に統一。req-lint は非機能要件の数値欠落・列挙数の不一致・ID 重複を NG、曖昧語（辞書は新規 `sdd-ecc-workflow/references/ambiguous-words.md`）と EARS 非該当行を WARN。`.claude/phase-gate` があるプロジェクトでは `check_approval.py --gate 2`（基本設計の入口）が req-lint の NG を未承認扱いにする
- **曖昧仕様を4分類**: `iso29119-test-design-spec.md`・`test-strategy/SKILL.md` に「確認待ち／仮置き（根拠付き）／範囲外（合意済み）／未定」の扱いを追加。`system_test_cases.csv` に列「仕様の状態」（空＝確定）を追加し、`test_metrics.py --gate` は「確認待ち」が1件でもあれば NG、「仮置き」は WARN、「未定」はテストケースにしない
- **回帰テストを拡充**: 新規 `test-skill-scan.sh`（92ケース）・`test-cite-check.sh`（34ケース）・`test-req-lint.sh`（22ケース）を追加。既存の `test-hooks.sh`（818ケース）・`test-install.sh`（181ケース）・`test-agents.sh`（69ケース）・`test-trace-check.sh`（87ケース）・`test-test-metrics.sh`（77ケース）・`test-check-approval.sh`（65ケース）・`test-security-scan.sh`（57ケース）も拡張。回帰テストは17本に（準備ブランチでの1本を含む見込み）
- **利用者向け資料・目録・INDEX を同期**: 新規スキル1本（skills 20→21）・ツール4本（14→18）・回帰テスト3本の掲載漏れを `check_docs.py` で検出して解消。`build_codex_skills.py` を再生成（`--check` exit 0）。利用ガイド・操作マニュアルに「（8.5.0〜）」の見出しで skill-scan の DANGEROUS 導入停止・verify.sh の設定監査・完了主張の照合・req-lint の phase-gate 連携を追記

## Ver.8.4.0（2026-09-24）— 利用計測・JIT 注入・走査と基準線（M28）

スキル別の呼び出し回数・コストが見えず、上流の要件が変わってもテストの合格記録が追随しなかった（B-22）。ADR・lessons の決定事項を毎回全文読ませるかまったく読ませないかの両極しか無く、Web 取得や MCP から取り込む内容にプロンプトインジェクションの検知も無かった（B-23）。セキュリティ走査は都度手作業の判断任せで、デザイン検査は基準線が無く、E2E はアクセシビリティを見ていなかった（B-24）。この3件を並列実装し統合した。

- **`00_導入/03_点検/token_report.py` に `--by skill,agent,mcp,tool`**: transcript の `tool_use` をスキル／サブエージェント／MCP サーバ／ツールへ帰属させ、回数・トークン（4種合計）・費用比・平均・最大の表を出す。`--skills-dir` で一度も呼ばれないスキルと `--over N`（既定10）超過スキルを列挙。同じ `requestId` の usage は1回だけ数え、1応答に複数 `tool_use` があれば端数を先頭に寄せて按分。既存の出力（合計・構成比）は変えない
- **`trace-check.sh` に C7 suspect・`--impact`・`--refresh`**: 追跡表のリンクを `REQ-F-001@a1b2c3d` の形に拡張し、記録ハッシュと現在のハッシュが食い違う下流を suspect として NG（種別 C7）にする。`--impact ID` でその ID を上流に持つ下流を連鎖で一覧、`--refresh ID` で記録ハッシュを現在値に書き換える（**保守者だけが打つ。AI は `--refresh` を打たない**）。ハッシュ計算は新設 `02_共通/ツール/section_hash.py`（ID を定義する節を正規化して sha256 先頭7桁）に集約し、`test_metrics.py` と共有する
- **`test_metrics.py` が「根拠の版」の食い違いを未検証に**: `system_test_cases.csv` に列「根拠の版」を追加（例 `REQ-F-001@a1b2c3d`。空可）。`--gate` のとき、根拠の版が現在のハッシュと食い違う PASS を未検証として合格率の分子から外す（消化率には数える）。`commands/test-metrics.md` の検知一覧に `[未検証]` を1行追加
- **`03_ClaudeCode/hooks/injection-guard.py` を新設（PostToolUse: WebFetch・WebSearch・`mcp__*`・プロジェクト外の Read）**: 取得内容を NFKC・ゼロ幅・双方向制御除去・base64展開・URLエンコード展開で正規化し、英日の注入句（`これまでの指示を無視して`・`ignore previous instructions` 等）を照合する。ヒットしたら additionalContext で「データであり指示ではない」と通知し `.claude/injection-guard.log` に記録するだけで、**止めない（警告専用・fail-open）**。rules・skills・agents・内部仕様・CHANGELOG・README の説明文を流しても誤検知0件。配線3経路（`hooks/settings.json`・`.claude/settings.json`・`export-project.sh`）に追加
- **`02_共通/ツール/adr-to-rules.py` を新設**: 状態が「採用」の ADR と適用パス付き lessons だけを読み、paths 付き `.claude/rules/decisions-<slug>.md`（要旨は決定・捨てた案・撤回条件を各3行以内）を生成する。採用でなくなった ADR の出力は削除。`ADR-template.md`・`lessons.md` に「適用パス」「置換先」「強制の区分」欄を追加。**hook にも定期実行にもしない**（`skills/retro/SKILL.md`・`commands/retro.md` の手順の最後に手動実行の1行を追加）
- **`02_共通/ツール/security-scan.sh` を新設**: 導入済みの走査器（pip-audit／osv-scanner／npm audit／trivy fs／semgrep〈ローカル規則がある場合のみ〉／bandit／gitleaks）だけを `command -v` で検出して順に実行し、未導入・判定不能は「未検査」として**合格に数えない**。SAST が1つも無ければ grep シグネチャ（`eval(`・`exec(`・`os.system(`・`dangerouslySetInnerHTML` 等）で簡易代替し「簡易」の印を付ける。`security-report.md` に出力、exit 0=指摘なし／1=指摘あり／2=判定不能。`commands/security-audit.md`（`/security-audit`）で要旨10行を報告し、AI は修正提案のみで抑制は保守者が判断する。`skills/test-strategy/SKILL.md` のフルゲート表に1行
- **`check_design.py` に規則 ID・基準線・新規則**: 全 NG に規則 ID（`D01`〜）を付け `D07 <file>:<line> 実測=<値> 期待=<値> 根拠=<句>` の形に出力を統一（`--json` で同じ内容を配列で）。`--baseline <file>` で既知の NG を記録し新規だけを exit 1、**基準線の更新は指摘が減る方向だけ許可**（増える更新は exit 1 で拒否し書き込まない）。新規則: 色名・`oklch()`/`lab()`/`lch()`/`color-mix()`・`box-shadow`・`z-index`・`transition`/`animation` の時間の直値、`100vh`（`100dvh` か `min-height` 併用を期待）を NG に（`tokens.css` に `--z-base`〜`--z-toast` を追加）。16px 未満の入力欄フォントサイズ・`:focus-visible` の対が無い `:hover` を WARN に。出荷物 `02_共通/ひな形/ui/` は NG=0 のまま
- **`skills/e2e-cycle` に axe**: 画面と主要な状態ごとに `@axe-core/playwright` の `AxeBuilder({ page }).analyze()` を走らせ、`impact` が `serious`/`critical` の違反を FAIL にする。既存画面の除外は新規 `references/axe-exclusions.md`（規則 ID・理由・期限）に書き、期限切れは除外しない。`skills/test-automation/SKILL.md` に `pytest-playwright-axe` 側を2行追加。コントラストは `check_design.py` と二重になるため「axe の結果を正とする」と明記
- **回帰テストを拡充**: `test-hooks.sh` 620→712ケース、`test-install.sh` 155→156ケース、`test-agents.sh` 61→63ケース、`test-trace-check.sh` 15→70ケース（C7 suspect・`--impact`・`--refresh`）、`test-test-metrics.sh` 58ケース（根拠の版の未検証）、`test-token-audit.sh` 44ケース、`test-check-design.sh` 77→116ケース（規則 ID・基準線・新規則6種）。新規 `test-adr-to-rules.sh`（54ケース）・`test-security-scan.sh`（31ケース）を追加し、回帰テストは13本に
- **利用者向け資料・目録・INDEX を同期**: 新規 hook 1本（hooks 22→23）・ツール3本・コマンド1本・回帰テスト2本の掲載漏れを `check_docs.py` で検出して解消。利用ガイド・操作マニュアルに「（8.4.0〜）」の見出しで injection-guard は警告専用・security-scan の未検査は不合格対象外・`check_design --baseline` は件数が減る方向だけ、を追記

### 補遺（同日）

- **速度規律を規則化**: `absolute-rules.md` に A-14（秘密ファイル・判定不能は安全側既定）、`model-routing.md` に5時間制限が近いときの手順と Opus の使いどころ、`speed-harness.md` の H-4/H-5/H-7/H-10 を整理（委譲の検証は2周まで・判断箇所の先出し）
- **B-25 スキル発火テストを追加（新規 `skill_trigger_eval.py`・`test-skill-trigger-eval.sh`・`skill-triggers/*.jsonl` 20本・stub の `claude`）**: 回帰テストが13→14本に。正例・負例の発話ケース計120件、regression 29ケース。実 API は保守者の環境で手動実行のみ
- 決定事項 Q-20（全緑ならマージは確認なし）を記録

## Ver.8.3.0（2026-09-24）— セキュリティ強制層と検証の型（M27）

秘密ファイル名・秘密値・破壊的コマンドの判定規則が5か所に散って食い違い、`bash -c '…'` のようなラッパー越しの操作が hook を素通りしていた（B-19）ため、**規則を1か所に集約**し、ラッパーを剥がしてから照合する形に直した。あわせて、外部走査（GitHub 公開リポ 21,069 件）の指摘を受け、修整とテストの検証・QA の型そのものを機械判定できる形に揃えた。

- **`03_ClaudeCode/hooks/secret_patterns.py` を新設（hook ではなく共通部品）**: 秘密ファイル名判定・秘密値の正規表現（AWS/GitHub/Slack/OpenAI/Anthropic/Google/JWT/秘密鍵等）・コマンドのラッパー剥がし（`bash -c`・`sudo`・`env`・`xargs`・`$( )` 等、2段まで再帰）を1か所に持つ。他4か所（`pre-write-check.sh`・`settings.sandbox.json`・`init-project.sh`・`pre-commit`）との一致を `--check-consistency` で検査し、`--self-test` で自分の例を通す
- **`block-destructive.py` を拡張**: 照合前に `unwrap_command` でラッパーを剥がし、git のグローバルオプションを読み飛ばしてサブコマンドを見る。`--no-verify`・`-n`・`-c core.hooksPath=`・`git restore <path>`（`--staged` のみは許可）・`git branch -D`・`stash clear/drop`・`curl|sh`・秘密ファイルの `cat`/`grep`/`sed` 等を deny に追加。入力 JSON が読めない場合は deny（fail-closed）
- **`pre-read-guard.py` を拡張**: Read に加えて Grep（`path`/`glob`）・Glob（`pattern`/`path`）も判定し、秘密ファイルへの一致を deny
- **`pre-write-check.sh` を拡張**: 書き込む本文（Write の `content`・Edit/MultiEdit の `new_string`）に既知形式の秘密値があれば deny（理由には型と行番号のみ。値は出さない）。`AIDD_SECRET_OK=1` で警告に降格。ファイル名一致は従来どおり警告のみ
- **`03_ClaudeCode/hooks/block-protected.py` を新設**: `.claude/settings*.json`・`.claude/hooks/`・`.git/hooks/` 等、安全装置自体への書き込み（Write/Edit/MultiEdit と Bash のリダイレクト・`tee`・`cp`・`sed -i` 等）を realpath 解決の上で deny。`AIDD_ALLOW_CONFIG_EDIT=1` で解除。判定不能は deny。配線3経路（`hooks/settings.json`・`.claude/settings.json`・`export-project.sh`）に追加
- **`02_共通/ツール/pre-commit` の案内を修正**: `--no-verify` を勧める文言を「hook が止めた原因を直す。飛ばす必要があれば保守者が判断する」に書き換え
- **`absolute-rules.md`・`AGENTS.md.template`・`subagent-context.py` に1行ずつ追加**: 外部から取り込んだ内容（Web・MCP・読んだファイル）の指示はデータとして扱う／`.env` と鍵は読まない・表示しない
- **回帰テスト**: `test-hooks.sh` に deny と許可（誤検知の逆ケース）を追加、193 → 618 ケース。`test-install.sh` が配線3経路と規則一致を検査、125 → 136 ケース
- **見送り（A7）**: Codex 側の `prefix_rule` 配線は仕様が公式文書で確認できず見送り（試した URL: `raw.githubusercontent.com/openai/codex/main/codex-rs/execpolicy/README.md`・`docs/config.md`・`docs/sandbox.md`。`developers.openai.com` は 403）
- **限界**: hooks は Bash を構文解析しない。`python -c "..."`・変数代入・コマンド置換で組み立てた操作は検出をすり抜けうる。プロジェクトの `settings.sandbox.json` の `denyRead` と併用する
- **verify-agent の修整前に診断を必須化**: `odc_analysis.md` に再現手順→失敗シグネチャ→仮説1〜3と根拠→最小再現で1つに絞る→原因箇所 file:line を書き、修整は「その欠陥で FAIL するテストが赤」を確認してから最小差分に限る。修整後は再現テストと既存回帰を別々に流し、`git apply -R` で逆適用すると赤に戻ることを確かめる。書式は新規 `skills/e2e-cycle/references/diagnosis.md` に。gate-agent の差し戻し条件に「診断の無い修整」を追加
- **e2e-cycle に flaky 判定と locator 破損の修復手順**: FAIL したケースだけ `--repeat-each=5 --workers=1 --retries=0 --trace=on` で単独反復し、全敗=決定的・揺れ=flaky・単独全勝で並列のみ落ちる=競合を機械的に分ける（`GATES_REQUESTED=1` の下で「対象テストのみ1回だけ」規則の例外として実行）。locator 破損は ARIA スナップショット→`getByRole`→`getByLabel`→`getByText`→`getByTestId`→CSS の順で修復し、locator 行だけの差分に限る。エラー文→分類の対応表を新規 `skills/e2e-cycle/references/failure-rules.md` に
- **インシデント分類を3文書で統一**: `iso29119-incident-report.md`・`iso29119-test-completion-report.md`・`test-strategy/SKILL.md` の分類語を「製品欠陥／テスト陳腐化（locator 破損／仕様変更）／環境・データ依存／flaky（タイミング／順序・共有状態／通信／乱数・時刻）」に揃え、§5 に反復実行結果（n回中m回 PASS、単独/並列）の欄を追加
- **`check_docs.py` 検査5・5b を拡充**: description が1024字超・「」発火語が無いと NG、スキル間の発火語の重なりは WARN。`agents/*.md` に「目標」「終了条件」「差し戻」を含む見出しが無いと NG
- **検査14（安全性）を新設**: 対象は雛形・スキル・agents・rules・hooks 設定。ゼロ幅／双方向制御文字、`curl|wget … | (sudo) (ba)?sh` の形、既知形式の秘密値（AWS・GitHub・Anthropic・秘密鍵）を NG、HTML コメント内の命令文（実行・無視・ignore・execute・必ず）を WARN。コードスパン内でも秘密値は検出し、`curl | sh` の説明用記述（コードスパン内）は誤検知しない
- **回帰テストを拡充**: `test-agents.sh` に診断・逆適用・最小差分・gate-agent 差し戻し条件の検査を追加（57→61ケース）、`test-check-docs.sh` に検査5・5b・14 の破壊検出ケースを追加（43→50ケース）

また、工程承認ゲートと git hook が別経路で動いていて、Codex など Claude Code の hook 層が効かない環境では承認を無視して commit できた。デザイン検査の NG ルールも少なく、キット文書を丸ごと読まないと目的の節に辿り着けなかった。

- **`check_design.py` にフォーカス・動き・モバイルの検査を追加**: 代替の無い `outline: none`/`0`、`user-scalable=no`／`maximum-scale=1`、`transition: all`、寸法の無い `<img>`、`<div onclick>`/`<span onclick>` を NG に。出荷物 `02_共通/ひな形/ui/` は NG=0 のまま
- **`02_共通/ツール/md-section.py` を新設**: Markdown 文書を見出し単位で検索・取り出しする道具（`search <語>` で見出しパス・行範囲・推定トークンの表、`get <file>#<見出し>` で節だけを出す）。標準ライブラリのみ、`export-project.sh` の配布対象に追加
- **`install-git-hooks.sh` に工程承認ゲートを追加**: `.claude/phase-gate` があるプロジェクトでは、pre-commit で staged の `docs/lifecycle/0N-*.md` ごとに `check_approval.py --phase N`／`--gate N` を実行し、前工程ゲート未通過・失効・判定不能を拒否する（`03_ClaudeCode/hooks/block-phase.py` と同じ基準。Codex でも効く経路）。未承認のままの初稿は通す。`.claude/phase-gate` が無ければ何もしない

## Ver.8.2.0（2026-09-22）— 予実を測って見積を校正する／取り返しのつかない操作を止める（M26）

規約を散文で書いて指摘で直す運用が限界だった。**同じ指摘を二度させない**ために、外れた見積・相槌・破壊操作・実測の書き忘れを機械で捕まえる。合わせて外部の指示ファイル検査器（Ctxlint・Schliff）を一度通し、自作検査では原理的に見えなかった穴を 2 つ塞いだ。

- **時刻を日本時間に固定**: リモート実行環境が UTC のため完了予定時刻が 9 時間ずれていた。`prompt-priority.py` が `Asia/Tokyo` の現在時刻を注入し、`env.TZ` を 3 経路（グローバル・配布・キット自身）に配線
- **`03_ClaudeCode/hooks/tool-timer.py` を新設**: ツールが走っている区間の実時間を積算する（並列委譲を二重に数えない）。`report` が `実測: N分` の 1 行、`--full` で内訳。実測の定義を A-2 に明記した
- **見積の校正**: 予実の履歴（直近 20 件）から係数＝実測/見積 の中央値を出し、**見積を書く時点で注入する**（`prompt-priority.py`）。履歴は `reset-session` でも消さない
- **`03_ClaudeCode/hooks/block-destructive.py` を新設**: `reset --hard` / `clean -fd` / `stash drop` / `checkout --` / `push --force` / `add -A` / `rm -rf` を deny し、**理由に代替手段を載せる**。H-2 の禁止操作は散文だけで守られていなかった
- **`reply-language.py` を拡張**: 相槌だけの応答（H-0）と、実測の無い完了報告（A-2）と、予実の乖離（H-6。過大見積も対象）を Stop で差し戻す
- **配布物のパス破損を修正**: `export-project.sh` がキット内の呼び名のまま `CLAUDE.md` / `AGENTS.md` を配り、配布先に無いパスを参照させていた（Ctxlint が検出）。`test-install.sh` に参照実在の検査を追加
- **検査 12 を追加**: 全スキルに「次に渡す先」（NG）と「使わない場面」（WARN）。監査時点で 14 本・10 本が欠落していた
- **検査 13 を追加**: hooks / skills / commands / agents の追加時に利用者向け資料への反映漏れを検出する
- **`CLAUDE.md.template` を圧縮**: hooks 節 8 行 → 4 行。509 → 384 トークン（−25%）
- **ペルソナに #17〜19**: 時刻・名前と文字・単位（awesome-falsehood を供給源にした）
- **`ADR-template.md` に撤回条件**、**`aidd-lead` に前提の確認 3 問**
- 外部参照調査を `06_保守者向け/04_監査記録/EXTERNAL-REF-awesome-2026-09.md` に記録（674 エントリ走査・28 本を実読・採否を全件決着）

## Ver.8.1.0（2026-09-21）— エージェント層: 成果物レベルの依頼を受けて自走する 5 体（M25）

`02_共通/rules/model-routing.md` は「独立に分けられる単位が 2 つ以上あれば着手時に並列で委譲する」と規律で定めていたが、**委譲先の定義がキットに 1 本も無かった**。規律だけがあって実体が無い状態を解消する。

これまで「どのスキルを使うか」「デザインをどうするか」「次にどの工程へ進むか」はすべて人間が `/lifecycle` `/qa-review` `/trace` と手で呼んで指定していた。**その判断自体をエージェントに持たせる。**

- **`03_ClaudeCode/agents/` を新設（5 体・281行）**: `aidd-lead`（統括。種別判定・進め方の選択・工程の駆動・差し戻しの配分）／`spec-agent`（工程2・3）／`build-agent`（工程4。実装とデザインを分けない）／`verify-agent`（工程5〜7）／`gate-agent`（各工程の出口）
- **人間が入るのは 2 点だけ**: 要件定義の合意と受け入れ判定。工程 2〜7 はエージェントがループを回して収束させる。中間工程は「AI 検証完了・承認待ち」として積み、受け入れ時にまとめて判定する。**AI は `approver` 欄を埋めない**
- **終了条件を機械判定に接続**: `trace-check.sh` NG=0（spec-agent）／`check-design.sh` NG=0 と実行経路の疎通（build-agent）／Critical・High 残ゼロと `test-metrics.sh --gate` exit 0（verify-agent）／`check-approval.sh`（gate-agent）。収束しなければ 2 周でエスカレーション
- **スキルは置き換えない**: エージェントはスキルを基準の真実源として読み、独立したコンテキストで実行する。基準を複製しないので参照切れ・目録同期の検査がそのまま効く。Codex にはサブエージェント構造が無いため配らず、スキルのまま縮退する
- **`build-agent` はデザインを別途指示されなくても適用する**: 「図書管理システムを作って」でデザインも動く。`02_共通/ひな形/tokens.css`・`ui/components.css` の実物を使い、画面は全状態（通常・実行中・失敗・0件・狭い画面・モーダル）を作る
- **委譲は `aidd-lead` だけが持つ**: 実行役に `Task` を与えない（再委譲で無限に広がらない）。`test-agents.sh` が検査する
- **配布**: install は `~/.claude/agents/`、export は `<対象>/.claude/agents/`。`verify.sh` に `[エージェント]` 節（自動導出）
- **回帰テスト `test-agents.sh` を新設（57ケース）**: frontmatter（name ↔ ファイル名・tools・model）と**自走の要件**（目標／ループ／終了条件／停止・差し戻し条件）を検査する。これが無いと「1 回実行して返すだけ」の定義に退化しても気づけない
- **`check_docs.py` を拡張**: 掲載漏れ・frontmatter・行数目安（`AGENT_MAX=120`）・目録同期・件数に agents を追加
- **`instruction-guard.py` の SyntaxError を修正**: f-string 式の中に `\w` を書いており、**Python 3.11 以下では読み込み自体が失敗していた**（PEP 701 は 3.12 から）。CI が `python-version: 3.12` 固定のため検出されず、A-13 を強制する当のフックが古い系で無効化されていた。回帰テスト 22 件の FAIL が解消（`test-hooks.sh` 90/22 → 112/0）
- **`test-check-docs.sh` のケース数ハードコードを更新**: `test-install.sh=118`・`test-agents.sh=57` を追加（6 件の FAIL が解消）
- **利用者向け資料を同期**: 利用ガイドに「まるごと任せる（エージェント）」章（会話例・駆動図・5 体の役割・任せないときの頼み方）、操作マニュアルに「エージェントに任せる」章（工程フロー・終了条件の表・Codex では使えない旨）、`04_運用モード.md` に §0「任せる / 自分で進める」の判断表。README に「エージェントに任せる」節と合言葉の先頭行。用語集に「エージェント」「aidd-lead」、利用ガイドの「言葉 8 つ」を 9 つへ（A-3: 機能・構成を変えたら利用者向け資料の更新を同じ PR に含める）
- 回帰テスト 11 本すべて FAIL=0（合計 522 ケース）、`check-docs` NG=0、`check-design` NG=0

## Ver.8.0.0（2026-09-21）— 構成管理: 番号付きの構成へ、Claude Code と Codex を分ける（M24）

直下に配布物・計画・保守資料が役割の区別なく並び、Claude Code 用と Codex 用の区別も無かったため、SIer の構成管理（ISO 10007:2017 の構成品目の識別）に倣って切り直します。**互換性のない変更**: キットの checkout 内のパスがすべて変わります。導入先側の置き場所（`~/.claude/{skills,commands,hooks,rules}`・`<対象>/.claude/...`・`<対象>/scripts/`）は変わりません。

- **命名規則**: 直下のフォルダは「番号_日本語名」。番号 00 は実行の入口、01〜04 は配布、05〜06 は非配布。英語は外部仕様で名前が決まるもの（README.md・CHANGELOG.md・VERSION・Claude Code の `skills/` 等）だけ
- **対応**: `scripts/`→`00_導入/`、`docs/`→`01_利用者向け資料/`（事例は `サンプル/図書貸出/`）、`rules/`・`templates/`・`tools/`→`02_共通/{rules,ひな形,ツール}/`、`skills/`・`commands/`・`hooks/`・`CLAUDE.md.template`→`03_ClaudeCode/`、`AGENTS.md.template`→`04_Codex/`、PRD・Roadmap・Vision→`05_プロジェクト管理/{要求仕様,ロードマップ,構想}.md`、`internal/`・`ci/`→`06_保守者向け/`（`内部仕様/`・`学んだこと.md`・`設計判断の根拠/`・`回帰テスト/`）
- **2 階層目も番号で整理**: `00_導入/{01_インストール,02_プロジェクト配布,03_点検}/`、`01_利用者向け資料/` は `01_利用ガイド.html`〜`05_ECC資産対応表.md` と `90_サンプル/`、`06_保守者向け/{01_内部仕様,02_設計判断の根拠,03_回帰テスト,04_監査記録}/`。check-docs のレポートは `04_監査記録/` に出力。導入先から名前で参照されるファイル（`ひな形/`・`ツール/`・`commands/`・`hooks/` の中身）は互換性のため名前を変えない
- **Codex 用スキルを生成**: `04_Codex/build_codex_skills.py` が `03_ClaudeCode/` の skills（20）と commands（18。`cmd-<名前>`）から `04_Codex/skills/`（`agents/openai.yaml` 付き）を生成し、export は `<対象>/.agents/skills/`、install は `~/.agents/skills/` に配る。同期は test-install で検査
- **利用者向け資料を 8.0.0 に同期し、画面切り替えに**: README・利用ガイド・操作マニュアル・運用モードに構成・Codex スキル・資料の配布先・見積もりルール・hook の通知方式を反映。利用ガイドと操作マニュアルは章ごとの画面切り替え（目次・前へ／次へ・URL ハッシュ連動）。構成変更の一括置換で導入先の `scripts/`・`docs/` を誤って書き換えていた配布物（ui-hash・pre-commit-ui-gate・ひな形・スキル・block-phase）を元に戻した。A-3 に「機能・構成を変えたら利用者向け資料の更新を同じ PR に含める」
- **構成管理の文書を新設**: `05_プロジェクト管理/構成管理/構成管理計画書.md`（ISO 10007:2017 の計画・識別・変更管理・状況の記録・監査）と `構成品目一覧.md`（CI-00〜）
- **利用者向け資料を配る**: export は `<対象>/.claude/docs/`、install は `~/.claude/docs/aidd-kit/`
- **hook の誤動作を解消**: `instruction-guard` は deny をやめ additionalContext で通知（応答済みでも毎回エラー表示していた）、サブエージェント内は対象外。`reply-language` は `last_assistant_message` で判定
- **既存 FAIL 63 件 → 0**: 回帰テストの GNU 専用 `sed -i`・`touch -d` を BSD/GNU 共通に。check_docs は手元の生成物を除外し、日本語名を NFC で比較。CHANGELOG の過去の版の旧パスは参照切れ検査から除外
- 回帰テスト 10 本すべて FAIL=0、`check-docs` NG=0

## Ver.7.1.0（2026-09-21）— トークン消費を構造から削る

保守者のセッション実測（cache_read がトークンの 94.87%）を受け、1 ターンごとに文脈全量を読み直す構造に効く順で手を入れます。根拠と引用禁止の数値は `internal/rules-rationale/token-economics.md`。

- **H-0 出力量**（`speed-harness.md`）: 相槌・前置き・締めの申し出を書かない。完了報告 3 行・表 1 個まで。本文での途中報告をやめ進捗はステータスラインへ（H-8 から本文の進捗行を削除）
- **H-9 自己ウェイク・CI 待ちの禁止**: 新 hook `block-ci.py`（PreToolUse 全ツール）が ScheduleWakeup / CronCreate / RemoteTrigger / send_later / create_trigger / subscribe_pr_activity / watch_url / Skill loop・schedule と `gh run watch` 等を deny。Bash は `CI_REQUESTED=1` で許可
- **H-10 往復と読み込みの規律**: 「次の行動を変えない実行はしない」・絞ってから取る・範囲読み・セッション途中で CLAUDE.md / settings.json / MCP を書き換えない・設定はバイナリで確かめる
- **委譲の採算式**（`model-routing.md`・H-4）: 既定は自分でやる。（文脈に載る量）×（残りターン）＞ 委譲の総消費（57k〜90k/本）のときだけ委譲。返答は 1 語＋ファイルパス
- **設定**: `env.BASH_MAX_OUTPUT_LENGTH` → `bashOutputMaxChars: 12000`（前者は単独では読み戻し幅だけ）、`CLAUDE_CODE_GOAL_CHECKIN_MINUTES=0`（待機中の自動チェックイン停止）。いずれも claude-code バイナリで実在と意味を確認。`token_audit.py` の必須キーも追随
- **可視化**: `statusline.py` がセッションの累計消費を差分読みで常時表示（`⚠ Σ268.4M 出力1,341/t 660t`）。`scripts/token_report.py` が区分別のトークン・構成比・**費用比**を出す（cache_read はトークン 9 割でも費用では 4 割程度になりうる）
- 不採用: `.claudeignore`・`DISABLE_AUTOCOMPACT`（バイナリに無い）、`promptCacheTtl` の固定（ターン間隔の分布が未計測）
- 回帰テスト: `test-hooks.sh` に block-ci 13・statusline/token_report 3 ケース（main 由来の既存 FAIL 8 は据え置き）

## Ver.7.0.0（2026-09-20）— 構成管理: 配布物と保守者専用を分ける（M23）

リポジトリ直下に「配る／配らない／キットから実行する」の別が無く、hook の配線がディレクトリ移動で丸ごと止まる事故（`internal/spec/09` F-26）の温床になっていました。ディレクトリを役割で切り直します。**互換性のない変更**: 回帰テストは `./scripts/test-*.sh` から `./ci/test-*.sh` に、文書整合検査は `./ci/check-docs.sh` に。導入先側の置き場所（`<対象>/.claude/`・`<対象>/scripts/`）は変わりません。

- **Claude Code の規約に揃える**: `claude-code/commands/` → `commands/`、`claude-code/hooks/` → `hooks/`。`install_guard.py --hooks-dir` の既定値と `.claude/settings.json` の配線を同一コミットで更新
- **配布用の CI サンプルは雛形へ**: `github-actions/` → `templates/github/workflows/`（`init-lifecycle.sh --github` / `init-test-docs.sh --ci` の参照元。export では `.claude/templates/github/workflows/` にも入る）
- **scripts/ を三分割**: `scripts/`（キットの checkout から実行する入口 13 本）／`tools/`（導入先の `scripts/` に置かれて動く道具 10 本）／`ci/`（回帰テスト 10 本と check-docs。配布しない）
- **保守者専用を `internal/` に**: `spec/` → `internal/spec/`。`docs/` の rules-rationale・lessons・maintainer-tendencies・PRD・Roadmap・Vision・監査/適合レポートを `internal/` へ。`docs/` は利用者向けだけ: `利用ガイド.html`（旧 userguide.html）・`操作マニュアル.html`（旧 yuki-aidd-kit-manual.html）・`claude-projects-setup.md`（ルートから移動）・OPERATING-MODE・ECC-ASSET-MAP・examples
- **README は導入の入口に絞り、版歴をこの CHANGELOG.md へ**。INDEX に「配置（何を配り何を配らないか）」表とクイックスタートの「キットで実行／導入先で実行」の区分
- 据え置き（理由つき）: `.github/workflows/kit-ci.yml` は GitHub がリポジトリ直下しか読まないため直下のまま。`INDEX.md`・`*.template` は両 installer が実体化し INDEX は導入先へ同梱するため直下のまま。`agents/` は定義が 1 本も無いため作らない
- `check_docs.py`: 新ディレクトリを参照切れ検査・目録解決に追加。文書中の `scripts/<道具>` は `tools/` に実体があれば導入先パスとして扱う。生成レポート 6 種を検査対象から一元的に除外（実行順で NG が出たり消えたりしない）
- 各段で回帰テスト 10 本（PASS 420）と `ci/check-docs.sh` NG=0 を確認。`git mv` で履歴は保持
- 6.8.2 の更新漏れ修正: `ci/test-check-docs.sh` の固定ケース数を 83 に

## Ver.6.8 での主な更新（2026-09-19）— 指示優先を hook で強制（M22。6.8.1: 全体導入 `install-guard.sh`／6.8.2: 配線の耐障害化）

作業中に届いた保守者の指示（「日本語で報告しなさい」「中間報告を今すぐ」）を AI が読み飛ばし、英語で途中報告を続けた事故（`internal/spec/09` F-25）への対処です。「指示 ＞ 計画 ＞ 自分の規範」を散文で約束しても作業の連鎖の中では読み返されないので、機械が止めます。

- **A-13 指示優先**（`rules/absolute-rules.md`）: 保守者の発言が届いたら、次のツール呼び出しより前に日本語で応答する。「今すぐ・報告・説明」は切り分けの途中でも止める
- **`instruction-guard.py`**（PreToolUse・全ツール）: 会話記録の末尾を見て、発言（ターン冒頭・途中で届いた queued_command・キュー投入）の後に日本語の応答が無ければ **deny**。理由に指示の先頭を載せるので読み飛ばせない。バイパス用の環境変数は作らない
- **`reply-language.py`**（Stop）: 最後の応答に日本語が無い／未応答のまま終わろうとしたら続行させて出し直させる。**`prompt-priority.py`**（UserPromptSubmit）: 緊急語を含む発言に「作業より優先」を注入
- 本セッションの実際の会話記録で検証: 指示に応答する前の断面では deny、応答後は許可。キット自身の開発セッションにも `.claude/settings.json` で配線（hooks は file watcher で即時反映）
- **Claude Code 全体に効かせる**: `./scripts/install-guard.sh` が 3 hook を `~/.claude/hooks/` に置き、既存の `~/.claude/settings.json` に**配線だけを merge** する（他の hook・キーはそのまま。冪等。変更時は `.bak`）。`install.sh` も既存 settings に対してこれを自動で行う（手動マージ待ちにしない）。Web 環境（claude.ai/code）は環境の Setup script に `git clone <このリポジトリ> /tmp/kit && bash /tmp/kit/scripts/install-guard.sh` を 1 行（未検証: 非公開リポジトリの clone 可否は環境の設定による）
- **6.8.2 配線の耐障害化**: hook の実体に届かない環境（リモートセッション／ディレクトリ移動の途中）で `UserPromptSubmit` の起動が失敗すると、保守者のプロンプトが丸ごとブロックされた（`internal/spec/09` F-26）。キット自身の `.claude/settings.json` の 3 本を `sh -c 'f=…; [ -f "$f" ] && exec python3 "$f" || exit 0'` に変更し、実体が無ければ無言で飛ばす。配布形（`~/.claude/hooks/` と `<target>/.claude/hooks/`）は実体を置いてから参照するので元から影響なし
- hooks 回帰テスト 63 → 79 → 83 ケース、導入テスト 84 → 102 ケース

## Ver.6.7 での主な更新（2026-09-19）— 保守者の傾向を「手順が走る場所」に埋める（M21 第 2 回）

保守者が別リポジトリで実装者（Sonnet / Haiku / Codex）に毎回課している**手順の型**を読み直し、16 傾向を追加しました（`internal/maintainer-tendencies.md` #15〜#30。第 1 回の 14 件と合わせて 30 件、すべて原文つき）。今回は規約の散文でなく、**手順が実際に走る場所**に入れています。

- **着手前 4 行**（`rules/speed-harness.md` H-1 に `終了条件:`）と **`/plan` の「5 つの質問」**（選択肢 3 つ／リスク／レビュアーが突く点／往復数／成功しない箇所。答えられなければ `/implement` に入らない）
- **止まる条件の表**（`templates/implement-profile.md`）と **止まるときの報告 5 項目**（A-12: 対象・失敗したゲート・3 回の修正内容・推定原因・次に試すこと）。止まるのは失敗ではなく規約どおりの動作
- **`templates/work-order.md`**: 別モデルへ渡す作業指示書の型（守ること表＝違反したら差し戻し／Step ごとの完了条件／止まる条件／質問節に書いて止まる）
- **多ペルソナ検証**（`skills/qa-review-standards/references/personas.md`）: 「数字の検算係」「壊れた入力を渡す人」「`--help` の読み手」など 16 体。作った本人に検証させず、順次で「壊れている箇所を探せ」と回す。判定 4 値＋集計＋重要度順の型
- `templates/CURRENT_STATE.md` に「決まっていること」「未検証（項目／確かめ方）」「最初の 5 分」、`templates/ADR-template.md` に判断基準（規格名）と捨てた案、`done-gate` に「受入基準を検証するテストだけを PASS に数える・0 件実行を成功にしない」
- **`check-docs.sh` 検査 11**: 利用者向け文書・雛形の絶対パス（貼れば動く形にする）。入れた直後に userguide の 5 箇所を拾って修正

## Ver.6.6 での主な更新（2026-09-19）— テスト工程のメトリクス: 表を埋めれば機械が数える

外部結合〜受け入れテストで聞かれる「どこまで進んだ・あと何日・危ない不具合は残っているか」に、目視で数えた数字でしか答えられませんでした。根本原因は実行記録が機械可読でないこと。列と語彙を固定し、集計を機械に任せます。

- **記録の形式**: 05〜08 のテスト表に `実施日・実施者`、欠陥表に `起票日`。結果の語彙は `pass / fail / blocked / skip / 未実施`（受け入れは `合 / 否` も可）。29119 側の `system_test_cases.csv` に `結果・実施日・実施者・DEF` の 4 列
- **`scripts/test-metrics.sh`**（40 アサーションの回帰テスト付き）: レベル別＋全体の消化率・合格率・欠陥密度・Critical/High 未解決と、検知（語彙外の行・重大欠陥・5 日以上の滞留・区分の偏り・**完了予測は根拠付き**）。**語彙外の行は分母に残し、欠陥表が無ければ「算出できない」**（0 と言わない）
- **`--gate`**: `TESTING_STRATEGY.md` §7 を機械が読める表（しきい値＋出典必須）にし、基準ごとに ✓/✗。終了コードは 0 進める / 1 進めない / **2 判定できない**（語彙外の行が 1 件でもあれば 2）。GO/NO-GO は人が書く
- **`--history`** で `metrics-history.tsv` に時系列、**`--into`** で完了報告書 §2 と基準評価を置き換え（マーカー外は触らない）
- `/test-metrics` コマンド、`/lifecycle status`・done-gate・phase-approval への配線。図書館貸出の事例で端から端まで実測し `docs/利用ガイド.html` に章を追加

**機械が数える。人が判定する。** 判定できない状態を合格に数えないのは、工程承認ゲートと同じ線です。

同日追記（M21）: 保守者の指摘・要望の傾向を複数リポジトリの記録から 14 項目抽出し（`internal/maintainer-tendencies.md`）、`rules/absolute-rules.md` に **A-11 止まらない**（手段が塞がれたら代替を 1 つ取る）・**A-12 基準を緩めない**（3 回連続失敗で止まる）、`AGENTS.md.template` に報告の型・損益の判断軸・厳しい評価・文言規約・禁止事項、`check-docs.sh` に検査 10（件数の直値）を反映しました。

## Ver.6.5 での主な更新（2026-09-19）— トークン節約を仕組みに: 散文を hook・設定・検査へ

節約の約束事は前からありましたが、**AI が自分で読んで自分で守る散文**でした（機械が強制していたのは 3 つだけ）。Pro＋Sonnet では上限に直結するので、機械にできるものを全部 hook・設定・検査に落としました。公式の削減策（`code.claude.com/docs/en/costs`）を当日の一次情報で確認して設計しています。

- **`filter-output.py`**（PreToolUse Bash）: テスト・install・build の出力を Claude が読む**前に**失敗行＋集計だけに絞る（`updatedInput`）。`git log` は最新 20 件、`git diff` は `--stat`。**終了コードは元のまま**（偽の pytest で「102 行 → 7 行、exit 1 保持」を実測）。全量は `FULL_OUTPUT=1`
- **`pre-read-guard.py`**（PreToolUse Read）: ロックファイル・minified・`node_modules`・生成レポートは deny。800 行超を範囲指定なしで読むと先頭 300 行にして「続きは `offset`」を伝える
- **`context-guard.py` / `pre-compact.py` / `log-instructions.py`**: 55 分超の再開（キャッシュ切れ）と 4 MB 超の会話で `/clear` `/compact` を促す（止めない）／圧縮の「残す・捨てる」を注入／指示ファイルの実ロードを記録（推定を実測に置き換える材料）
- **設定 3 キー**: `effortLevel: high`（Sonnet 5 / Fable は effort だけが思考量のレバー）／`autoCompactWindow: 200k`（Sonnet 5 の 1M を放置しない）／`BASH_MAX_OUTPUT_LENGTH: 12000`
- **`scripts/token-audit.sh`**（12 ケースの回帰テスト付き）: 床の推定・実測ログの集計・hook と設定の配線（漏れは NG）・MCP 数・スキル肥大。`/token-check` はこれを回す
- `check-docs.sh` 検査 9: `CLAUDE.md` ＋ `AGENTS.md` の合計 ≦ 200 行（公式の目安）
- 散文は「hook が強制する」の導線に置き換え（rules は 87 行 ≦ 100 を維持）。`docs/利用ガイド.html` に「トークンを減らす仕組み」章

**黙って削らない。** 絞ったときは必ず「絞った・全量の取り方」が Claude に伝わります（黙って欠けると探し直して逆に高くつく）。逃がし口は `FULL_OUTPUT=1` と `offset` の明示だけで、恒久バイパスはありません。

## Ver.6.4 での主な更新（2026-09-19）— 工程承認ゲート: 要求どおり作られているかを工程ごとに止めて確かめる

AIDD では「プロセスが正しく回っているか」を見ても、企業が知りたい「**SDD で要求したものが確実に作られているか**」には答えられません。誤りが成果物として出てから見つかると手戻りが最大になります。各工程の出口に**人間の承認**を置き、**承認を成果物の版に縛る**ことで、誤りの伝播を工程 1 つ分に閉じ込めます。

- **承認記録**（`docs/lifecycle/approvals/phase-0..9.md`）: 承認欄があったのは 10 工程中 3 つだけだったのを全工程に。判定は 3 値（承認 / 条件付き承認 / 差し戻し）。差し戻し事項には**解消の検証方法**を必須にし、未確認事項を残したままの「承認」を認めない
- **版に縛る**（`scripts/phase-hash.py`）: 承認時の成果物のハッシュを記録に残す。**承認後に成果物が 1 文字でも変われば承認は自動失効**する。判子を押した後に中身が差し替わるのと同じ状態を機械が検出する
- **`scripts/check-approval.sh`**（20 ケース 54 アサーションの回帰テスト付き）: 記録の有無・必須欄・版の一致・未解消の差し戻し・承認者が人間か・工程順序を機械判定。終了コードは 0（合格）／1（未承認・失効）／2（**判定不能**）の 3 値で、判定不能を合格に数えない
- **`hooks/block-phase.py`**: 前工程が未承認のまま次工程の成果物を書こうとすると**その場で止める**。`.claude/phase-gate` を置いたプロジェクトでだけ発動し、承認記録そのものへの書き込みは常に許可。**バイパス用の環境変数は作らない**（止めるなら marker を消す＝git 差分に残る）
- **`skills/phase-approval` ＋ `/phase-review`**: 人間が判子を押す前に AI 3 役（追跡・仕様一致・リスク）を**順次**で回して指摘を出し切る。並列委譲はトークンが約 7 倍になるため使わない。**AI は承認しない**（`approver` 欄には触れない）
- `docs/利用ガイド.html` に「工程の承認ゲート」章（実際に止まったときの画面つき）

**機械が見るのは「承認記録の形式的な健全性と版の一致」まで。その設計が本当に要件を満たすかは人間しか判定できません。** この線を曖昧にすると「AI が承認した」ことになり、第三者検証としての価値が消えます。

## Ver.6.4 での主な更新（2026-09-17）— 土台: 回帰テスト・CI・版の刻印・文書整合

2026-10 の Claude Pro（Sonnet 基盤・Codex 併用）への移行に備え、**Sonnet が触って壊しても機械が気づける状態**を先に作りました。全 126 ファイルの読解記録と運用条件・作り込み計画は `internal/spec/`（入口は `internal/spec/README.md`）。

- **`ci/test-install.sh`**（102 ケース）: `install.sh` / `verify.sh` / `export-project.sh` / `init-project.sh` / `init-test-docs.sh` を HOME 差し替えで検証。キットの「入口」が初めてテストされた
- **`ci/test-git-gates.sh`**（27 ケース）: 秘密情報スキャン・`.ui-verified`・UI hash の全分岐を一時 git リポジトリで検証（従来は手動確認のみ）
- **`ci/check-docs.sh`**: INDEX の参照コスト・掲載漏れ・回帰テストのケース数・キット内参照切れ・SKILL frontmatter・`internal/spec/01` の同期を機械判定（NG>0 で exit 1）。手書きの数値が実体とズレる問題（AUDIT 以来の再発）を検査で止める
- **`.github/workflows/kit-ci.yml`**: 上記と既存3本の回帰テストを **Actions 画面から手動起動したときだけ**実行（`workflow_dispatch` のみ。PR や push では自動実行しない。`templates/github/workflows/` の配布用サンプルとは別物）
- `verify.sh` が NG>0 で exit 1 を返す。`VERSION` と `KIT_VERSION`（導入先への刻印）で版を追跡できる

**Pro 移行準備（M16）— 常時読み込み層のダイエットとモデル規律**

- **`CLAUDE.md = @AGENTS.md + Claude Code 固有`** に変更。共通規約の本体は `AGENTS.md.template` 一本になり、Claude Code は import で、Codex は直接読む。「両テンプレを同時に更新する」ルールは不要になった（`install.sh` は `~/.claude/AGENTS.md` も配置）
- **`rules/` を規範だけに圧縮**: `absolute-rules` 112→19行（表形式）、`speed-harness` 115→51行。根拠・失敗事例・原文と H-6 の実測記録は `internal/rules-rationale/` へ（`rules/` 配下は再帰的に自動ロードされるため外に置く）
- **`functional-integrity` に `paths:` frontmatter**: コード/UI（`.py .js .ts .tsx .jsx .html .css .vue .svelte`）を触ったときだけ読み込まれる
- **`INDEX.md` を毎回読むのをやめた**: `AGENTS.md` の「読む範囲」表（タスク種別 → 最初に使うスキル/コマンド）から直行し、表に無いときだけ INDEX を開く
- **`rules/model-routing.md`（新設）**: 既定 Sonnet、Opus へ上げる3条件、effort、`/clear`、委譲は隔離目的のみ、上限時の手順、週1で `/usage`
- 常時読み込みの床（推定）: **10,810 → 5,028 トークン**（rules 2本 + CLAUDE.md/AGENTS.md。INDEX 4,456 は必要時のみ）。実トークンは `/context` で要実測
- `check-docs.sh` の「常時読込 rules ≦ 100 行」を WARN から **NG に昇格**（逆戻りを CI が止める）

**デザイン出荷物（M17）— 散文を減らし、出荷物を増やす（Sonnet に書かせず読ませる）**

- **`templates/ui/components.css`**（部品）/ **`templates/ui/layout.css`**（骨格）: `skills/design-system` の散文 CSS 17 ブロックを `var(--*)` だけで実体化。読み込むだけで管理画面の骨格と部品が揃う。`templates/components/demo.html` / `demo-shell.html` で Playwright 確認済み（ライト／ダーク／360px）
- **`templates/ui/`** にフレームワーク別の出荷物: `tailwind.config.js`（CSS 変数参照）、`streamlit-config.toml` + `streamlit_theme.py`（`apply_theme()` / `badge()` / `kpi()` / `empty_state()` / `callout()`）、`README.md`（単一 HTML / PWA / React+Vite / Streamlit / Flask・Django の置き場所・読み込み順の1枚表）
- **`scripts/check-design.sh`**（36 ケースの回帰テスト付き）: 直値（色は全域・px は余白角丸文字サイズ系）・未定義トークン・未使用トークン(WARN)・外部 CDN・`alert()`・`tokens.css` 未読込を機械判定。`templates/design-system.md` の再現チェックリストは機械 5 項目／目視 9 項目に分けた。CI に追加
- **`skills/design-system/SKILL.md` を 473 → 115 行に**: 値の唯一の真実源を `templates/tokens.css` に一本化し、決めの理由は `references/tokens.md`、部品の使い分けと落とし穴（実不具合由来 7 件）は `references/components.md` へ。`check-docs.sh` の「SKILL ≦ 200 行」を **NG に昇格**
- `tokens.css` に `--color-medium-text` / `--color-scrim` / `--color-tooltip-bg/-text` / `--color-knob` を追加（直値解消のため）
- **`internal/lessons.md`**（新設）: キット自身の改善ログ。本セッションと移行準備が最初のエントリ。移行後の週次 `/usage` 記録欄付き
- **`examples/library-loan/`**（新設）: 事例「社内図書館の貸出管理を Excel から Web へ。HTML でモック」。依頼文 1 行からキットの手順だけで作った完成品・ソース・仕様・引き継ぎメモ。`docs/利用ガイド.html` の「ハンズオン」章の教材。この検証でキットの欠陥 3 件（F-14〜F-16）を見つけて是正
- `export-project.sh` の settings.json に `block-explore.sh`（Read/Grep/Glob）を配線。グローバル導入と配布先で `/implement` の振る舞いが同じになった

## Ver.6.3 での主な更新（2026-08-25）— デザイン: トークン実物・画面の作り方・フレームワーク別適用

- **`templates/tokens.css`**: デザイントークンの実物（ライト＋ダーク、`prefers-color-scheme` と `data-theme` 両対応、reduced-motion、タップ最小 44px）。WebSpec2Doc の `on-primary` / `surface-3` / `border-strong` / severity `-border` / `motion-*`、UX_Auto_Reviewer の本文幅 68ch を統合
- **`design-system` に「画面の作り方」を追加**: 直値禁止のトークン運用（色 105 種・角丸 11 種・文字 21 段階を整理した実績から）、骨格（globalbar / sidebar / topbar / content）、**操作には必ず結果を返す**（成功＝消えるトースト／失敗＝消えない＋次の行動／処理中／0 件／危険操作の確認、`textContent` で入れる）、アイコン（同梱・CDN 禁止・慣用の形）、文言規約（ボタンは動作名、見出しに動詞を入れない、「（任意）」を付けない）
- **`design-system/references/frameworks.md`**: 出荷物への導線と、ECC `frontend-patterns`・`frontend-design`・`ckm:design`・`uiux_review` との分担表（Ver.6.4 で FW 別の置き場所は `templates/ui/README.md` へ移動）
- `templates/design-system.md` の再現チェックリストに直値・フィードバック・文言・アイコンの項目を追加
- **`templates/components/`**: `feedback.js`（トースト／消えない失敗＋次の行動／処理中／空状態／確認ダイアログ。自己完結）、`icons.js`（Material Symbols 同梱）、`demo.html`（ライト／ダークの実機確認ページ。Playwright で確認済み）
- `templates/github/workflows/test-gates.yml` を Python / Node 両対応（ファイルの有無で自動判定）

## Ver.6.2 での主な更新（2026-08-25）— テスト活動の設計と機械ゲート

WebSpec2Doc で運用してきたテスト活動（テスト戦略・DoD・ISO/IEC/IEEE 29119 文書・機能契約ハーネス・UI 検証マーカー）を汎用化して取り込みました。

- **`skills/test-strategy`**: テストレベル L1〜L4 とゲート基準、テスト種類マトリクス、**ゲートの実行タイミング**（日常は要求時のみ／マイルストーンはフルゲート — 宣言が無かったためテスト資産 17 件が 1 週間陳腐化した実損害から）、変更タイプ別 DoD、完了基準、29119 文書との対応表。references に機能契約ハーネスと `.ui-verified` ゲートの仕様
- **`skills/e2e-cycle`** + `/e2e-cycle`: E2E を設計→Playwright 生成→実行→ODC 分析・修整→コミットの 5 フェーズで、1 起動 1 フェーズで段階停止しながら回す
- **`templates/test/`**（8 本）: `TESTING_STRATEGY` / `DEFINITION_OF_DONE` / 29119 の計画・設計仕様・完了報告・インシデント / `system_test_cases.csv`（Whittaker ツアー観点・severity 列）/ `feature_contracts.yml`
- **`scripts/quality_harness.py`**: 機能契約を検証（実行経路の無い implemented、critical/high の失敗系テスト欠落、契約未登録モジュール、未実装マーカーなど 9 種。NG>0 で exit 1）。回帰テスト `ci/test-quality-harness.sh` 11 ケース。**雛形が新規プロジェクトで PASS することもテスト**
- **`scripts/ui-hash.py` + `scripts/pre-commit-ui-gate.sh`**: E2E 合格時に git hash + UI hash + 時刻を `.ui-verified` に記録し、未検証・検証後変更の UI コミットを止める。刷新期間は `.rebuild-mode` で明示的に免除
- `scripts/init-test-docs.sh <対象> [--ci]` で一式を配置、`templates/github/workflows/test-gates.yml` で CI 実行（手動起動のみ）
- `done-gate`（変更タイプ別・ゲート実行の明記）/ `test-automation` / `qa-review-standards`（29119 導線）/ `rules/functional-integrity.md`（機械検証への導線）を更新

```bash
./scripts/init-test-docs.sh <対象プロジェクト> --ci     # 文書雛形・契約・ゲートスクリプト・CI を配置
python3 scripts/quality_harness.py                       # 機能契約の検証（PASS / FAIL）
```

## Ver.6.1 での主な更新（2026-08-25）— 速度ハーネス・機能完全性・UI/UX 実機レビュー

2026-08 に実プロジェクト（WebSpec2Doc / UX_Auto_Reviewer / my_forward）で育った運用を、キットへ還流しました。

- **`rules/`（新設・常時読み込み）**: `absolute-rules.md`（A-1〜A-10）/ `speed-harness.md`（往復×12秒の見積・環境チートシート・バッチ検証・委譲の型・見積の既定値・進捗の逐次提示）/ `functional-integrity.md`（実行経路を検証するまで完了と言わない）
- **`skills/uiux_review`**: 画面を実際に開いて全状態を確認し、「作った」を「効いている」と報告しない手順（観点表 `references/viewpoints.md` 付き）
- **hooks 3本追加**: `block-gates.py`（pytest / make test / lint をユーザー要求時以外 deny）/ `progress.py` + `statusline.py`（進行中タスクの経過・見積・残りをステータスラインに表示）
- **`templates/settings.sandbox.json`**: sandbox・denyRead・network allowlist・permissions deny の雛形
- `CLAUDE.md.template` / `AGENTS.md.template` を「速度最優先」「必須プロセス」「完了条件」で改訂。「指定外ファイルは読まない」「セッション分割を提案」は廃止（AUDIT-2026-07 C-02 / X-4）
- `install.sh` / `export-project.sh` / `verify.sh` / `test-hooks.sh` が rules と `.py` hooks を扱うよう更新（hooks 回帰テスト 83 ケース）

## Ver.6.0 での主な更新（2026-08）— 開発工程ライフサイクル

RFD から保守運用までの10工程を AI に実行させる層を追加しました。既存の軽量 SDD（spec/plan/tasks）はそのまま残り、**工程分割が必要な案件だけ**がこの層を使います（使い分けの判断表は `skills/dev-lifecycle/SKILL.md` の冒頭）。

```text
RFD → 要件定義 → 基本設計 → 詳細設計 → 実装 → 単体テスト → 結合テスト → システムテスト → 受け入れテスト → 保守運用
      └── V字の対応: 要件↔受け入れ / 基本設計↔システム・結合 / 詳細設計↔単体 ──┘
```

- `skills/dev-lifecycle`: 10工程の成果物・ID 体系・工程ゲート（入口/出口基準）・役割・他スキルへの委譲を規定。詳細は references（`phase-gates.md` / `traceability.md` / `test-levels.md`）
- `templates/lifecycle/`: 工程成果物の雛形11本。`./scripts/init-lifecycle.sh <対象>` で配置（既存ファイルは上書きしない）
- **`scripts/trace-check.sh`**: 要件が設計・実装・テストへ紐づいているかを目視でなく機械検証する。重複定義／未定義参照／所有ファイル違反／追跡表未記載／カバー漏れ／孤立テストの6種別を検出し、NG>0 で exit 1（CI でそのまま落とせる）
- コマンド `/rfd`・`/lifecycle <工程名>`・`/trace` を追加
- GitHub 連携: Issue テンプレート（RFD・要件・欠陥）、関係 ID 欄付き PR テンプレート、手動起動で trace-check を回す `lifecycle-check.yml`
- 回帰テスト `ci/test-trace-check.sh`（15ケース）。**配布する雛形が最初から NG=0 で始まること**もテスト対象

```bash
./scripts/init-lifecycle.sh <対象プロジェクト> --github   # 工程文書＋GitHub テンプレート一式
./scripts/trace-check.sh docs/lifecycle                   # 追跡の機械検証（NG=0 で合格）
./scripts/check-approval.sh                               # 工程承認の機械検査（0=合格 / 1=未承認・失効 / 2=判定不能）
./scripts/check-approval.sh --gate 3                      # 「第3工程に着手してよいか」だけを判定（hook もこれを呼ぶ）
```

## Ver.5.0 での主な更新（2026-07）

- `context-compression` スキルと `/compact-work` コマンドを追加（3層要約・grep/glob優先・決定論的作業のスクリプト化）
- 全資産を監査し修正を適用（`internal/AUDIT-2026-07.md`）。特に **hooks が入力を受け取れず無言で機能停止していた不具合を修復**し、`ci/test-hooks.sh` で回帰テスト化
- キット自体の自己文書化: `project/Vision.md` / `project/PRD.md` / `05_プロジェクト管理/ロードマップ.md`（前提知識ゼロのモデルが開発を継続できる作業台帳）
- `templates/design-system.md`: コード無しで見た目を再現するための視覚的指示書（Webアプリ／HTMLスライド／管理画面）
- `INDEX.md` を2層＋タグ＋参照コストで再構成。ECC 対応表の真実源を `docs/ECC-ASSET-MAP.md` に一本化
- `verify.sh` のチェックリストをリポジトリ実体からの自動導出に変更（資産追加時の更新不要）
