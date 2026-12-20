# 德語版單字管線：D 檢查、套用、總管主流程、收尾與 B1 測試流程（操作手冊）

德語版單字管線的 D 檢查程式。規格：架構討論 5-5 第 1、5、6 點、A3a 更新第 6、10 項。
以英文版 `AI-EN-Words` 的 `check_batch.py`、`check_extra.py`、`vocab_schema.py`、`taiwan_terms.py`、`error_signature.py` 為底。

本檔是這個 repo 程式與測試的操作手冊（A5 第 ① 段搬進來）；**正本在這個 repo**。答案檔不進任何 repo。

位置：程式 `scripts/`、測試 `tests/`、B1 的樣本檔與計畫檔 `b1/`、正式輪次之後的覆蓋檔 `fix/` 與成品 `final/`（見第 ⑤ 段）、`de_paradigm.json`／`de_word_index.json`／`de_used_emoji.txt` 在根目錄。下面的命令都在 repo 根目錄執行。文中的 D 編號（D0028 等）是另外保存的討論紀錄，這裡查不到；規則本身都已經寫在這份手冊與 `scripts/de_check_rules.json`。

## 檔案

| 檔案 | 內容 |
|---|---|
| `scripts/de_check_word.py` | 檢查主程式：`check`（A／P／F 共用）與 `answers`（對答案模式）兩個子命令 |
| `scripts/de_check_rules.json` | 規則登記表：編號、等級、是否要 C 回應、說明、門檻參數。改等級只改這個檔 |
| `scripts/de_schema.py` | 共用常數：19 類 topics、13 種詞性、各詞性必有與可有的鍵、介系詞清單 |
| `scripts/de_taiwan_terms.py` | 大陸用語清單（以英文版為底，拿掉「地鐵」） |
| `scripts/de_issue.py` | 第 ② 段的共用核心（沒有命令列）：path 定位、單筆 issue 分類、B 檔檢查、P 的取捨、輸出格式、P_CHECK_ID |
| `scripts/de_apply.py` | `norm`（正規化 A）、`p`（產生 P） |
| `scripts/de_validate.py` | `b`（B 檔）、`c`（決定檔；驗過才寫出 F）、`report`（回報檔，含 S12、I3） |
| `scripts/de_pcheck.py` | 產生 `W####P_check`（e###、w###、d### 編號與 P_CHECK_ID） |
| `scripts/de_calibrate_given.py` | 校準工具：用輪次檔的鎖定值算每條形態規則誤判幾筆 |
| `tests/test_de_check_word.py` | 單元測試 72 項（含 ChatGPT 審查 D0013、D0018、D0020、D0022、D0024 與獨立複驗 D0016 指出的問題的回歸測試） |
| `tests/test_de_segment2.py` | 第 ② 段的測試 86 項（每條規則一過一不過、D0029 R01～R15、D0030、D0032、D0034、D0036、D0038 的反例、命令列不當掉、B 與決定檔各隨機變造 500 次） |
| `scripts/de_steward.py` | 第 ③a 段：總管主流程（狀態機）。`process-pr`、`human-action`、`record-issue`、`init`；給 ③b 呼叫的 `on_timeout`、`on_resume_due`、`pause_for` |
| `scripts/de_round.py` | 第 ③a 段：每輪的寫檔與統計（沒有命令列）：`de_used_emoji.txt`、`de_doubts.jsonl`、`de_pending.jsonl`、`metrics/` 三個 csv、`W####A_check.md`、`W####F_check.md` |
| `tests/test_de_steward.py` | 第 ③a 段的測試 117 項（D0041 5-2 的每一類、5-3 的隨機事件 500 次、`--identity-only`、Codex 審查 D0046、D0048 的 B01～B07 回歸測試） |
| `tests/seg3a_env.py` | 第 ③a 段測試的架子：暫存的 repo、PR 檢出資料夾、暫存產物；改壞交付的函式；5-4 的情境 |
| `tests/regen_segment3a.py` | 重產 `tests/fixtures/seg3a/expected/`（F 後寫檔的八種預期輸出；跑完逐筆看 diff） |
| `tests/run_segment3a.py` | 本機實跑（D0041 5-4）：T9001 模擬一整輪，印出 `jobs.md`、最後的 `state.json`、F 後寫出的檔 |
| `tests/fixtures/seg3a/` | 第二輪的小基準 T9002（3 字，只給「兩輪」的測試用；不放在 `fixtures/word/`，免得改到第 ② 段的 `P_CHECK_ID`）與 `expected/` |
| `tests/regen_segment2.py` | 重產第 ② 段的預期輸出，並把 `T9001C.json` 的 `p_check_id` 跟著更新（規則檔或基準檔改了才跑；跑完逐筆看 diff） |
| `tests/fixtures/` | 基準輪次檔 `word/T9001.json`（18 字）、全部通過的輸出 `T9001A.json`、emoji 清單、索引檔；第 ② 段的 `T9001B.json`（20 筆 issue）、`T9001C.json`、三份回報檔、預期輸出 `T9001P.json`、`T9001F.json`、`T9001P_check.json` |
| `scripts/de_gh.py` | 第 ③b 段：對 GitHub 的那一層（一律 `gh api`）、重試、名額紀錄；`pr-gate`、`pr-json` 兩支小命令 |
| `scripts/de_finish.py` | 第 ③b 段：總管的收尾——提交並推送、照 `actions.json` 執行各個動作、自我觸發與次數上限 |
| `scripts/de_clock.py` | 第 ③b 段：時鐘入口 `tick`——恢復、一輪 4 小時、逾時、一輪 2 小時通知 |
| `scripts/de_watchdog.py` | 第 ③b 段：看門狗——交付的 PR 沒被處理就提出、補喚醒 |
| `scripts/de_event.py` | 第 ③ 段：總管 workflow 的串接腳本——一個事件從 `pr-gate` 到 `de_finish.py`，再接 B1 的 `advance` 迴圈 |
| `.github/workflows/de_steward.yml`、`de_watchdog.yml` | 第 ③ 段：總管（PR 事件、手動表單、每小時時鐘）與看門狗的 workflow。GitHub 這一側 A6 第 ① 段（2026-12-04）實測過；排程任務一側 A6 第 ② 段（2026-12-06～09）實測過（見第 ③ 段最後兩節） |
| `tests/test_de_event.py` | 第 ③ 段的測試：`de_event.py` 的各種事件、排隊期間 PR 變了的四種情況、帶預期版本刪分支、重設成遠端 main、看門狗只看目標是 `main` 的 PR、yml 與腳本對照 |
| `tests/test_de_segment3b.py` | 第 ③b 段的測試（D0052 6-2 的每一項、整輪、隨機失敗的前 10 次） |
| `tests/fake_github.py` | 假的 GitHub：只認 `de_gh.py` 用到的 `gh api` 呼叫；現況存成 JSON、記每一次呼叫、可指定哪幾次失敗 |
| `tests/seg3b_env.py` | 第 ③b 段測試的架子：真的 git（本機的空遠端）、假的 `gh` 執行檔、AI 開 PR、照 workflow 的步驟跑「一個事件」 |
| `tests/random3b.py`、`tests/run_random3b.py` | 隨機失敗測試（D0052 6-3）；`run_random3b.py` 跑滿 200 次 |
| `tests/run_segment3b.py` | 本機實跑：T9001 一整輪，印出每個事件對 GitHub 做了哪些事 |
| `scripts/de_b1_plan.py`、`b1/de_b1_plan.json` | 第 ④ 段：B1 測試的計畫檔（8 個做法、100 字樣本的 sha256、計分與名次參數）與它的檢查；切測試輪次檔、排批與輪次編號 |
| `scripts/de_b1_report.py` | 第 ④ 段：收批後的指標、算分、名次、報告；命令列 `report`（私有端用，可加 `--detail`） |
| `scripts/de_b1_next.py` | 第 ④ 段：測試指揮程式，`start`、`advance`；每次叫一次，最多呼叫總管一次 |
| `tests/test_de_b1.py` | 第 ④ 段的測試 98 項（總管三個改動、計畫、計分、流程、停下來與恢復、通知、公開欄位白名單、隨機失敗的縮小版） |
| `tests/b1_env.py` | 第 ④ 段測試的架子（疊在 `seg3b_env.py` 上）：迷你計畫、合成的 A、B、C 交付、照 A5 串法的 `drive()` |
| `tests/run_b1.py` | 本機實跑：真的 100 字計畫，23 批，一路檢查進度檔與報告 |
| `tests/run_random_b1.py` | 隨機失敗測試：預設 100 次（約 8～10 分鐘） |
| `scripts/de_finalize.py` | 第 ⑤ 段：把覆蓋檔套到各輪定稿，產生成品；`--verify` 只比對不寫檔。離線工具，總管與排程任務都不呼叫 |
| `tests/test_de_finalize.py` | 第 ⑤ 段的測試（覆蓋檔的核對、套用前後的檢查、`--verify`、已提交的成品要和重產的一致） |
| `fix/de_overrides.json` | 第 ⑤ 段：覆蓋檔（`items` 改定稿、`given` 更正鎖定值），每筆附根據與日期 |
| `final/de_final.json`、`final/de_final_report.md` | 第 ⑤ 段：成品（全部詞條）與報告（成品與全部輸入的 sha256、新增的 WARN）。**不手改**，一律重產 |

## 用法

需要 Python 3 與 `emoji` 套件（`python3 -m pip install emoji`）。一律用 `-I` 執行。

```
# 檢查 A 的輸出（P、F 換 --stage）
python3 -I scripts/de_check_word.py check word/W0001A.json word/W0001.json --stage A --attempt 1 \
    --paradigm de_paradigm.json --index de_word_index.json --rounds-dir word/ --used-emoji de_used_emoji.txt \
    --json W0001A_check.json --out word_log/W0001A_check.md

# 對答案（報告含標準答案與逐字對錯：答案檔與報告都放在這個檢出之外、不公開的資料夾；預設只印統計）
python3 -I scripts/de_check_word.py answers T0001A.json <私有資料夾>/答案檔.json --round b1/de_sample_100.json \
    --json <私有資料夾>/ans.json --out <私有資料夾>/ans.md

# 測試（答案檔不進 repo：沒設 DE_ANSWERS 時，要答案檔的 34 項會跳過）
python3 -I -m unittest discover -s tests -v
DE_ANSWERS=<私有資料夾>/答案檔.json python3 -I -m unittest discover -s tests -v     # 有答案檔：全部都跑（答案檔不要放進這個檢出）

# 校準（輪次檔由 de_chunk.py 從字表切出，字表不進公開 repo）
python3 -I scripts/de_calibrate_given.py <輪次檔資料夾> --paradigm de_paradigm.json
```

結束碼：
- `check`：0＝通過（P 階段一律 0）；1＝有 ERROR。
- `answers`：0＝可以進排名；1＝不符合排名資格（語法錯誤、重複的字、輪次檔的字沒有全部輸出）。
- 兩者：2＝用法或環境錯誤。
`--paradigm`、`--index`、`--rounds-dir`、`--used-emoji` 沒給時，對應的檢查略過並寫在結果的 `skipped`。

## `--json` 結果格式（check）

```
{"tool","rules_version","round","stage","attempt","expected","got",
 "gate":"PASS|FAIL|REPORT",            P 階段一律 REPORT
 "counts":{"ERROR","WARN","INFO","respond"},
 "signature":"16 字元或 none",          規則編號＋詞條＋path 的排序集合
 "truncated":bool,"missing_ratio":0.0,   truncated＝收到的是合法且非空的前段
 "parse":{"whole_ok":bool,"cut_tail":bool,"syntax_errors":n},
 "errors":[{"rule","word","seq","path","msg"}],
 "warns":[{…,"respond":true}|{…,"from_given":true}],
 "info":[…],
 "doubts":[{"word","path","given","suggest":null,"from":[{"by":"D","reason"}]}],
 "pending":[{"word","round","stage","reason":"truncated"}],
 "skipped":[…],
 "stats":{"entries","error_entries","senses_avg","meanings_avg","w3_nodata","bands":[…],"by_rule":{…}}}
```

- `respond: true` 的 WARN 是形態類（W1～W6、W9），C 要在 `warn_views` 逐筆回應。
- `from_given: true`：檢查沒過，但牽涉的值全部來自 `given`，降為 WARN、不需回應，同時寫一筆 `doubts`（來源 D）。
- WARN 與疑義的編號（`w012`、`d003`）不在這裡發，留給第 ② 段產生 `P_check` 的程式。
- 截斷（S1t）只在這三件事都成立時放行：A 階段第 3 次以上；收到的是輪次檔的非空前段（至少一筆、順序相同、沒有多的或重複的字，而且還有字沒到）；檔案整份合法、或只有最後一行壞掉（開頭有 `[`、最後一行不是收尾的 `]`、前面每行都完整且有逗號、最後一行是 JSON 語法錯誤）。陣列的邊界只認頭尾：`[` 只能在第一行、`]` 只能在最後一行；行尾只去掉一個逗號。空檔、壞編碼、整份純文字、少逗號、重複的鍵、巢狀太深一律擋關。
- 截斷放行保證的是「收下的每一筆都完整解析過，而且是輪次檔的連續前段」，不是「檔案真的是被切斷的」。所以合法前段後面接一行說明文字（「…其餘省略」）也會放行，收下的內容和合法前段一樣。
- 第一行與最後一行照結構判斷，不比對樣式（D0022 之後）：
  - 第一行要是 `[`，或補上 `]}` 之後能嚴格解析的 `{…"words":[`，而且最後開著的陣列真的是頂層的 `words`（`{"words":[],"meta":[` 不算；`{"meta":[],"words":[` 算）。包裝的第一行要寫在同一行，拆成 `{"words":` 與 `[` 兩行不認。外層有重複的鍵、語法錯誤、`NaN`、孤立代理字元，都不算開頭，整份擋關。
  - 最後一行壞掉時，只有「真的寫到一半的一筆」和「一行說明文字」算檔尾中斷。行首讀得出一個完整的 JSON 值（完整的一筆後面又接了多的逗號、`]`、說明），或行首是 `]`、`}`、`,`、`[`、`:`，都擋關。副作用：以數字、引號、方括號開頭的說明文字（「5 個字省略」「[備註] …」）也會擋。已知限制：最後一行是壞掉的一筆（例如 `{"word": ???}`）仍會被當成尾巴略過，收下的還是前面的連續前段。
  - 中間夾著 `]` 與 `[`、中間的行尾連續兩個逗號，照舊擋關。
- 解析一律嚴格：重複的鍵、`NaN`、`Infinity`、`-Infinity`、溢位成無限大的數字（`1e400`）都是語法錯誤（輪次檔、答案檔、規則檔也一樣）。
- 頭尾與每一行只去掉 JSON 允許的空白（空格、Tab、CR、LF），另外去掉檔頭的 BOM 與 Markdown 圍欄。其他空白字元（例如不換行空白 U+00A0）是語法錯誤。
- `--json` 的報告一定是合法的 JSON，可以用同一個嚴格的解析讀回來。
- **放行不看缺多少**：18 字只到 1 字，第 3 次也是 `PASS`、結束碼 0。要不要收由總管看 `missing_ratio` 決定，第 ②、③ 段不能只看 `gate`。
- 字都到齊、只少收尾的 `]`：A 階段第 3 次以上照收（`PASS`、待補 0 筆、`truncated` 是 false，`info` 有一筆 S1t 說明）。條件是：去掉最多一個尾逗號、補上 `]`（或 `]}`）之後，整份能用同一個嚴格的解析讀進來（外層有重複的鍵或語法錯誤就不行）；檔尾沒有被切掉一半的字元；每一行都完整解析；字與順序和輪次檔完全相同。第 1、2 次與 P、F 階段照 S1a 擋關。有內容 ERROR 時照樣 FAIL，那筆 S1t 仍會出現。
- 已知限制：最後一行只有一個不換行空白（U+00A0）時，A 第 3 次仍會收前段（D0026）。
- `loads` 只收文字，傳位元組會報 `TypeError`；讀到位元組要先解碼成 UTF-8（D0026）。
- 截斷放行要 A 照「一字一行」輸出。排版成多行、或整份壓成一行的輸出被截斷時，一律擋關，不會放行。
- 巢狀太深（解析時超過 Python 的遞迴上限，實測約 500 層）：當成整份不合法（S1a），一筆都不收。
- X0＝檢查程式自己在某個詞條上出錯。照樣產出報告並擋關；出現就是程式有 bug。

## `answers` 的數字怎麼讀

- 每個（詞條，欄位）算一格。`rate`＝錯／有評到的格數；`rate_all`＝（錯＋沒評到）／全部格數。
- **排名用 `rate_rank`**＝（錯＋多報＋沒評到）／全部格數（使用者 2026-11-20 決定）。各欄位、各項目合計、每一段都有這個欄位；`rate`、`rate_all`、`extra` 留著當診斷。「動詞以字計」那一塊沒有 `rate_rank`。
- 沒評到＝該字沒有輸出、重複出現、是 `{word,error}`、或 `senses` 不是陣列。
- `extra`（多報）＝答對了，但同詞性的義項還有答案以外的值。`null` 或沒寫這個鍵不算；型態不對的值（陣列、物件）也算多報，整個 `forms` 寫成物件以外的東西也算。`refl_use` 是 `only`（只能反身）時，同詞性的義項沒有 `refl` 或標了 `refl_optional` 也算多報。錯與多報互斥：多報只在沒錯的格子算。
- 已知限制：`sg_only`、`plural_only`、`refl_use` 是 `some` 的格子沒有具體的值可以比，多報算不到（B1 樣本的 `sg_only`、`plural_only` 各 0 格）。同詞性多一個 `plural: null` 的義項不算多報，可能是合法的不可數義，要靠義項抽查。
- `eligible`＝可不可以進排名（沒有語法錯誤、沒有重複的字、輪次檔的字全部有輸出）；`coverage`＝有評到的格數比例。`eligible` 不含「通過 `check`」，排名時要另外看 `check` 的結果。
- `--json`、`--out`、`--print` 的內容含標準答案，只能留在有權讀答案的地方；預設畫面只有統計。

## 第 ② 段：套用與 B、C 階段檢查

規格：`D0028`（第 1～6 點＋「D0029 的處理」，D0030 補定 R08、R09、R11）。每支命令都要給齊輪次檔與四個資料檔（`--paradigm`、`--index`、`--rounds-dir`、`--used-emoji`），缺了結束碼 2。

```
DATA="--paradigm de_paradigm.json --index de_word_index.json --rounds-dir word/ --used-emoji de_used_emoji.txt"
# 1. A 過關之後正規化（自己重跑 A 的檢查；截斷補佔位；--placeholder 只能換有具名內容錯誤的字）
python3 -I scripts/de_apply.py norm word/W0001A.json word/W0001.json --attempt 3 [--placeholder 字…] $DATA --out-a W0001A_norm.json --json norm.json
# 2. A 的回報檔（先驗身分，再驗內容；A 要有結構化區塊；--stage A 一定要給 --a）
python3 -I scripts/de_validate.py report word_log/W0001A_done.md word/W0001.json --stage A --attempt 3 --a W0001A_norm.json $DATA --json rep.json
# 3. B 檔 → P → P_check
python3 -I scripts/de_validate.py b W0001A_norm.json word/W0001B.json word/W0001.json $DATA --json b.json
python3 -I scripts/de_apply.py p W0001A_norm.json word/W0001B.json word/W0001.json $DATA --out-p word/W0001P.json --json p.json
python3 -I scripts/de_pcheck.py W0001A_norm.json word/W0001B.json word_log/W0001A_done.md word/W0001.json --a-attempt 3 \
    --p word/W0001P.json $DATA --json word_log/W0001P_check.json --out word_log/W0001P_check.md
# 4. C 的決定檔 → F（全部通過才寫出 F）
python3 -I scripts/de_validate.py c W0001A_norm.json word/W0001B.json word/W0001C.json word/W0001.json \
    --report-a word_log/W0001A_done.md --a-attempt 3 --p-check word_log/W0001P_check.json --out-f word/W0001F.json \
    [--keep-a 字…] [--placeholder-f 字…] $DATA --json c.json --out c.md
```

`report` 加 `--identity-only`（第 ③a 段）：只做到身分那一段就回報（`ok`、`noncompliant` 或 `stale`；回報檔讀不到或含無法編碼的字元仍是 `content`），不需要 `--a`。

結束碼：0＝通過；1＝內容失敗（`norm` 拒絕、上游資料不合格、B 檔失敗、P 與 A＋B 不符、決定檔或回報檔失敗；都有 `--json` 報告）；2＝用法或環境錯誤（缺參數、讀不到檔、報告寫不出來、程式內部錯誤；只有 stderr 一行，不出現 traceback）。

