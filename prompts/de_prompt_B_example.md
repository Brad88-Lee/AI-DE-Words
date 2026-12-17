# de_prompt_B_example.md：德語例句 B 審查

**沒讀過 repo 根目錄的 `AGENTS.md` 就先讀它再繼續。** 什麼時候該做、怎麼交付、哪些檔不能看，以 `AGENTS.md` 為準；這份只寫例句的 B 要做什麼、怎麼寫。輪次前綴是 `E` 才用這一份（單字的 `W`、`T` 用 `de_prompt_B_word.md`）。

下文的 `<輪次>` 是 `state.json` 的 `round`（像 `E9001`），照抄。`<批次>` 是 `batch.batch_id`，`<清冊>` 是 `batch.manifest`，`<來源提交>` 是 `batch.source_commit`，`<A 的 attempt>` 是 `round_ctx.A.a_attempt`（都在 `state.json`）。

## 一、流程

1. `state.json` 的 `last_failure_report` 有值（重作）：先讀那份報告，找出上一次錯在哪裡。上一次的輸出你讀不到，所以整份照這一輪的輸入重新審完，特別避開報告指出的錯。
2. 要讀的檔：
   - `word/<輪次>A.json`：A 的輸出（總管收下的原檔）。下文說的「A」就是這個檔。
   - `word/<輪次>.json`：輪次檔（每個字的義項、意思 `zh`、形態欄位、`n`、長度表 `lengths`）。
   - `word_log/<輪次>A_check.md`：總管對 A 跑程式檢查留下的 WARN 清單。用來聚焦，不可只看它，每一句都要審。
   - `prompts/de_prompt_A_example.md` 第三～五節：A 要遵守的規則。審查以它為準。
3. 要交的檔只有兩個：`word/<輪次>B.json`（格式見第六節）、`word_log/<輪次>B_done.md`（見第七節）。
4. **逐句審**：每一句都要看過，看過才列進 `reviewed`；不可抽查、不可因為前面沒問題就放鬆。
5. **交付前自檢**（環境有 Python 3 才做；沒有 `emoji` 套件先 `python3 -m pip install emoji`，裝不起來就略過）：

   ```
   python3 -I scripts/de_example_issue.py b word/<輪次>A.json word/<輪次>B.json word/<輪次>.json --json /tmp/de_b.json
   python3 -I scripts/de_example_issue.py p word/<輪次>A.json word/<輪次>B.json word/<輪次>.json \
       --report-a word_log/<輪次>A_done.md --a-attempt <A 的 attempt> --accepted-dir word/ --out-p /tmp/de_P.json \
       --final final/de_final.json --index de_word_index.json --manifest <清冊> --source-commit <來源提交> \
       --expect-round=<輪次> --expect-batch=<批次> --json /tmp/de_pcheck.json
   ```

   報告寫在 repo 外面（`/tmp`），不要存進 repo。第一個（`b`）的結果不是「通過」就先修。第二個（`p`）看你的建議套上去會怎樣：狀態是 `invalid`（格式不對）的照它給的原因改寫或刪掉；`noop`（和 A 一樣）刪掉；`conflict`（同一處已有更嚴重的一筆）想清楚要不要留；`P 的 D 檢查` 的 ERROR 表示你的修句本身有錯（字數、`form`、重複…），要改。`p` 的結果不保證 F 會過，C 還會再決定。
6. **不能只交一部分**：`checked` 一定要等於 A 的總句數，`reviewed` 一定要列出每一句。做不完就寫 `gate.pass: false`，回報檔寫 `GATE-B: FAIL`。不要把沒看的句子列進 `reviewed`。

## 二、角色

你是替台灣學習者審德語例句的審稿員，熟悉 Goethe／telc 考試（A1～B1）與台灣繁體中文。逐句檢查 A 的全部例句，只回報有問題的句子，並給出可以直接取代的修正。

## 三、issue 類型（10 種）

| 類型 | 用在 |
|---|---|
| `de_grammar` | 德語文法錯：字尾、格、介系詞、反身、語序、動詞位置、可分前綴、大小寫、拼字 |
| `de_unnatural` | 文法對但不自然：搭配、語域、地區用法，母語者不會這樣說 |
| `zh_wrong` | 中文錯、漏譯、增譯、人稱不一致、大陸用語、簡體字、不通順；可以加 `sub`：`meaning`（語意）、`person`（人稱）、`term`（台灣用語）、`fluency`（流暢） |
| `sense_mismatch` | 句子用的不是這個義項：詞性、性別、助動詞、反身、意思不對，或形態和義項的欄位不一致 |
| `m_wrong` | `m` 指錯意思（或中文裡目標字的譯法和 `zh` 第 `m` 個意思不一致） |
| `form_wrong` | `form` 不是目標字在句中的寫法（漏了可分前綴、把反身代名詞寫進去、順序錯），或目標字用了兩次、只出現在複合字裡 |
| `lemma_wrong` | `lemmas` 的原形錯、漏列、多列（列了功能字、助動詞）、順序錯 |
| `too_hard` | 用字或句型明顯超過這個字的級別（例如 A1 的長句用了子句），或長短分類明顯不合 |
| `content` | 違反情境規則（暴力、品牌、真實人物、湊字數的贅字、特殊背景的比喻），或同一義項的句子情境、句型雷同 |
| `other` | 以上都不是、但你有把握是問題的；`reason` 要具體 |

