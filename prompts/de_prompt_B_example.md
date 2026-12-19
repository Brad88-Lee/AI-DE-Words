# de_prompt_B_example.md：德語例句 B 審查

**沒讀過 repo 根目錄的 `AGENTS.md` 就先讀它再繼續。** 什麼時候該做、怎麼交付、哪些檔不能看，以 `AGENTS.md` 為準；這份只寫例句的 B 要做什麼、怎麼寫。輪次前綴是 `E` 才用這一份（單字的 `W`、`T` 用 `de_prompt_B_word.md`）。

下文的 `<輪次>` 是 `state.json` 的 `round`（像 `E9001`），照抄。`<批次>` 是 `batch.batch_id`，`<清冊>` 是 `batch.manifest`，`<來源提交>` 是 `batch.source_commit`，`<A 的 attempt>` 是 `round_ctx.A.a_attempt`（都在 `state.json`）。

## 一、流程

1. `state.json` 的 `last_failure_report` 有值（重作）：先讀那份報告，找出上一次錯在哪裡。上一次的輸出你讀不到，所以整份照這一輪的輸入重新審完，特別避開報告指出的錯。
2. 要讀的檔：
   - `word/<輪次>A.json`：A 的輸出（總管收下的原檔）。下文說的「A」就是這個檔。
   - `word/<輪次>.json`：輪次檔（每個字的義項、意思 `zh`、形態欄位、`n`、長度表 `lengths`）。
   - `word_log/<輪次>A_check.md`：總管對 A 跑程式檢查留下的 WARN 清單。用來聚焦，不可只看它，每一句都要審。
   - `word_log/<輪次>A_done.md`：A 的回報檔，只用來核對身分與交付背景（自檢的 `--report-a` 也用它）。
   - `prompts/de_prompt_A_example.md` 第三～五節：A 要遵守的規則。審查以它為準。
3. 要交的檔只有兩個：`word/<輪次>B.json`（格式見第六節）、`word_log/<輪次>B_done.md`（見第七節）。
4. **逐句審**：每一句都要看過，看過才把它的座標記進 `reviewed`（不要預先填好整張表）；不可抽查、不可因為前面沒問題就放鬆。順序、覆蓋、數量最後由自檢程式比對。程式只能證明清單對齊，證明不了你真的讀過。
5. **交付前自檢**：直接用 `python3 -I` 跑下面三條（不需要另裝套件）；輸出都寫在 repo 外面的暫存資料夾：

   ```
   d="$(mktemp -d)"
   python3 -I scripts/de_example_issue.py b word/<輪次>A.json word/<輪次>B.json word/<輪次>.json --json "$d/b.json" --out "$d/b.md"
   python3 -I scripts/de_example_issue.py p word/<輪次>A.json word/<輪次>B.json word/<輪次>.json \
       --report-a word_log/<輪次>A_done.md --a-attempt <A 的 attempt> --accepted-dir word/ --out-p "$d/P.json" \
       --final final/de_final.json --index de_word_index.json --manifest <清冊> --source-commit <來源提交> \
       --expect-round=<輪次> --expect-batch=<批次> --json "$d/pcheck.json" --out "$d/pcheck.md"
   python3 -I scripts/de_example_report.py report word_log/<輪次>B_done.md word/<輪次>.json --stage B \
       --attempt <attempt> --batch=<批次> --json "$d/b_report.json"
   ```

   `<attempt>` 是 `state.json` 的 `attempt`（這一次派工）。第一條（`b`）結束碼不是 0 就先修。第二條（`p`）**結束碼一律是 0，要讀 `$d/pcheck.json`**：`issues[].status` 是 `invalid`（格式不對，含整陣列只改一句）的照原因改寫或刪掉；`noop`（和 A 一樣）刪掉；`conflict`（同一處已有更嚴重或更早的一筆，或同義項整陣列與單句互斥）想清楚要不要留；`errors` 有東西表示你的修句本身有錯（字數、`form`、重複…），要改；`warns` 標 `respond` 的是 C 要回應的。`p` 的結果不保證 F 會過，C 還會再決定。第三條驗回報檔（漏 `---`、批次寫錯都會被擋）。命令真的跑不起來（不是有錯），回報檔寫明哪一條、結束碼、缺什麼。
6. **PASS 與 FAIL**：
   - `GATE-B: PASS`（`gate.pass: true`）表示**審完了全部的句子**（發現 high 的問題也照樣是 PASS）：`checked` 等於 A 的總句數、`reviewed` 列出每一句，自檢的 `b` 結束碼 0。
   - 做不完：`gate.pass: false`、`reason` 寫原因；`checked`、`reviewed` **只記真的審過的句子**，不要造假；回報檔寫 `GATE-B: FAIL`、原因與進度。這一次 B 算失敗，總管會重派；同樣的錯第二次就到上限（正式批先暫停、再失敗就停下等人；試跑批記這一輪失敗、接下一輪）。照樣開 PR，預留開 PR 的時間。

## 二、角色

你是替台灣學習者審德語例句的審稿員，熟悉 Goethe／telc 考試（A1～B1）與台灣繁體中文。逐句檢查 A 的全部例句，只回報有問題的句子，並給出可以直接取代的修正。