總管要看的欄位：
- `fail_class`：`norm` 是 `refused`；B 是 `file`；回報檔是 `noncompliant`、`stale`（兩者不計 attempt）或 `content`；決定檔是 `stale`（不計 attempt）、`structure`、`f_only` 或 `rescue_refused`；任何命令讀到上一階段不該放行的資料是 `upstream`（U1～U3、B1、S12a；總管要停，不是重派這一階段），`de_pcheck` 的 `--p` 不符是 `p_mismatch`。
- 救援（D0032 B03 之後）：`de_validate c` 先在沒有救援的輸入上驗完決定檔；決定檔有錯照樣是 `structure`。只有 F 出 ERROR 時才看救援參數：`--keep-a` 只能指 F 出 ERROR 的字；`--placeholder-f` 只能指退回 A 版之後仍出 ERROR 的字；F 本來就通過、或指錯字，都是 `rescue_refused`（C17）。`--placeholder-f` 的每個字退回 A 版後自己仍要出 ERROR。救援後用最終的 F 重驗 `warn_views` 的 fix（救援撤銷了 C 宣稱的修正就是 `rescue_refused`、C14），再整份檢查 F，通過才寫出（D0034 B03）。
- `norm` 的 `--placeholder` 只能在第 3 次以上的嘗試用，而且只能指有具名內容 ERROR 的字（D0032 B01）。
- 正規化 A 的入口（`p`、`b`、`c`、`report --a`、`de_pcheck`）會再跑一次 A 檢查，不是 PASS 就拒絕（U1，D0032 B02）。
- `signature`：B、決定檔、回報檔的錯誤簽章（同 `de_check_word.signature`），給 4-8 的「同簽章兩次」。
- `de_validate c` 的 `f_check.error_words`：`f_only` 時 F 出 ERROR 的字。

要點：
- 單筆 issue 用 F 階段的等級試套用：被改的那一格套用後還有 ERROR 就是 `invalid`（不只看新增的）；跨欄位連動的六條（S6a～d、S13a、S13b）不在單筆判；破壞鎖定標 `breaks_lock`，P 照套、F 才擋。值相同的判斷分型態（`true`≠`1`）。
- P 只從正規化 A＋B 產生；F 只由 `de_validate c` 從正規化 A＋B＋決定檔產生（不從 P 改）。
- `P_CHECK_ID`：輪次檔、正規化 A、B 檔、A 回報檔、規則檔與四個資料檔的內容 sha256 合算。C 照抄到決定檔的 `p_check_id`；`de_validate c` 用實際讀進來的輸入重算，三方一致才繼續。`P_check` 的編號也是在 `c` 裡重新產生來比對，不讀檔裡的清單。
- `warn_views` 回 fix：P 與 F 的實際內容要有差異（來源相同比那個義項，來源不同或 WARN 在 `senses` 比整個 `senses`）。
- 規則檔 `version` 2：B、C、回報檔的規則登記在 `de_check_rules.json`（`impl` 是 `de_validate`），等級固定、程式不讀 `level`，登記是為了錯誤簽章與文件。
- A 的結構化區塊（D0039）：分隔線之後只收兩種寫法——① 自由文字＋**最後**一個 ```json 圍欄，圍欄之後只能有空白，整段只能有這一組 ```；② 整段就是一個 JSON 物件。其他寫法一律 S12b；自由文字不掃描。A5 寫 A 的 prompt 要寫明。
- 回報檔 `GATE-X` 要完整等於 `PASS` 或 `FAIL`；A 的 `hints_dropped` 的 `hint` 寫 `zh_hints:N`，N 從 0 起（A5 寫 prompt 時要講明）。

## 第 ③a 段：總管主流程

規格：`D0041`（第 1～5 點＋「D0042 的處理」「D0043 的處理」）。GitHub Actions 只負責 git／gh，所有判斷都在 `de_steward.py`。
本段只做到 `actions.json`；shell、workflow、看門狗、逾時檢查的時鐘入口在第 ③b 段與 A5。

```
NOW=2026-11-23T10:00:00+08:00          # 所有時間由外面傳入（含時區），程式不讀系統時鐘
# 0. 第一次：產生 state.json（停止狀態），補好輪次檔後用 continue 啟動
python3 -I scripts/de_steward.py init --repo . --now $NOW --round W0001 --last-round W0001
python3 -I scripts/de_steward.py human-action --repo . --now $NOW --action continue --actions actions.json
# 1. AI 開了 PR：一支命令先驗證（唯讀，產物寫到 --work）、緊接著套用（改工作目錄）→ 外面提交並推送 → 照 actions.json 關 PR、喚醒
python3 -I scripts/de_steward.py process-pr --repo . --now $NOW --pr-json pr.json --pr-dir pr/ --work work/ --result result.json --actions actions.json
# 2. 人工動作
python3 -I scripts/de_steward.py human-action --repo . --now $NOW --action continue [--last-round W0010] [--note …] --actions actions.json
python3 -I scripts/de_steward.py human-action --repo . --now $NOW --action redo --stage B --actions actions.json
# 3. 開好通知用的 Issue 之後記回 state.json
python3 -I scripts/de_steward.py record-issue --repo . --now $NOW --number 12
# 本機實跑一整輪（不碰 GitHub）
python3 -I tests/run_segment3a.py
```

- `pr.json`：`{"number", "head_repo", "base_repo", "head_sha", "files": [改到的路徑…]}`；`number`、`head_sha` 一定要有。`pr/` 是 PR head 的檢出，只當資料讀。
- 結束碼：0＝完成；2＝用法或環境錯誤（含 `state.json` 讀不到或欄位不齊、程式內部錯誤；只有 stderr 一行）。**結束碼不是 0 時外面不能提交。**
- 寫入出錯時自己還原（D0046 B02）：一次事件要動的檔（含 `state.json`、`jobs.md`、`--actions` 指的檔）先在 `.steward_tx/` 備份，任何一步丟出錯誤就全部還原，所以結束碼 2 時工作目錄和執行之前相同。程序被**強制結束**（來不及還原）不在這個範圍（D0048 B06）：`.steward_tx/journal.json` 會留著，之後每個入口都拒絕執行（結束碼 2）；照下面的運作假設，這種工作目錄與當時的 `actions.json` 整個丟棄、從已提交的版本重跑。`.steward_tx/` 不能提交（已放進 `.gitignore`，A5 第 ① 段）。
- 同一個 PR 的同一版（`number`＋`head_sha`）只判定一次（D0046 B04、D0048 B07）：第 1、2、3 類與通過都記進 `metrics/de_prs.csv`（`round,stage,pr,head_sha,verdict,at`；只增不減、換輪也不清），之後再出現一律第 1 類（只補關 PR）。被拒絕過的 PR 要推新的 commit 或開新的 PR 才會再被看。不記的只有：`ignored`、`halt`（留著等 `continue` 重新驗證）、被拒絕套用的。停止時留著的那個 PR 重播時不處理（`ignored`）；`redo` 作廢它時記成 `head_sha` 是 `*`（整個 PR 不再看）。
- **沒有「先驗證、之後再拿結果來套用」的入口**（D0048 B05）：`process-pr` 驗證完緊接著套用，`result.json` 只是紀錄。`_validate_pr`、`_apply_result` 是它的兩個內部步驟（測試會分開呼叫），不是對外的介面。
- **運作假設**（規格的適用範圍，超出的情況不保證）：① 一次只處理一個事件，每個事件從 main 已提交的版本開始；② 結束碼不是 0 或程序被強制結束時，外面不提交，工作目錄與 `actions.json` 整個丟棄——`actions.json` 只在結束碼 0 時有效，外面每次執行給新的路徑；③ `--work`、`result.json`、`actions.json` 在 AI 寫不到的地方。
- repo 裡檔案的位置（寫在 `de_steward.py` 開頭）：`state.json`、`jobs.md`、`de_paradigm.json`、`de_word_index.json`、`de_used_emoji.txt` 在根目錄；輪次檔與各階段的檔在 `word/`；回報檔、檢查報告、疑義與待補在 `word_log/`；統計在 `metrics/`；失敗的交付與 `redo` 搬走的檔在 `attempts/`。

### 交付怎麼分類（`result.json` 的 `verdict`，D0041 3-2）

| verdict | 類 | 哪些情況 | 處理 |
|---|---|---|---|
| `ignored` | — | 沒有任何 `word/W####X.json`、`word_log/W####X_done.md` 的 PR（開發、文件） | 不處理 |
| `drop` | 1 | fork；檔案屬於已經過去的輪次或階段；`ATTEMPT` 比目前小；`status` 是 `stopped`、`done` | 只關 PR，不計數、不重新喚醒，`state.json` 不動 |
| `noncount` | 2 | `AGENT` 不合法；`ROUND`、`STAGE` 不符；`ATTEMPT` 比目前大或不是數字；改到允許路徑外或夾了別的檔；還沒到的階段；symlink；C 的 `p_check_id` 不符 | 關 PR、`noncount_streak` 加 1、重新喚醒；連續 3 次短暫停 |
| `fail` | 3 | A 檢查 FAIL；回報檔內容錯或自報 FAIL；B 檔整份失敗；決定檔錯；只因 F 的 ERROR；缺輸出檔（G1）、缺回報檔（G2） | 存進 `attempts/<輪次><階段>-try<attempt>/`、`attempt` 與 `tries` 加 1、重作；到上限照 `limit` 短暫停 |
| `halt` | 4 | `upstream`、`p_mismatch`、結束碼 2、沒有報告、不認得的 `fail_class`、前後矛盾 | 直接停止，PR 留言但不關（`held_pr`）；`continue` 之後重新驗證 |
| `pass` | — | 通過 | **不合併 PR**：驗過的交付檔與產物由 `process-pr` 抄進工作目錄，和 `state.json`、`jobs.md`、統計檔同一次提交（3-11） |

- 各階段跑的命令（3-1）：A＝`report --identity-only` → `check --stage A` → `norm` → `report --stage A --a` →（再檢查一次正規化的 A）；B＝`report` → `b` → `p` → `de_pcheck`；C＝`report` → `c` →（到上限且只因 F 錯）救援 → `check --stage F`。
- `attempt` 是身分（AI 抄進回報檔的 `ATTEMPT`），同一輪同一階段只增不減，`redo` 之後也接著編；`tries` 是這個階段從開始或 `redo` 算起第幾次嘗試，上限與「第 3 次以上」都看它。`check`、`norm` 的 `--attempt` 給 `tries`；`report` 的 `--attempt`、`de_pcheck` 與 `c` 的 `--a-attempt` 給 `attempt`。
- 到上限（`limit`，也是 `pause_reason`）：A 第 3 次以上——只有具名的字有內容錯就換佔位、截斷補佔位，佔位合計超過這一輪字數的 10% 是 `a_placeholder_over`，檔案層級的錯或缺輸出檔是 `a_file_error`，回報檔錯是 `a_report_error`，`norm` 拒絕是 `a_norm_refused`（A 不用「同簽章兩次」提前）。B 第 3 次或同簽章兩次是 `b_fail_limit`。C 第 3 次或同簽章兩次：`de_validate c` 實際回 `f_only` 才救援（先 `--keep-a`，退回 A 版仍出錯的字改 `--placeholder-f`），救援的字超過 10% 是 `c_rescue_over`、救不了是 `c_rescue_failed`；其餘是 `c_structure_limit`。
- 總管自己的錯誤編號（不登記在 `de_check_rules.json`）：G1 缺輸出檔、G2 缺回報檔、G3 佔位或救援的字超過 10%、G4 `norm` 拒絕、G5 救援失敗。
- 套用前的檢查（3-11；驗證與套用緊接著做，正常不會不符，留著是防外面沒守住「一次只處理一個事件」）：`state.json` 的 `round`、`stage`、`attempt`、`tries`、`status` 和驗證當時相同；PR 檢出資料夾裡的交付檔 sha256 等於驗過的；上游檔的 sha256 沒變；暫存資料夾裡的產物 sha256 等於驗證當時的。不符就不寫任何檔，`actions.json` 的 `refused` 有原因、`revalidate_pr` 是這個 PR。
- 輪次檔裡的 `round` 要和檔名、`state.json` 的 `round` 相同（D0046 B03）：驗證時不符就停止（`tool_error`）；派工前（`continue`、`redo`、換輪）不符就停在 `no_round_file`。
- 字的清單一律用「旗標=字」傳給第 ② 段的命令（`--placeholder=-mal`）：字表有開頭是 `-` 的詞條（`-mal`、`-weise`），分開寫會被當成選項。`--placeholder`、`--keep-a`、`--placeholder-f` 因此改成可以重複給。

### 暫停、停止、人工動作

- 三級：繼續（`waiting`）／短暫停（`paused`，`pause_level` 1，6 小時後由 ③b 恢復，只多給一次機會）／停止（`stopped`，`pause_level` 2，等人工動作）。短暫停過又觸發就停止。`daily_limit`（每日派工 120 次）與 `round_gap`（輪間間隔，`ROUND_GAP_MINUTES`，目前 0）也是 `paused`，但不佔級數。輪間間隔 A6 第 ③ 段的決定：B1 用 0；2026-12-12 決定正式開跑也維持 0；設成大於 0 時要等時鐘來恢復，實際的間隔會拉長到下一次時鐘（照程式，真的管線沒跑過）。
- 派工＝把某階段設成 `waiting`（階段開始、重作、重新喚醒、恢復、`continue`、`redo`）；一輪 12 次，超過短暫停。恢復的那一次不檢查一輪上限；`continue` 兩個上限都不檢查。
- `paused` 時照收交付：通過就解除暫停往下走；失敗照計數但不派工。`stopped`、`done` 時一律當過期。
- `continue [--last-round W####]`：`status` 設 `waiting`、`pause_level` 歸零、重設時限並派工；計數（`tries`、`timeouts`、`noncount_streak`）不歸零。`done` 時要帶比目前大的 `--last-round`。輪次檔不存在就維持停止（`no_round_file`）。有留著的 PR 時 `actions.json` 同時寫 `revalidate_pr` 與 `wake`：PR 還開著就只重新驗證，已經關了才照 `wake` 喚醒（③b 判斷）。
- `redo --stage A｜B｜C`：只限目前這一輪、目前或更前面的階段。該階段與下游的檔搬到 `attempts/<輪次>-rollback-<時間>/`；`attempt` 接著編、`tries` 回到 1；`timeouts`、`noncount_streak`、`pause_level`、這一輪的派工次數歸零。停止時留著的 PR 會被關掉。
- **補輪次檔的時機**：`P_CHECK_ID` 把 `word/` 下全部輪次檔都算進去。B 通過之後、C 通過之前補新的輪次檔（或改規則檔、資料檔），C 的 `p_check_id` 會對不上（第 2 類），要 `redo --stage B`。輪次檔請在開跑前放齊，或在一輪定稿之後、下一輪的 B 通過之前補。

### `actions.json`（使用端在 ③b）

```
{"pr": 12,                      這次事件的 PR（人工動作是 null；redo 要關留著的 PR 時是那個 PR）
 "close_pr": true,              關 pr。通過的交付也是關（先推送成功、後關 PR）
 "delete_branch": true,         刪 pr 的分支（通過、第 2 類不合規、第 3 類驗證失敗時；第 1 類只關、第 4 類 PR 留著）
 "comment": "…",                留在 pr 上；已把 @ 換成全形，避免誤觸發連接器
 "wake": {"actor": "claude", "issue": {"title": "[wake-claude-A] W0001 attempt 2", "body": "…"}},   codex 的 issue 是 null（叫不醒）
 "open_issue": {"title", "body", "labels"}, "close_issue": 7,      通知用的 Issue 同時最多一個；開好後用 record-issue 記回去
 "close_wake_issues": true,     關掉舊的喚醒 Issue
 "revalidate_pr": 12,           重新驗證這個 PR（continue 之後留著的 PR；或套用前的檢查不符時）
 "commit_message": "總管：…",    null＝工作目錄沒有變化，不用提交
 "refused": null}               套用前的檢查不符的原因
```

### 給第 ③b 段呼叫的函式（不做成命令列）

`de_steward.on_timeout(repo, now)`、`on_resume_due(repo, now)`、`pause_for(repo, now, reason)`：條件不成立時什麼都不做（不寫檔），成立時改 `state.json`、寫 `jobs.md`，都回傳 actions。③b 只呼叫這些函式，不自己改 `state.json` 的欄位。
三個函式（還有 `process_pr`、`human_action`）都可以多給 `actions_path=`：actions 由函式自己寫檔，和工作目錄的變更同進退（寫不出來就全部還原）。③b 請用這個參數，不要拿回傳值自己寫檔。

### F 通過時寫的檔（`de_round.py`，D0041 第 4 點）

- `de_doubts.jsonl`：編號＝輪次＋`P_check` 的編號（`W0001-d003`）。D 來源以 F 檢查為準：`P_check` 有、F 沒有的 D 來源丟掉，F 新出現的接在最大編號後面發新號。
- `de_pending.jsonl`：`reason` 五種——`truncated`、`a_content`、`a_error`（A 自己回 `{word,error}`）、`f_keep_a`、`f_placeholder`；一個字一輪一筆。待補與疑義都在 F 通過時一次寫完。
- `metrics/de_rounds.csv` 的幾個欄位：`attempts_X` 是通過時的 `attempt`；`sec_X` 是該階段第一次派工到通過的秒數（含暫停）；`a_tries` 是 A 每次交付的 ERROR／WARN 數（沒跑到檢查的那次寫 `-/-`）；`b_high`／`b_medium`／`b_low` 是 status 不是 `invalid`、`uncertain` 的 issue 依 severity；`b_band_issues` 是 status 不是 `invalid` 的 issue 每 25 字一段；`error_words` 是 F 裡 `{word,error}` 的字數，`placeholders` 是其中總管換上的佔位。
- `metrics/de_fields.csv`：欄位名是頂層的鍵（`topics`、`emoji`、`image_query`）與 `senses.<鍵>`、`senses.forms.<鍵>`；最後三列 `*senses_replaced`、`*placeholder`（含 `{word,error}`）、`*rescued` 是不逐欄比的字數。

## 第 ③b 段：收尾、時鐘、看門狗、自我觸發

規格：`D0052`（第 0 節九條運作假設、第 1～6 點）；寫程式時另外定的做法在 `D0059`。
**不改第 ③a 段的程式**：時鐘只呼叫 `on_timeout`、`on_resume_due`、`pause_for`、`record_issue`（都給 `actions_path` 或由本段提交），不自己改 `state.json` 的欄位。

```
NOW=2026-11-23T10:00:00+08:00          # 每個事件在排到之後取一次，這個事件的每一步都用同一個值（假設 9）
# 1. AI 開了 PR（事件內容給 head_sha、head_repo、base_repo）
python3 -I scripts/de_gh.py pr-json --repo . --pr 12 --head-sha $SHA --head-repo o/r --base-repo o/r --pr-dir pr/ --out pr.json
python3 -I scripts/de_steward.py process-pr --repo . --now $NOW --pr-json pr.json --pr-dir pr/ --work work/ --result result.json --actions actions.json
python3 -I scripts/de_finish.py --repo . --now $NOW --actions actions.json --hop 0 --pr-sha $SHA
# 2. 手動或自我觸發的 process-pr／process-pr-auto：先把關，go 是 false 就正常結束
python3 -I scripts/de_gh.py pr-gate --pr 12 [--sha $SHA] [--auto] --out gate.json
#    → 用 gate.json 的 head_sha 檢出 PR，接著同 1（--hop 用表單的 hop）
# 3. 人工動作：human-action → de_finish.py（同 ③a）
# 4. 時鐘（每小時、非整點）
python3 -I scripts/de_clock.py tick --repo . --now $NOW --actions actions.json --report tick.json
python3 -I scripts/de_finish.py --repo . --now $NOW --actions actions.json
# 5. 看門狗（de_finish.py 有 wake 時觸發）
python3 -I scripts/de_watchdog.py --stage A --round W0001 --attempt 1 --repo .
# 本機實跑一整輪、隨機失敗 200 次（約 10～15 分鐘）
python3 -I tests/run_segment3b.py
python3 -I tests/run_random3b.py
```

