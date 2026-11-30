# de_prompt_C_word.md：德語單字 C 決定

**沒讀過 repo 根目錄的 `CLAUDE.md` 就先讀它再繼續。** 什麼時候該做、怎麼交付、哪些檔不能看，以 `CLAUDE.md` 為準；這份只寫 C 要做什麼、怎麼寫。

下文的 `<輪次>` 是 `state.json` 的 `round`，照抄（正式輪次像 `W0001`，B1 測試像 `T0001`）。

## 一、流程

1. `state.json` 的 `last_failure_report` 有值（重作）：先讀那份報告，找出上一次錯在哪裡。上一次的決定檔你讀不到，所以整份照這一輪的輸入重新做完，特別避開報告指出的錯。
2. 要讀的檔：
   - `word/<輪次>A.json`：A 的輸出（已由總管正規化）。下文說的「A」就是這個檔。
   - `word/<輪次>B.json`：B 的審查；`issues` 是對 A 的修正**建議**。
   - `word/<輪次>P.json`：預套用檔＝A 加上 B 全部有效、非 uncertain 的建議（同一個位置有好幾筆時，只套嚴重度最高、最先出現的那一筆）。
   - `word_log/<輪次>P_check.md`：總管對 P 的檢查。第一行是 `P_CHECK_ID`；裡面有 F 會擋的錯（`e###`）、WARN（`w###`）、疑義（`d###`），以及 B 的 issue 各狀態的筆數與「要注意的」：狀態 `invalid`（無效，附原因）、`conflict`（同一個位置已有別筆被套用），以及「會破壞鎖定」的。`uncertain` 看 B 的 `severity`；`fix` 和 A 的現值相同的（`noop`）不另外列，要你自己比。
   - `word_log/<輪次>P_check.json`：同一份檢查的機器格式，只給自檢命令用，你不用讀。
   - `word/<輪次>.json`：輪次檔（`given` 鎖定值、`hints` 提示）。
   - `word_log/<輪次>A_done.md`：A 的回報檔（自檢要用它的 `ATTEMPT`）。
   - `prompts/de_prompt_A_word.md` 第二～七節：A 要遵守的規則，最後的資料要符合它。
3. 要交的檔只有兩個：`word/<輪次>C.json`（決定檔，格式見第四節）、`word_log/<輪次>C_done.md`（見第六節）。**不要輸出整份資料**：最後的資料（F）由總管照你的決定從 A 重新套出來。
4. **分段**：輪次檔檔頭有 `parts` 時，照它分段做決定。每做完一段，把目前為止的決定寫進決定檔，提交並推到分支（不開 PR），再做下一段；段與段之間等 `rest_minutes` 分鐘（用 `sleep`；0 就不等；環境沒辦法等就在回報檔照實寫，不要假裝等過）。最後一段做完、整份自檢之後才開 PR。沒有 `parts` 就一次做完。不分段也一樣要先推空提交、約每 15 分鐘推一次進度（`CLAUDE.md` 第三節）。
5. **交付前自檢**（環境有 Python 3 才做；沒有 `emoji` 套件先 `python3 -m pip install emoji`，裝不起來就略過）：

   ```
   python3 -I scripts/de_validate.py c word/<輪次>A.json word/<輪次>B.json word/<輪次>C.json word/<輪次>.json \
       --report-a word_log/<輪次>A_done.md --a-attempt <A 回報檔的 ATTEMPT> --p-check word_log/<輪次>P_check.json \
       --paradigm de_paradigm.json --index de_word_index.json --rounds-dir word/ --used-emoji de_used_emoji.txt \
       --out-f /tmp/de_F.json --json /tmp/de_c_check.json
   ```

   輸出都寫在 repo 外面（`/tmp`），不要存進 repo，也不要交 `/tmp/de_F.json`。結果不是「通過」就先修決定檔。
6. 做不完：照樣交回報檔，`GATE-C: FAIL`，原因寫在自由文字。

## 二、F 是怎麼來的（先弄懂這一節）

**F＝A ＋ 你決定 apply 的 B 的 issue ＋ 你的 `extra`。** F 不是從 P 改出來的：P 只是讓你看「B 全部照套會變成什麼樣子」。