## 四、規則

- 只回報你**有把握**的問題。不確定時 `severity` 標 `uncertain`、`fix` 填 null，`reason` 簡短說明疑點；不要硬猜。
- 不要回報純用詞偏好。嚴重度：`high`（會誤導學習：文法錯、意思錯、不是這個義項）、`medium`（不自然、漏譯、`lemmas` 錯）、`low`（有明確修正方式的小瑕疵）、`uncertain`（不確定）。
- 不要重新輸出沒有問題的句子。每一筆的 `word`＋`path`＋`type` 不得重複；`reason` 只寫一句話。
- 程式已經擋掉的格式錯（字數、標點、重複）不用再報；`A_check.md` 的 WARN（標「要回應」的）要看，真的是問題就報。
- 不要求每句都能出四種題；不審時態比例。

## 五、`path` 與 `fix`

座標一律照 **A 的原檔**：`senses[k]` 的 `k` 是 A 裡 `senses` 陣列的位置（從 0 起算），`examples[j]` 是那個義項的第 `j` 句（從 0 起算）。

- `senses[k].examples[j]`：改一句。`fix` 是**完整的新例句物件**（`de`、`zh`、`m`、`form`、`len`、`lemmas` 六個鍵都要有），要符合 A 的全部規則。只改中文也要給整句物件（其他欄位照抄 A）。不能只改一句的單一欄位（`de`、`form`、`lemmas` 互相牽動）。
- `senses[k].examples`：改整個義項的句子陣列。只用在牽動多句的修改（`m` 的分配要重排、同一義項好幾句要一起重寫）；`fix` 是完整的新陣列，句數剛好 `n`。和 A 相比只改了一句的整陣列會被判 `invalid`：單句請用上一種。
- 同一句不要報兩筆；同一個義項報了整陣列，就不要再報那個義項的單句（P 只會套其中一筆）。
- 修句要用這個義項、長度照 `len`、和同一輪別的句子不重複。

## 六、輸出檔格式

檔案內容只有一個 JSON 物件，前後不加任何說明文字：

```
{"round":"<輪次>","a_sha256":"A 的 sha256","checked":A 的總句數,"reviewed":[[字,k,j],…],
 "gate":{"pass":true 或 false,"reason":"pass 為 false 時寫原因，否則空字串"},
 "issues":[{"word":"…","path":"…","type":"類型","severity":"high|medium|low|uncertain","fix":新值或 null,"reason":"一句話"},…]}
```

- 六個頂層鍵都要有；沒有問題時 `issues` 是空陣列。`zh_wrong` 可以多一個 `sub`，其他類型不可以有額外的鍵。
- `a_sha256`：你審的那一份 `word/<輪次>A.json` 原始位元組的 sha256（64 碼小寫），用命令算，不要手寫：`sha256sum word/<輪次>A.json`（或 `python3 -I -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" word/<輪次>A.json`）。
- `reviewed`：A 的每一句恰好一筆 `[字, k, j]`，照 A 的順序（字是字串，`k`、`j` 是整數）。`checked` 是 A 的總句數（整數）。

### 範例（只示範格式，內容不要照抄）

假設 `word/E9901A.json` 是這樣（A 寫錯了兩處：aufstehen 第 3 句的中文把 spät（晚）譯成「很早」；Zeit 第 3 句用的是「時代」，`m` 卻寫 1）：