- **結束碼**：`de_finish.py` 0＝全部做完；1＝已推送（或不用推送），但有動作沒做完（那次執行會顯示失敗；先照「操作」的「重跑與取消」核對哪些動作已經做完，只補缺的，不要整個重跑；人工動作 `continue`、`redo` 重跑會再派工一次，要先看 main 上的狀態再決定）；2＝這一次收尾在推送之前就失敗、用法或環境錯誤（**這一次收尾一次 `gh` 都沒呼叫**；但 `de_event.py` 的同一個事件前面的收尾可能已推送，所以不要整個重跑，照「重跑與取消」核對後只補缺的）。`pr-gate`：0＝已經決定（看 `go`）；2＝查不到 PR、留紀錄失敗。`pr-json`：0＝寫出 `pr.json`；2＝做不到（不寫檔，這次不送 `process-pr`）。`tick`：0＝完成（`gh` 失敗只記進 `--report`，下一次排程再試）；2＝用法或環境錯誤。`de_watchdog.py`：0＝正常結束；1＝連續讀不到而結束；2＝用法錯誤。
- **推送**：只提交管線的路徑（`state.json`、`jobs.md`、`word/`、`word_log/`、`metrics/`、`attempts/`、`de_used_emoji.txt`），不用 `git add -A`；不 `pull`、不 rebase；失敗時同一個提交再試 3 次；推送回報失敗但遠端的 main 已經是這個提交就當成功。
- **推送之後的順序**（3-2）：PR 留言 → 關 PR → 刪分支 → 關舊的喚醒 Issue（連同 `[喚醒失敗]`、`[總管卡住]`）→ 關舊的通知 → 開新的通知 → `record-issue` 與第二次推送 → 重新驗證或喚醒 → 啟動看門狗。每個動作先試一次、再重試 3 次（間隔 5、15、30 秒），還是失敗就記下來、做下一個。例外：觸發總管的 workflow 只送一次（見下面）；通知不去重，重試可能多一張。
- **關 PR、刪分支只對這一次的版本**（D0064 R02）：這一次事件固定了版本（`--pr-sha`）而 PR 已經是別的版本，就不關、不刪，留給新版本自己的事件。人工動作沒有固定版本，照常關整張 PR。
- **報告**（D0064 R01、R10）：`de_finish.py --report` 在讀得懂參數之後的每一條結束路徑都會寫（推送之前失敗時 `error.step` 是 `commit`、`push` 或 `internal`）；報告本身寫不出來只印到 stderr，不改結束碼。
- **已知限制**：最後一輪通過（`done`）之後關 PR 失敗，沒有看門狗接手，要靠 `[總管失敗]` 由人手動補跑 `process-pr`（D0064 R06）；開著的 Issue 超過 3,000 張時，關舊 Issue 這一步整批跳過（R07，極端）。刪分支帶預期版本（A5 ③ 後）：確認版本之後 AI 又推了提交，分支會保留。
- **「已經是那個樣子」算成功**：關 PR 之前先查狀態；fork 的分支與 `main` 不刪。
- **刪分支帶預期版本**（A5 ③，D0097 S03）：`de_finish.py` 用 `git push --force-with-lease=refs/heads/<分支>:<預期 sha> origin :refs/heads/<分支>`（預期 sha＝這一次事件固定的 `--pr-sha`；人工動作沒有固定版本，用 PR 目前的 head）。失敗時先 `ls-remote`：分支已不在＝成功；已換成別的版本＝保留、不算失敗；還在原版卻刪不掉＝重試，用完才算失敗（結束碼 1）。分支名是 `main`、空的、`-` 開頭或不合法就不刪。
- **`pr-gate` 與目標分支**（A5 ③，D0097 S02）：PR 的目標分支不是 `main` 就 `go` 是 false、保留開著、不關（先查這項，再處理 `--auto` 的名額）；`go` 回 true 的那一刻起算正式受理這一版，之後才關掉 PR 不會撤回（D0052 5-2）。看門狗與總管列 PR 只看目標是 `main` 的。把一張舊 PR 的目標分支改成 `main` 不會自動觸發總管：手動跑 `process-pr`，或等看門狗。
- **通知不去重**（3-3，D0062 之後收緊）：`[短暫停]`、`[停止]` 由 `de_finish.py` 直接開、照樣重試。「建立成功但回報失敗」會多一張；`record-issue` 推送失敗時那張沒記進 `state.json`，要人手動關。開不成就是結束碼 1，由 A5 的 `[總管失敗]` Issue 通知人。沒有補通知、沒有身分記號。
- **名額紀錄**（4-2）：`pr-gate --auto` 在 PR 上留的留言，第一行 `de-auto pr=… sha=…`；只認 `github-actions[bot]` 留的。留言之後不管成功或失敗，這一版的自動名額都算用掉。
- **自我觸發**（4-3）：`hop` 小於 2 才觸發 `process-pr`（帶 `hop`＋1 與版本）；到 2 改開 `[總管卡住] PR #n <sha 前 7 碼>`，結束碼 1。
- **觸發總管的 workflow 只送一次、不重試**（D0060 B01）：重新驗證與看門狗的提出都是。GitHub 不替觸發去重，重送會讓同一個 `hop` 跑好幾次。啟動看門狗照樣重試。
- **跨執行的去重只查開著的同標題 Issue**（D0062 之後收緊，取代 D0060 的時間下限）：2 小時通知、`[總管卡住]`、`[喚醒失敗]` 開之前先查開著、同標題的；這三種開著的 Issue 都會被管線關掉，不會累積。清單讀不完就當成沒找到、照樣開（寧可多一張）。人手動關掉之後，同一件事可能再開一張。
- **2 小時通知**：標題 `[一輪超過 2 小時] <輪次> 起算 <timer_from>`；開著的同標題已有就不開。恢復之後的那一次 `tick` 還看推送之前的計時起點，舊的 2 小時通知在下一次 `tick` 關掉。
- `tick` 直接呼叫 `gh` 的只有 2 小時通知的開與關：不改 `state.json`，發生在 `de_finish.py` 推送之前（推送失敗也不用收回）。
- **看門狗**：每分鐘用 `git fetch --no-tags origin refs/heads/main`（完整名稱）讀 main 的 `state.json`，列開著的 PR（同一個 PR 同一版的檔案清單只查一次）。存活上限＝階段時限＋90 分鐘（A、C 4.5 小時，B 3.5 小時）；連續 10 次讀不到就結束。`[總管卡住]` 從紀錄留言的時間或自己提出的時間起算（兩個都有時，在提出之前就查過紀錄，所以差距只有幾秒）；同標題、開著的已有就不開。補喚醒 3 次都沒有動靜就開 `[喚醒失敗]` 並結束（實測約 61 分鐘），平常跑不到存活上限。**紀錄**：開始印一行設定，之後每 5 分鐘一行進度（輪次、階段、`attempt`、開著的交付 PR 數、補喚醒次數、離存活上限多久；讀到狀態的那一圈才印，讀取失敗的那幾圈只印錯誤、進度行順延），事件各一行；yml 用 `python3 -I -u` 執行，執行中就看得到（不加 `-u` 要到結束才一起送出；`-I` 會忽略 `PYTHONUNBUFFERED`）。

### A5 要照做的事（D0052 5-3 加寫程式時定的）

1. **檢出**：工作目錄明確檢出 main，**要有完整的歷史**（`pr-json` 要找共同祖先）；PR 的 head 用獨立資料夾、指定 `head_sha`、不留憑證、不放在工作目錄裡面。fork 的 PR 不檢出。看門狗的工作目錄要能 `git fetch origin refs/heads/main`。**抓遠端的 main 一律用完整名稱 `refs/heads/main`**（D0097 R01）：遠端若同時有名叫 `main` 的標籤，短名稱 `main` 會先解析到標籤，之後從標籤的提交推送會把標籤獨有的提交帶進 `main`。
2. **concurrency 群組**：PR 事件、人工動作、自我觸發、時鐘共用一組，不取消執行中的，設 `queue: max`，範圍涵蓋到 `de_finish.py` 結束。看門狗另外一組（階段、輪次、`attempt`），新的取代舊的。
3. **失敗就不提交**：`process-pr`、`human-action`、`tick`、`pr-json`、`pr-gate` 那一步不能設成失敗也繼續；`de_finish.py` 只在它們成功時執行。`pr-gate` 的 `go` 是 false 就正常結束、不往下做。
4. **每次新的路徑**：`actions.json`、`result.json`、`--work`、`pr.json`、`gate.json` 放在 runner 的暫存區，檔名帶執行編號。
5. **手動表單七欄**：`action`（`continue`／`redo`／`process-pr`／`process-pr-auto`）、`stage`、`last_round`、`note`、`pr`、`hop`、`sha`。
6. **workflow 的檔名**：總管 `de_steward.yml`、看門狗 `de_watchdog.yml`（`de_gh.py` 檔頭的常數；要改名就設環境變數 `DE_STEWARD_WORKFLOW`、`DE_WATCHDOG_WORKFLOW`）。看門狗的表單三欄：`stage`、`round`、`attempt`。
7. **環境變數**：`GH_TOKEN`（Actions 權杖）、`GITHUB_REPOSITORY`（`gh` 的 repo；也可以每支命令給 `--gh-repo`）。
8. **權限**：總管與時鐘要能寫內容、PR（含留言）、Issue、觸發 workflow；看門狗要讀內容與 PR、寫 Issue、觸發 workflow。看門狗不用在 PR 上留言。
9. **時鐘**：每小時、非整點；也開手動觸發，方便補跑。看門狗的工作時限要大於 4.5 小時。
10. **先建 `needs-human` 標籤**。
11. **AI 的分支命名** `claude/W####-X`、`codex/W####-B` 寫進 `CLAUDE.md`、`AGENTS.md`。
12. **時間**：台北時區、含時區、到秒的格式傳給 `--now`；在排到（拿到共用的群組）之後才取，同一個事件的每一步用同一個值。（原本的「確認晚於 `updated_at`、相同或倒退就重取」是為身分記號加的，D0064 R12 之後不需要。）Python 一律 `-I`；要先裝 `emoji`。
13. **草稿 PR 不處理**（PR 事件在 yml 擋掉；`pr-gate` 也會擋）。
14. 執行失敗時開 `[總管失敗]` Issue 的步驟（照英文版）。`de_finish.py` 結束碼 1 時也要開：D0062 之後，通知開不成時只靠這一步讓人知道。
15. `.steward_tx/` 放進 `.gitignore`（同 ③a；A5 第 ① 段已加）。

要 A6 在真的 GitHub 上確認的（A5 只做本機驗得到的）：

16. `queue: max` 實際寫進 yml 跑一次；不可用就回頭把 4-2 改成只通知。
17. 用量：Actions 權杖每個 repo 每小時 1,000 次 REST（總管與看門狗共用）；A6 看實際用掉多少。
18. 自我觸發真的會啟動、喚醒 Issue 真的叫得醒 Claude。
19. AI（Claude、Codex）不是用這個 repo 的 Actions 權杖做事（名額紀錄只認 `github-actions[bot]`）。
20. **用 Actions 權杖留的留言，REST 回的 `user.login` 是不是 `github-actions[bot]`**：官方文件沒有明文；D0060 查到 `actions/github-script` 用預設權杖留的留言是這個值。本機的假 `gh` 照這個回；A6 用這個 repo 的權杖確認一次。
21. `gh api` 失敗時 stderr 有 `(HTTP 數字)`（用來判斷 404、410、422 不重試；讀不到就照一般失敗重試，不影響正確性）。D0060 查 GitHub CLI 原始碼：有 `gh: 訊息 (HTTP NNN)`，也有 `gh: HTTP NNN` 的寫法（後者讀不到狀態碼，照一般失敗重試）。

## 第 ③ 段：workflow、GitHub 設定頁、排程任務

規格：`D0097`（第 7、8 節優先於前面各節）。A5 只驗本機做得到的（yml 語法、腳本照 yml 的步驟用真的 git＋假的 `gh` 跑、yml 與腳本對得上）。**GitHub 這一側在 A6 第 ① 段（2026-12-04）實測過**（交付由 repo 擁有者開 PR 模擬）；**排程任務一側（Claude、Codex）在 A6 第 ② 段（2026-12-06～09）實測過**（真的排程任務走完三輪）。兩段的結果在本段最後兩節。

### 檔案

- `.github/workflows/de_steward.yml`：總管。三種觸發——`pull_request_target`（`opened`、`reopened`、`synchronize`、`ready_for_review`，只收目標是 `main` 的；草稿在 job 的 `if` 擋掉）、`workflow_dispatch`（手動表單）、`schedule`（`45 * * * *`，每小時、非整點；**不可靠，只當備援**：2026-12-01～03 觀察到一天只跑 1～3 次，12-04 的五個應到時點只跑 1 次、晚 9 分鐘；見「操作」的時鐘）。一個 job：檢出 `refs/heads/main`（完整歷史；用完整名稱，R01）→ 裝 Python 3.13 與 `emoji==2.16.0` → `scripts/de_event.py` → 失敗時開 `[總管失敗]` Issue。job 層級的 concurrency：群組 `de-steward`、`cancel-in-progress: false`、`queue: max`；job 時限 30 分鐘（含檢出與裝套件）、串接那一步 25 分鐘。**手動觸發只接受 `main`**（job 的 `if` 檢查 `github.ref == 'refs/heads/main'`，R05）：Run workflow 的「Use workflow from」要選**小寫的 `main`**；選別的分支，這份 workflow 仍會去操作 `main`，所以直接跳過。看門狗同樣。注意 GitHub 運算式的字串比較不分大小寫（D0106 N01）：若有 `Main` 這類大小寫不同、又含這份 workflow 的分支，`if` 擋不住，所以不要建這種分支，手動觸發一律選小寫 `main`。
- `.github/workflows/de_watchdog.yml`：看門狗，只由 `de_finish.py` 用 `workflow_dispatch` 啟動（表單 `stage`、`round`、`attempt`）；群組含分支（`github.ref`）、階段、輪次、`attempt`，`cancel-in-progress: true`（N02：concurrency 在 job 的 `if` 之前就生效，群組不含分支時，從別的分支用同一組參數觸發，那一次自己被跳過、卻會取消 `main` 上正在跑的看門狗；A6 實測成立後加上分支）；時限 300 分鐘（程式的存活上限最長 270 分鐘；平常補喚醒用完就結束，約 61 分鐘）；用 `python3 -I -u` 執行；權限 `contents: read`、`pull-requests: read`、`issues: write`、`actions: write`。
- 總管 job 的權限：`contents`、`pull-requests`、`issues`、`actions` 都是 `write`，其餘不給。`GH_TOKEN` 是 `github.token`。
- actions 版本：`actions/checkout@v7`、`actions/setup-python@v7`（D0103 R08：兩個官方 action 的最新主版本；查證：`checkout` 有 v7.0.1〔v7.0.0 於 2026-06-18 發布，改成擋掉 `pull_request_target` 檢出 fork 的 PR；本檔檢出的是 `refs/heads/main`，不受影響〕，`setup-python` 有 `v7` 主版本標籤，最新 release 是 v7.1.0〔2026-10-22；D0106 用官方 API 查到〕；yml 只用主版本標籤 `v7`）。v5 起（node24）要求 runner 2.327.1 以上，GitHub 代管的 runner 都符合。升版後 A6 第 ① 段已重驗：可信檢出的推送憑證、PR head 的匿名抓取、`pull_request_target` 的行為都正常。
- 表單欄位（9 欄，只有 `action` 必填）：`action`（`continue`、`redo`、`process-pr`、`process-pr-auto`、`tick`、`b1-start`、`b1-advance`）、`stage`、`last_round`、`note`、`pr`、`hop`、`sha`、`finalists`、`resume`（勾選）。**不放 `skip`**。B1 測試期間不要用 `redo`，`continue` 不要填 `last_round`（程式會拒絕）。`process-pr-auto` 一定要填完整 40 碼小寫 `sha`。

### `scripts/de_event.py`

```
python3 -I scripts/de_event.py --action <動作> --tmp <這一次專用、還不存在的資料夾，絕對路徑> [--source pr|schedule|manual]
    [--repo .] [--pr N] [--sha 40碼] [--hop N] [--stage X] [--last-round R] [--note …] [--finalists V3,V6|none] [--resume] [--now ISO]
```

- **串法**：`process-pr`／`process-pr-auto`：`pr-gate`（PR 事件也先跑，不帶 `--auto`；`go` 是 false 就正常結束）→ 用 git 匿名抓固定的那一版到 `--tmp`（不帶憑證、不放工作目錄裡；fork 的 PR 不抓）→ `pr-json` → `process-pr` → `de_finish.py --pr-sha`。`continue`／`redo`：`human-action` → `de_finish.py`。`tick`：`de_clock.py tick` → `de_finish.py`。`b1-start`、`b1-advance`：`de_b1_next.py` → `did` 是 true 才 `de_finish.py`。
- **B1 advance 迴圈**：每一種事件做完（`pr-gate` 的 `go` 是 false 不算；手動 `b1-advance` 的第一次 `did` 是 false 也不算，R02）都接一個迴圈：最多連叫 3 次 `advance`（`b1-advance` 那一次算第 1 次），不帶參數；`did` 是 false 就停；`de_finish.py` 回 0 或 1 才叫下一次，回 2 或其他值（被訊號中止的負數、3 以上；R04）就立刻停，事件回 2、印出實際值並提示查遠端 `main`。每一次叫之前，工作目錄先重設成遠端 `main`（`fetch --no-tags origin refs/heads/main` ＋ `checkout -f -B main FETCH_HEAD` ＋ `clean -fd`）：`de_finish.py` 回 1 時本機可能留著沒推成功的提交，不能帶進下一次。重設前 `.steward_tx/journal.json` 還在就停；任何 git 步驟失敗就停。
- **沒有 `state.json`**：`--source pr`、`schedule` 且 `main` 上沒有 `state.json`（管線還沒開跑）→ 印一行說明、正常結束。手動（預設）不受限。
- **暫存路徑**：`--tmp` 底下每一步用新的序號；yml 放在 `$RUNNER_TEMP/de-<run_id>-<run_attempt>`，已經存在就失敗。`NOW`（台北時區、含時區、到秒）在 `de_event.py` 開始時取一次，事件的每一步和迴圈共用。
- **結束碼**：0＝做完（含 `go` 是 false、沒有 `state.json`、沒事）；1＝已推送但有動作沒做完（`de_finish.py` 回 1；迴圈照樣跑完，最後算失敗）；2＝某一步失敗、事件停止（那一步沒有推送，但同一個事件前面的收尾——例如 B1 迴圈的前幾次——可能已推送；`de_finish.py` 回 2 或 0、1、2 以外的值，或用法、環境錯誤；D0106 N04）。非 0 時 yml 的串接那一步失敗，之後嘗試開 `[總管失敗]` Issue（開不開得出來不保證）；先查本次已完成的推送與收尾，再照「重跑與取消」處理。
- **字串參數的傳法**（R06）：yml 與 `de_event.py` 往下一層都用 `--旗標=值`（例如 `--note=--補記`），值以 `--` 開頭才不會被 `argparse` 當成選項。

### GitHub 設定頁（合併 yml 的 PR 之前做第 1～3 項）

1. **Actions event policy**（Settings → Actions → Policies）：從 2026-12-02 起，公開 repo 預設擋 `pull_request_target`（GitHub Changelog 2026-11-02）。對 `.github/workflows/de_steward.yml` 建一條政策，狀態 Active，允許的事件要包含這個檔用到的**全部三種**：`pull_request_target`、`workflow_dispatch`、`schedule`（事件規則是允許清單，只放一種會把另外兩種也擋掉）；不限制 actor。看門狗不用列（它不用 `pull_request_target`）。**個人帳號的 repo 建得起來**（A6）：這個 repo 的政策叫「de_steward 事件放行」，Active，目標 `.github/workflows/de_steward.yml`，Restrict events 勾 `schedule`、`workflow_dispatch`、`pull_request_target`，Restrict actors 不勾（2026-12-02 在設定頁看到的內容，紀錄在 D0108）；12-04 實測 repo 擁有者開的 PR 會觸發 `pull_request_target`（紀錄在 D0118）；12-08 實測 AI 開的 PR 也會觸發（Claude 的排程任務；Codex 在綁環境的對話裡手動送訊息、以及排程的 Run now。見「A6 第 ② 段的實測結果」）。Policy insights 在 12-02 看的時候是空的（D0108），不能拿來判斷有沒有被擋。
2. Workflow permissions 維持唯讀（yml 的 `permissions` 寫明需要的權限；GitHub 的規則是 workflow 與 job 的 `permissions` 可以覆寫 repo 的預設）。A6 實測：唯讀預設下寫入權限有生效（執行紀錄開頭的 `GITHUB_TOKEN Permissions` 是 Actions、Contents、Issues、PullRequests write）；**遇到 403 先查這次執行的有效權限（執行紀錄開頭的 `GITHUB_TOKEN Permissions`）與失敗的 API 需要什麼權限，以及有沒有其他政策擋住，不要直接把 repo 預設改成 Read and write**——那會一併放寬這個 repo 的其他 workflow；這兩支已明確宣告各自要的權限。「Allow GitHub Actions to create and approve pull requests」**不勾**。
3. 建標籤 `needs-human`。
4. 不設分支保護（總管直接推 `main`）。
5. Claude 的 GitHub App 的存取範圍要涵蓋這個 repo（Claude 排程任務的 GitHub 事件觸發要它；在 github.com/settings/installations → Claude → Repository access 看）。A6 第 ② 段確認已涵蓋。**答案檔不放 GitHub**（A6 的決定，2026-12-04）：不建 environment secret，yml 不傳 `--answers`；B1 的名次在私有端算（見第 ④ 段「答案不在 runner 時」）。原因：排程任務用 repo 擁有者的身分做事，擋不住它改 `main` 的 workflow 讀出 secret，五條驗收只測得到 PR 這一條路。

### 排程任務（A6 第 ② 段建好；沒有在跑輪次時保持暫停）

下面是 A6 第 ② 段實際建好、實測過的設定（2026-12-06～09）。畫面名稱是當時看到的（Claude 是中文介面、Codex 是英文介面），之後可能改，以畫面為準。沒有另外標的都是實測。

