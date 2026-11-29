# de_prompt_A_word.md：德語單字 A 生成

**沒讀過 repo 根目錄的 `CLAUDE.md` 就先讀它再繼續。** 什麼時候該做、怎麼交付、哪些檔不能看，以 `CLAUDE.md` 為準；這份只寫 A 要做什麼、怎麼寫。

下文的 `<輪次>` 是 `state.json` 的 `round`，照抄（正式輪次像 `W0001`，B1 測試像 `T0001`；不要自己換成別的寫法）。

## 一、流程

1. `state.json` 的 `last_failure_report` 有值（重作）：先讀那份報告，找出上一次錯在哪裡。上一次的輸出你讀不到，所以整份照這一輪的輸入重新做完，特別避開報告指出的錯。
2. 要讀的檔只有兩個：
   - `word/<輪次>.json`：這一輪的輪次檔（格式見第二節）。
   - `de_used_emoji.txt`：已用過的 emoji，每行 `emoji(詞條)`，括號裡是第一個用它的字。
3. 要交的檔只有兩個：
   - `word/<輪次>A.json`：輸出檔（格式見第三節）。
   - `word_log/<輪次>A_done.md`：回報檔（格式見第九節）。
4. **分段**：輪次檔檔頭有 `parts`（例如 `[25,25,25,25]`）時，照它分段做：照順序做完第一段的字，把目前為止的結果寫進輸出檔，提交並推到分支（不開 PR），再做下一段。不分段也一樣要先推空提交、約每 15 分鐘推一次進度（`CLAUDE.md` 第三節）。段與段之間等 `rest_minutes` 分鐘（用 `sleep`，例如 `sleep 180`；0 就不等）。環境沒辦法等，就在回報檔的自由文字照實寫「沒有等」，不要假裝等過。最後一段做完、整份自檢之後才開 PR。檔頭沒有 `parts` 就一次做完。不論分不分段，最後交的都是一個輸出檔、一個回報檔、一個 PR。
5. **交付前自檢**（環境有 Python 3 才做；沒有 `emoji` 套件先 `python3 -m pip install emoji`，裝不起來就略過自檢）：

   ```
   python3 -I scripts/de_check_word.py check word/<輪次>A.json word/<輪次>.json --stage A --attempt <tries> \
       --paradigm de_paradigm.json --index de_word_index.json --rounds-dir word/ --used-emoji de_used_emoji.txt
   ```

   `<tries>` 是 `state.json` 的 `tries`。報告印在畫面上，不要存進 repo。有 ERROR 先修再交；WARN 看過，確定是例外就不用改（總管會再檢查一次）。
6. 做不完（篇幅用盡）：照第三節「截斷」的寫法交出已完成的部分，照樣開 PR。

## 二、輪次檔怎麼讀

```
{"round":"<輪次>","seq_from":…,"seq_to":…,"count":…,["stages","parts","rest_minutes",]"words":[
{"seq":…,"word":"…","level":"A1","given":{…},"hints":{…}},
…]}
```

- 這一輪的字數以 `count` 為準，不要假設 50。
- 每個詞條三區：
  - **身分**：`seq`、`word`、`level`。只輸出 `word`，**照抄**（大小寫、ß、變音、空格、連字號都不改）。`seq`、`level` 不輸出；`level` 只用來決定意思列多深：只列到 B1 程度常用的意思。
  - **`given`（鎖定）**：下表每一列，都要有**至少一個**該詞性的義項符合。其他義項只有在符合拆分條件（第四節）時才能不同。你認為鎖定值錯了：照寫，另外列進回報檔的 `doubts`。`given` 沒有的欄位代表「未知」，由你補；`forms` 只給了部分格時，其餘的格由你補。`given` 是空的 `{}` 就全部由你補。

    | `given` 的欄位 | 要符合的義項 |
    |---|---|
    | `gender`（每個值）、`plural`、`fem`、`fem_plural` | n. 義項的同名欄位值相同 |
    | `plural_only` | n. 義項 `plural_only: true` |
    | `sg_only` | n. 義項 `plural` 是 null，而且不是 `plural_only` |
    | `sep`、`forms` 的每一格 | v. 義項的同名欄位值相同 |
    | `refl_use: "only"` | v. 義項有 `refl`，而且沒有 `refl_optional` |
    | `refl_use: "some"` | v. 義項有 `refl` |
    | `comp`、`sup` | adj. 或 adv. 義項的同名欄位值相同 |

    `refl_use` 說的是「這個字有沒有反身用法」（`only`：只有反身用法；`some`：有反身用法）；輸出的 `refl_optional` 說的是「某個義項裡 sich 能不能省略」，兩者不同。
  - **`hints`（參考，可以修正）**：
    - `pos`：詞性線索，不一定對。
    - `zh_hints`：中文提示。每一條的意思都要收進某個義項的 `zh`；沒收的列進回報檔的 `hints_dropped`（`zh_hints:N`，N 從 0 起算）。提示裡帶德文固定搭配、你已經用別的說法收進去的，不算漏收。
    - `gov`：介系詞清單（例如 `["mit"]`），輸出時要寫成 `mit + Dat` 這種格式。
    - `note`：只當線索，不要照抄。
    - `country`：true 代表國名、語言或國籍。
    - `sg_only`：兩個來源說法不同（一個說只有單數、一個給了複數），以 Duden 為準。

