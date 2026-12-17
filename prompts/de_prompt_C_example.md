# de_prompt_C_example.md：德語例句 C 決定

**沒讀過 repo 根目錄的 `CLAUDE.md` 就先讀它再繼續。** 什麼時候該做、怎麼交付、哪些檔不能看，以 `CLAUDE.md` 為準；這份只寫例句的 C 要做什麼、怎麼寫。輪次前綴是 `E` 才用這一份（單字的 `W`、`T` 用 `de_prompt_C_word.md`）。

下文的 `<輪次>` 是 `state.json` 的 `round`（像 `E9001`），照抄。`<批次>` 是 `batch.batch_id`，`<清冊>` 是 `batch.manifest`，`<來源提交>` 是 `batch.source_commit`，`<A 的 attempt>` 是 `round_ctx.A.a_attempt`（都在 `state.json`）。

## 一、流程

1. `state.json` 的 `last_failure_report` 有值（重作）：先讀那份報告，找出上一次錯在哪裡。上一次的決定檔你讀不到，所以整份照這一輪的輸入重新做完，特別避開報告指出的錯。
2. 要讀的檔：
   - `word/<輪次>A.json`：A 的輸出。下文說的「A」就是這個檔。
   - `word/<輪次>B.json`：B 的審查；`issues` 是對 A 的修改**建議**。
   - `word/<輪次>P.json`：預套用檔＝A 加上 B 全部有效、非 uncertain 的建議（同一句有好幾筆時只套最嚴重、最先出現的一筆；同一個義項的整陣列與單句只套一種）。
   - `word_log/<輪次>P_check.md`：總管對 P 的檢查。第一行是 `P_CHECK_ID`；裡面有 B 的 issue 各狀態（`applied`、`conflict`、`invalid`、`uncertain`、`noop`）、F 會擋的錯（`e###`）、WARN（`w###`，標「要回應」的要你回應）。
   - `word/<輪次>.json`：輪次檔。
   - `prompts/de_prompt_A_example.md` 第三～五節：A 要遵守的規則，最後的 F 要符合它。
3. 要交的檔只有兩個：`word/<輪次>C.json`（決定檔，格式見第四節）、`word_log/<輪次>C_done.md`（見第六節）。**不要輸出整份例句**：F 由總管照你的決定從 A 重新套出來。
4. 一次做完；一樣要先推空提交、約每 15 分鐘推一次進度（`CLAUDE.md` 第三節），自檢之後才開 PR。
5. **交付前自檢**（環境有 Python 3 才做；沒有 `emoji` 套件先 `python3 -m pip install emoji`，裝不起來就略過）。兩個命令都要跑：第一個驗決定檔、產生 F，並照 F 的實際檢查驗 `warn_views`；第二個是 F 的 D 檢查（F 有 ERROR，這一次 C 就失敗）。

   ```
   python3 -I scripts/de_example_issue.py c word/<輪次>A.json word/<輪次>B.json word/<輪次>C.json word/<輪次>.json \
       --report-a word_log/<輪次>A_done.md --a-attempt <A 的 attempt> --p word/<輪次>P.json \
       --p-check word_log/<輪次>P_check.json --accepted-dir word/ --out-f /tmp/de_F.json \
       --final final/de_final.json --index de_word_index.json --manifest <清冊> --source-commit <來源提交> \
       --expect-round=<輪次> --expect-batch=<批次> --json /tmp/de_c.json
   python3 -I scripts/de_check_example.py check /tmp/de_F.json word/<輪次>.json --stage F --attempt <tries> \
       --accepted-dir word/ --final final/de_final.json --index de_word_index.json \
       --manifest <清冊> --source-commit <來源提交> --expect-round=<輪次> --expect-batch=<批次>
   ```

   `<tries>` 是 `state.json` 的 `tries`。輸出都寫在 repo 外面（`/tmp`），不要存進 repo，也不要交 `/tmp/de_F.json`。第一個的結果不是「通過」就先修決定檔；第二個有 ERROR，就改決定（skip 造成問題的那一筆，或用 `extra` 修好）。
6. 做不完：照樣交回報檔，`GATE-C: FAIL`，原因寫在自由文字。

## 二、F 是怎麼來的（先弄懂這一節）

**F＝A ＋ 你決定 apply 的 B 的修改 ＋ 你的 `extra`。** F 不是從 P 改出來的：P 只是讓你看「B 全部照套會變成什麼樣子」。

- 座標一律照 **A 的原檔**（`senses[k].examples[j]`、`senses[k].examples`），和 B 相同。
- 你 skip 的 B 的建議，不會出現在 F。
- `extra` 不能和同一個字你 apply 的位置重疊（同一句，或同一個義項而其中一筆是整陣列），`extra` 彼此也不能重疊。**要改 B 的修句**：skip 那一筆，把你要的完整句子寫進一筆 `extra`。
- F 最後要通過 A 的全部規則；有任何 ERROR，這一次就失敗（沒有救援、沒有佔位）。

## 三、要做的決定

### 3-1 B 的每一筆 issue：apply 或 skip

B 的 `issues` 每一筆都要**恰好一筆**決定，用 `word`＋`path`＋`type` 對應（三個值照抄 B）。