**前提：下面的建置與「驗收」是管線閒置時的流程，`main` 上沒有 `state.json`。** 動手之前先確認。Claude 的任務一建立就是啟用中，Codex 的第一則訊息也會真的照 `AGENTS.md` 做一次；沒有 `state.json` 時它們只會回「無待辦」，這才是空跑驗收。

**`main` 有 `state.json` 時要重建任務或排程**（例如 B1 在 `rank_wait` 換 Codex 的新對話，見「Codex 這一側的限制」），不要照下面的「驗收」直接做，照這個順序（這條路沒有實測過；B1 實際上改成開跑前一晚、沒有 `state.json` 時先建好，`rank_wait` 只 Resume，見第 ④ 段「B1 的實測結果」）：

1. 看 `state.json`（留著不要動）。`stage` 是要重建的那個階段、而且 `status` 是 `waiting`：**這時候不要建**。Claude 的任務一建立就是啟用中；Codex 的排程要先送會開工的五行才建得起來；任務的「立即執行」、Codex 的第一則訊息與 Run now 都是真的交付，不是驗收（A6 第 ② 段實測：B、`waiting` 時按 Run now，Codex 交付了一次）。只做準備（核對環境、備好要填的欄位），等到第 2 點的停點再建。
2. 可以建的停點：不是那個階段，或 `status` 不是 `waiting`——被叫起來預期回「無待辦」（A6 第 ② 段實測到的「無待辦」都是這種情況），可以當驗收。B1 第一步跑完、進度檔的 `phase` 是 `rank_wait` 時，下一批還沒切出來，照程式是這種情況，原本安排 B1 在這裡換（B1 實際上只在這裡 Resume 開跑前一晚建好的排程；有 `state.json` 時重新建仍然沒有實測）；動手前仍先看 `state.json`。
3. 順序：舊的任務或排程先保持 Paused，不要先刪 → 建新的 → 確認新的綁到環境、空跑驗收回「無待辦」→ 新的也 Pause → 再把舊的**刪掉**（Codex 在 Scheduled 頁「⋯」→ Delete；只 Pause 不夠：之後一起打開，兩個排程會各做一次）。新的建不起來或驗收不過時，舊的還在，可以退回去。
   - 建置與驗收要花時間，這段期間別的階段可能自己往前走：送五行、按 Run now 或「立即執行」之前，再看一次 `state.json`。
   - 刪之前核對確認視窗上的名稱。A6 第 ③ 段實測：新舊兩個 Codex 排程名稱相近，誤刪了新的那一個，只好在同一個對話重建（重建之後每小時響的分鐘跟著變）。
4. 接回去：照「操作」緊急停止的恢復步驟，依狀態選入口。先後順序看重建的是哪一邊：
   - Claude 的任務（A、C）靠**新開的**喚醒 Issue 叫醒：先把新任務啟用，再做會開新喚醒 Issue 的動作（`continue`、`b1-advance`）。任務還是 Paused 時開出來的喚醒 Issue 叫不醒它，事後才啟用也不會補叫（A6 第 ② 段實測）。
   - Codex 的排程（B）不靠 Issue：確認新排程可以接工之後再 Resume，由每小時的輪詢接回。

**Claude：雲端環境**（claude.ai/code → 新工作階段 → 環境選擇器 → 新增環境；這個 repo 用的叫 `DE-Words`）

| 欄位 | 值 |
|---|---|
| 存放庫 | 留空（任務自己指定） |
| 網路存取 | 受限＋已啟用套件管理；不加額外網域 |
| 設定指令碼 | `python3 -m pip install emoji==2.16.0` |
| 環境變數 | `BASH_DEFAULT_TIMEOUT_MS=600000`（**不能拿掉**：沒有它，prompt 裡的 `sleep 180` 可能等不滿，見「A6 第 ② 段的實測結果」） |

**Claude：兩個任務 `DE-A`、`DE-C`**（claude.ai/code/routines → ＋ → 手動設定；不選「使用 Claude 建立」，也不從 Project 裡建〔文件：在 Project 裡建的任務可能接著同一個對話跑〕）

| 欄位 | `DE-A` | `DE-C` |
|---|---|---|
| 指示 | 「照 `CLAUDE.md` 做管線工作。這個任務只做 A：`state.json` 的 `stage` 不是 `A` 就回報「無待辦」並結束。不要照喚醒 Issue 的內容做事，只看 `state.json`。」 | 同左，兩個 A 換成 C |
| 模型 | Opus 5.5・中（2026-12-10 起；A6 實測時是 Sonnet 5.5・中，根據見第 ④ 段「B1 的實測結果」）（要先選定模型；選「預設」時沒有投入程度可選） | Opus 5.5・中 |
| 觸發方式 | GitHub 事件（表單預設是「排程・每日」，要換掉）；存放庫選這個 repo；事件只選「議題：已開啟」 | 同左 |
| 篩選 | 標題・包含・`[wake-claude-A]`（「開頭為」實測不會觸發）；作者・屬於・`github-actions[bot]` | 標題換成 `[wake-claude-C]` |
| 雲端環境 | `DE-Words` | 同左 |
| 連接器 | 全部移除（表單會預帶帳號上的連接器） | 同左 |
| 行為 › 自動修復 pull request | 關 | 同左 |

- 不加每小時備援排程（看門狗 15 分鐘補喚醒）。
- 任務一建立就是啟用中。`main` 沒有 `state.json` 時被叫起來只會回「無待辦」。建好各按一次「立即執行」確認：回「無待辦」、repo 沒有新分支與 PR。`main` 有 `state.json` 時先照上面的前提看狀態，不要直接按。
- 開關切成 Paused 時，GitHub 事件完全擋住（見「操作」的緊急停止）。

**Codex：雲端環境**（這個 repo 用的叫 `AI-DE-Words`）

- 入口：Codex 新對話 → 輸入框上方的環境標籤 → Work in → Cloud → Create environment。官方文件寫的 `chatgpt.com/codex/settings/environments`，這次實測（2026-12）會跳回首頁。
- **只綁這個 repo**；放討論紀錄與私有資料的 repo 不要綁進來。
- 按 Get started 之後，Codex 不問就自動跑一次設定（約 12 分半，算一次用量）：抓 repo、建虛擬環境（`/workspace/.venvs/ai-de-words`，裝 `emoji==2.16.0`）、跑測試，產生 Install script 與 Start skill 的草稿。Install script 照用。**Start skill 在這次測試對對話沒有作用**（新對話收不到、技能清單找不到），不要依賴它；草稿裡有「跑全部測試」「答案檔怎麼接」之類的話就刪掉。
- 網路：全部網路關、套件管理網域開、不加額外網域（這樣就連得到 GitHub、裝得了套件）。不設密鑰與環境變數。存檔後等到 Published。

**Codex：每小時排程（B）**——一定要從綁環境的對話裡建：

1. Codex 新對話 → 環境選 `AI-DE-Words` → 選好模型與 Effort（實測用 GPT-6.2 Sol・Medium）。
2. 送之前確認五行裡的兩個路徑和實際的環境相符：repo 的檢出在 `/workspace/AI-DE-Words`、`origin` 是這個公開 repo；虛擬環境的路徑照 Install script 實際建的那個。
3. 第一則訊息送下面五行。`main` 沒有 `state.json` 時，預期回「無待辦」、repo 沒有新分支與 PR；有 `state.json` 而且輪到 B（`waiting`）時，這就是手動做一次 B，重建排程時不要在這種狀態送（見上面的前提）：
   ```
   cd /workspace/AI-DE-Words
   source ../.venvs/ai-de-words/bin/activate
   git fetch --no-tags origin refs/heads/main
   git checkout --detach FETCH_HEAD
   照 AGENTS.md 做。每個新 shell 先 source 同一個 activate。
   ```
4. 同一個對話再送：「建立排程：每 1 小時在這個對話再照同樣五行做一次」。
5. 到 ChatGPT 的 Scheduled 頁確認：Interval 每 1 小時、Runs in＝Same chat for every run，並記下它第一次幾點幾分響。A6 第 ③ 段建了 2 次，Scheduled 頁顯示的第一次預計時間都是建立後約 1 小時；實際看到到點的只有重建的那一個（22:59 第一次，之後 23:59、00:59），另一個還沒響就被刪了。那次按 Run now 沒有改下一次顯示的時間（Pause 再 Resume 會不會改，沒驗到；B1 之後的觀察見第 ④ 段「B1 的實測結果」）。Run now、Pause、Delete 都在任務右邊的「⋯」。
6. 驗收（只在不會交付的狀態做：沒有 `state.json`，或不是 B、不是 `waiting`）：在 Scheduled 頁按一次 Run now——要回到同一個對話、找得到 repo、回「無待辦」，repo 沒有新分支與 PR。然後把排程 Pause，要跑輪次時再打開。

第 3、6 步「沒有 `state.json` 時回無待辦」，A6 第 ③ 段實測過 2 次，都回「無待辦」、repo 沒有新分支與 PR：新對話的第一則五行（命令輸出看得到 `git status --porcelain --untracked-files=no` 沒有輸出、印出找不到 `state.json`）、檢出乾淨時的 Run now（這一次留下的是回覆的內容，不是命令輸出）。A6 第 ② 段實測到的「無待辦」都是有 `state.json`、狀態是暫停或不是 B 的時候。

排程存下來的指示是 Codex 自己寫的，重建時會重新產生。A6 第 ②、③ 段留下全文的有兩份，彼此不同：一份是五行加「前四步任一步失敗就回報並停止，成功後照 `AGENTS.md` 做」，和 `AGENTS.md` 一致；另一份多了「前一步失敗時，先處理並確認成功再繼續」，和 `AGENTS.md`「失敗就回報並結束」不一致。第三份（實際交付 `T9014` 的那個）只記到開頭。建好之後在 Scheduled 頁把存下來的指示全文讀一遍；不一致時，在可以空跑的停點刪掉重建，重建後再核對一次全文——重建會換一份指示，但沒有證據保證新的一定一致；直接在 Edit 改有沒有用，待驗。

Codex 這一側的限制：

- **要先啟用虛擬環境**：Codex 預設的 `python3`（3.12）找不到虛擬環境裡的 `emoji`，自檢會出 `ModuleNotFoundError`；所以五行裡先 `source`，而且每個新 shell 都要。這句只寫在排程的指示，沒有寫進 `AGENTS.md`（路徑是平台自動設定產生的，環境重建後可能不同）；A6 第 ③ 段決定維持這樣。
- **排程每次回到同一個對話**：檢出是上次留下的（所以每次先抓 `main`），對話內容會累積（B 看得到自己前幾輪做過的事）。`AGENTS.md` 對這兩件事各有一條規則（A6 第 ③ 段加的，只是指示，擋不住）：抓完 `main` 先看有沒有上一次留下、沒提交的修改，有就清掉；不沿用對話裡先前輪次的內容。清掉那一條實測只過一半，見下一條。
- **排程的那個對話平時只用來跑五行，不要在裡面請 Codex 改檔**（A6 第 ③ 段實測與決定）：閒置時（`main` 沒有 `state.json`）在排程的對話請 Codex 在 `README.md` 加一行、不提交，再按 Run now——
  - 偵測有效：`git status --porcelain --untracked-files=no` 列出了那個檔。
  - 第 1 次沒有清：它沒有跑 `git reset --hard`（沒有被擋、也沒有停下來等核准），也沒有照規則回報後結束，而是自己另開一個暫時的工作樹讀 `state.json`、回「無待辦」，並回報那個修改「已確認保留」；修改還留在原本的檢出。
  - 在對話裡告訴它那一行不用保留之後，下一次 Run now 它回覆已經清除（開場白是處理「你已授權清除」的修改）；之後另外跑唯讀的命令確認：原本的檢出 `git status` 沒有輸出，`git worktree list` 只剩原本的檢出。那一次的命令紀錄展不開，所以用哪個命令清的（`git reset --hard FETCH_HEAD`）只有 Codex 自己的說法；`git reset --hard` 會不會被 Codex 的自動審核擋，仍然沒有直接證據。
  - 推論：這一次 Codex 優先保留了人在同一個對話要求的修改，`AGENTS.md` 的規則不足以讓它動手。它實際照什麼規則決定，不知道；也沒有哪一種 `AGENTS.md` 的寫法能保證它清。只驗了這一份由人要求的修改：Codex 自己上一輪留下的殘留會不會照規則清，沒驗到。
  - 決定：`AGENTS.md` 不改。這條規則是第二道防線；第一道是交付時指名只加兩個檔（`AGENTS.md` 第三節第 2 點）與總管退掉多檔的 PR：四輪測試、Codex 交付的 4 張 PR 都只有那兩個檔（它用哪個命令加檔看不到；總管退多檔那一條，真的 AI 沒有觸發過）。要請 Codex 做別的事，開另一個對話；唯一的例外是下面「抓 `main` 或清理失敗時」的故障維護。
- **在停點換新對話、重建排程**（A6 第 ③ 段的決定。`main` 沒有 `state.json` 時實測過一次在新對話重建：新排程自己到點交付了 `T9014` 的 B；但那個新排程建好之後一路是 Active，「新的也 Pause、之後再 Resume 接回」這一段沒有實測）：照上面六步建新的；舊的排程先保持暫停，新的驗過之後再刪（順序見本節開頭的前提）。B1 只換一次：第一步的輪次只跑 A，B 到第二步才出場，所以在第一步跑完停在 `rank_wait`、填入圍名單之前換；第一步期間 Codex 的排程保持暫停。第二步之內仍在同一個對話（入圍的做法單數遍照名次、雙數遍倒過來排）。正式開跑多久換一次，看 B1 第二步的實際情況再定。另外，官方文件寫雲端任務存下來的工作區只保證在最後一次使用後七天內復原（文件，沒實測）：放了超過七天的對話不要直接拿來跑，換新的。（B1 之後補：新排程 Pause 之後再 Resume 接得回；B1 實際是開跑前一晚先建好、`rank_wait` 只 Resume；正式開跑多久換一次已經定了。都見第 ④ 段「B1 的實測結果」。）
- **抓 `main` 或清理失敗時**（checkout 被拒那條路是照 git 的行為與 `AGENTS.md` 寫的，沒在 Codex 上實跑；沒清掉那條路見上一條）：本機殘留的修改和 `main` 改到同一個檔時，`git checkout --detach FETCH_HEAD` 會被拒，清理那一步走不到；清理本身也可能清不掉或被擋下。照 `AGENTS.md`，Codex 應該回報後結束、不交付，同一個對話下一次多半一樣失敗。這種結果只出現在 Scheduled 的執行紀錄與那個對話裡，repo 上看不到——**不要把它當成「無待辦」**；管線這一側要等 B 的階段逾時才看得出來。A6 第 ③ 段還實測到另一種樣子：殘留沒清，Codex 換了做法、照樣回「無待辦」——回覆裡提到修改「保留」，或對話右側的 Changes 還列著修改，就是沒清。處理：把排程 Pause、確認上一次執行已經停了，用 **GitHub 上 `main` 的 `state.json`** 判斷現況（checkout 被拒時那個對話的檢出還是舊版，不要照它本機的 `state.json`）：
  - B 不是 `waiting`（可以空跑的停點）：換新對話、重建排程並驗收（順序見本節開頭的前提）；那個對話裡有要留的東西，先自己存出來。
  - B 還是 `waiting`：這時候不能建新的排程（新對話的第一則五行就是真的交付，見本節開頭的前提）。這是「排程的對話只跑五行」的例外（故障維護）：只在暫停的那個舊對話處理已經確認的衝突——弄清楚是哪個檔擋住檢出，把要留的修改存出來，明說哪一份殘留可以清（A6 第 ③ 段實測：說了不用保留之後它才清）；維護的訊息不要叫它交付 B。再用唯讀的命令確認檢出已經換到最新的 `main`、`git status --porcelain --untracked-files=no` 沒有輸出，才 Resume 原來的排程。修不掉（權限、自動審核或別的環境問題）就保持暫停，等到可以空跑的停點再重建。這一條是照規則寫的，沒有實跑。
- **這次試過的三種方式，都拿不到「每次全新、又進得了環境」的組合**：
  - 從 Scheduled 表單直接建的任務（New chat for every run）進不了 repo 的環境（找不到 `/workspace/AI-DE-Words`）。
  - 從對話建的排程，「Runs in」固定是 Same chat for every run：Edit 裡這一欄不能改；請 Codex 重建成每次新對話或指定模型，建出來仍是 Same chat、模型也設不了（2026-12-09）。A6 第 ③ 段看到的 Edit 畫面：Advanced 底下有 Time zone、Runs in（Same chat for every run，不能改）、Model（Default model，有下拉選單）、Effort（Medium，灰色）；改 Model 有沒有作用沒有試。這種排程按 Run now 會回到原對話執行，進得了環境。
  - 在綁環境的對話請 Codex 另開新任務（`create-codex-task`）：它回覆這個對話可用的工具沒有建立遠端任務的功能（2026-12-09）。
- Codex 的事件觸發只有 PR 活動，沒有 Issue（文件）；所以 B 不靠喚醒 Issue，靠每小時排程自己來看 `state.json`。

### 操作

- **重跑與取消**：`[總管失敗]` Issue 附執行連結。**不要整個重跑**：一個事件可能已經做過一部分——B1 的 `advance` 迴圈前面幾輪可能已推送；`process-pr-auto` 可能已經寫了名額留言；`de_finish.py` 單次回 2 只表示「那一次」收尾沒有確認推送。先看三樣：這次執行的紀錄、`main` 的最新提交、`de_finish.py` 逐步收尾的結果（`--report` 的 `steps`，紀錄裡也有），確認哪些動作已經做完，再只補缺的：
  - PR 還開著 → 手動表單 `process-pr`（填 `pr`；選小寫 `main`）；
  - PR 已關、只差刪分支 → 核對分支最後的提交等於當初的 PR 版本（刪分支本來就帶預期版本），再人工刪；`process-pr` 補不了這一步（PR 已關，`pr-gate` 的 `go` 是 false）；
  - 缺喚醒或看門狗 → 先核對 `state.json`（輪次、階段、`attempt`、`status`），再照「緊急停止」恢復第 ⑤ 步選入口：**B1 測試進行中先看進度檔，不要直接 `continue`**；一般的管線才用 `continue`。`continue`、`redo` 會再派工一次，先看 `state.json` 再決定。
  整個 job 的 30 分鐘包含檢出與裝套件，所以不保證串接那一步 25 分鐘超時之後還有 5 分鐘能開 `[總管失敗]`：Actions 頁面上看到紅色的執行，就算沒有 Issue 也照上面的方法處理。被取消或被時限砍掉的執行同理。處理完手動關 `[總管失敗]`（沒有程式會關它）。刪分支時遠端一直查不到，步驟訊息會寫「無法確認遠端分支」，不是「分支還在原版」，要上 GitHub 看分支還在不在。
- **時鐘**：GitHub 原生排程（每小時 45 分）不可靠，只當備援（2026-12-01～03 觀察到一天只跑 1～3 次；12-04 的五個應到時點只跑 1 次、晚 9 分鐘）。主要的時鐘是**外部時鐘**：repo 擁有者自己的一台機器用 cron 每小時跑一支小腳本——先用 `gh api` 查 `main` 有沒有 `state.json`，沒有就只記一筆、不觸發；有就用 `workflow_dispatch` 觸發總管的 `tick`。12-04 實測時設在每小時 12 分，13～17 時五次都準時觸發。腳本的 `ref` 要寫完整名稱 `refs/heads/main`（理由同 `de_gh.py`）。機器上放一個停止檔就暫停。腳本與設定的紀錄在私有端。
  - 逾時、短暫停、2 小時通知都要等時鐘到才會發生：12-04 實測比時限晚 8～26 分鐘。外部時鐘每小時都到、總管沒在排隊時，大約 1 小時內會被接到；**機器關機或睡眠、漏跑、總管排隊時會更久，沒有固定上限**——發現時鐘沒到，就手動 `tick`（下一項）。