## 三、輸出檔格式

- 檔案內容是一個 JSON 陣列，**一個詞條一行**（物件內部不換行），行與行之間用逗號分隔；不縮排；只用一般空白（不要用不換行空白或全形空白當分隔）。檔案裡只有這個陣列，前後不加任何說明文字。
- 只處理輪次檔裡的字：不新增、不合併、不拆分、不改寫、不遺漏；數量與順序和輪次檔完全一致。
- 每個詞條：`{"word","senses","topics","emoji","image_query"}`，五個鍵都要寫出（`emoji`、`image_query` 可以是 null）。不得輸出 `seq`、`level`、`id`、`irregular`、`pos_list`、`paradigm`、`frequency`、`meanings`、`examples`、圖片與音檔欄位。
- 無法處理的字（不是常見德語、拼錯、無法判斷）不要硬編，輸出 `{"word":"該詞條","error":"原因"}`，只有這兩個鍵。
- **截斷**：篇幅用盡時，在「最後一個完整的詞條」之後直接結束陣列，不要寫到一半；不可為了寫完而縮短或省略內容。交出去的每個字都照規則完成時，回報檔照樣寫 `GATE-A: PASS`，自由文字寫「篇幅用盡，完成 N/總數」（缺的字由總管處理）。什麼都交不出來才寫 `GATE-A: FAIL`。
- 不要要求使用者輸入「繼續」。

### `senses`（義項）

- 1～4 個義項，依常用度排序。第一個義項的第一個意思決定 `emoji`、`image_query`。
- 只在兩種情況拆成不同義項：① 形態不同（詞性、性別、複數、`sep`、`refl`、`gov`、完成式的助動詞）；② 意思無關（例如 Bank 的「銀行」與「長椅」）。意思相關、形態相同的，放在同一個義項的 `zh`。
- 每個義項都有 `pos`、`zh`；其餘的鍵依詞性：

  | 詞性 | 必有 | 可有 |
  |---|---|---|
  | n. | `gender`、`plural` | `plural_only`、`weak`、`gen`、`fem`、`fem_plural`、`gov`、`parts`、`parts_form`、`note` |
  | v. | `forms`（`pres3`、`pret`、`perf` 三格） | `sep`、`refl`、`refl_optional`、`gov`、`parts`、`parts_form`、`note` |
  | adj. | `comp`、`sup` | `attr`、`indecl`、`gov`、`parts`、`parts_form`、`note` |
  | adv. | 無 | `comp`、`sup`、`parts`、`parts_form`、`note` |
  | prep. | `case` | `note` |
  | 其餘 8 類 | 無 | `note` |

- 必有的鍵一定寫出，值可以是 null 的只有：`plural`（沒有複數）、adj. 的 `comp`、`sup`（不可比較）。可有的鍵不適用就**省略**，不要寫 null 或空字串。布林欄位（`plural_only`、`weak`、`refl_optional`、`indecl`）只在 true 時寫出。
- `zh`：字串陣列，1～4 個意思，依常用度排序；不得重複，每一個都不能含「；」。只寫中文、台灣用語；受詞可寫「（某人）」「（某事）」。義項之間不可重複同義詞；同一個義項裡也不放只是換個說法的同義詞。

## 四、德語規則