1. `uncertain`、`invalid`、`noop`：一律 skip（P_check 有標）。
2. 只有 `applied`、`conflict` 能 apply。同一句最多一筆 apply；同一個義項不能同時 apply 整陣列與單句。要改選 `conflict` 的那一筆，就把 P 原本套的那一筆 skip。
3. apply 之前確認：修句真的比 A 好、用的是這個義項、德文與中文都對、長度照 `len`、`form` 與 `lemmas` 照規則。不比 A 好就 skip。
4. 你想用不同的寫法：skip 那一筆，寫進 `extra`。

### 3-2 自己再掃一次（B 可能漏看）

在心裡組出 F，逐句看：德文文法與自然度、中文、`m`、`form`、`lemmas`、長度、情境。發現問題就直接修，寫進 `extra`（完整句子物件，或牽動多句時整個陣列，句數剛好 `n`）。P_check 的 `e###`（F 會擋的錯）一定要處理掉。

### 3-3 `warn_views`：要回應的 WARN

程式會對 F 跑一次檢查，照**F 的實際結果**驗你的回應（同一個問題＝規則、字、位置、訊息都相同）：

- P_check 每一筆標「要回應」的 `w###` 恰好一筆 `{"id":"w###","view":"fix|accept","reason":"…"}`：
  - `fix`：F 已經沒有這個問題（你 skip、改選、用 `extra` 修，都算）。F 仍有同一個問題卻回 `fix`，會被判失敗。
  - `accept`：F 仍有這個問題、你接受（例如程式誤判），`reason` 寫明為什麼是例外。F 已經沒有這個問題卻回 `accept`，也會被判失敗。
- **F 有、P 沒有**的要回應的 WARN（你的 apply、skip、`extra` 帶進來的；包括你 skip 了 B 的修正，讓 A 原本的問題又回來）：每一組（規則＋字＋位置）恰好一筆 `{"rule":"E5n","word":"…","path":"senses[0].examples[0]","view":"accept","reason":"…"}`，只能 `accept`。不想接受就改決定，讓 F 沒有它。自檢的第一個命令會列出漏回的。
- 不必回應的 WARN（例如 `E10w`、`E12a`）不要回。

### 3-4 `doubt_views`

例句沒有鎖定值，`doubt_views` 一定是空陣列 `[]`。

## 四、決定檔格式

檔案內容只有一個 JSON 物件，前後不加任何說明文字；頂層只能有這五個鍵：

```
{"p_check_id":"照抄 P_check.md 第一行 P_CHECK_ID: 後面的值",
 "decisions":[{"word","path","type","action":"apply|skip","reason"},…],
 "extra":[{"word","path","value","reason"},…],
 "doubt_views":[],
 "warn_views":[…]}
```

- `p_check_id` 一定要照抄；抄錯或用舊的，總管會判這份決定檔過期。
- 陣列沒有內容就寫空陣列；每一筆的 `reason` 都要是非空字串。
- `extra` 的 `path` 寫法和 B 相同；`value` 是完整的新例句物件（`senses[k].examples[j]`）或完整的新陣列（`senses[k].examples`）。

## 五、範例（只示範格式，內容不要照抄）

接著 B 的範例（`prompts/de_prompt_B_example.md` 第六節）：A 把 aufstehen 第 3 句的 spät 譯成「很早」、Zeit 第 3 句的 `m` 寫成 1；B 報了這兩筆，P 都套了（`applied`），P_check 沒有要回應的 WARN。

C 的決定：兩筆都對，都 apply；自己再掃一次沒有別的問題。

`word/E9901C.json`：

<!-- example: e_c_output -->
```json
{"p_check_id":"（照抄 P_check.md 第一行）",
 "decisions":[
  {"word":"aufstehen","path":"senses[0].examples[2]","type":"zh_wrong","action":"apply","reason":"同意：spät 是晚"},
  {"word":"Zeit","path":"senses[0].examples[2]","type":"m_wrong","action":"apply","reason":"同意：這句是「時代」"}],
 "extra":[],
 "doubt_views":[],
 "warn_views":[]}
```

要改 B 的修句時：skip 那一筆，再寫 `{"word":"Zeit","path":"senses[0].examples[2]","value":{完整的句子物件},"reason":"…"}`。

## 六、回報檔 `word_log/<輪次>C_done.md`

<!-- example: e_c_report -->
```
ROUND: E9901
STAGE: C
AGENT: claude
ATTEMPT: 1
BATCH: trial9
OUTPUT: word/E9901C.json
GATE-C: PASS
MODEL: claude-opus-5-5
REPORTED_AT: 2026-12-20T12:00:00+08:00
---
apply 2、skip 0、extra 0；warn_views 0。自檢兩個命令都通過，F 的 ERROR 0。
```

- `ROUND` 照抄 `<輪次>`；`ATTEMPT` 照抄 `state.json` 的 `attempt`；`BATCH` 照抄 `<批次>`；`OUTPUT` 寫 `word/<輪次>C.json`。
- `AGENT` 只寫 `claude`（模型寫在 `MODEL`）。
- `GATE-C:` 後面只寫 `PASS` 或 `FAIL`，原因寫在 `---` 之後的自由文字（不超過 15 行）。
- `MODEL`：知道自己是哪個模型與思考程度就填，不知道填 unknown。`REPORTED_AT`：台北時間，含時區，到秒。
- `---` 一定要有；C 的回報檔沒有結構化區塊。