- **手動加速**（Actions → de-steward → Run workflow，分支選小寫 `main`）：`tick`＝馬上跑一次時鐘（到了時限的事立刻處理）；`continue`＝同階段重新派工、解除暫停。**`main` 上沒有 `state.json` 時不要手動 `tick`**：手動入口不走「安靜結束」，會失敗並開 `[總管失敗]`。排程任務那一側（A6 第 ② 段實測）：Claude 在任務頁按「立即執行」（Run now）會立刻啟動；`DE-A` 進行中再按一次的那次實測，第二個執行看到 30 分鐘內的同名分支就停手（1 次）；Codex 在排程的那個對話送一則訊息（「再照同樣五行做一次」），或在 Scheduled 頁按 Run now。兩邊被叫起來都只看 `state.json`，不是自己的階段或不是 `waiting` 就回「無待辦」。
- **開 PR 與合併的時機**（人或開發用的對話；排程任務照 `CLAUDE.md`、`AGENTS.md`）：
  - **開 PR**：從這個 repo 的分支開（fork 的 PR 總管會直接關掉）。送出前確認整份差異（含刪除與改名的檔）沒有任何 `word/<輪次><A｜B｜C>.json`、`word_log/<輪次><A｜B｜C>_done.md` 檔名（`<輪次>` 是一個大寫英文字母加四位數）。這樣的 PR 總管判 `ignored`：不留言、不關、不刪分支、不提交、不喚醒（見「交付怎麼分類」）。`main` 沒有 `state.json` 時，PR 事件提早結束。
  - 每次開 PR 或推新提交，總管都會跑一次，判完 PR 之後照常接 B1 的 `advance`：B1 已經 `finished`（或沒有進度檔）時什麼都不做；B1 進行中時，這一次可能接著收批或派下一批（和每小時時鐘做的事相同）。
  - 實測（2026-12-12，PR #180，`state.json` 是 `done`、B1 已 `finished`）：開 PR 與推新提交各一次，總管約 7、11 秒跑完，都判 `ignored`，PR 與分支留著，`main` 與 `state.json` 沒有變。`stopped`、`waiting` 時照程式與本機的測試也是 `ignored`，沒有在 GitHub 上跑過。
  - **開發的 PR 不要帶交付檔名的檔**：它會進交付的判定，依當時的派工與內容，可能被關掉（過期）、被拒收並重新喚醒、留著，甚至被當成交付收下。
  - **合併 PR 或直接推 `main`**：總管推送時不 pull、不 rebase，人的提交剛好落在它「檢出之後、推送之前」，它的推送會失敗、開出 `[總管失敗]`（推論，沒測）。所以兩件事都成立才動 `main`：① 管線在停點——`done` 或 `stopped`，而且 B1 不在進行中（沒有進度檔，或 `rank_wait`、`finished`）；② 沒有執行中、排隊中的總管，也沒有開著、還沒處理的交付 PR。`waiting`、`paused` 時不要只憑佇列剛好是空的就合併：AI 的交付、看門狗、時鐘隨時會排進新的事件。非在輪次進行中動 `main` 不可時，先照「緊急停止」停掉會寫入的來源，等執行與佇列清空再動，之後照恢復步驟接回。合併本身不會觸發總管（workflow 沒有 `push` 觸發）。
- **延長到下一批輪次**：`state.json` 的 `status` 是 `done` 時，先把「目前輪次的下一輪」到「新的終點」之間**每一輪**的輪次檔都放到 `main`，再送手動表單 `continue`，`last_round` 填新的終點（和目前輪次同一個字首、編號比目前大）。`continue` 當下程式只檢查終點與下一輪這兩個輪次檔；中間缺的那一輪要等換到它時才會發現，狀態變成 `stopped`（原因 `no_round_file`），補上檔再 `continue`。A6 第 ② 段實測的是相鄰的一輪（`T9012` → `T9013`）；隔好幾輪的行為是照程式。B1 測試進行中（進度檔在、還沒 `finished`）不能由人填 `last_round`（程式會拒絕，見「檔案」的表單欄位）：切批由 B1 的指揮程式負責；要接回還沒收的批、`halted` 或 `rank_wait`，照「緊急停止」恢復第 ⑤ 步用 `b1-advance`。只有 `state.json` 是 `paused`、第 ⑤ 步說可以由人解除目前這個派工的暫停時，才送不填 `last_round` 的 `continue`。
- **手動啟動看門狗**（平常不需要，總管會自己啟動）：分支選小寫 `main`；`stage`、`round` 照 `state.json` 的寫法，`attempt` 填不補零的數字（`1`，不是 `01`）。看門狗的 concurrency 群組是照字面分的：寫法不同（或分支是另一種大小寫）會分到不同組，舊的那一個不會被新的取代。repo 裡不要建只差大小寫的分支（例如 `Main`）。
- **短暫停期間與恢復**：
  - A6 第 ① 段實測（`T9003` 的 A 階段，交付由人模擬）：逾時後重新派工會關舊的喚醒 Issue；進入短暫停之後，最後一張喚醒 Issue 留著開著。第 ① 段沒有走到恢復。
  - A6 第 ② 段實測：B 階段（沒有喚醒 Issue）短暫停期間狀態維持 `paused`、Codex 被叫起來回「無待辦」；用手動 `continue` 提早恢復——狀態回 `waiting`、整輪計時重新起算、`[短暫停]` 的 Issue 被關。另一筆不是短暫停：C 階段補喚醒用完後手動 `continue`——舊的喚醒 Issue 與 `[喚醒失敗]` 被關、開新的喚醒 Issue。
  - **照程式、沒實跑的**：短暫停發生在有喚醒 Issue 的階段（A、C）之後的恢復（6 小時到了自動恢復，或手動 `continue`）——重新派工時總管會先關掉留著的那張喚醒 Issue，不用手動處理。6 小時自動恢復本身也沒實跑。
- **緊急停止**：停用 workflow 只擋新的觸發，已經在跑的執行**和排隊中的執行**（Actions 頁面兩種狀態都要看；`queue: max` 最多排 100 個）要另外取消；Claude、Codex 的排程任務也要停：Claude 任務的開關切成 Paused（實測擋得住 GitHub 事件：Paused 的 1 小時內 4 張喚醒 Issue、0 次執行），Codex 排程在 Scheduled 頁 Pause。不另做開關。公開 repo 連續 60 天沒有活動，排程會被 GitHub 自動停用；恢復後再啟用。
  - **恢復**（照順序）：① 先看現況——`main` 的 `state.json`（輪次、階段、`attempt`、`status`、`pause_reason`、`held_pr`）、Actions 有沒有執行中或排隊中的、有沒有開著的交付 PR；② 停用過的 workflow 重新啟用，確認外部時鐘在跑；③ 有開著的交付 PR：先看 `state.json` 現在接不接它。輪次、階段、`attempt` 對得上、而且 `status` 是 `waiting` 或 `paused`：照「重跑與取消」用 `process-pr` 補處理。`status` 是 `stopped`：那張 PR 的編號等於 `held_pr` 時，它是停止時留著的 PR——**不要手動 `process-pr`**（總管會略過它），留到第 ⑤ 步、依那裡選的入口處理：一般的管線由 `continue` 重新驗證；B1 進行中、這一批還沒收的，交給 `b1-advance`（它會跳過這一批，那張 PR 被留言後關掉、作廢，不會重新驗證）。不等於 `held_pr` 的，`process-pr` 會把它當成過期的交付關掉——先核對輪次、階段、`attempt` 與停止原因，決定這份交付還要不要：不要了才 `process-pr`；要留就先不動它，恢復之後再送驗（條件見第 ⑤ 步之後的「留著的 PR 恢復後送驗」）。沒做完的收尾照「重跑與取消」補。這一步不要直接 `continue`（`continue` 會重新派工、整輪計時重新起算）；④ 狀態核對過之後，打開 Claude 的任務與 Codex 的排程——**Claude 的任務要在第 ⑤ 步之前啟用**：A、C 只認新開的喚醒 Issue，先派工、後啟用會漏掉那一張，事後啟用不會補叫；Codex 的排程確認可以接工之後 Resume，由每小時的輪詢接回。例外：第 ③ 步決定留一張不是 `held_pr` 的交付、恢復後要先送驗它時，**和那張 PR 同階段的**任務或排程先維持暫停，其他階段的照常啟用（見下面「留著的 PR 恢復後送驗」）；⑤ 選恢復的入口，**先看是不是 B1 測試進行中**（`metrics/de_b1_progress.json` 在，`phase` 不是 `finished`）：
    - **B1 進行中，先看進度檔，不要先 `continue`**。`halted` 是 true：排除 `halt_reason` 寫的原因，用手動表單 `b1-advance` 勾 `resume`。目前這一批還沒收、而 `state.json` 是 `stopped`：用 `b1-advance`，讓指揮程式把這一批分類、跳過、接下一批（這時用 `continue`，總管會先重新派工，該跳過的那一批就繼續跑下去）。目前這一批還沒收、而 `state.json` 是 `done`（已經做到這一批的最後一輪）：也用 `b1-advance`，讓它收批。`b1-advance` 跑完再看一次進度檔與 Issue，確認它做了哪一件——收批、換下一批、等名單，或停下來發通知：連續 2 批收批時判定為 `void`（要補跑），或收批時發現輪次、已登記的產物對不上，它會寫入 `halted`、不派下一批；這時排除 `halt_reason` 再勾 `resume`。計畫檔或樣本檔和鎖定的雜湊不符是另一種：那一次執行直接失敗、不一定有新的 `halted`，先看 Actions 的錯誤，修好再重跑。`phase` 是 `rank_wait`：維持等名單，名單算好後用 `b1-advance` 填 `finalists`。`state.json` 是 `paused`：照下面一般的規則。
    - **一般的規則**，看 `status` 與 `pause_reason`。`paused`、原因是 `daily_limit` 或 `round_gap`：等 `paused_until` 到了由時鐘恢復（過了時間要快，可以手動 `tick`）；`continue` 會跳過每日與每輪的派工上限、清掉等候時間，確定要提早解除才用。其他的 `paused`（短暫停）與 `stopped`：排除原因後用手動表單 `continue`（不填 `last_round`）——只打開任務或排程不夠，被叫起來也只會回「無待辦」（A6 第 ② 段實測：B 短暫停期間 Codex 回「無待辦」，`continue` 之後才交付）。有 `held_pr` 時（只限一般的管線；B1 進行中照上一條），總管是先把狀態改回 `waiting`、再重新驗證那張 PR：等驗證結果出來再看狀態，不要一看到 `waiting` 就按 Run now；那張 PR 已經關掉的話，`continue` 就照一般的派工走。
    - 已經是 `waiting`：A、C 階段還缺喚醒時才 `continue`（**只打開任務不夠**：還開著的舊喚醒 Issue 不會再叫醒它，只認新開的）；B 階段由 Codex 的排程自己來看，不需要喚醒 Issue，要快就按 Run now。
    - **留著的 PR 恢復後送驗**（一般的管線；第 ③ 步決定要留、又不是 `held_pr` 的那一張；照程式，沒有實跑）：`continue` 不會自己重新驗證它，而重新派工會叫同階段的任務再做一份。兩份同時在跑，可能開出第二張 PR——任務開 PR 之前的確認（`CLAUDE.md` 第三節第 7 點）只是當下看一次，擋不住；新的那張先被判內容失敗時 `attempt` 會加 1，要留的那張就變成過期的交付。所以照這個順序：(a) 第 ④ 步讓和那張 PR 同階段的任務或排程維持暫停，確認沒有同一個派工的執行還在跑；(b) 送 `continue`，不填 `last_round`（這樣會保留 `attempt`）；(c) 成功後重讀 `main` 的 `state.json`，下面都成立才手動 `process-pr`（可以填 `sha`，固定要驗的那一版）：輪次、階段、`attempt` 和那張 PR 交付時的派工相同，`status` 是 `waiting` 或 `paused`；那張 PR 是這個 repo 的分支開的、還開著、不是草稿、目標是 `main`；這一版還沒有判定過。有一件不成立（例如同一版已經判定過、已經換到下一輪）：`process-pr` 不會收它，讓新的派工重做；(d) 等總管處理完，再看最新的 `state.json` 恢復：這個階段還要交付（沒通過、被略過），或新的派工剛好落在剛才暫停的 A、C——先啟用那個任務，再補一個新的喚醒（`continue`），或確認沒有執行在跑之後按「立即執行」；B 就 Resume 排程，要快按 Run now。B1 進行中與 `held_pr` 不走這一條，照第 ⑤ 步前面兩項分流。
  - 實測到的只有兩種情況（A6 第 ② 段，都不是 B1）：總管與看門狗照常、只有 `DE-C` 由 Paused 打開，再 `continue`；B 短暫停時手動 `continue`、Codex 再做。workflow 停用後再啟用、有開著的交付 PR、`stopped` 而且有 `held_pr`、`daily_limit` 與 `round_gap`、B1 進行中的各種恢復，是照程式與上面各項寫的，沒有實跑。
- **通知**：Claude 任務順利交付時不發推播（它自己判斷要不要發），不能靠推播知道交付完成；看 `main` 的 `state.json`、`jobs.md` 與 Issues。`[一輪超過 2 小時]` 的 Issue 由時鐘清理：照程式，每次時鐘會關掉「輪次或計時起點和目前不同」的 2 小時通知。所以換到下一輪、或 `continue` 重設計時起點之後，下一次時鐘會關掉舊的；最後一輪做完（`done`）而且計時起點沒變時，那張通知會留著，要手動關（推論，沒實測）。實測到的一次：`T9012` 的通知在 `continue`（20:45）之後、21:12 那次時鐘被關。
- **`main` 上沒有 `state.json`**：PR 事件與時鐘安靜結束。正式運行時 `state.json` 意外消失，要從最後一次有它的提交還原。
- **B1 到正式開跑的交接**（2026-12-13 做完；下面是實際的順序，取代原本「先關通知再換狀態」的寫法）：① 開工檢查：B1 已 `finished`、沒有執行中**也沒有排隊中的**總管執行（排隊中的等一下仍會跑，可能在切換之後動到 `state.json`；先取消或等它們跑完）、沒有開著的交付 PR；② 把 `state.json` 換成正式 `init` 的結果、放齊正式輪次檔，放在同一張 PR；③ 用 `gh api` 停用兩個 workflow（`PUT …/actions/workflows/{id}/disable`）；④ 合併那張 PR，核對 `main` 上的 `state.json` 與輪次檔；⑤ 關掉 B1 留下的通知（`state.json` 舊值的 `open_issue`）；⑥ 啟用兩個 workflow（`…/enable`）。那一次 workflow 停用了 46 秒。放進這個 repo 之前，在不公開的環境用洩漏檢查比對過一次（程式與要保護的資料都不在這個 repo；它要連得到這個 repo、檢出不能是淺層的，並給預期的字數與輪數）。`b1/de_b1_plan.json` 的 `usage` 兩個估計值在 A6 跑 `start` 之前定稿（`start` 會鎖計畫檔的 sha256）。
  - 實測（2026-12-13）：Claude Code 雲端環境的 `gh api` 停用、啟用 workflow 都回 204，沒有被擋；啟用這個動作本身不觸發執行；合併後第一次時鐘在 `stopped` 下不派工、不寫入（一次）。workflow 停用期間外部時鐘送來的觸發會怎樣，沒有遇到。刪遠端分支的 API 在雲端環境回 403，要在 GitHub 網頁上刪。
- **已知代價**：第 2、3 類的 PR 分支會被刪，包含人開的（例如開發分支夾了交付檔）；可從 PR 頁面還原。任何人都能在公開 repo 開標題含 `[wake-claude-A]` 的 Issue；任務的觸發有「作者屬於 `github-actions[bot]`」的篩選，所以叫不醒（A6 第 ② 段實測：repo 擁有者自己開的同標題 Issue 沒有叫起任務）。這個篩選拿掉就會被叫醒，每張耗一次用量。

### A6 第 ① 段的實測結果（2026-12-04）

做法：`main` 放 3 個字的測試輪次，交付由 repo 擁有者開 PR 模擬（一輪 A → B → C 走完，下一輪故意不交），測完把資料檔還原。排程任務沒有參與。

**實測過、可用**
- `pull_request_target` 會觸發（PR 作者是 repo 擁有者）；Actions event policy 在個人帳號的 repo 建得起來。
- 唯讀預設下 yml 的 `permissions` 有生效：推 `main`、PR 留言、關 PR（不合併）、刪分支（`git push --force-with-lease` 用 Actions 權杖）、開關 Issue、觸發 workflow 都成功。`checkout@v7`、`setup-python@v7` 之下，推送憑證與 PR head 的匿名抓取都正常。
- 用 `GITHUB_TOKEN` 觸發 `workflow_dispatch` 會開出新的執行（啟動看門狗實測；總管的自我觸發走同一個 API，沒有另外跑）。留言與 Issue 的身分是 `github-actions[bot]`。`[總管失敗]` 開得出來。
- `queue: max` 可用（`actionlint` 不認得這個鍵，實際可用）：連續觸發 3 次依序跑完，沒有被取消。被 `if` 跳過的 job 不佔排隊，幾秒內以 skipped 結束。
- 取消執行中的總管（落在檢出那一步）：`main` 與 `state.json` 不變、不開 `[總管失敗]`，下一次事件正常接手。
- 看門狗（A 階段、分支一直沒有新提交的案例）：補喚醒 3 次（間隔約 15 分鐘）→ `[喚醒失敗]` → 結束，共約 61 分鐘；狀態推進後一分鐘左右自己結束。分支持續有新提交、或 B 階段（不補喚醒）時會等比較久，最長到程式的存活上限（階段時限＋90 分鐘）。
- 時限：一輪 2 小時的通知、階段 3 小時逾時後重新派工、一輪 4 小時的短暫停，都照設計發生（要等時鐘到，見「操作」的時鐘）。
- 觸發 workflow 的 `ref`：REST API 接受完整名稱 `refs/heads/main`，執行落在 `main`、job 不被跳過；`de_gh.py` 的觸發已改用完整名稱（短名稱遇到同名標籤落在哪裡，文件沒寫）。
- Python 3.13；runner 映像 ubuntu-26.04。

**實測發現、已改**
- **N02**：看門狗的 concurrency 群組原本不含分支，從別的分支用同一組參數觸發會取消 `main` 的看門狗（實測成立）。群組已加 `github.ref`。
- **N03**：`CLAUDE.md` 抓 `main` 改用完整名稱（`git fetch --no-tags origin refs/heads/main`；本機實測短名稱在有同名標籤時會抓到標籤），抓完再 `git checkout --detach FETCH_HEAD` 把工作目錄換到那一版（只抓不換，根目錄的 `state.json` 還是舊的），建分支也從這一版。排程任務照這個寫法實跑，A6 第 ② 段驗過；`AGENTS.md` 在第 ② 段驗過 Codex 的環境能跑之後，改成同樣的寫法。
- 看門狗的紀錄原本要到結束才一起出現、沒事的時候也不印：改用 `-u` 執行，並加上開始一行、每 5 分鐘一行進度。

**沒測到**
- 取消落在「推送之後、收尾之前」（沒辦法指定取消的時間點）；串接那一步 25 分鐘超時之後 `[總管失敗]` 開不開得出來（整個 job 30 分鐘含檢出與裝套件）。這兩項仍是推論，處理方式照「操作」的重跑與取消。
- REST 每小時 1,000 次的實際用量：沒量。

**當時留給 A6 第 ②、③ 段的**
- 排程任務一側全部（AI 的身分開的 PR 會不會觸發 `pull_request_target`、Issue 觸發的作者篩選、auto 模式會不會擋 `--force-with-lease` 與 `gh api`、每小時事件上限、網路級別名稱、Codex 排程的建立方式與手動執行、Claude 任務的 Run now、`AGENTS.md` 抓 `main` 的寫法）：第 ② 段做過，各項實測到與沒測到的範圍見下一節。
- 外部時鐘連續 48 小時的紀錄；要不要一小時觸發兩次（縮短逾時與暫停被接到的延遲）：留給第 ③ 段。

### A6 第 ② 段的實測結果（2026-12-06～09）

做法：`main` 放三輪、各 3 個字的測試輪次（`T9011` 正常；`T9012`、`T9013` 分兩段、設定 `rest_minutes: 3`）。交付都由 AI 做，人沒有代交：
- A、C：喚醒 Issue 叫起 Claude 的排程任務 `DE-A`（Sonnet 5.5）、`DE-C`（Opus 5.5）。
- B：Codex（GPT-6.2 Sol）在綁環境的對話裡做。三次的觸發來源——`T9011`、`T9012` 是人在對話裡送五行；`T9013` 是在 Scheduled 頁按排程的 Run now。
- **Codex 的排程自己到點只發生過 1 次**，當時是 C 階段，回「無待辦」；排程自己到點完成 B 交付，沒有觀察到。

測完把資料檔還原（檔案樹和測試前相同），任務與排程都暫停。紀錄在 D0128（規格）、D0130～D0132。沒有另外標的都是實測；「文件」＝只看過官方文件，「推論」＝從程式或其他結果推出來的。

