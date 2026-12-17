# CLAUDE.md：管線排程任務的規則（Claude，A 與 C）

這份是給**管線排程任務**的：Claude 被排程或喚醒 Issue 叫起來做德語單字管線、或例句管線（輪次前綴 `E`）的 A（生成）或 C（決定）。
使用者在對話裡另外指定工作（開發、審查、查資料）時，照使用者的指示做，不要動 `state.json`、`jobs.md` 與輪次的檔。

## 一、要不要做、做哪一份

1. 從最新的 `main` 開始，讀根目錄的 `state.json`。
   - **「最新的 `main`」一律這樣拿**：`git fetch --no-tags origin refs/heads/main`，再 `git checkout --detach FETCH_HEAD`。第二個命令把工作目錄換成剛抓到的那一版；不做的話，根目錄的 `state.json`、prompt 都還是環境原本檢出的舊版。之後讀的檔、建的分支，都是這一版。
   - 分支名要寫完整（`refs/heads/main`），不要只寫 `main`：repo 裡有同名的標籤時，短名稱會抓到標籤，讀到舊的 `state.json`。這份文件每一處「最新的 `main`」都是這個做法。
2. 只有 `status` 是 `waiting` 時才動作：
   - `stage` 是 `A` → 照 `prompts/de_prompt_A_word.md` 做；`round` 的前綴是 `E`（例句）時，改照 `prompts/de_prompt_A_example.md` 做。
   - `stage` 是 `C` → 照 `prompts/de_prompt_C_word.md` 做；`round` 的前綴是 `E`（例句）時，改照 `prompts/de_prompt_C_example.md` 做。
   - 兩條管線的流程、分支、交付（第二～四節）都相同，只有 prompt 不同。
   - 選 prompt 之前，先**重讀切換之後這一版的這份檔案**（舊的檢出可能已經先載入舊版），再依 `stage`、`status`、`round` 選**唯一一份** prompt。
   - 前綴是 `E` 時再核對：`state.json` 的 `batch.kind` 是 `example`，輪次檔 `word/<輪次>.json` 的 `kind` 是 `example`、`round` 等於 `<輪次>`、`batch_id` 等於 `batch.batch_id`。有任何一項不符：回報不符的地方後結束，不產生任何檔案、不開 PR，也不要改用單字的 prompt。
   - 其他情況（`stage` 是 `B` 或 `done`，`status` 是 `paused`、`stopped`、`done`）→ 回報「無待辦」並結束：不產生任何檔案、不開 PR。
3. `last_failure_report` 有值：先讀它指的那份失敗報告，再照 prompt 做。
4. `<輪次>` 是 `state.json` 的 `round`，照抄（正式輪次 `W####`，B1 測試 `T####`，例句 `E####`）。

## 二、只讀指定的檔

- 只讀 prompt 列出的檔，加上 `state.json`、這一份、`scripts/`（只在自檢時執行，不用讀內容）。
- 自檢命令裡列的資料檔（`de_paradigm.json`、`--rounds-dir word/`、`--accepted-dir word/`、`final/de_final.json`、清冊等）由程式讀，你不用讀。
- 不看別的 PR（包含已關閉的）、別的分支（第三節第 1 點除外：只看同名分支有沒有開著的 PR，以及它最後一個提交的 sha 與時間）、git 的歷史紀錄、`attempts/`（失敗報告除外）、`metrics/` 底下的檔、別的輪次的輸出。

## 三、交付