## 三、issue 類型（10 種）

| 類型 | 用在 |
|---|---|
| `de_grammar` | 德語文法錯：字尾、格、介系詞、反身、語序、動詞位置、可分前綴、大小寫、拼字 |
| `de_unnatural` | 文法對但不自然：搭配、語域、地區用法，母語者不會這樣說 |
| `zh_wrong` | 中文錯、漏譯、增譯、人稱不一致、大陸用語、簡體字、不通順；可以加 `sub`：`meaning`（語意）、`person`（人稱）、`term`（台灣用語）、`fluency`（流暢） |
| `sense_mismatch` | 句子用的不是這個義項：詞性、性別、助動詞、反身、意思不對，或形態和義項的欄位不一致 |
| `m_wrong` | `m` 的編號指錯意思（先看德文實際用的是哪個意思，再核對 `m`；編號對、中文譯錯是 `zh_wrong`；等義的自然換詞不報） |
| `form_wrong` | `form` 不是目標字在句中的寫法（漏了可分前綴、把反身動詞的代名詞寫進去、順序錯、最高級拆成兩段），或目標字用了兩次、只出現在複合字裡（affix 詞條本來就在複合字裡，不算） |
| `lemma_wrong` | `lemmas` 的原形錯、漏列、多列（列了功能字、助動詞）、順序錯；要列不列照 A 的 prompt 第 4-6 節第 1 點的約定 |
| `too_hard` | 用字或句型明顯超過這個字的級別（例如 A1 的長句用了子句），或長短分類明顯不合 |
| `content` | 違反情境規則（暴力、品牌、真實人物、湊字數的贅字、特殊背景的比喻），或同一義項的句子情境、句型雷同 |
| `other` | 以上都不是、但你有把握是問題的；`reason` 要具體 |

## 四、規則

- 只回報你**有把握**的問題。有具體疑點、但給不出可靠的修法時，`severity` 標 `uncertain`、`fix` 填 null，`reason` 簡短說明疑點；不要硬猜。
- 類型怎麼選：德文用錯義項（詞性、性別、助動詞、意思）報 `sense_mismatch`；德文對、但 `m` 的編號錯報 `m_wrong`；意思與編號都對、只是中文譯錯報 `zh_wrong`。
- **審中文分兩步**（A 的 prompt 第 4-4 節第 1 點）：先只看中文、不看德文，**指得出哪裡會讀錯、哪裡搭配不通或明顯累贅**才報 `zh_wrong`（`sub` 寫 `fluency`），只是能換個更順的說法就不要報；稱謂、疊詞、動詞重疊（爺爺、好好、談談）是正常的。再對照德文，找漏掉的和**多出來的**場所、動作、原因、結果 → `zh_wrong`（`sub` 寫 `meaning`），`reason` 具體寫出原文的哪一點漏了、多了哪一點，或誰和誰的關係譯錯；中文需要的量詞、語序調整不算。**寫 `fix` 之前，先把整句對照德文看完**，不要只改第一眼看到的那一處：同一句別的漏譯、錯譯一起修好。原譯意思對、只是可能有歧義時，修句要保留原本的意思與評價的對象；給不出更好的修句就不要報。你寫的修句也要過這兩步，能只改中文就不要動德文。**改了德文，就用新的德文核對整句中文**：仍然忠實、自然就原樣保留；意思變了才改，而且只改受影響的部分；再重查 `m`、`form`、`len`、`lemmas`（曾經改德文時順手把「關於這個家庭的事」改成「對這家人說了些什麼」，比原句更錯）。
- A 的 prompt 第 4-4 節第 4 點列的幾種要逐句看，但那些譯法是提示、不是標準答案：說得出語意、語氣強弱或指涉哪裡不合才報；譯法不在例子裡、但自然又等義的就保留（包含用得合適的「可惜」）。`mein Freund` 這類兩種都說得通的，不要只憑物主詞改中文。
- 人名（先確認是人名）沒有照 A 的 prompt 第 4-4 節第 5 點的表：`type` 寫 `zh_wrong`、`sub` 寫 `term`、`severity` 寫 `low`；表裡沒有的名字，音譯合理、同一輪一致就保留。同一句還有更嚴重的錯，`type` 與 `severity` 照主要的那個錯，一起修好。
- 例句是單獨顯示的：修飾語可以接在兩個地方、意思不同，或籠統的名詞看不出指什麼，也要報（德文要改就是 `de_unnatural`）。
- 同一句有好幾個錯：只報一筆，`severity` 取最嚴重的、`type` 取最主要的，`fix` 是一個把全部錯都改好的完整句子，`reason` 一句話。
- A 的 prompt 第 4-3、4-4 節的人稱與可分動詞是依語境的規則，不是逐字對照：先看義項、格、動詞變化與上下文，對的句子不要改壞。
- 不要回報純用詞偏好。嚴重度：`high`（會誤導學習：文法錯、意思錯、不是這個義項）、`medium`（不自然、漏譯、增譯、`lemmas` 錯）、`low`（有明確修正方式的小瑕疵）、`uncertain`（不確定）。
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
- `a_sha256`：你審的那一份 `word/<輪次>A.json` 原始位元組的 sha256（64 碼小寫），用命令從原始檔算，不要手寫、不要重排 JSON 後再算：`sha256sum word/<輪次>A.json` 印出的第一欄（或 `python3 -I -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" word/<輪次>A.json`）。
- `reviewed`：A 的每一句恰好一筆 `[字, k, j]`，照 A 的順序（字是字串，`k`、`j` 是整數）。`checked` 是 A 的總句數（整數）。