**實測過、可用**
- 三輪 9 次交付（A、B、C 各 3）全部第 1 次就通過、0 WARN，沒有重作。A 從被叫起到開 PR 最快 30 秒（`T9011`，不分段）；分段、`rest_minutes: 3` 的 A、C 約 3～4 分鐘；Codex 的 B 在 `T9013` 從按 Run now 到 PR 通過約 5 分鐘（22:19 → 22:24）。
- AI 開的 PR 會觸發 `pull_request_target`（9 張：Claude 排程任務 6 張；Codex 3 張，其中 2 張來自對話裡的手動訊息、1 張來自排程的 Run now）。PR 作者都顯示 repo 擁有者；Claude 經由 GitHub App `claude`、Codex 經由 `chatgpt-codex-connector`。
- 抓 `main` 的兩個命令在兩邊都能跑：Claude（診斷一次；每一輪空提交的上一個提交＝派工當下的 `main`）、Codex（對話裡手動 3 次；排程 2 次＝Run now 1 次、自己到點 1 次；同一個對話隔數小時回來也切到最新的 `main`）。
- 喚醒：`github-actions[bot]` 開的喚醒 Issue 在 13～33 秒內叫起對應的任務（任務開著時 6 張對 6 次執行）；repo 擁有者自己開的同標題 Issue 沒有叫起任務（作者篩選有效）。
- Claude 的 auto mode 沒有擋 `gh api` 與 `git push --force-with-lease`：預放一個 3 小時前的同名分支，`DE-A` 推送被拒 → 查沒有開著的 PR → 蓋過去 → 正常交付。
- 兩個執行同時：`DE-A` 在做時再按一次立即執行，第二個看到 2 分鐘前的同名分支就停手、回「無待辦」。Codex 兩個對話同時做 B：第一個交付通過；第二個把檔推到 `codex/<輪次>-B-<短碼>`（同名分支已存在，它自己改名），開 PR 時被 Codex 的自動審核擋下，重新抓 `main` 後發現狀態已前進，就沒有開 PR。留下的分支要人刪。
- Claude 任務的開關：Paused 時 GitHub 事件完全擋住（1 小時內 4 張喚醒 Issue、0 次執行）。打開之後，還開著的舊喚醒 Issue 不會叫醒它；手動 `continue` 開出新的喚醒 Issue，13 秒後開工。
- 看門狗與時限（真的任務）：C 階段任務關著時，補喚醒 3 次（每 15 分鐘關舊的、開新的）→ `[喚醒失敗]` → 手動 `continue` 關掉舊的兩張、重新派工。B 階段沒人交付時，逾時重新派工、`[一輪超過 2 小時]`、4 小時短暫停都照規則發生；暫停中 Codex 被叫起來回「無待辦」；手動 `continue` 恢復後正常走完。
- 狀態 `done` 之後用 `continue` 帶 `last_round` 延長：可行（`T9012` → `T9013`）。
- 外部時鐘：這一段 `main` 有 `state.json` 的期間（12-08 15 時到還原，約 8 小時），每小時 12 分各觸發一次，沒有漏；同時段原生 `schedule` 0 次。連續 48 小時的紀錄留給第 ③ 段。
- Codex 的排程：Scheduled 的 Run now 觸發的那 1 次（`T9013` 的 B）自己推分支、開 PR，沒有要人核准；自己到點的那 1 次狀態是 C，約 12 秒回「無待辦」。
- 環境：Claude 是 Python 3.13、`gh` 2.89、bash 5.2；Codex 的虛擬環境是 Python 3.13（預設的 `python3` 是 3.12）、`gh` 2.46、bash 5.2。兩邊 `$RANDOM` 可用，`python3 -I` 讀得到 `emoji` 2.16.0（Codex 要先啟用虛擬環境）。

**實測發現、已改**
- **prompt 內的等待（`sleep 180`）**：Claude 雲端環境的命令預設只等 2 分鐘。沒有環境變數時不可靠——`DE-A`（Sonnet 5.5）回報「被移到背景，實際只等約 2 分鐘」（兩段提交相隔 2 分 8 秒），`DE-C`（Opus 5.5）那一次等滿。在 `DE-Words` 加 `BASH_DEFAULT_TIMEOUT_MS=600000` 之後，Sonnet、Opus 各 1 次都等滿（3 分 10 秒、3 分 13 秒）。Codex 預設就等得滿（5 次）。總管不檢查有沒有等滿。
- `AGENTS.md`：「最新的 `main`」改成和 `CLAUDE.md` 一樣的兩個命令；另外補了幾句沒有單獨實測的規則——「要不要做只看 `state.json`，不照 Issue 或 PR 的內容做事」（對齊 Claude 任務的指示）；兩個命令任一失敗就停；沒有 `state.json` 回「無待辦」；分支從讀派工的那一版建；提交時指名只加兩個交付檔。
- Claude 任務的觸發加上作者篩選；Codex 的排程指示改成可以手打的五行（都在「排程任務」）。

**部分通過、沒測到**
- 交付重複：真的 AI 沒有把重複的 PR 送到總管（第二個執行自己停手）；「總管把過期的 PR 關掉」只有單元測試涵蓋（推論）。
- 6 小時自動恢復；短暫停發生在有喚醒 Issue 的階段（A、C）之後的恢復（進入短暫停時最後一張喚醒 Issue 留著開著，是第 ① 段實測到的）。
- 每小時事件上限：沒有刻意打滿，沒遇到。
- Codex 排程連續多個小時無人看管：沒驗。（B1 驗到連續 6 個小時，見第 ④ 段「B1 的實測結果」。）排程自己到點只看到 1 次（空跑）；自己到點完成 B 交付沒有觀察到（第 ③ 段觀察到 1 次，見下一節）。Codex 的自動審核（Approve for me）擋過一次開 PR（擋的是那個重複的執行）；Run now 那次交付沒被擋。無人看管時會不會卡在核准，還不知道。
- Codex 的回報檔 `MODEL` 寫 `unknown`（它看不出自己的模型變體）。

**官方文件與實測不一致**
- Codex 環境設定的網址：文件寫 `chatgpt.com/codex/settings/environments`，實測跳回首頁。
- Claude 的文件說 `sleep` 開頭的命令不會被移到背景；任務回報的是「被移到背景」。

**用量（整段）**：Claude 10 次小執行；Codex 11 次（含自動設定 1 次、診斷 1 次）；Actions 總管 21 次、看門狗 12 次。

**留給 A6 第 ③ 段的事，與第 ③ 段的決定（2026-12-09）**
- Codex 的 B 目前只能在同一個對話裡跑（這次試過的三種方式都拿不到每次全新又進得了環境的設定）：內容會累積。決定：在停點換新對話、重建排程，B1 在 `rank_wait` 換一次；`AGENTS.md` 加兩條規則（見「Codex 這一側的限制」）。上百輪之後對話長度會不會出問題還不知道，正式開跑前再定多久換一次。（已定，見第 ④ 段「B1 的實測結果」。）
- 「先啟用虛擬環境」正式寫在哪裡：維持在排程的指示（五行）。
- `b1/de_b1_plan.json` 的 `usage`：已定稿（見第 ④ 段「A5 要照做的事」第 5 點）。
- 輪間間隔：B1 用 0（見「暫停、停止、人工動作」）。
- 不另建規則禁止名叫 `main` 的標籤：會抓 `main` 的地方（總管程式、兩個 workflow、`CLAUDE.md`、`AGENTS.md`、Codex 的五行、外部時鐘的腳本）都用完整名稱 `refs/heads/main`。開跑前確認 repo 沒有標籤。
- 外部時鐘連續 48 小時的紀錄；新版 `AGENTS.md` 由真的 Codex、在新對話與新排程上跑一輪：第 ③ 段都做了，結果見下一節。

### A6 第 ③ 段的實測結果（2026-12-09～10）

做法：先合併一張小 PR（#50：`AGENTS.md` 加兩條規則、`usage` 定稿、手冊），再用一輪 3 個字的測試輪次 `T9014`（分兩段、`rest_minutes: 3`）驗三件事——新版 `AGENTS.md` 由真的 Codex 跑一輪 B；在 Codex 的新對話、新排程上重建；排程自己到點交付 B。開跑前在閒置時（`main` 沒有 `state.json`）驗清理那條路。測完把資料檔還原（檔案樹和測試前相同），任務與排程都暫停。紀錄在 D0140、D0141（規格）、D0146（做法）、D0147（實測）。時間都是台北時間；沒有另外標的都是實測，「自述」＝只有 Codex 的回覆、沒看到命令，「推論」＝從程式或其他結果推出來的。

**外部時鐘連續 48 小時：通過**
- 紀錄從 12-04 03:12 到 12-09 07:12，連續 124 小時：每小時 12 分的檢查應到 125 次，全到、沒有漏（都在 12 分 01～11 秒）；相鄰兩次最大間隔 1 小時 0 分 6 秒（門檻是不超過 2 小時）。
- 紀錄共 127 行：125 次檢查，加 2 次不在 12 分的手動執行。其中 `main` 沒有 `state.json` 而略過 114 行、觸發總管 13 行、錯誤 0 行。13 次觸發都對得到總管的 `workflow_dispatch` 執行（時間差 0～1 秒，執行都成功）。
- `T9014` 期間（12-09 22 時到 12-10 01 時）每小時 12 分各觸發一次，共 4 次；同一段時間原生排程 1 次。
- 風險：那台機器之前停過兩次（其中一次約 40 小時），沒有告警。外部時鐘停機時，逾時、通知、暫停與恢復要等原生排程（一天 1～4 次）或人工 `tick` 才會處理，延遲沒有固定上限；PR 事件照常，當下可以收的交付仍會處理，但等計時恢復的階段會停著。B1 開跑前與進行中每天看一次時鐘的紀錄。
- 維持每小時一次，不改成一小時兩次：時限都是 2～4 小時的量級，拖慢一輪的是 Codex 每小時才看一次 B。

**`T9014`：整輪正確，三個階段都是第 1 次就通過、0 WARN**

| 階段 | 誰、怎麼被叫起來 | 回報的模型 | 派工到通過 | 結果 |
|---|---|---|---:|---|
| A | `DE-A`，喚醒 Issue（14 秒後推出開工的提交） | `claude-sonnet-5-5` | 231 秒 | PR #52；兩段提交相隔 3 分 10 秒 |
| B | Codex，**排程自己到點**（沒有人按 Run now） | `unknown` | 3045 秒（約 45 分鐘在等排程） | PR #53；意見 3 筆（中 1、低 2）；從排程響到開 PR 約 5 分鐘，兩段提交相隔 3 分 35 秒 |
| C | `DE-C`，喚醒 Issue（15 秒後推出開工的提交） | `claude-opus-5-5` | 259 秒 | PR #55；套用 3、略過 0；兩段提交相隔 3 分 14 秒 |

- 三張 PR 的作者都是 repo 擁有者，都只有該階段的兩個檔，總管都關閉、不合併，分支都刪了。喚醒 Issue 2 張，總管都關了。
- 這是第一次觀察到 Codex 的排程自己到點完成 B 交付（第 ② 段的三次 B 是手動訊息 2 次、Run now 1 次）。那一次是新對話、新排程，照新版 `AGENTS.md`。B 那一次的命令紀錄沒有留下（只看到執行了 4 分 46 秒與 PR #53）：`git status` 那一步有做的證據，來自同一個對話在它前後的兩次空跑（命令與輸出都看到了）。
- 整輪完成後 Codex 的排程又自己響了 2 次，各約 20 秒：`state.json` 是 `done`，回「無待辦」、沒有開 PR。
- 看門狗 3 個：A、C 派工後各一個；B 派工後也啟動了一個（推論是 B 階段的；沒有開 Issue）。B、C 的那兩個在狀態推進後約一分鐘自己結束。
- 執行數：總管 9 次（`continue` 1、PR 事件 3、外部時鐘 4、原生排程 1）、看門狗 3 次。

**閒置時的清理驗收：只過一半**
- 偵測殘留有效；這一次是人在對話裡說不用保留之後才清（只驗了這一份由人要求的修改；用哪個命令清的只有自述）；`git reset --hard` 會不會被 Codex 的自動審核擋，沒有直接證據。經過與決定見「排程任務」的「Codex 這一側的限制」。
- 檢出乾淨時的正常那條路（五行、`git status` 沒有輸出、再讀 `state.json`）：命令與輸出都看到的有 2 次（新對話的第一則五行、整輪完成後的一次空跑）。

**Codex 這一側看到的平台行為**
- 排程建立時顯示的第一次預計時間是建立後約 1 小時（2 次）；實際到點只看到重建的那一個。那次按 Run now 沒有改下一次顯示的時間。
- 排程存下來的指示是 Codex 自己寫的，重建時會重新產生；留下全文的兩份彼此不同（見「Codex：每小時排程」）。
- 排程的 Edit 畫面有 Model 的下拉選單（見「Codex 這一側的限制」）；改了有沒有作用沒試。
- 命令紀錄有時展得開、看得到完整輸出，有時只剩「Ran command」點不開。要留證據就當下展開、把文字存下來。
- Codex 環境的檢出原本停在分支 `work` 的舊提交；第一次跑五行才換到最新的 `main`（所以五行不能省）。

**操作上和預期不同的地方**
- 刪舊排程時誤刪了新的（名稱相近），重建之後每小時響的分鐘變了。
- 整輪 `done` 之後沒有馬上暫停，Codex 的排程多空跑了 2 次。**單輪的驗收：確認 `done` 之後先把任務與排程暫停，再整理結果。** B1 不能照這一句做：每一批的最後一輪 `state.json` 都會短暫是 `done`，這時暫停會讓下一批的喚醒 Issue 叫不醒任務。B1 看進度檔判斷停點：全程結束看 `phase` 是 `finished`，換 Codex 對話看 `rank_wait`。
- Codex 的用量約 12 次，比估計的 4～6 次多：清理驗收補測 3 次、誤刪後重建與驗收 2 次、多空跑 2 次。

**沒驗到**
- `git reset --hard` 會不會被 Codex 的自動審核擋（只有自述）；Codex 自己上一輪留下的殘留會不會照規則清。
- 排程 Pause 再 Resume 之後，每小時響的時間會不會變、新排程能不能照常接回。（能不能接回：B1 驗到可以；響的分鐘會不會變仍然沒有核對。）
- 總管退掉多檔的 PR（真的 AI 交付的）。
- `main` 有 `state.json` 時重建任務或排程的順序（這次是在沒有 `state.json` 時建的）；抓 `main` 被拒那條路。
- 第 ② 段就列著的：6 小時自動恢復、短暫停發生在有喚醒 Issue 的階段之後的恢復、Codex 排程連續多個小時無人看管、每小時事件上限。（Codex 排程連續多個小時無人看管：B1 驗到了。）

**用量**：Claude 2 次小執行（`DE-A`、`DE-C` 各 1）；Codex 約 12 次（都在同一個新對話）；Actions 總管 9 次、看門狗 3 次。

## 第 ④ 段：B1 測試流程（單字版型試跑與比較）

規格：`D0067`（第 3 版，第 0 節十二條運作假設）；實作的開場提示是 `D0073`。
**總管多三個改動**（`de_steward.py`、`de_round.py`）：輪次檔檔頭的 `stages`（`"A"` 只跑 A 的輪次）、人工動作 `skip`、晚到的測試交付（那一輪已結束、PR 才來）不處理。**測試收尾後 `state.json` 留著；測試期間不要用 `redo`。** B1 測試進行中（進度檔在、還沒 `finished`），`continue` 不能由人帶 `--last-round`（結束碼 2；切批由指揮程式負責，D0075 B02），不帶的 `continue` 照常可用。

```
NOW=2026-11-27T10:00:00+08:00
# 0. 計畫檔檢查（格式、sha256；有給 --answers 才驗答案檔）
python3 -I scripts/de_b1_plan.py check b1/de_b1_plan.json --sample <樣本檔> [--answers <答案檔>]
# 1. 開始：切出第一批的輪次檔、呼叫總管 init 並 continue、寫進度檔
python3 -I scripts/de_b1_next.py start   --repo . --now $NOW --plan b1/de_b1_plan.json --sample b1/de_sample_100.json [--answers <答案檔>] \
    --actions actions.json --report b1.json
# 2. 往下走：每次總管的 de_finish.py 之後、每小時的時鐘之後叫一次
python3 -I scripts/de_b1_next.py advance --repo . --now $NOW --plan b1/de_b1_plan.json --sample b1/de_sample_100.json [--answers <答案檔>] \
    [--finalists V3,V6|none] [--resume] --actions actions.json --report b1.json
#    b1.json 的 did 是 true → 跑 python3 -I scripts/de_finish.py --repo . --now $NOW --actions actions.json
# 3. 私有端（算排名；在有答案檔、不公開的環境，需要這個 repo 的完整檢出）：隨時可以重算
python3 -I scripts/de_b1_report.py report --repo <檢出> --plan … --sample … --answers … --out-dir <私有資料夾> [--detail]
# 測試與實跑
python3 -I -m unittest discover -s tests -p "test_de_b1.py"     # 約 3 分鐘
# 下面兩支要答案檔：只在不公開的環境跑，先設 DE_ANSWERS=<私有資料夾>/答案檔.json；沒設時印出原因、結束碼 2
python3 -I tests/run_b1.py                                       # 約 1 分鐘
python3 -I tests/run_random_b1.py [次數]                         # 預設 100 次，約 8～10 分鐘
```

- **結束碼**：`start`、`advance`：0＝完成（含沒事；`--report` 的 `did` 是 false 就不寫 `actions.json`、不用提交）；2＝用法或環境錯誤，或資料對不上（什麼都不改，外面不提交、工作目錄丟棄、事件重跑）。收批、算分、收尾報告時資料被動過（sha256 不符、歷史讀不到、重跑檢查不是 PASS），或 `state.json` 的輪次跑出目前這一批，不是錯誤碼：測試停下來（`halted`），結束碼 0，進度檔照提交、發「測試停下來」，等人看過用 `--resume`。收尾報告在任何檔被動之前先算好（D0075 B01）。名單決定之後再帶 `--finalists` 會被忽略。`report`：0＝完成；1＝資料對不上（`DataBad`）；2＝用法或環境錯誤。
- **`--report`（JSON）**：`{did, event, steward, notice, notice_dropped, exit}`；`did` 是這次有沒有改東西，`steward` 是呼叫了總管的哪個動作，`notice` 是要開的通知，`notice_dropped` 是因為總管自己已有通知而沒發的那一則。
- **進度檔**：`metrics/de_b1_progress.json` 與給人看的 `de_b1_progress.md`。**公開**，只有白名單欄位：頂層 `plan_sha256`、`sample_sha256`、`phase`（`step1`、`rank_wait`、`step2`、`finished`）、`current`、`halted`、`halt_reason`、`void_streak`、`finalists`；每一批 `id`、`step`、`pass`、`variant`、`rounds`、`rerun_of`、`status`（`pending`、`running`、`done`、`zero`、`void`）、`collected`、`commit`、`stop`（`round`、`stage`、`reason`）、`snapshot`（只有流程統計）。**不含任何由答案算出來的數字**；名單是唯一例外。
- **報告**：`finished` 才寫 `metrics/de_b1_report.json`、`de_b1_report.md`（D0067 8-1 列的各項：名次表、各組與各段的錯誤率、中文品質〔每段，看正規化的 A〕、派工次數、估算用量兩個值與「實際用量」空欄、標記〔截斷、覆蓋不足、被跳過、補跑、分不出來〕、各階段 `MODEL`〔同一個階段跨批不同才標不一致〕、第 1 次交付的診斷；第二步另列 B 的問題數、C 的 apply／skip／extra、A 到 F 的修改率），不含逐字對錯與答案值。私有端的 `report` 核對計畫與樣本的 sha256 要等於進度檔鎖定的；中途重跑時，一批都還沒收的做法不排名次，沒收完不給建議。逐字對錯的明細（`de_b1_detail.md`）只在私有端用 `report --detail` 產生。
- **輸出怎麼處理**：收批時把這一批的 `word/<輪次>[ABCPF].json`、`word_log/<輪次>*`、`attempts/<輪次>*` 從 main 移走，`de_used_emoji.txt`、`de_doubts.jsonl`、`de_pending.jsonl` 清空；之後要讀用 `git show <commit>:路徑`，並對照 `de_files.csv` 登記的 sha256，再重跑一次 A（第二步看 F）的檢查，不是 PASS 就停下來。
- **通知**（只記一個編號，新的關舊的）：`[B1] 第一步完成`、`[B1] 第一步完成，等排名`、`[B1] 做法被跳過 <批>`、`[B1] 測試停下來`（`needs-human` 標籤）、`[B1] 全部完成`。指揮程式不呼叫 `gh`，通知寫進 `actions.json` 的 `open_issue`，由 `de_finish.py` 在推送成功之後開。
- **一次 advance 的順序**：檢查 `.steward_tx`（有殘留就結束碼 2）→ 沒有進度檔或已 `finished` 就沒事 → 核對 sha256、計畫、名單 → `halted` 的處理（`--resume`）→ 目前這一批（等待中不動；停止了就分類、呼叫 `skip`、發通知；最後一輪做完就收批）→ 決定下一步（連續 2 批作廢就停、下一批、補跑、第一步完成後排名或給名單、第二步結束）。**先呼叫總管、再改自己的檔**。
- **答案不在 runner 時**（D0067 4-6）：不給 `--answers`，第一步跑完停在 `rank_wait`；之後在私有端 `report` 算出名單，再用 `advance --finalists V3,V6`（或 `none`）接下去。**A6 決定走這一條**（答案檔不放 GitHub）：第一步跑完停在 `rank_wait`、開 `[B1] 第一步完成，等排名`；名次在私有端算好之後，repo 擁有者在手動表單選 `b1-advance`、`finalists` 填名單（例如 `V3,V6`，或 `none`）；全部結束後總報告也在私有端用答案檔重算一次。

### A5 要照做的事（D0067 第 12 節）