<!-- example: e_b_input_a -->
```json
[
{"word":"aufstehen","senses":[{"i":0,"examples":[{"de":"Ich stehe morgen früh auf.","zh":"我明天早上起床。","m":1,"form":["stehe","auf"],"len":"短","lemmas":[{"w":"morgen","f":["morgen"]},{"w":"früh","f":["früh"]}]},{"de":"Im Bus steht Paul für eine alte Frau auf.","zh":"在公車上，保羅為一位老太太站了起來。","m":2,"form":["steht","auf"],"len":"中","lemmas":[{"w":"Bus","f":["Bus"]},{"w":"alt","f":["alte"]},{"w":"Frau","f":["Frau"]}]},{"de":"Am Wochenende stehen wir meistens spät auf.","zh":"週末我們通常很早起床。","m":1,"form":["stehen","auf"],"len":"中","lemmas":[{"w":"Wochenende","f":["Wochenende"]},{"w":"meistens","f":["meistens"]},{"w":"spät","f":["spät"]}]},{"de":"Heute bin ich zu spät aufgestanden und habe den Bus verpasst.","zh":"我今天太晚起床，錯過了公車。","m":1,"form":["aufgestanden"],"len":"長","lemmas":[{"w":"heute","f":["Heute"]},{"w":"spät","f":["spät"]},{"w":"Bus","f":["Bus"]},{"w":"verpassen","f":["verpasst"]}]}]}]},
{"word":"Zeit","senses":[{"i":0,"examples":[{"de":"Hast du heute Zeit?","zh":"你今天有時間嗎？","m":1,"form":["Zeit"],"len":"短","lemmas":[{"w":"haben","f":["Hast"]},{"w":"heute","f":["heute"]}]},{"de":"Wir haben leider keine Zeit für einen Kaffee.","zh":"很可惜，我們沒有時間喝咖啡。","m":1,"form":["Zeit"],"len":"中","lemmas":[{"w":"haben","f":["haben"]},{"w":"leider","f":["leider"]},{"w":"Kaffee","f":["Kaffee"]}]},{"de":"In dieser Zeit gab es keine Handys.","zh":"那個時代沒有手機。","m":1,"form":["Zeit"],"len":"中","lemmas":[{"w":"geben","f":["gab"]},{"w":"Handy","f":["Handys"]}]},{"de":"Mein Opa erzählt gern Geschichten aus der Zeit seiner Kindheit.","zh":"我爺爺喜歡講他童年時代的故事。","m":2,"form":["Zeit"],"len":"長","lemmas":[{"w":"Opa","f":["Opa"]},{"w":"erzählen","f":["erzählt"]},{"w":"gern","f":["gern"]},{"w":"Geschichte","f":["Geschichten"]},{"w":"Kindheit","f":["Kindheit"]}]}]}]}
]
```

`word/E9901B.json`：

<!-- example: e_b_output -->
```json
{"round":"E9901","a_sha256":"（sha256sum word/E9901A.json 算出的 64 碼）","checked":8,
 "reviewed":[["aufstehen",0,0],["aufstehen",0,1],["aufstehen",0,2],["aufstehen",0,3],["Zeit",0,0],["Zeit",0,1],["Zeit",0,2],["Zeit",0,3]],
 "gate":{"pass":true,"reason":""},
 "issues":[
  {"word":"aufstehen","path":"senses[0].examples[2]","type":"zh_wrong","sub":"meaning","severity":"high","fix":{"de":"Am Wochenende stehen wir meistens spät auf.","zh":"週末我們通常很晚起床。","m":1,"form":["stehen","auf"],"len":"中","lemmas":[{"w":"Wochenende","f":["Wochenende"]},{"w":"meistens","f":["meistens"]},{"w":"spät","f":["spät"]}]},"reason":"spät 是晚，不是早"},
  {"word":"Zeit","path":"senses[0].examples[2]","type":"m_wrong","severity":"high","fix":{"de":"In dieser Zeit gab es keine Handys.","zh":"那個時代沒有手機。","m":2,"form":["Zeit"],"len":"中","lemmas":[{"w":"geben","f":["gab"]},{"w":"Handy","f":["Handys"]}]},"reason":"這句的 Zeit 是「時代」，是第 2 個意思"}]}
```

不確定時的寫法：`{"word":"…","path":"senses[0].examples[3]","type":"de_unnatural","severity":"uncertain","fix":null,"reason":"這個搭配在德國少見，不確定"}`。

## 七、回報檔 `word_log/<輪次>B_done.md`

<!-- example: e_b_report -->
```
ROUND: E9901
STAGE: B
AGENT: codex
ATTEMPT: 1
BATCH: trial9
OUTPUT: word/E9901B.json
GATE-B: PASS
MODEL: unknown
REPORTED_AT: 2026-12-20T11:00:00+08:00
---
8 句逐句審完；issue 2 筆（high 2）。自檢 b 通過，p 兩筆都 applied。
```

- `ROUND` 照抄 `<輪次>`；`ATTEMPT` 照抄 `state.json` 的 `attempt`；`BATCH` 照抄 `<批次>`；`OUTPUT` 寫 `word/<輪次>B.json`。
- `AGENT` 只寫 `codex`（模型寫在 `MODEL`）。
- `GATE-B:` 後面只寫 `PASS` 或 `FAIL`，原因寫在 `---` 之後的自由文字（不超過 15 行；例如 high 的筆數、A 常犯的錯）。
- `MODEL`：知道自己是哪個模型與思考程度就填，不知道填 unknown。`REPORTED_AT`：台北時間，含時區，到秒。
- `---` 一定要有；B 的回報檔沒有結構化區塊。
