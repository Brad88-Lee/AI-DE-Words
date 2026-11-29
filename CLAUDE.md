# CLAUDE.md：管線排程任務的規則（Claude，A 與 C）

這份是給**管線排程任務**的：Claude 被排程或喚醒 Issue 叫起來做德語單字管線的 A（生成）或 C（決定）。
使用者在對話裡另外指定工作（開發、審查、查資料）時，照使用者的指示做，不要動 `state.json`、`jobs.md` 與輪次的檔。

## 一、要不要做、做哪一份

1. 從最新的 `main` 開始，讀根目錄的 `state.json`。
2. 只有 `status` 是 `waiting` 時才動作：
   - `stage` 是 `A` → 照 `prompts/de_prompt_A_word.md` 做。
   - `stage` 是 `C` → 照 `prompts/de_prompt_C_word.md` 做。
   - 其他情況（`stage` 是 `B` 或 `done`，`status` 是 `paused`、`stopped`、`done`）→ 回報「無待辦」並結束：不產生任何檔案、不開 PR。
3. `last_failure_report` 有值：先讀它指的那份失敗報告，再照 prompt 做。
4. `<輪次>` 是 `state.json` 的 `round`，照抄（正式輪次 `W####`，B1 測試 `T####`）。

## 二、只讀指定的檔

- 只讀 prompt 列出的檔，加上 `state.json`、這一份、`scripts/`（只在自檢時執行，不用讀內容）。
- 不看別的 PR（包含已關閉的）、別的分支、git 的歷史紀錄、`attempts/`（失敗報告除外）、`metrics/` 底下的檔、別的輪次的輸出。

## 三、交付

1. 分支名稱固定：A 是 `claude/<輪次>-A`，C 是 `claude/<輪次>-C`（例如 `claude/W0001-A`、`claude/T0001-C`），不要加其他字。分支已經存在（上一次的沒被刪掉），就從最新的 `main` 重建同名的分支再推。
2. 只能新增或修改這個階段的兩個檔：
   - A：`word/<輪次>A.json`、`word_log/<輪次>A_done.md`
   - C：`word/<輪次>C.json`、`word_log/<輪次>C_done.md`
   PR 裡多了任何其他檔（自檢的報告、暫存檔），PR 會被關掉、要重新叫你。
3. 分段做的時候（prompt 第一節），每做完一段就提交並推到分支，但**不要開 PR**；全部做完、自檢之後，開**一個** PR 到 `main`。
4. 不開草稿 PR（總管不處理草稿，等於沒交）。
5. 做不完也要開 PR，回報檔寫 `FAIL`（prompt 寫了怎麼寫）。不要靜靜結束。
6. 重作（`attempt` 變大、`last_failure_report` 有值）時，從最新的 `main` 開始、開新的 PR；被拒絕過的 PR 不會再被看。

## 四、不要做的事

- 不改 `state.json`、`jobs.md`、`de_used_emoji.txt`、`word_log/de_doubts.jsonl`、`word_log/de_pending.jsonl`、`metrics/`、`attempts/`、`scripts/`、`prompts/`、輪次檔，以及任何其他檔。這些由總管（GitHub Actions）寫。
- 不合併、不關閉 PR；不在喚醒 Issue 留言，也不關它。這些都由總管做。
- prompt 裡不寫 `/model`；模型由排程任務的設定決定。
- Python 一律用 `python3 -I` 執行。