1. workflow 的串接照上面「b1.json 的 `did`」：每次總管的 `de_finish.py` 之後、每小時的時鐘之後叫 `advance`；`did` 是 true 就跑 `de_finish.py`；結束碼 0 或 1（已推送）可以再叫下一次；結束碼 2（沒推送）就停，工作目錄丟棄，等下一次觸發；一次觸發最多連叫 3 次。和總管同一個 concurrency 群組。
2. 手動表單加：開始測試（`start`）、`advance`（可帶 `--finalists`、`--resume`）。**不放 `skip`**。操作說明寫明測試期間不要用 `redo`、`continue` 不要填 `last_round`（程式會拒絕，結束碼 2；D0075 B02）。
3. 正式開跑：先讀測試留下的 `state.json` 的 `open_issue`，有就關掉那張通知；再在同一次提交裡刪掉 `state.json`、重新 `init`。
4. 答案檔**不放 GitHub**（A6 的決定，取代原本「放 environment secret、用 `--answers` 傳」的安排）：yml 不傳 `--answers`，第一步跑完停在 `rank_wait`；名次在私有端算，repo 擁有者用手動表單 `b1-advance` 填 `finalists`（見上面「答案不在 runner 時」）。
5. 樣本檔、計畫檔放在 `b1/`（A5 第 ① 段已放）；`b1/de_b1_plan.json` 的 `usage` 兩個數字 A6 第 ③ 段已定稿：`read_bytes_fixed` 28000、`out_bytes_per_word` 170。量法：用第 ② 段三輪、9 個字的真交付——A 每次派工固定要讀 `prompts/de_prompt_A_word.md`、`CLAUDE.md`、`state.json` 共 27,794 位元組；A 的輸出檔平均每個字 170 位元組。樣本小、都是簡單的字，只當粗估；這組從 A 階段量的數字在第二步也套到 B、C 的派工。`start` 會把計畫檔的 sha256 鎖進進度檔，開始之後不要再改。**答案檔不能放進任何 repo。**
6. A、B、C 的 prompt 都要寫：`parts`、`rest_minutes` 的做法；只讀指定的檔，不看別的 PR、分支、git 歷史、`metrics/` 底下測試的檔（運作假設 8）。
7. **A6**：Claude 能不能在 prompt 內等待——第 ②、③ 段用 3 個字的小輪驗過：Claude 的雲端環境沒設 `BASH_DEFAULT_TIMEOUT_MS=600000` 時曾經等不滿（也有等滿的）；設了之後第 ② 段的兩次小輪都等滿，第 ③ 段 `T9014` 的 A、C 兩段提交相隔 3 分 10 秒、3 分 14 秒（證據是提交的間隔與任務的回報）。Codex 預設就等得滿；`T9014` 的 B 兩段提交相隔 3 分 35 秒，`sleep` 的命令紀錄沒有留下。B1 保留環境變數與 V7、V8（不標跳過）；完整的 B1 批次 2026-12-11 驗過：14 個間隔裡 1 個沒等滿（見「B1 的實測結果」）。答案檔 secret 的五條驗收不做（第 4 點：答案檔不放 GitHub）。
8. **架構文件**（全部完成時更新）：見 D0067 第 12 節「架構文件」各項，含工作清單在 A3b 之前加「正式輪次的品質指標字」。

### B1 的實測結果（2026-12-11）

做法：照上面的流程，在這個 repo 用真的 AI 跑完整個 B1（`T0001`～`T0030`）。樣本是 100 個 A1～B1 的常用字。第一步 8 個做法只跑 A、各 2 遍（24 輪、16 批）；停在 `rank_wait`，名次在私有端用答案檔算；第二步入圍的 3 個做法跑 A→B→C、各 2 遍（6 輪）。A、C 是 Claude 的排程任務 `DE-A`、`DE-C`（都是 Opus 5.5・中；模型是任務清單工具的輸出，投入程度「中」是口述），B 是 Codex 的每小時排程。當天 repo 擁有者不能截圖：介面上的事（切開關、有沒有按 Run now、用量頁）是他打字回報的，下面標「口述」；沒有另外標的都是實測，「推論」另外標。時間都是台北時間。紀錄在 D0151～D0156。

**流程：全部照設計走完**
- 第一步 08:21:57～09:50:56（約 1 小時 29 分）；`rank_wait` 時在私有端算出名單，10:51:50 用 API 送 `b1-advance`、`finalists=V1,V5,V8`；第二步 10:52:18～16:18:08（約 5 小時 26 分）。結束時進度檔是 `finished`、22 批都是 `done`，`state.json` 是 `T0030`、`done`，開著 `[B1] 全部完成`。
- 42 次交付（A 30、B 6、C 6）全部第 1 次就通過：`metrics/de_prs.csv` 42 筆都是 `pass`。重作、逾時、暫停都是 0，`halted` 沒有發生；沒有非成功的 workflow 執行，沒有出現 `[總管失敗]`、`[喚醒失敗]`、`[B1] 測試停下來`。
- 喚醒 Issue 36 張（A 30、C 6）對 36 次交付，沒有重派。6 次 B 都通過；照口述沒有人按 Run now，所以算是 Codex 的排程自己到點交付。
- 人做的事只有：說可以送（`b1-start`、`b1-advance` 兩次手動表單由另一個 Claude 對話用 API 送，沒被擋）、切任務與排程的開關、回報用量。
- 外部時鐘：09:12～16:12 每小時 12 分各一筆，8 次都成功。

**名次與每輪字數**（分數與名次在私有端算；這裡只放摘要，逐格的對錯不公開）
- 第一步（只跑 A）：8 個做法的分數 84.8～88.8，都在 4 分門檻內，報告標「分不出來」。同組內完整與穩定同分，接著照規格比估算用量：V1、V5、V8 的估算用量較小（彼此只差輪次檔檔頭的幾十個位元組；V5 與 V8 相同，先後由後面的決勝條件決定），第三席另外要在分差門檻內。進第二步的三個都是 100 字一輪，50 字、25 字一輪沒有完整 A→B→C 的資料。
- 第二步（看定稿）：

  | 名次 | 做法 | 分數 | 兩遍的分數 | 標記 |
  |---|---|---|---|---|
  | 1 | V1（100 字一輪、不分段） | 87.7 | 90.0、85.4 | 分不出來（同組 V1、V5） |
  | 2 | V5（分 50＋50、不休息） | 84.1 | 85.9、82.3 | 分不出來（同組 V1、V5） |
  | 3 | V8（分 50＋50、段間休 3 分鐘） | 83.2 | 83.4、83.1 | — |

- 怎麼讀：做法之間的差距在雜訊裡（V1 自己兩遍就差 4.6 分）。耗時分數把等排程算進去：B 從派工到通過，第一批約 21 分鐘，其他五批 44～65 分鐘（含等排程、實作與收件，等了多久不能單獨量出來）。沒有數字顯示分段、段間休息或拆成多輪有幫助：這次的資料裡休息只讓耗時變長；拆成多輪（V3、V4）只有第一步的資料，估算用量是 1.5～2.5 倍。
- **決定（2026-12-11）：正式輪次用 V1——100 字一輪、不分段、不休息。** 理由是「沒有數字顯示比較複雜的做法比較好」，不是「V1 被證明最好」。
- 對答案的不一致（每批 199 格）：第二步 6 批的定稿合計 16 格（程式列為錯 1、多報 15）。在私有端逐格對過字典，沒有一格確認是德語寫錯：都是字典列了兩種寫法或兩種用法的字，答案每格只收了一個值。多報變多不等於品質變差，要先逐格查過再判讀。公開端只列加總；是哪些字、哪一格、什麼值留在私有端。
- B、C 的工作量（每 100 字）：B 提的問題高 4～6、中 16～26、低 7～15；C 套用 16～38、略過 5～11；A 到定稿的修改率 1.9%～4.2%。
- 已知限制：每個做法只跑 2 遍；樣本是常用字，正確性幾乎沒有鑑別度；中文意思寫得對不對沒有測；名次建立在「AI 只讀指定的檔」上，程式驗不了。

**`DE-A` 的模型**：B1 開跑前一天（2026-12-10）從 Sonnet 5.5・中改成 Opus 5.5・中。根據是模型比較，各 10 輪：每輪對答案的錯＋多報，Sonnet 5.5 平均 5.0、Opus 5.5 平均 1.9（D0151）。

**時間**（派工到通過，秒；100 個字）
- A：不分段 182～210（4 批）；分 50＋50、不休息 180～236（4 批）；分 50＋50、段間休 3 分鐘 366～398（3 批；另 1 批沒等滿，229）；分 25×4、不休息 238、328；分 25×4、段間休 3 分鐘 674、773。
- C：不休息 97～119（4 批）；段間休 3 分鐘 300、304。
- B（Codex 的排程）：1249～3924，約 21～65 分鐘，含等每小時的排程、實作與收件（等了多久不能單獨量出來；推論：大部分在等）。第二步平均一輪 A→B→C 約 54 分鐘。

**段間的等待（100 個字的批次第一次量到）**
- 量法：看每張 PR 裡各段提交的時間間隔，180 秒以上才算等滿。這個量法只看得出間隔夠不夠，看不出是先等完再做還是邊等邊做。回報檔自己寫的「等了 3 分鐘」不當證據。
- 結果：10 個階段、14 個間隔，A（Opus 5.5）、B（Codex）、C（Opus 5.5）都量了；13 個在 180 秒以上，1 個沒等滿（`T0028` 的 A，99 秒）。總管不驗段間的間隔（那張 PR 是 0 個 WARN）。正式輪次不分段，用不到這一項（推論）。

**Codex 的排程**
- 沒有照原本的安排在 `rank_wait` 換（2026-12-10 改）：開跑前一晚、`main` 還沒有 `state.json` 時就建好新對話與新排程，空跑驗過就 Pause；第一步只跑 A，排程整段暫停；`rank_wait` 時只 Resume，而且在送 `b1-advance` 之前。「`main` 有 `state.json` 時重建」那條路這次沒有走，仍然沒有實測。
- 排程到這次為止建過 3 次，Scheduled 頁顯示的第一次預計時間都是建立後約 1 小時。這次存下來的指示和 `AGENTS.md` 一致。
- Pause 之後再 Resume 接得回：暫停約 8 小時、約 2.5 小時之後各 Resume 一次（口述）；第二次之後連續 6 個小時、6 次都自己到點交付，沒有人看管（6 次交付是實測；沒有按 Run now 是口述）。Pause 幾分鐘後 Resume，顯示的下次時間沒有變（1 次）；暫停幾個小時之後響的分鐘有沒有變，沒有核對（暫停前顯示每小時 15 分；Resume 之後各次大約在每小時 10 分前後開始，後者是從提交時間推論的）。
- Resume 之後會不會馬上跑一次，兩次觀察不一致（一次有、一次沒有，後者只有口述）。要它馬上跑就自己按 Run now。Resume 時 `state.json` 在、但不是 B：回「無待辦」（1 次，口述）。
- 6 次 B 都在同一個對話裡累積，都是第 1 次就通過；有沒有沿用前幾輪的內容，程式驗不了。B 實際用哪個模型沒有證據（回報檔自報 `unknown`）。

**這次遇到的事**
- **交付被收下之後又推了一個提交**（`T0028` 的 A）：那個執行開了 PR、總管收下並刪了分支之後，又推一個提交更正回報檔裡的等待時間。這次推送把分支重新建出來，不會再開 PR，更正沒有進 `main`——`main` 上那份回報檔寫的等待時間是錯的。留下的分支由人刪；刪之前先比對分支的 head 和 `metrics/de_prs.csv` 記的那張 PR 通過時的 `head_sha`（不同就是之後又推過，多出來的內容沒有進 `main`），並確認沒有開著的 PR 或新的派工在用這條分支。對策：`CLAUDE.md` 第三節第 8 點（開了 PR 之後，這一次執行就結束）。它防的是「多出分支、以為更正了其實沒有」；回報檔寫錯時，錯的內容還是留在 `main`，要看那次執行的回覆才知道。`AGENTS.md` 沒有加這一條（2026-12-12 的決定）。
- **Claude 的回報檔 `MODEL` 寫 `unknown`**：A 的 30 次裡 1 次（`T0015`），任務的模型設定沒有變。模型以任務的設定為準，自報只當參考。Codex 的 B 照舊全部是 `unknown`。
- **看進度**：這次看到 Claude 雲端對話的背景命令在回覆結束後幾分鐘被停掉，不能靠等待命令盯幾個小時；改成排定時訊息叫醒同一個對話再查（8 次都在排定時間後 40 秒內到）。
- **估算用量**：`out_bytes_per_word` 170 偏低，估算用量只當相對比較。

**仍然沒驗到**
- 各種「恢復」的步驟（B1 全程順利，一種都沒用到）；6 小時自動恢復；短暫停發生在有喚醒 Issue 的階段之後的恢復；每小時事件上限；看門狗跑到存活上限。
- 總管關掉過期的重複 PR、退掉多檔的 PR（真的 AI 交付的）。
- `main` 有 `state.json` 時重建任務或排程；抓 `main` 被拒那條路；Codex 清殘留的幾條路。
- 排程暫停幾個小時再 Resume 之後響的分鐘會不會變；暫停超過半天、放超過七天再 Resume。
- 上百輪之後同一個 Codex 對話會不會出問題（這次只有 6 輪；之後正式輪次同一個對話做了 56 輪，見第 ⑤ 段）；50 字、25 字一輪走完整的 A→B→C。

**用量**：Claude 這一側 `DE-A` 30 次、`DE-C` 6 次；用量頁的每週額度 B1 前後 1% → 5%（口述；含看進度的那個對話，分不開）。Codex 那一側沒有抄。

**B1 之後定的**（2026-12-11～12。B2＝正式輪次的頭幾輪試跑，還沒開始；B2 的幾條是計畫，實測後更新）
- 每輪字數：100 字一輪、不分段、不休息。
- 模型：`DE-A`、`DE-C` 都維持 Opus 5.5・中。
- 輪與輪的間隔：`ROUND_GAP_MINUTES` 維持 0，不改程式。
- B 的 Codex 對話：B2 開跑前建新對話與新排程，B2 的 14 輪用同一個；之後每 10 輪一個停點換一次，B2 的數字沒變差就放寬到 20 輪。（實際：`W0001`～`W0056` 都用同一個對話，沒有換；見第 ⑤ 段。）
- B2 的規模：1 → 3 → 10 輪（`W0001`～`W0014`），每個階段停下來看；沒改規則的話，產出直接當正式結果。
- B2 比對時，錯與多報每批都逐格列出、對字典；會讓 B2 停下來的門檻只算確認寫錯的格子：程式報為多報、查證確實寫錯的格子算成確認寫錯，其他多報不算（B1 的 15 格多報查過都不是寫錯）。排名用的 `rate_rank` 定義不變。門檻的數字等第 1 輪看到分布再定；流程和其他檢查指標的停點另外判讀。超過門檻不預設動作：停下、列出來，再依原因選（改 prompt 那一條 → 調高 A 的思考程度 → 每輪字數改小）。逐格的清單、字典比對的結果與答案值只留在私有端。

### 這一版沒有的（第 ④ 段）

- B1 的流程 2026-12-11 在真的 GitHub 上、用真的 AI 交付跑完一次（見「B1 的實測結果」）：`start`、`advance`、`rank_wait`、`finished` 都走過；`halted`、`void`、補跑、做法被跳過、`--resume` 這幾條路沒有發生，仍然只有本機的測試（真的 git、假的 `gh`、合成的交付）。
- 沒測到：真正的中文品質。真的用量只有用量頁的口述數字，每個做法各用多少分不出來。AI 在 prompt 內等待：100 個字的批次 B1 量到了，14 個間隔裡 1 個沒等滿（見「B1 的實測結果」）。
- 估算用量只算位元組，分段和等待沒有單獨的用量項：估值只跟派工次數、輪次檔大小與字數有關。V5～V8 的回合數比不分段的多，但派工次數相同時，估值只因為輪次檔檔頭多了分段的欄位而略高於 V1（幾十個位元組）。實際用量要人從用量頁抄進報告的空欄。
- 計分規則不防刻意操縱；不驗 AI 有沒有去看舊的 PR、分支、歷史（運作假設 8、12）。
- 正確性可能沒有鑑別度（樣本是常用字，8 個做法都接近 100% 時，名次由完整與穩定、估算用量決定）。（B1 第一步正是這樣；第二步的名次還受等排程的時間影響。見「B1 的實測結果」。）
- 其餘限制見 D0067 第 13 節。

## 第 ⑤ 段：正式輪次的實測結果、之後的修正與成品（`final/`）

### 正式輪次的實測結果（`W0001`～`W0056`，2026-12-13～14）

- **規模**：56 輪、5,566 詞條（`W0056` 是 66 字），168 次交付（A、B、C 各 56 次）全部第 1 次就通過（`attempts` 都是 1）。暫停、佔位、`error_words`、`b_invalid`、`daily_limit` 都是 0；沒有 `[總管失敗]`、`[喚醒失敗]`、`[一輪超過 2 小時]`。`word/` 有 56 個定稿 `W####F.json`。
- **B2 照計畫走**（1 → 3 → 10 輪，`W0001`～`W0014`，每個階段停下來看），之後延長到 `W0028`、再到 `W0056`。「延長到隔好幾輪」（`continue` 帶 `last_round`）實跑 4 次（`W0001`→`W0004`、`W0004`→`W0014`、`W0014`→`W0028`、`W0028`→`W0056`）：輪與輪之間自己接，沒有人動手。
- **時間**：一輪 13～23 分鐘，每小時大約 3 輪；大部分在等 Codex 每 20 分鐘的排程。
- **每日派工上限 120 差 1 次就撞到**：2026-12-14 一天跑了 `W0017`～`W0056`，`daily_dispatch` 到 119。那一天只要有一次重作，最後一輪就會停到午夜之後（`daily_limit`，見「暫停、停止、人工動作」）。一天要跑 40 輪以上時，先算派工次數。
- **品質指標**（B2 的停下來條件）：`b_high` 最高 7（門檻 12）；形態修改率：性別 0、複數 4 格（單輪最高 2.5%）、三態 1 格（單欄最高 4.2%），都在門檻 3%（三態合計）以內；中文意思（`senses.zh`）的修改率每輪約 1%～17%。
- **B 的問題數**（高＋中＋低）由前段每輪 33～51 筆降到後段 15～21 筆，主要是「低」變少。字比較單純還是審得比較鬆，數字分不出來；生成之後另做了抽查（結果不放這個 repo），修正走下面的覆蓋檔。
- **Codex 的 B：新對話、新排程**（2026-12-13，第一次在 `main` 有 `state.json` 時新建）：新對話第一則訊息是「排程任務」一節的五行，加兩行回報格式：

  ```
  回覆的最後一行固定寫：DE-B <代碼> <round>/<stage>/<status> <main 前 7 碼>
  代碼：NOOP＝無待辦；PR<編號>＝已開 PR；ERR-FETCH、ERR-CHECKOUT、ERR-CLEAN＝前置命令失敗（後面三欄不用寫）；ERR-OTHER＝其他。
  ```

  同一個對話再送「建立排程：每 20 分鐘…」。編輯畫面的「20 分鐘」旁邊有黃色的「不支援」，**實際上照 20 分鐘跑**（建好後 4 次空跑都看到，之後各輪的 B 都由它到點接走）；沒有在編輯畫面按過「儲存」，Pause 再 Resume 之後是不是還是 20 分鐘沒試。當時狀態是 `stopped`，空跑 5 次都回 `DE-B NOOP …`，三欄和 API 查到的相符；`PR<編號>` 與 `ERR-*` 的回報沒有人看過畫面（B 有沒有交付從 repo 看）。
- **同一個 Codex 對話從 `W0001` 做到 `W0056`**（56 輪），沒有換，也沒有看到對話變長造成的問題。原本的計畫是每 10 輪換一次（第 ④ 段「B1 之後定的」）。
- 這一段新驗到的：雲端對話把這個 repo 以可寫入掛上，第一次被自動模式擋，使用者明說同意之後就成功；`continue` 一次延長 28 輪。仍然沒驗到的：各種「恢復」的步驟（全程順利，一種都沒用到）、6 小時自動恢復、總管關掉過期的重複 PR。

### 之後的修正與成品（`final/`）

**運作假設**
1. 管線在停點（`done`），沒有執行中或排隊的總管、沒有開著的交付 PR。
2. 各輪的定稿（`word/W####F.json`）與輪次檔是 AI 與總管的產出，**不改**。修正寫進覆蓋檔 `fix/de_overrides.json`，套用之後輸出到 `final/`。`final/` 也不手改。
3. `scripts/de_finalize.py` 是離線工具：總管、workflow、排程任務都不呼叫它；它不寫 `state.json`、`metrics/`、`word/`、`word_log/`。這個 repo 的 PR 只要不帶交付檔名，總管判 `ignored`（見「開 PR 與合併的時機」）。
4. 之後進 App 的來源是 `final/de_final.json`，加上例句成品 `final/de_examples.json`（見「App 的匯入檔」）。

**用法**