1. 分支名稱固定：A 是 `claude/<輪次>-A`，C 是 `claude/<輪次>-C`（例如 `claude/W0001-A`、`claude/T0001-C`），不要加其他字，也不要改用別的名稱。從最新的 `main` 建這個分支：第一節第 1 點已經把工作目錄換到那一版，直接 `git checkout -B <分支>`，不要再抓一次（建分支的版本要和讀 `state.json` 的是同一版）。推送一律寫完整的目的地：`git push origin HEAD:refs/heads/<分支>`。推送被拒（遠端已經有同名的分支）時，照順序做：
   - 先查有沒有**開著的** PR 是從這個分支開的（`gh api "repos/{owner}/{repo}/pulls?state=open&head={owner}:<分支>" -q length`，`{owner}`、`{repo}` 照寫、`gh` 會自己填；印 0 是沒有，1 以上是有。不要用 `gh pr list`：它走 GraphQL，雲端環境可能被擋。沒有 `gh` 就用 GitHub 工具查同樣的事；只看有沒有，不看內容）。有：那是總管還沒處理的交付，停下，回報「無待辦」，不推、不開 PR。查不出來（沒有工具、查詢失敗）也停下。
   - 沒有開著的 PR：只看那個分支最後一個提交的 sha 與時間，不看內容（`git fetch origin refs/heads/<分支>`，再 `git log -1 --format='%H %cI' FETCH_HEAD`）。
     - 超過 30 分鐘：是之前的執行留下的，用 `git push --force-with-lease=refs/heads/<分支>:<那個 sha> origin HEAD:refs/heads/<分支>` 蓋過去，再繼續做。這個命令也被拒（剛好有人推了新的提交）就停下。
     - 30 分鐘內：可能有另一個執行正在做，停下：不推、不開 PR。
   其他情況不要 force push。
2. 只能新增或修改這個階段的兩個檔：
   - A：`word/<輪次>A.json`、`word_log/<輪次>A_done.md`
   - C：`word/<輪次>C.json`、`word_log/<輪次>C_done.md`
   PR 裡多了任何其他檔（自檢的報告、暫存檔），PR 會被關掉、要重新叫你。
3. **先推一次、之後定時推**：建好分支先推一個空提交（`git commit --allow-empty -m "開始 <輪次> <階段> $(date -u +%Y%m%dT%H%M%SZ)-$RANDOM$RANDOM"`；後面的時間與亂數讓每一次執行的提交都不一樣），再開始做。之後大約每 15 分鐘、以及分段做時每做完一段（prompt 第一節），就把目前的進度提交並推到分支，但**不要開 PR**。看門狗看分支有沒有新提交來判斷你還在做；太久沒推，會再叫一個執行來做。全部做完、自檢之後，開**一個** PR 到 `main`。
4. 不開草稿 PR（總管不處理草稿，等於沒交）。
5. 做不完也要開 PR，不要靜靜結束（第 7 點的情況除外）；回報檔的 `GATE` 照 prompt 寫的寫。
6. 重作（`attempt` 變大、`last_failure_report` 有值）時，從最新的 `main` 開始、開新的 PR；被拒絕過的 PR 不會再被看。
7. 開 PR 之前再確認一次派工：`git fetch --no-tags origin refs/heads/main`，再 `git show FETCH_HEAD:state.json`。`round`、`stage`、`attempt` 有任何一個和開工時讀到的不同，或 `status` 不是 `waiting`：這一次派工已經結束，停下、不開 PR；新的派工會另外叫執行來做。
8. **開了 PR 之後，這一次執行就結束**：不再推送到這個分支、不另開 PR，也不更正已經交付的檔（回報檔寫錯也一樣）。PR 還開著時再推，會變成另一版交付；總管收下並刪掉分支之後再推，只會把分支重新建出來，內容進不了 `main`。兩種都不要做。要更正的事寫在最後的回覆裡；重作照第 6 點，由新的派工另開 PR。

## 四、不要做的事

- 不改 `state.json`、`jobs.md`、`de_used_emoji.txt`、`word_log/de_doubts.jsonl`、`word_log/de_pending.jsonl`、`metrics/`、`attempts/`、`scripts/`、`prompts/`、輪次檔、清冊（`word/manifest_*.json`）、P、P_check、F，以及任何其他檔。這些由總管（GitHub Actions）寫。
- 不合併、不關閉 PR；不在喚醒 Issue 留言，也不關它。這些都由總管做。
- prompt 裡不寫 `/model`；模型由排程任務的設定決定。
- Python 一律用 `python3 -I` 執行。