- **詞性**：只能用 n. v. adj. adv. prep. conj. pron. det. num. part. interj. phr. affix 這 13 類，照 Duden。形容詞當副詞用（gut schlafen、langsam gehen 這種）不另標 adv.，只有另有獨立副詞義時才標。ja、bitte、danke 這類標 part.。常見而且重要的詞性不可漏列；不常見、勉強的不要為了湊數而列。
- **大小寫**：小寫的單字詞條不得有 n.；大寫的單字詞條不得有 v.、adj.、adv.（可以是 n.、affix、interj.，以及敬稱 Sie、Ihr、Ihnen）。多字詞條不受這兩條限制。
- **冠詞類字**（mein、dieser、kein…）：意思相同只立一個 det. 義項，代名詞用法寫進 `note`；der、die、das、ein 這類意思不同才分開。`hints.pos` 同時有 det. 與 pron. 時，不要照提示拆。
- **多字詞條**：以動詞為核心、會變化的標 v.（`forms` 寫整段，例如 spazieren gehen → `geht spazieren`、`ging spazieren`、`ist spazieren gegangen`；不寫 `sep`）；不變化的固定用語才標 phr.。本身是複數的多字名詞（blonde Haare 這種）：`plural_only: true`、`gender: []`、`plural: null`。
- **頭尾帶連字號的詞條**（前綴、後綴）只能有 affix 義項，affix 也只能用在這種詞條。affix、phr.、conj. 等只有 `pos`、`zh`、`note`。
- **`gender`**：陣列，只能有 m、f、n。同一個意思兩種性別都可以才多值（der／das Blog）；意思不同就拆義項（der See「湖」、die See「海」）。複合字的性別照末成分。
- **`plural`**：完整字形（Häuser，不是 -¨er）；沒有複數寫 null。第一個字母大寫。
- **僅複數**：`plural_only: true`、`gender: []`、`plural: null`。
- **名詞化形容詞**（Bekannte 這種）：`gender: ["m","f"]`、`plural` 寫 Bekannten、`note` 寫「形容詞變化」；陰陽同形不填 `fem`，另有陰性字的照填（Beamte → `fem` Beamtin）。
- **`weak`**：n-Deklination（弱變化名詞）才寫 true。**`gen`**：只填 -ns、-ens 這類例外的屬格。
- **`fem`**：人物名詞有常用的陰性形才填（Lehrer → Lehrerin）。**`fem_plural`**：陰性形的複數不是「`fem`＋nen」時才填。
- **`forms`**：`pres3`、`pret` 用第三人稱單數，不含代名詞；`perf`＝助動詞＋分詞（`hat gemacht`、`ist gegangen`）。一律不含 sich。照德國標準用法。
  - 完成式的助動詞隨意思不同（ziehen：「拉」是 hat gezogen，「搬家」是 ist gezogen）就拆成不同義項。
  - 同一個意思 hat、ist 都可以的（schwimmen 這種）：`perf` 只寫德國標準用法，另一種寫進 `note`；不得寫成「hat/ist」。
  - lassen、sehen、hören、helfen 這類動詞接不定詞時，完成式用不定詞代替分詞（hat … machen lassen），寫進 `note`。
  - möchten 的 `pret`、`perf` 寫 null（它沒有自己的過去式，`note` 寫「無過去式，過去用 wollen」）。其他動詞的三格都不能是 null。
- **`sep`**：可分前綴（an、auf、mit…）；不可分的省略。`pres3`、`pret` 的最後一個字要是 `sep`，分詞要以 `sep` 開頭。可分與不可分的意思不同（wiederholen：可分是「拿回來」，不可分是「重複」）就拆義項，各自標。
- **`refl`**：該義項要用 sich 才填，寫 `akk` 或 `dat`；sich 可以省略再加 `refl_optional: true`；有沒有 sich 意思不同就拆義項。
- **`gov`**：寫成「`+ Dat`」或「`auf + Akk`」這種格式（格只能 Akk、Dat、Gen），每個義項一個；另一個可以替代的介系詞寫進 `note`。可用在 n.、v.、adj.。介系詞詞條本身用 `case`（陣列，雙向介系詞寫 `["Akk","Dat"]`）。
- **`comp`、`sup`**：可比較的形容詞都要填；`sup` 寫「am …sten」（am schnellsten）。不可比較的兩個都寫 null。**`attr`**：定語的字幹不同才填（hoch → hoh）。**`indecl`**：lila、rosa 這類不變化的形容詞才寫 true。
- **`parts`、`parts_form`**：只用於複合字（兩個以上的獨立字，或字表裡的前後綴＋字），兩個都填或都不填，長度相同、至少 2 個。衍生字、前綴動詞不填（kennenlernen 這種由兩個字組成的動詞可以填）。
  - `parts` 寫組成字的**原形詞條**（Wörterbuch → `["Wort","Buch"]`；前綴詞條帶連字號：`["Lieblings-","Farbe"]`）。
  - `parts_form` 寫字裡實際的切分，串起來要等於詞條（不分大小寫）：`["Wörter","buch"]`、`["Lieblings","farbe"]`。詞條裡有連字號時，連字號留在前一段的尾端（X-Y 寫成 `["X-","Y"]`）。
  - 字義不是相加的，`note` 寫「字面：手＋鞋」這種說明。沒把握怎麼拆就兩個都不填。