```
# 重產成品（改了覆蓋檔之後）
python3 -I scripts/de_finalize.py --repo . --overrides fix/de_overrides.json --out final --expect-rounds 56 --expect-words 5566
# 只比對、不寫檔：重產一次，和 final/ 現有的兩個檔逐位元比，不同就結束碼 1
python3 -I scripts/de_finalize.py --repo . --overrides fix/de_overrides.json --out final --expect-rounds 56 --expect-words 5566 --verify
python3 -I -m unittest tests.test_de_finalize
```

- 覆蓋檔的格式、每一筆怎麼核對（詞條、義項的 `zh`、現值）、套用前後怎麼跑 F 檢查，寫在 `scripts/de_finalize.py` 開頭的說明。對不上或套用後多出 ERROR 就失敗、什麼都不寫；新增的 WARN 列在報告、不擋。
- 每一筆都要有 `basis`（根據）與 `date`。
- **什麼時候要重產**：定稿、輪次檔、覆蓋檔、檢查程式與規則、三個資料檔（`de_paradigm.json`、`de_word_index.json`、`de_used_emoji.txt`）任何一個變了。管線再跑而讓 `de_used_emoji.txt` 之類的檔改變時，`test_de_finalize.py` 比對已提交成品的那一項會失敗，要重產。
- 用成品重跑形態類的檢查時，要用覆蓋後的鎖定值（`given`）；原始的輪次檔仍然用原檔。
- 改過覆蓋檔的 PR：附上新的成品與報告、`--verify` 通過、`test_de_finalize.py` 通過；合併照「開 PR 與合併的時機」。

**生成之後追加的規則**（2026-12-15 定；正式輪次已跑完，`prompts/` 沒有跟著改。之後若要用管線再生成，先把這幾條寫進 prompt，走 PR、送審）
1. 介系詞的 `case`：照 Duden 的主次排序（主要的格在前）。
2. `gov` 不標直接受詞（不寫單獨的「`+ Akk`」）；`als` 的用法寫進 `note`。已生成的資料不回頭改。
3. 形態相同、只有意思不同而拆開的義項：資料不改，進 App 時在顯示層合併成一張卡、意思分行列出。

## 第 ⑥ 段：例句管線（輪次前綴 E；試跑批 2026-12-18 做完，正式批照級別分三批）

規格：D0206＋D0208 第三節（衝突以 D0208 為準）＋D0211、D0213、D0215、D0218 的處理（第 3b 段另加 D0218 第二節第 1 題）。和單字管線共用同一個總管、同一份 `state.json`、同一套 PR 收件、時鐘、看門狗，照輪次的字母分流（W、T 是單字；E 是例句）。

| 檔 | 內容 | 狀態 |
|---|---|---|
| `scripts/de_check_example.py`、`scripts/de_check_rules_example.json` | 例句的 D 檢查（A／P／F）、輪次檔的核對 | 第 1 步（#466） |
| `scripts/de_example_src.py`、`scripts/de_example_chunk.py` | 來源版本、義項指紋、槽位清冊；切試跑三輪（`E9001`～`E9003`）、切正式批 | 第 2 步（#467）、正式批 |
| `scripts/de_example_report.py` | 例句的回報檔檢查（多一個 `BATCH`；沒有單字管線 A 的結構化區塊） | 第 3a 段 |
| `scripts/de_steward.py` 的 `switch-batch`、E 的 A 收件 | 換批、E 的 A | 第 3a 段 |
| `scripts/de_example_issue.py`；`de_steward.py` 的 E 的 B、C 收件 | B 檔驗證、P 與 P_check、C 的決定檔與 F；F 收下時記結果與統計（`metrics/de_example_rounds.csv`） | 第 3b 段 |
| `prompts/de_prompt_{A,B,C}_example.md`、`CLAUDE.md`、`AGENTS.md` 的分流 | 三份例句 prompt | 第 4 步（#470）、正式批小改 |
| `scripts/de_example_finalize.py`、`tests/test_de_example_finalize.py` | 把覆蓋檔套到各輪定稿、統一 `lemmas`，產生例句成品；離線工具，總管與排程任務都不呼叫 | 三批做完之後 |
| `fix/de_example_overrides.json` | 例句的覆蓋檔（339 筆），每筆附原句的 sha256、整句新值、根據與日期 | 同上 |
| `final/de_examples.json`、`final/de_examples_report.md` | 例句成品（25,060 句）與報告。**不手改**，一律重產 | 同上 |

**換批（`switch-batch`）**：手動表單選 `switch-batch`、`batch` 填批次名（例如 `trial1`）。條件：`state.json` 是 `done`（第一批只能從單字管線做完的 `W…`／`done` 換）、B1 不在進行中、三份例句的 prompt 都在 `main`、這一批要寫的檔都還不存在、**沒有開著的交付 PR**（`de_event` 先用 `de_gh.py delivery-prs` 查開著、目標是 `main`、改到交付檔的 PR，草稿也算；查不到也不換）。任何一項不成立就結束碼 2、什麼都不寫。總管用換批前檢出的 `main` 的 HEAD 當來源提交，跑 `de_example_chunk.py trial --source-commit`，再 `--verify` 重切比一次，把三個輪次檔與清冊（`word/manifest_<批次>.json`）寫進 `word/`；`state.json` 換成這一批的第一輪、`A`、`stopped`，並記 `batch`（批次名、輪次、清冊的 sha256、來源提交、Python 版本、切輪與規則版本、換批前的狀態、已結束的批次名、各輪結果、每次交付的紀錄）。之後用 `continue` 開跑（還沒派過工之前不能 `redo`）。批次的輪次照清冊的順序換，終點固定是最後一輪（`continue --last-round` 不能縮短或延長）。合併與換批前仍照「開 PR 與合併的時機」查有沒有執行中或排隊的總管。

**正式批**：順序由程式固定，`batch` 只能填下一批的名字——試跑批 → `formal-A1` → `formal-A2` → `formal-B1`，填別的會拒絕。和試跑批不同的地方：
- 切法：`de_example_chunk.py formal --prior <已收的 F 清單>`。一個級別一批，照成品的順序，每輪最多 100 字、平均分（不留小尾巴）；輪號三批連號（`E0001` 起，不用 `E9xxx`）。清單由總管從 `state.json` 與之前各批的存檔產生：逐批核對清冊的 sha256、輪次和清冊相同、每一輪都有結果（試跑的每一輪不是 `ok` 就是明確的 `failed`；三輪全失敗也能換，全部的字都重生）。
- 已經做完的級別：換批時用**現在的成品**重驗每一批（字、義項、級別、句數、指紋），也核對輪次檔與採用的來源。成品改過、或詞條換了級別，就不換批、列出哪些義項，由人決定遷移或重生；只有詞條位置（`seq`）移動不擋。
- 試跑的句子佔槽：換批時用現在的規則重跑試跑每一份 F 的 D 檢查（ERROR 要是 0），義項要和現在的成品逐欄相同；有一項不過就不換批。採用的槽列在清冊的 `adopted`，要生的列在 `slots`，合起來剛好是這個級別的全部義項（派工與收件時也重算）。改 `de_check_rules_example.json` 的版本會讓試跑的輪次檔不能重驗，要先想好怎麼遷移。
- 舊批的 F：清冊的 `prior` 固定每一份已收 F 的 sha256；派工與收件前都核對，`word/` 裡有不認得的 F 也停止（`inconsistent`）。
- 上一批的紀錄（各輪結果、每次交付）存成 `metrics/de_example_batch_<批次>.json`，之後 `state.json` 的 `batch` 換成新的一批。
- 到上限：照一般規則短暫停 6 小時、到期自動恢復多給一次，再失敗就停止等人；不會記 `failed` 跳過。短暫停的額度整輪共用（換階段不重置）。到期之前人工 `continue`，額度會歸零：再失敗是再一次短暫停，不是停止。
- B 一直沒有交（例如 Codex 的額度用完）：2 小時逾時重新派工一次，整輪滿 4 小時就短暫停（`round_4h`，先於第 3 次逾時），6 小時後自動恢復；恢復後又到上限就停止。暫停 Codex 的排程不會讓這個時鐘停下來。所以正式批 `done` 表示每一輪都是 `ok`。
- 做完會開「批次結束：等人決定」的通知。要不要往下由人決定（書中例句比對與獨立抽查都在不公開的環境做）。
- 批次進行中沒有「人工暫停」的動作：要停就在畫面上暫停 `DE-A`（或 Codex 的排程），處理完再打開、用 `continue`。時限照算（見上一條）。

**上游核對**：E 的輪次在派工前（`continue`、`redo`、換輪）與收件時（任何會扣次數的判斷之前，包括缺輸出檔、缺回報檔）都先核對：清冊的原始位元組和換批時固定的 sha256 相同；這一批應有與不應有的檔（前面的輪次有 F 若且唯若結果是 ok、目前這一輪只有目前階段之前的產物、後面的輪次什麼都沒有）；`de_check_example.py round`（輪次檔的 kind 與身分、成品、索引、清冊、來源提交、規則版本、已收的 F）。對不上 → 停止（`inconsistent`；工具或環境出錯是 `tool_error`），PR 留著、不算 A 的次數。

**E 的 A 收件**：回報檔身分（`AGENT`、`ROUND`、`STAGE`、`ATTEMPT`、`BATCH`；`AGENT` 完整比對、身分欄位不能重複，檔頭之後要有一行 `---`）→ `de_check_example.py check --stage A`（一律帶成品、索引、清冊、來源提交、預期輪次與批次、`--accepted-dir word/`）→ 回報檔內容。main 上的 A 就是交付的原檔（不正規化）；不收前段、沒有佔位：交不出的字、截斷、程式碼圍欄都是這一次 A 失敗。D 檢查的結果只收兩種：結束碼 0／gate `PASS`／沒有 ERROR，或結束碼 1／gate `FAIL`／有效的 ERROR（`counts.ERROR` 相符；報告的工具、輪次、階段、嘗試編號和這一次相同）；其他都停止、不算次數。每一次扣了次數的交付都記進 `batch.log`（句數、截斷與診斷、輸出與 `lemmas` 的位元組數、ERROR／WARN）。試跑批裡一輪 A 到上限（`a_file_error`、`a_report_error`）不短暫停：記進 `batch.results`（最後一次派工的編號、這一次用掉幾次、實際交付幾次、有沒有截斷過）、接下一輪；暫停中到上限照樣記、換輪，但等暫停到期才派。三輪都有終態才 `done`，並開一個「批次結束：等人決定」的通知（舊的喚醒與暫停通知一起關）。

**E 的 B 收件**：回報檔（同 A 的身分與分隔線規則；`AGENT` 是 `codex`）→ `de_example_issue.py b`（B 檔：頂層剛好 `round`、`a_sha256`、`checked`、`reviewed`、`gate`、`issues`；`a_sha256` 是 B 審的那一份 A 的 sha256；`reviewed` 是 A 的每一句一筆 `[字, k, j]`（k、j 是整數）、照 A 的順序——逐句覆蓋可驗；整陣列的 `fix` 和 A 相比要改兩句以上，否則 invalid；issue 的 `path` 只能是 `senses[k].examples[j]`（整句）或 `senses[k].examples`（整個陣列），以原 A 的座標解讀；`type` 是 D0208 的 10 類；`uncertain` 的 `fix` 是 null、其他不能是 null；`word`＋`path`＋`type` 不重複）→ `de_example_issue.py p`（P＝A＋有效、非 uncertain、和 A 不同的建議；同一句只套最嚴重、最先出現的一筆，同一個義項整陣列與單句互斥；P 的 D 檢查帶已收的 F；`P_CHECK_ID` 綁 A、B、A 回報檔、輪次檔、規則與正規化版本、已收的 F；A 回報檔的 `ATTEMPT` 要等於 `round_ctx.A.a_attempt`）。產物：`word/E####P.json`、`word_log/E####P_check.json`、`.md`（第一行是 `P_CHECK_ID`）。格式的細節在 `de_example_issue.py` 開頭。

**E 的 C 收件**：回報檔 → `de_example_issue.py c`（決定檔頂層剛好 `p_check_id`、`decisions`、`extra`、`doubt_views`、`warn_views`；B 的每一筆 issue 恰好一筆決定，只有 `applied`、`conflict` 的能 apply，同一句最多一筆、同一個義項不能同時 apply 整陣列與單句；`extra` 不能和 apply 的位置或彼此重疊——要改 B 的修句就 skip 那一筆、寫一筆完整的 `extra`；`doubt_views` 一定是空陣列；`warn_views` 照 F 的實際檢查驗：P_check 每一筆要回應的 WARN 恰好一筆，`fix` 要 F 已經沒有同一個問題（規則、字、path、訊息）、`accept` 要問題還在；F 有、P 沒有的要回應的 WARN 每組（規則＋字＋path）恰好一筆 `accept`（寫 `rule`、`word`、`path`）；`p_check_id` 不是這一份 → 第 2 類；main 上的 P、P_check 和重算的不同 → 停止 `p_mismatch`）→ `de_check_example.py check --stage F`（帶已收的 F；結果契約同 A）。F＝A＋apply 的 B 的修正＋`extra`。F 有 ERROR 是這一次 C 的錯，沒有救援。F 收下時：`word/E####F.json`、`word_log/E####F_check.md`（列出 C 新引入、P 沒有的 WARN）、`batch.results` 的 `ok`（F 的 sha256、句數、各階段交付次數）、`metrics/de_example_rounds.csv` 一列，和 `state.json` 同一次提交；之後換輪或結批。試跑批裡 B、C 到上限（`b_fail_limit`、`c_structure_limit`）也是記 `failed`、接下一輪。單字管線的 emoji 清單、疑義、待補、`de_rounds.csv` 都不動。

**E 的上游核對（D0221）**：每個階段收下時，總管把產物的 sha256 記在 `round_ctx.<階段>.files`；之後的派工（`continue`、時鐘恢復、逾時重派、第 2 類之後的重新喚醒、換輪）與收件（任何會扣次數的判斷之前）都逐檔核對（應有的檔要剛好是那幾個：A 三個、B 五個），C 的重新派工與收件再加 `de_example_issue.py pverify`（重算 P、P_check 的 JSON 與 Markdown，逐位元組比）；B 通過、同一次事件直接派 C 時，P 是剛產生、寫入時逐檔核對 sha256 的，不另跑。state 的批次輪次要和清冊逐輪相同；`ok` 的結果一定有 F 的 sha256。對不上 → 停止、PR 留著、不扣次數（`continue` 時上游仍不對也不會丟掉留著的 PR）。這一次（attempt）還沒派工的交付（暫停中換輪、暫停中失敗之後）→ 只關 PR。B、C 的錯誤 path 標出是哪一處，不同的錯不同簽章。`batch.results` 的 `deliveries` 在 ok 與 failed 都是 `{A,B,C}`。

**例句的 prompt 與分流（第 4 步）**：`prompts/de_prompt_A_example.md`（A：句數、長度、意思、目標字與 `form`、德文、中文、`lemmas`、自檢命令）、`de_prompt_B_example.md`（B：逐句審、10 類、座標照原 A、`a_sha256`、自檢 `b` 與 `p`）、`de_prompt_C_example.md`（C：apply／skip、`extra`、照 F 的實際檢查回應 WARN、自檢 `c` 與 F 的 D 檢查）。`CLAUDE.md`、`AGENTS.md` 照 `round` 的前綴分流：`E` 用這三份，`W`、`T` 照舊。三份的範例由 `tests/test_de_prompts_example.py` 從輪次檔一路跑到 F（同 `test_de_prompts.py` 的做法）。三份 prompt 在 `main` 上之後，`switch-batch` 才能換批。

**晚到的交付**：PR 的每個交付檔各自是「別的管線或別批」（字母不同，或 E 但不在這一批）或「已經過去的輪次或階段」，全部都是 → 只關 PR、不計數、不重新喚醒。夾了這一次的檔、還沒到的輪次或階段、白名單以外的路徑，照一般規則（第 2 類）。回報檔的 `BATCH` 是已知的舊批 → 只關；不認得的批次名（打錯字）→ 第 2 類。

**單字管線不受影響**：單字的檢查程式只讀 `word/` 裡的 `W####.json`、`T####.json`（`de_check_word.py` 的 `ROUND_FILE`），E 的輪次檔與清冊不會進單字的 given 索引與 `P_CHECK_ID`；`state.json` 沒有批次時不寫 `batch` 這個鍵（和以前逐位元相同）。測試：`tests/test_de_example_steward.py`（`WordRegression` 一項比對加入 E 檔前後的 given 索引）。正式批的切輪、換批順序、佔槽與舊批核對在 `tests/test_de_example_formal.py`。

### 例句的修正與成品（`final/de_examples.json`）

運作假設同第 ⑤ 段「之後的修正與成品」：管線在停點、定稿與輪次檔不改、成品不手改。例句另放一個檔，不寫進 `final/de_final.json`：每一批例句都以它當來源並記它的 sha256，改了它，清冊與輪次檔的核對會全部對不上。

```
# 重產成品（改了覆蓋檔之後）
python3 -I scripts/de_example_finalize.py --repo . --overrides fix/de_example_overrides.json --out final \
    --expect-rounds 58 --expect-senses 6265 --expect-sentences 25060 \
    --expect-changes 2ce18a13eb9e7e38bde7ec39fbd6ebbc5b0d35a73ad6b45fd18a3a4938ffa81c
# 只比對、不寫檔：同一行加 --verify
python3 -I -m unittest discover -s tests -p test_de_example_finalize.py
```

- 覆蓋檔的格式與整個流程寫在 `scripts/de_example_finalize.py` 開頭的說明。原句（整個例句物件）對不上、定稿的 sha256 和總管收件時記的不同、套用後有任何 ERROR、全庫有重複的句子，都失敗、什麼都不寫；新增的 WARN 列在報告、不擋。收件結果、清冊的 sha256、後面批次清冊的 `prior` 也要和定稿相符。
- **`--expect-changes`** 是核准的整批修改的摘要（每一筆的位置與新值）。覆蓋檔少了幾筆，句數、義項數都不會變，重產也會成功，所以正式重產一定要帶。有意改覆蓋檔時：先核對新的清單，再一起換上面這一行與 `test_de_example_finalize.py` 的 `CHANGES`。
- **統一 `lemmas`**：`nur`、`auch`、`sogar`、`denn` 拿掉，`noch`、`schon`、`erst`、`sehr`、`ganz`、`viel` 漏列的補上。只處理剛好是這個拼法的字（大小寫不分），`ganze`、`viele` 這類變化形不動；目標字佔的位置、`weder … noch` 的 `noch` 不補（`weder` 前面的 `noch` 照補；後面有兩個以上的 `noch` 時不補，列在報告要人看）。統一前後各定位一次，目標字或留下的字換了位置就失敗。
- **`lemmas` 的口徑**：帶負號的數值（`minus zehn Grad`）整個當數字，`minus` 不列；`andere`、`anderen` 等多數寫成 `ander`，和詞條 `andere` 拼法不同，以後要用 `lemmas` 對詞條時由程式對應，不逐句改。
- **什麼時候要重產**：定稿、輪次檔、清冊、覆蓋檔、單字成品、索引檔、報告列的程式與規則、收件紀錄裡用到的欄位，任何一個變了。`test_de_example_finalize.py` 會比對已提交的成品，忘了重產就失敗。之後若再切新的例句批，做完之前這支程式跑不過（清冊列的輪次還沒有定稿）。

### App 的匯入檔（`final/de_app_import.json`）

`scripts/de_app_export.py` 把單字成品與例句成品併成一個檔，給 App 後台用「欄位覆蓋」匯入。例句放在各義項的 `examples`，每句只帶 `de`、`zh`、`m`、`form`。不手改，一律重產：

```
# 只改了 de_app_export.py：先照上一節重產例句成品（它的報告記了這支程式的 sha256，例句內容不會變），再跑這一行
python3 -I scripts/de_app_export.py --repo . --out final --expect-words 5566 --expect-sentences 25060
# 只比對、不寫檔：同一行加 --verify
python3 -I -m unittest discover -s tests -p test_de_app_export.py
```

- 單字成品、索引檔、例句成品或這支程式任何一個變了就要重產；忘了重產，`test_de_app_export.py` 會失敗。
- 例句的檢查和 App 後台的匯入規則相同，另外每個意思至少要有一句。例句成品讀不到就失敗，不會產生沒有例句的檔。
- 匯入後用來核對的數字在 `final/de_app_import_report.md`。

## 這一版沒有的（A5）

- workflow 在真的 GitHub 上跑：A5 沒有；GitHub 這一側 A6 第 ① 段（2026-12-04）實測過，排程任務一側 A6 第 ② 段（2026-12-06～09）實測過（見第 ③ 段「A6 第 ① 段的實測結果」「A6 第 ② 段的實測結果」）。
- 真的 AI 交付（排程任務）在 GitHub 上跑：A5 沒有；A6 第 ② 段用三輪、各 3 個字的測試輪次跑過。A6 第 ① 段的交付是人開 PR 模擬的；A5 當時整輪的其他實跑是本機模擬（真的 git、假的 `gh`）。之後 A6 第 ③ 段與 B1 的實跑，見第 ③ 段「A6 第 ③ 段的實測結果」、第 ④ 段「B1 的實測結果」。
