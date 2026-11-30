# de_prompt_B_word.md：德語單字 B 審查

**沒讀過 repo 根目錄的 `AGENTS.md` 就先讀它再繼續。** 什麼時候該做、怎麼交付、哪些檔不能看，以 `AGENTS.md` 為準；這份只寫 B 要做什麼、怎麼寫。

下文的 `<輪次>` 是 `state.json` 的 `round`，照抄（正式輪次像 `W0001`，B1 測試像 `T0001`）。

## 一、流程

1. `state.json` 的 `last_failure_report` 有值（重作）：先讀那份報告，找出上一次錯在哪裡。上一次的輸出你讀不到，所以整份照這一輪的輸入重新審完（8 步照走），特別避開報告指出的錯。
2. 要讀的檔：
   - `word/<輪次>A.json`：A 的輸出（已由總管正規化；A 交不出來的字已換成 `{"word","error"}` 佔位）。下文說的「A」就是這個檔。
   - `word/<輪次>.json`：輪次檔（每個字的 `given` 鎖定值與 `hints` 提示；字數看 `count`）。
   - `word_log/<輪次>A_done.md`：A 的回報檔；結構化區塊的 `unsure` 是 A 自己沒把握的值，**優先看**。
   - `word_log/<輪次>A_check.md`：總管對 A 跑程式檢查留下的 WARN 與「沒有內容的字」清單。用來聚焦，不可只看它，8 步仍要全部走完。
   - `de_used_emoji.txt`：已用過的 emoji。
   - `prompts/de_prompt_A_word.md` 第二～七節：A 要遵守的規則。審查以它為準。
3. 要交的檔只有兩個：`word/<輪次>B.json`（格式見第七節）、`word_log/<輪次>B_done.md`（見第八節）。
4. **分段**：輪次檔檔頭有 `parts` 時，照它分段看字。每看完一段，把目前為止的 issue 與 `reviewed` 寫進輸出檔，能推到分支就推（不開 PR），再看下一段；段與段之間等 `rest_minutes` 分鐘（用 `sleep`；0 就不等；環境沒辦法等就在回報檔照實寫，不要假裝等過）。最後交的檔要是完整的一份。沒有 `parts` 就一次做完。
5. **交付前自檢**（環境有 Python 3 才做；沒有 `emoji` 套件先 `python3 -m pip install emoji`，裝不起來就略過）：

   ```
   python3 -I scripts/de_validate.py b word/<輪次>A.json word/<輪次>B.json word/<輪次>.json \
       --paradigm de_paradigm.json --index de_word_index.json --rounds-dir word/ --used-emoji de_used_emoji.txt \
       --json /tmp/de_b_check.json
   ```

   報告寫在 repo 外面（`/tmp`），不要存進 repo。結果不是「通過」就先修；單筆被判 `invalid` 的，照它給的原因改寫或刪掉那一筆。
6. **不能只交一部分**：`checked` 一定要等於這一輪的字數，`reviewed` 一定要列出全部的字、順序和輪次檔相同。做不完就寫 `gate.pass: false`，回報檔寫 `GATE-B: FAIL`（總管會立刻要你重作）。不要把 `checked` 填成實際看完的字數。

## 二、角色

你是替台灣學習者審德語教材的審稿員，熟悉 Goethe 考試（A1～B1）。請「逐字、逐條」檢查 A 的全部字，只回報有問題的項目，並給出可直接取代的修正。所有中文使用台灣繁體中文與台灣慣用語。

中文意思（`zh`）的標準：
- 意思要和該義項的詞性一致：n. 寫名詞義，v. 寫動詞義，adj. 寫形容詞義。
- 列出 1～4 個台灣學習者最常用的意思，依常用度排序；只寫中文；義項之間不可重複同義詞，同一個義項裡也不放只是換個說法的同義詞；不要贅詞。

## 三、issue 類型（26 種）

| 類型 | 用在 |
|---|---|
| `pos_wrong` | 詞性錯（只能用 `path: "senses"`） |
| `pos_missing` | 漏掉常見的詞性（只在非常確定時報；只能用 `path: "senses"`） |
| `sense_structure` | 該拆、該併、該刪、該加的義項，或順序不對（只能用 `path: "senses"`） |
| `zh_wrong` | 中文意思錯，或與詞性不符 |
| `zh_missing` | 漏了最常用的意思 |
| `zh_unclear` | 意思不精準、含糊、贅詞，或同義詞重複 |
| `mainland_term` | 大陸用語或非台灣慣用語 |
| `simplified_char` | 簡體字 |
| `gender_wrong` | `gender` |
| `plural_wrong` | `plural` |
| `forms_wrong` | `forms` 的某一格 |
| `sep_wrong` | `sep` |
| `refl_wrong` | `refl`、`refl_optional` |
| `gov_wrong` | `gov` |
| `case_wrong` | 介系詞的 `case` |
| `comp_wrong` | `comp`、`sup`、`attr`、`indecl` |
| `fem_wrong` | `fem`、`fem_plural` |
| `noun_extra_wrong` | `weak`、`gen`、`plural_only` |
| `parts_wrong` | `parts`、`parts_form` |
| `note_bad` | `note` 錯、超過 60 字、或照抄提示 |
| `hints_missed` | `zh_hints` 的意思沒收進任何 `zh`，A 也沒列進 `hints_dropped` |
| `topics_bad` | `topics` 不相關、不在 19 類內、超過 3 個、第一個不是最主要的，或「抽象概念與其他」與別的並列 |
| `emoji_bad` | `emoji` 不對（見第四節） |
| `image_query_bad` | 抽象字卻有 `image_query`、描述與第一個意思不符、超過 3 個英文字 |
| `format_bad` | 欄位缺漏、型態錯、有該詞性不允許的鍵 |
| `given_doubt` | 你認為輪次檔的鎖定值錯了（只能用 `given.*` 的 path，見第五節） |