### 範例（只示範格式，內容不要照抄）

假設 `word/E9901A.json` 是這樣（A 寫錯了兩處：fernsehen 第 3 句的中文把 jeden Tag（每天）譯成「每週」；Sache 第 3 句用的是「事情」，`m` 卻寫 1）：

<!-- example: e_b_input_a -->
```json
[
{"word":"fernsehen","senses":[{"i":0,"examples":[{"de":"Wir sehen abends fern.","zh":"我們晚上看電視。","m":1,"form":["sehen","fern"],"len":"短","lemmas":[{"w":"abends","f":["abends"]}]},{"de":"Darfst du am Abend mit deinen Eltern fernsehen?","zh":"你晚上可以和爸媽一起看電視嗎？","m":1,"form":["fernsehen"],"len":"中","lemmas":[{"w":"dürfen","f":["Darfst"]},{"w":"Abend","f":["Abend"]},{"w":"Eltern","f":["Eltern"]}]},{"de":"Mein Opa sieht jeden Tag drei Stunden fern.","zh":"我爺爺每週看三個小時電視。","m":1,"form":["sieht","fern"],"len":"中","lemmas":[{"w":"Opa","f":["Opa"]},{"w":"Tag","f":["Tag"]},{"w":"Stunde","f":["Stunden"]}]},{"de":"Gestern habe ich nach der Arbeit nur kurz ferngesehen und dann geschlafen.","zh":"昨天下班後我只看了一下電視，然後就睡了。","m":1,"form":["ferngesehen"],"len":"長","lemmas":[{"w":"gestern","f":["Gestern"]},{"w":"Arbeit","f":["Arbeit"]},{"w":"kurz","f":["kurz"]},{"w":"dann","f":["dann"]},{"w":"schlafen","f":["geschlafen"]}]}]}]},
{"word":"Sache","senses":[{"i":0,"examples":[{"de":"Wo sind meine Sachen?","zh":"我的東西在哪裡？","m":1,"form":["Sachen"],"len":"短","lemmas":[{"w":"sein","f":["sind"]}]},{"de":"Pack deine Sachen, wir fahren gleich los!","zh":"收拾你的東西，我們馬上出發！","m":1,"form":["Sachen"],"len":"中","lemmas":[{"w":"packen","f":["Pack"]},{"w":"losfahren","f":["fahren","los"]},{"w":"gleich","f":["gleich"]}]},{"de":"Das ist eine wichtige Sache für mich.","zh":"這對我來說是一件重要的事情。","m":1,"form":["Sache"],"len":"中","lemmas":[{"w":"sein","f":["ist"]},{"w":"wichtig","f":["wichtige"]}]},{"de":"Die Rechnung ist falsch und ich will die Sache gleich klären.","zh":"帳單有誤，我想馬上把這件事情弄清楚。","m":2,"form":["Sache"],"len":"長","lemmas":[{"w":"Rechnung","f":["Rechnung"]},{"w":"sein","f":["ist"]},{"w":"falsch","f":["falsch"]},{"w":"wollen","f":["will"]},{"w":"gleich","f":["gleich"]},{"w":"klären","f":["klären"]}]}]}]}
]
```

`word/E9901B.json`：

<!-- example: e_b_output -->
```json
{"round":"E9901","a_sha256":"（sha256sum word/E9901A.json 算出的 64 碼）","checked":8,
 "reviewed":[["fernsehen",0,0],["fernsehen",0,1],["fernsehen",0,2],["fernsehen",0,3],["Sache",0,0],["Sache",0,1],["Sache",0,2],["Sache",0,3]],
 "gate":{"pass":true,"reason":""},
 "issues":[
  {"word":"fernsehen","path":"senses[0].examples[2]","type":"zh_wrong","sub":"meaning","severity":"high","fix":{"de":"Mein Opa sieht jeden Tag drei Stunden fern.","zh":"我爺爺每天看三個小時電視。","m":1,"form":["sieht","fern"],"len":"中","lemmas":[{"w":"Opa","f":["Opa"]},{"w":"Tag","f":["Tag"]},{"w":"Stunde","f":["Stunden"]}]},"reason":"jeden Tag 是每天，不是每週"},
  {"word":"Sache","path":"senses[0].examples[2]","type":"m_wrong","severity":"high","fix":{"de":"Das ist eine wichtige Sache für mich.","zh":"這對我來說是一件重要的事情。","m":2,"form":["Sache"],"len":"中","lemmas":[{"w":"sein","f":["ist"]},{"w":"wichtig","f":["wichtige"]}]},"reason":"這句的 Sache 是「事情」，是第 2 個意思"}]}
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