- 你 skip 的 B 的建議，不會出現在 F。
- `extra` 是在「A ＋ 你 apply 的修改」之上再套；所以 **`extra` 的 `senses[i]` 序號，照「A ＋ 你 apply 的修改」數，不是照 P 數**。
- `extra` 的 path 不能和同一個字你 apply 的 path 相同或重疊（`senses` 涵蓋這個字全部的 `senses[…]`），同一個字的兩筆 `extra` 也不能重疊。
- 這個字只要 B 有 `path: "senses"` 的 issue，你改義項的 `extra` 就只能用 `path: "senses"`，不能用 `senses[i]…`（`topics`、`emoji`、`image_query` 不受影響）。要在 B 的整個義項修改之上再改，就 skip 那一筆，把你要的完整義項陣列寫進一筆 `extra`。
- A 交不出來的字（`{"word","error"}` 佔位）不能有 `extra`。
- F 最後要通過 A 的全部規則；有任何 ERROR，這一次就失敗。

## 三、要做的決定

### 3-1 B 的每一筆 issue：apply 或 skip

B 的 `issues` 每一筆都要**恰好一筆**決定，用 `word`＋`path`＋`type` 對應（三個值照抄 B 的寫法）。例外只有兩種，這兩種不寫決定：
- 那一筆的 `word`、`path`、`type` 有一個不是字串（對應不到）。
- `path` 是 `given.*`，而且 P_check 沒把它標成 `invalid`（B 懷疑鎖定值，見下面）。`given.*` 被標成 `invalid` 的，照樣要寫一筆 skip。

只有下列都通過才 apply：

1. `word` 在 A 裡存在；`path` 是 `senses[i]…` 時，那個義項也存在；欄位可以是 A 已經寫的，也可以是該詞性允許、但 A 沒寫的選填鍵（等於新增）。`fix` 是針對這個欄位寫的（不是別的欄位、別的字）。
2. `severity` 是 `uncertain`：一律 skip。P_check 標 `invalid` 的、`fix` 和 A 的現值相同的：一律 skip。`fix` 是 null 而 `severity` 不是 uncertain：代表設成 null 或刪除，對的話照樣 apply。
3. 套用後型態與值都符合 A 的規則（詞性允許的鍵、值域、形態格式、台灣用語）。
4. 套用後仍符合鎖定值（輪次檔的 `given`）；P_check 標「會破壞鎖定」的，除非你另外處理好，否則 skip。
5. 中文意思要和詞性一致，用台灣繁體與台灣慣用語。
6. 同一個位置有兩筆以上的建議（P 只套了一筆，其他標 `conflict`）：以較合理的那一筆為準 apply，其他都 skip；同一個位置最多一筆 apply。要改選 `conflict` 的那一筆，就把 P 原本套的那一筆 skip。
7. 套用後不可比 A 更差、更怪。
8. 你想用不同的值：skip 那一筆，把你的值寫進 `extra`。

沒被標 `invalid` 的 `given.*` issue（B 懷疑鎖定值）不用決定、也不會被套用；它會出現在 P_check 的疑義裡，用 `doubt_views` 表示看法。

### 3-2 自己再掃一次（B 可能漏看）

決定完之後，在心裡組出 F，逐字檢查：各詞性必有的鍵都在；義項 ≤ 4、每個義項的 `zh` ≤ 4；台灣用語、沒有簡體字；`emoji` 的規則（第一個意思、Emoji 13 以前、沒有重複）；`topics` ≤ 3。發現問題就直接修，寫進 `extra`。

P_check 的 `e###`（F 會擋的錯）一定要處理掉：skip 造成問題的那一筆，或用 `extra` 修好。

### 3-3 `warn_views`：回應 P_check 標「要回應」的 WARN

每一筆標「要回應」的 `w###` 都要恰好一筆回應，其他的不要回：
- `fix`：你讓 F 在那一塊和 P 不同（skip B 的建議、改選另一筆、用 `extra` 修，都算）。回 `fix` 但 F 和 P 在那一塊其實一樣，會被判失敗。
- `accept`：維持 P 的樣子，`reason` 寫明為什麼這是例外。

### 3-4 `doubt_views`：對疑義表示看法

P_check 標「要回應」的 `d###`（來源有 A 或 B 的）每一筆都要恰好一筆看法：`agree`（同意鎖定值錯了）、`disagree`（鎖定值是對的）、`unsure`。只有 D（程式）來源的可以不回。看法不會改資料，只會記進疑義清單，之後統一處理。

## 四、決定檔格式

檔案內容只有一個 JSON 物件，前後不加任何說明文字；頂層只能有這五個鍵：