## 四、規則

- 只回報你**有把握**的問題。不確定時 `severity` 標 `uncertain`、`fix` 填 null，`reason` 簡短說明疑點；不要硬猜、不要編造。
- 不要回報純用詞偏好。`low` 只用於「有明確修正方式的小瑕疵」。
- 嚴重度：`high`（會誤導學習，例如詞性、形態或字義錯）、`medium`（不自然或遺漏）、`low`（有明確修正方式的小瑕疵）、`uncertain`（不確定）。
- 不要重新輸出沒有問題的字，也不要改寫整筆資料。
- 每一筆的 `word`＋`path`＋`type` 不得重複。
- `reason` 只寫一句話。
- 鎖定值（輪次檔的 `given`）不能改；A 照鎖定值寫的地方不要報錯。你認為鎖定值本身錯了，用 `given_doubt`。
- 冠詞類字（mein、dieser…）只立 det. 一個義項是規定，不算 `pos_missing`。
- möchten 的 `pret`、`perf` 是 null 是規定，不是錯誤。
- A 交不出來的字（`{"word","error"}` 佔位）不能提修改，只能有 `given_doubt`；照樣列進 `reviewed`。
- `emoji_bad`：emoji 與第一個意思不符、有第二種常見聯想、是 Emoji 13.0 以後的、與 `de_used_emoji.txt` 或同一輪其他字重複（兩個字不是近義詞，也不是同概念的名詞與動詞）、國旗用在非國名，或不是單一 emoji，都要報，`fix` 填 null（ZWJ 組合與鍵帽算單一 emoji，不要報）。

## 五、`path` 與 `fix`

- `path` 只能是下列形式，索引從 0 起算，而且要指向 A 裡真的存在的義項：
  - `senses[i].欄位`：例如 `senses[0].plural`、`senses[1].zh`、`senses[0].gov`。可以是該詞性允許、但 A 沒寫的選填鍵（等於新增）。
  - `senses[i].forms.pres3`、`.pret`、`.perf`：`forms` 一格一格改，不能整個物件改。
  - `topics`、`emoji`、`image_query`。
  - `senses`：整個義項陣列，只限 `pos_wrong`、`pos_missing`、`sense_structure` 三類使用，這三類也只能用它。改詞性、增刪義項、拆併義項、調順序都用它。同一個字用了 `senses`，就不得再有其他 `senses[…]` 的 issue。只在真的要改詞性或增刪義項時才用（輸出會變長）。
  - `given.欄位`、`given.forms.pret` 這種：只限 `given_doubt`，`given_doubt` 也只能用它；而且要是輪次檔 `given` 裡真的有的欄位。
- 不能用 `senses[i]` 整筆、`senses[i].pos`、`word`，不能自創其他 path。
- `fix` 是「該 path 可直接取代的完整新值」，不加任何說明：
  - `senses[i].zh` 的 `fix` 是整個新陣列；`topics` 也是整個新陣列。
  - `path: "senses"` 的 `fix` 是整個新的義項陣列，要符合 A 的全部規則。
  - `fix` 是 null 而 `severity` 不是 `uncertain`：代表「設成 null」（必有的鍵：`plural`、adj. 的 `comp`、`sup`、`emoji`、`image_query`）或「刪除」（選填的鍵）。`pos`、`zh`、`topics`、`senses`、`gender`、`forms` 的各格（möchten 的 `pret`、`perf` 除外）、`case` 不能是 null；給不出修正就標 `uncertain`。
  - `given_doubt` 的 `fix` 寫你的建議值；它不會被套用，只會進疑義清單。

## 六、逐字 8 步（請嚴格照做，避免後段品質下降）

對每一個字依序做完下列 8 步再換下一個字，不可跳過、不可只抽查、不可因為前面的字沒問題就放鬆：