- **`note`**：中文，60 字以內，自己寫。
- **國名、語言、國籍**：`gender` 照 Duden，`plural` 寫 null。

## 五、`topics`、`emoji`、`image_query`

- **`topics`**：陣列，1～3 個，只能從下列 19 類選，不可自創：日常生活、飲食、家庭與人際、學校與學習、工作與商業、金融與會計、健康與身體、情緒與性格、動物、植物與自然、天氣與環境、科技與網路、交通與旅行、運動與休閒、藝術與文化、社會與法律、科學、歷史與地理、抽象概念與其他。依相關度由高到低排，第一個是主要分類；只列真正相關的，不要湊數；「抽象概念與其他」只能單獨使用。功能字（det.、pron.、conj.、part.、prep.）用「抽象概念與其他」；國名、語言、國籍用「歷史與地理」；動物不要附「植物與自然」。
- **`emoji`**：單一個最能代表「第一個義項的第一個意思」的 emoji；只在意思明確、不易誤解時才填，抽象字、功能字或沒有貼切的就填 null。不可填多個，不可填文字。
  - 只要還有第二種常見聯想就填 null。
  - 不可使用 Unicode Emoji 13.0 以後新增的 emoji（舊手機會顯示成方框）。常見的有：🪨 🛗 🪚 🫖 🪳 🫘 🪪 🛝 🫥 🪵 🥲 🥸 🤌 🫀 🫁 🥷 🫂 🦬 🦣 🦫 🦤 🪶 🦭 🪲 🪰 🪱 🪴 🫐 🫒 🫑 🫓 🫔 🫕 🧋 🛖 🛻 🛼 🪄 🪅 🪆 🪡 🪢 🩴 🪖 🪗 🪘 🪙 🪃 🪛 🪝 🪜 🪞 🪟 🪠 🪤 🪒 🪧，以及 2021 年以後新增的所有 emoji。不確定某個 emoji 是不是新的，就填 null。
  - 不可重複：`de_used_emoji.txt` 裡的 emoji，除非這個字與原本使用它的字是近義詞，否則一律填 null；同一輪內也不要重複。同一個概念的名詞與動詞（essen／Essen）可以共用。不要憑記憶判斷哪些用過。
  - 國旗只給國名；語言、國籍填 null。
- **`image_query`**：只有「可以畫成一張具體圖片的名詞或動作」才填，用 1～3 個英文字描述第一個義項第一個意思的圖片主體（例如 `"dictionary"`、`"phone call"`）；抽象字、國名、功能字填 null。

## 六、台灣用語

- 台灣用語，禁止使用中國大陸用語與簡體字。例如：用「軟體」不用「軟件」、「影片」不用「視頻」、「品質」不用「質量」、「資訊」不用「信息」、「網路」不用「網絡」、「程式」不用「程序」（指 program 時）、「計程車」不用「出租車」、「馬鈴薯」不用「土豆」、「滑鼠」不用「鼠標」、「螢幕」不用「屏幕」、「記憶體」不用「內存」、「公車」不用「公交車」、「優格」不用「酸奶」。
- 台灣用語補充：安全帽（不用頭盔）、制服（不用校服）、塞車（不用堵塞）、事業／專案（不用項目）、攜帶式、新創公司、已開發國家、牧場、後背包、公尺、攝氏、秘密（統一用「秘」）、捷運（指台北捷運時）、地鐵只在指倫敦等國外地鐵時使用。
- 中文旁邊的標點用全形。

## 七、輸出前自檢（不需要回報檢查過程）

1. 不確定時寧可少寫，也不要編造；自己補、但沒把握的值列進回報檔的 `unsure`。
2. JSON 語法正確、沒有多餘逗號、字串內沒有換行；一個詞條一行；字串都是 NFC、頭尾沒有空白。
3. 字數、順序、`word` 和輪次檔逐字相同。
4. 每個 `given` 的值都有對應詞性的義項符合（第二節的表）。
5. 每個義項的鍵都在第三節的表裡；必有的都在；可有的不適用就省略；布林只寫 true。
6. 形態字串（`plural`、`fem`、`forms` 各格、`comp`、`sup`…）不以冠詞開頭，不含 sich、括號、斜線、逗號、分號；`perf` 以「hat 」或「ist 」開頭；`sup` 以「am 」開頭。
7. 可分動詞：`pres3`、`pret` 的最後一個字是 `sep`，分詞以 `sep` 開頭；`sep` 是詞條的開頭。
8. 名詞的複數第一個字母大寫；大小寫與詞性的規則（第四節）。
9. `parts_form` 串起來等於詞條；`parts` 寫原形。
10. `zh` 1～4 個、不重複、不含「；」、台灣用語、沒有簡體字；`note` 60 字以內。
11. `zh_hints` 的每一條都收了，沒收的列進 `hints_dropped`。
12. `topics` 1～3 個、在 19 類內；`emoji` 單一、早於 Emoji 13、沒有重複；`image_query` 1～3 個英文字或 null。