```
{"p_check_id":"照抄 P_check.md 第一行 P_CHECK_ID: 後面的值",
 "decisions":[{"word","path","type","action":"apply|skip","reason"},…],
 "extra":[{"word","path","value","reason"},…],
 "doubt_views":[{"id":"d001","view":"agree|disagree|unsure","reason"},…],
 "warn_views":[{"id":"w001","view":"fix|accept","reason"},…]}
```

- `p_check_id` 一定要照抄；抄錯或用舊的，總管會判這份決定檔過期。
- 四個陣列沒有內容就寫空陣列；每一筆的 `reason` 都要是非空字串。
- `extra` 的 `path` 寫法和 B 相同（`senses[i].欄位`、`senses[i].forms.pret`、`topics`、`emoji`、`image_query`、`senses`），不能是 `given.*`；`value` 是新值本身，規則和 B 的 `fix` 相同（null 代表設成 null 或刪除）。
- 鎖定值錯了不要用 `extra` 改，用 `doubt_views` 表示看法。
- möchten 的 `pret`、`perf` 是 null 是規定，不是錯誤。

## 五、範例（只示範格式，內容不要照抄）

接著 B 的範例（`prompts/de_prompt_B_word.md` 第七節）：A 把 Wörterbuch 的 `parts` 寫成 Wörter、Buch，anrufen 的過去式寫成 rufte an，又把 anrufen 拆成兩個形態完全相同的義項；B 報了 `parts` 與兩個過去式。P 套了 B 的三筆，`word_log/W9901P_check.md` 列出一筆要回應的 WARN：

<!-- example: c_pcheck_line -->
```
- w001 W6a（要回應） anrufen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
```

C 的決定：`parts` 照 B 改；anrufen 的兩個義項要合併，所以兩筆過去式都 skip，改用一筆 `extra` 寫出合併後的完整義項陣列（過去式已改成 rief an），並回應 w001。這一輪沒有疑義，`doubt_views` 是空陣列。

`word/W9901C.json`：

<!-- example: c_output -->
```json
{"p_check_id":"（照抄 P_check.md 第一行）",
 "decisions":[
  {"word":"Wörterbuch","path":"senses[0].parts","type":"parts_wrong","action":"apply","reason":"同意：parts 寫原形 Wort、Buch"},
  {"word":"anrufen","path":"senses[0].forms.pret","type":"forms_wrong","action":"skip","reason":"值是對的，但兩個義項要合併，改用 extra 寫整個義項陣列（裡面的過去式已是 rief an）"},
  {"word":"anrufen","path":"senses[1].forms.pret","type":"forms_wrong","action":"skip","reason":"同上一筆"}],
 "extra":[
  {"word":"anrufen","path":"senses","value":[{"pos":"v.","zh":["打電話給（某人）","打電話"],"forms":{"pres3":"ruft an","pret":"rief an","perf":"hat angerufen"},"sep":"an"}],"reason":"兩個義項意思相關、形態相同，合併成一個（回應 w001）"}],
 "doubt_views":[],
 "warn_views":[{"id":"w001","view":"fix","reason":"已用 extra 合併成一個義項"}]}
```

有疑義時 `doubt_views` 的寫法：`{"id":"d003","view":"disagree","reason":"Duden 的複數就是輪次檔寫的這個"}`。

## 六、回報檔 `word_log/<輪次>C_done.md`

<!-- example: c_report -->
```
ROUND: W9901
STAGE: C
AGENT: claude
ATTEMPT: 1
OUTPUT: word/W9901C.json
GATE-C: PASS
MODEL: claude-opus-5-5
REPORTED_AT: 2026-12-01T12:00:00+08:00
---
apply 1、skip 2、extra 1；warn_views 1（fix 1）；doubt_views 0。自檢通過。
```

- `ROUND` 照抄 `<輪次>`；`ATTEMPT` 照抄 `state.json` 的 `attempt`；`OUTPUT` 寫 `word/<輪次>C.json`。
- `GATE-C:` 後面只寫 `PASS` 或 `FAIL`，原因寫在 `---` 之後的自由文字（不超過 15 行）。
- `MODEL`：知道自己是哪個模型與思考程度就填，不知道填 unknown。`REPORTED_AT`：台北時間，含時區，到秒。
- C 的回報檔沒有結構化區塊；數字由總管統計，自由文字只寫摘要。