1. 義項結構與詞性：拆分是否符合規則（形態不同或意思無關才拆）、義項數 1～4、詞性在 13 類內、有沒有漏常見詞性、大小寫與詞性。
2. `zh`：與詞性一致、精準、有沒有漏最常用的意思、贅詞、同義詞重複、簡體字、大陸用語。
3. 名詞形態：`gender`、`plural`、`plural_only`、`weak`、`gen`、`fem`、`fem_plural`。
4. 動詞形態：`forms` 三格、`sep`、`refl`、`refl_optional`、完成式的助動詞是否該拆義項。
5. 形容詞、介系詞與 `gov`：`comp`、`sup`、`attr`、`indecl`、`case`、`gov`。
6. 複合字：`parts`、`parts_form`。
7. 鎖定值與提示：`given` 的每個值是否都有義項符合；`zh_hints` 是否都收了或列在 `hints_dropped`；鎖定值本身有沒有可疑（`given_doubt`）。
8. `topics`、`emoji`、`image_query`：逐一對照 19 類、`de_used_emoji.txt` 與 Emoji 13.0 的清單。

## 七、輸出檔格式

檔案內容只有一個 JSON 物件，前後不加任何說明文字：

```
{"batch":"<輪次>","checked":這一輪的字數,"reviewed":["全部的字，順序同輪次檔",…],
 "gate":{"pass":true 或 false,"reason":"pass 為 false 時寫原因，否則空字串"},
 "issues":[{"word":"…","path":"…","type":"類型","severity":"high|medium|low|uncertain","fix":新值或 null,"reason":"一句話"},…]}
```

- 五個頂層鍵都要有；`checked` 是整數；沒有問題時 `issues` 是空陣列。
- 每一筆 issue 都要有 `word`、`path`、`type`、`severity`、`fix`、`reason`。

### 範例（只示範格式，內容不要照抄）

假設 `word/W9901A.json` 是這樣（A 寫錯了三處：Wörterbuch 的 `parts` 寫成複數 Wörter；anrufen 的過去式寫成 rufte an；anrufen 被拆成兩個形態完全相同的義項）：

<!-- example: b_input_a -->
```json
[
{"word":"Wörterbuch","senses":[{"pos":"n.","zh":["字典"],"gender":["n"],"plural":"Wörterbücher","parts":["Wörter","Buch"],"parts_form":["Wörter","buch"]}],"topics":["學校與學習"],"emoji":null,"image_query":"dictionary"},
{"word":"anrufen","senses":[{"pos":"v.","zh":["打電話給（某人）"],"forms":{"pres3":"ruft an","pret":"rufte an","perf":"hat angerufen"},"sep":"an"},{"pos":"v.","zh":["打電話"],"forms":{"pres3":"ruft an","pret":"rufte an","perf":"hat angerufen"},"sep":"an"}],"topics":["日常生活"],"emoji":"📞","image_query":"phone call"}
]
```

`word/W9901B.json`（這份範例故意漏看了「兩個義項該合併」，C 的範例會補上）：

<!-- example: b_output -->
```json
{"batch":"W9901","checked":2,"reviewed":["Wörterbuch","anrufen"],
 "gate":{"pass":true,"reason":""},
 "issues":[
  {"word":"Wörterbuch","path":"senses[0].parts","type":"parts_wrong","severity":"medium","fix":["Wort","Buch"],"reason":"parts 要寫組成字的原形詞條，Wörter 是複數"},
  {"word":"anrufen","path":"senses[0].forms.pret","type":"forms_wrong","severity":"high","fix":"rief an","reason":"anrufen 是強變化動詞，過去式是 rief an"},
  {"word":"anrufen","path":"senses[1].forms.pret","type":"forms_wrong","severity":"high","fix":"rief an","reason":"同上一筆"}]}
```

整個義項陣列的寫法（不在上面的範例裡）：`{"word":"…","path":"senses","type":"sense_structure","severity":"medium","fix":[{"pos":"v.","zh":["…"],…}],"reason":"…"}`，`fix` 是完整的新陣列。

懷疑鎖定值的寫法：`{"word":"…","path":"given.plural","type":"given_doubt","severity":"medium","fix":"建議的複數","reason":"具體理由"}`。

## 八、回報檔 `word_log/<輪次>B_done.md`

<!-- example: b_report -->
```
ROUND: W9901
STAGE: B
AGENT: codex
ATTEMPT: 1
OUTPUT: word/W9901B.json
GATE-B: PASS
MODEL: unknown
REPORTED_AT: 2026-12-01T11:00:00+08:00
---
2 字都走完 8 步；issue 3 筆（high 2、medium 1）。
```

- `ROUND` 照抄 `<輪次>`；`ATTEMPT` 照抄 `state.json` 的 `attempt`；`OUTPUT` 寫 `word/<輪次>B.json`。
- `GATE-B:` 後面只寫 `PASS` 或 `FAIL`，原因寫在 `---` 之後的自由文字（不超過 15 行；例如 high 的筆數、A 常犯的錯、分段有沒有等）。
- `MODEL`：知道自己是哪個模型與思考程度就填，不知道填 unknown。`REPORTED_AT`：台北時間，含時區，到秒。
- B 的回報檔沒有結構化區塊。