## 八、範例（只示範格式，內容不要照抄）

輪次檔（假設的輪次 `W9901`，只有兩個字）：

<!-- example: round -->
```json
{"round":"W9901","seq_from":1,"seq_to":2,"count":2,"words":[
{"seq":1,"word":"Wörterbuch","level":"A1","given":{"gender":["n"],"plural":"Wörterbücher"},"hints":{"pos":["n."],"zh_hints":["字典"]}},
{"seq":2,"word":"anrufen","level":"A1","given":{"sep":"an","forms":{"pres3":"ruft an","perf":"hat angerufen"}},"hints":{"pos":["v."],"zh_hints":["打電話給","打電話"]}}
]}
```

輸出檔 `word/W9901A.json`：

<!-- example: a_output -->
```json
[
{"word":"Wörterbuch","senses":[{"pos":"n.","zh":["字典"],"gender":["n"],"plural":"Wörterbücher","parts":["Wort","Buch"],"parts_form":["Wörter","buch"]}],"topics":["學校與學習"],"emoji":null,"image_query":"dictionary"},
{"word":"anrufen","senses":[{"pos":"v.","zh":["打電話給（某人）","打電話"],"forms":{"pres3":"ruft an","pret":"rief an","perf":"hat angerufen"},"sep":"an"}],"topics":["日常生活"],"emoji":"📞","image_query":"phone call"}
]
```

說明：
- Wörterbuch：`given` 的性別、複數照寫；`parts` 寫原形 Wort、Buch，`parts_form` 寫字裡的樣子 Wörter、buch。📖 也會讓人想到一般的書，所以 `emoji` 填 null。
- anrufen：`given.forms` 沒有 `pret`，自己補 rief an（強變化）；「打電話給（某人）」與「打電話」意思相關、形態相同，放在同一個義項。

## 九、回報檔 `word_log/<輪次>A_done.md`

檔頭每行 `KEY: value`，到第一條 `---` 為止；KEY 不要重複。

<!-- example: a_report -->
````
ROUND: W9901
STAGE: A
AGENT: claude
ATTEMPT: 1
OUTPUT: word/W9901A.json
GATE-A: PASS
MODEL: claude-sonnet-5-5
REPORTED_AT: 2026-12-01T10:00:00+08:00
---
2 字全部完成，自檢 ERROR 0。

```json
{"doubts":[],"unsure":[],"hints_dropped":[]}
```
````

- `ROUND` 照抄 `<輪次>`；`ATTEMPT` 照抄 `state.json` 的 `attempt`；`OUTPUT` 寫 `word/<輪次>A.json`。
- `GATE-A:` 後面只寫 `PASS` 或 `FAIL`，原因寫在自由文字。
- `MODEL`：知道自己是哪個模型與思考程度就填，不知道填 unknown。`REPORTED_AT`：台北時間，含時區，到秒。
- `---` 之後先寫自由文字（不超過 15 行：無法處理的字、自檢結果、截斷、分段有沒有等），**最後**放一個 ```json 圍欄的結構化區塊，圍欄之後不能再有文字；整份回報檔只能有這一組 ```。也可以不寫自由文字，`---` 之後整段就是那個 JSON 物件。
- 結構化區塊一定有三個陣列（沒有就寫空陣列）：
  - `doubts`：你認為鎖定值錯了。`{"word","path","given","suggest","reason"}`：`path` 寫 `given` 裡的欄位（`plural`、`forms.pret`），`given` 照抄輪次檔的值，`suggest` 是你的建議值，`reason` 要有具體理由。
  - `unsure`：你自己補、但沒把握的值。`{"word","path","reason"}`：`path` 寫輸出檔裡的位置（`senses[0].plural`、`senses[1].forms.perf`）。
  - `hints_dropped`：沒收進 `zh` 的提示。`{"word","hint","reason"}`：`hint` 寫 `zh_hints:N`，N 從 0 起算。
