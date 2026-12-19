# de_prompt_A_example.md：德語例句 A 生成

**沒讀過 repo 根目錄的 `CLAUDE.md` 就先讀它再繼續。** 什麼時候該做、怎麼交付、哪些檔不能看，以 `CLAUDE.md` 為準；這份只寫例句的 A 要做什麼、怎麼寫。輪次前綴是 `E` 才用這一份（單字的 `W`、`T` 用 `de_prompt_A_word.md`）。

下文的 `<輪次>` 是 `state.json` 的 `round`（像 `E9001`），照抄。`<批次>` 是 `state.json` 的 `batch.batch_id`，`<清冊>` 是 `batch.manifest`，`<來源提交>` 是 `batch.source_commit`。

## 一、流程

1. `state.json` 的 `last_failure_report` 有值（重作）：先讀那份報告，找出上一次錯在哪裡。上一次的輸出你讀不到，所以整份照這一輪的輸入重新做完，特別避開報告指出的錯。
2. 要讀的檔只有一個：`word/<輪次>.json`（這一輪的輪次檔，格式見第二節）。成品、清冊、別輪的 F 由自檢程式讀，你不用讀。
3. 要交的檔只有兩個：
   - `word/<輪次>A.json`：輸出檔（格式見第三節）。
   - `word_log/<輪次>A_done.md`：回報檔（格式見第八節）。
4. 例句的輪次不分段（輪次檔沒有 `parts`），整輪一次驗收；一樣要先推空提交、約每 15 分鐘把目前的進度提交並推到分支（`CLAUDE.md` 第三節）。同一次執行裡可以照輪次檔的順序、每寫完幾個字就寫進輸出檔一次（每次都是合法的 JSON 陣列）再推進度；最後整輪自檢、只開一張 PR。**預留自檢與開 PR 的時間**：硬被截斷的話，連 FAIL 的回報與 PR 都交不出來。
5. **交付前自檢**：直接用 `python3 -I` 跑下面兩條（不需要另裝套件）；報告寫在 repo 外面的暫存資料夾，依 `$d` 裡的完整報告修（畫面上的報告太長會被截短）：

   ```
   d="$(mktemp -d)"
   python3 -I scripts/de_check_example.py check word/<輪次>A.json word/<輪次>.json --stage A --attempt <tries> \
       --accepted-dir word/ --final final/de_final.json --index de_word_index.json \
       --manifest <清冊> --source-commit <來源提交> --expect-round=<輪次> --expect-batch=<批次> \
       --json "$d/a_check.json" --out "$d/a_check.md"
   python3 -I scripts/de_example_report.py report word_log/<輪次>A_done.md word/<輪次>.json --stage A \
       --attempt <attempt> --batch=<批次> --json "$d/a_report.json"
   ```

   `<tries>`、`<attempt>` 是 `state.json` 的 `tries`、`attempt`（兩個不一樣，照填）。**PASS 的條件：兩條都結束碼 0、ERROR 0**（例句管線沒有佔位、不收前段：有一個 ERROR 這一次 A 就失敗）。WARN 看過：標「要回應」的會交給 B、C 處理，能順手改好就改。命令真的跑不起來（不是有 ERROR），回報檔寫明哪一條、結束碼、缺什麼、哪些沒驗到。
6. 做不完：照第三節「PASS 與 FAIL」的寫法交，照樣開 PR。

## 二、輪次檔怎麼讀

```
{"round":"<輪次>","kind":"example","batch_id":"<批次>","count":字數,
 "lengths":{"A1":{"短":[3,6],"中":[7,9],"長":[10,12]},"A2":{…},"B1":{…}},…,"words":[
 {"seq":…,"word":"aufstehen","level":"A1","senses":[
   {"i":0,"n":4,"fp":"…","pos":"v.","zh":["起床","站起來"],"forms":{"pres3":"steht auf","pret":"stand auf","perf":"ist aufgestanden"},"sep":"auf"}]},
 …]}
```

- 這一輪的字數以 `count` 為準。`word` 照抄（大小寫、ß、變音、空格、連字號都不改）。
- 每個義項（`senses[k]`）：
  - `i`：義項的編號，照抄；`n`：這個義項要寫幾句（＝max（4，意思數））。
  - `pos`、`zh`（意思，1 起算第幾個就是 `m`）與形態欄位（`gender`、`plural`、`plural_only`、`fem`、`forms`、`sep`、`refl`、`refl_optional`、`gov`、`case`、`comp`、`sup`、`note`…）：句子要用**這個義項**，形態要和這些欄位一致。
  - `fp`：指紋，給程式核對用，不用管、不要輸出。
- `lengths`：句子的字數區間，**照這個字的 `level`** 取（A1 的字用 `lengths.A1`）。

## 三、輸出檔格式

- 檔案內容只有一個 JSON 陣列，**一個字一行**（物件內部不換行），行與行之間用逗號分隔；不縮排；只用一般空白。前後不加任何說明文字，不加 ``` 圍欄。
- 只處理輪次檔裡的字：數量與順序和輪次檔完全一致，不新增、不合併、不遺漏。
- 每個字：`{"word":…,"senses":[{"i":0,"examples":[…]},…]}`，只有這兩個鍵；`senses` 的個數、順序和輪次檔一樣，`i` 照抄。不要重抄義項的其他欄位。
- 每個義項的 `examples` 剛好 `n` 句，每句是 `{"de","zh","m","form","len","lemmas"}`（六個鍵都要有）：
  - `de`：德文句子。`zh`：中文翻譯。
  - `m`：這句用的是第幾個意思（1 起算，指 `zh` 的第幾個）。
  - `form`：目標字在句中的寫法，字串陣列（第四節第 3 點）。
  - `len`：`"短"`、`"中"`、`"長"` 之一。
  - `lemmas`：句中其他實詞的原形與寫法（第四節第 6 點）。
- **PASS 與 FAIL**：
  - `GATE-A: PASS` 只能在：輸出檔有輪次檔的**全部**字、每個義項剛好 `n` 句，而且第一節第 5 點的自檢 ERROR 0。
  - 做不完（篇幅不夠、某個字寫不出來）：不要縮短、不要硬編、不要用 `{"word","error"}` 佔位。輸出檔留下已經寫完的完整詞條（合法的 JSON 陣列，只給診斷用，**不會被收下**），回報檔寫 `GATE-A: FAIL`，自由文字寫原因與完成了幾個字幾句。
  - 總管怎麼處理 FAIL：這一次 A 算失敗、整份重派（不續寫前段）。同一輪第 3 次還失敗：正式批（`batch.mode` 是 `formal`）先暫停，再失敗就停下等人；試跑批（`trial`）這一輪記「失敗」，自動接下一輪。
- 不要要求使用者輸入「繼續」。

## 四、句子的規則

### 4-1 句數、長度與意思

1. 每個義項 `n` 句：**短 1 句、長 1 句，其餘都是中**（`n` 是 4 就是短 1、中 2、長 1）。
2. 字數照這個字級別的 `lengths`：`len` 標什麼，字數就要落在那一格。字數算法：照空白切開，只算含字母或數字的塊（獨立的 `€`、`–`、標點不算）；字內的連字號、`3,50`、`12:30` 各算一個字；分開寫的可分前綴也算一個字（`Ab 12:30 kostet die E-Mail 3,50 € – okay?` 是 7 個字）。字數不在 `len` 那一格（含長句上限＋1）是要回應的 WARN；少於 3 個字或達到長句上限＋2 是 ERROR。長句靠近下限就好，不要湊字。
3. 每個意思至少一句；`m` 要指到這句真的用到的意思，中文要讓人認得出是 `zh` 第 `m` 個意思；可以配合主語和情境自然換詞，不必逐字照抄釋義。
4. 同一個義項的句子情境不同、句型不同（陳述、疑問、命令、否定都可以），不能只換一兩個字；前三個字不要相同。

### 4-2 目標字

1. 句子要用**這個義項**：詞性、性別、完成式的助動詞、反身、介系詞都要對（fahren「去」的完成式是 ist gefahren；die See 是海，不是湖）。句中用到的複數、三態，要和這個義項的欄位一致。
2. 目標字在句中**用一次**。同形的別的字可以出現（可分前綴 `auf` 與介系詞 `auf` 可以同句），但不要讓讀者分不清哪一個是目標字。
3. `form`：逐字照抄目標字在句中的寫法（大小寫照句子），照出現順序：
   - 一般字：一段，一個字（`["Zeit"]`）。形容詞、副詞的 am … 最高級兩個字合成**一段**，保留中間的空格與句中的大小寫（`["am schnellsten"]`、句首 `["Am schnellsten"]`；寫成 `["am","schnellsten"]` 兩段會被擋）。
   - 可分動詞：合寫是一段（`["aufgestanden"]`），分開是兩段（`["steht","auf"]`）；前綴要寫進去。反身動詞的代名詞（sich、mich…）不算進動詞的 `form`；但詞條本身就是代名詞（`sich`）時，`form` 就是它（`Anna freut sich.` → `["sich"]`）。
   - 多字詞條（`Geld verdienen`）：每個必要的字都要在句中，照**句中**的順序各一段（`Er verdient viel Geld.` → `["verdient","Geld"]`；`Er hat viel Geld verdient.` → `["Geld","verdient"]`；冠詞、ein 類不必寫進去）。動詞照句子變化；多字的可分動詞，分開的前綴也要寫，段數可以超過兩段（`Ich trockne das Geschirr ab.` → `["trockne","Geschirr","ab"]`）。詞條裡的 `…` 不輸出；`um … zu` 這類要選 `zu` 單獨成字的句型（`um zu helfen` 可以，`um aufzuräumen` 的 zu 黏在字裡，對不到）。
   - 前綴詞條（`Lieblings-`、`Haupt-`）出現在複合字開頭、後綴詞條（`-mal`）出現在字尾：`form` 寫不含連字號的部分（`["Lieblings"]`、`["mal"]`）。詞綴所在的那個字單獨成字、或去掉詞綴剩不到 3 個字母時會有 WARN（`E9s`），交 B 判斷。
4. 目標字要單獨成詞，不能只出現在複合字或連字號字裡（`Haus` 不能只靠 `Krankenhaus`；`E-Mail` 裡不算有 `Mail`）。affix 詞條例外：它本來就在複合字裡。
5. 名詞目標字大寫；動詞目標字不在句首就小寫。

### 4-3 德文

1. 德國標準德語、新正字法；文法完整：冠詞與字尾、格、動詞位置（一般陳述句動詞第二位、子句動詞在句尾）。是非問句與命令句動詞在第一位，W 問句動詞在第二位。可分動詞**本身是限定動詞**時，主句裡前綴在句尾（`Ich stehe früh auf.`）；接在情態動詞後面、在子句、帶 zu 的不定詞、完成式都合寫（`Ich muss früh aufstehen.`、`aufgestanden`）。
2. 名詞大寫（多字動詞片語裡的名詞也大寫：`Geld verdienen`）；變音與 ß 照正字法（`muss` 的 ss 是對的），不可改寫成 ae、oe、ue、ss。`Sie`、`sie`、`ihr`、`Ihr` 依義項、格、動詞變化和上下文分清楚（`Sie ist müde.` 是「她」；`Ich helfe ihr.` 是與格的「她」；`Ist das Ihr Pass?` 是敬稱「您的」）。
3. 自然、道地，像 Goethe／telc 考試的日常場景：家庭、學校、工作、購物、旅行、醫生、公告、電子郵件、電話。不寫暴力、色情、政治爭議、品牌廣告；有暴力意思的字選非暴力的情境。人名用常見的德語名字，不用真實人物、品牌。
4. 不加湊字數的贅字（句尾多餘的 heute、jeden einzelnen Tag）；不用需要特殊背景的比喻。
5. 時態與句型：A1 以現在式與日常短主句為主，可以用自然的完成式、war／hatte、簡單問句與命令句，情態動詞的過去式少用；**A1 的長句只用主句**（可以用 und、aber、oder、時間、地點加長），不用 weil、dass、wenn、ob、obwohl、damit、bevor、nachdem、falls，連接詞的 als、während 也不用。A1 的義項非用較難的結構不可時（例如 `von` 表示被動句的施事者），保留那個結構，其他部分用現在式、常見詞、簡單的名詞組（長句仍然只用主句）。目標字本身已經是專門的詞時，其他部分用常見的詞，不要再加別的術語或一長串第二格。A2 可以多用完成式、常見的過去式、短的子句。B1 依需要。
6. 格式：不用引號、括號、省略號、縮寫（z. B.、usw.、ca.）；句尾剛好一個 `.`、`?` 或 `!`；句中不要再有句點（一句只寫一句）。只用一般空格，不用不換行空白、tab，不連續兩個空格。`de` 不含漢字。
7. 例句會**單獨顯示**，前後沒有別的句子：讀者要看得出修飾語修飾誰、籠統的名詞指什麼。一個片語可以接在兩個地方、意思不同時，移動它的位置；名詞太籠統時換成具體的（`Das hängt von der Zeit ab.` → `Das hängt von der Abfahrtszeit ab.`）。目標字本身不能換：籠統的名詞就是目標字時保留它，在句子裡給線索。

### 4-4 中文

1. 通順自然、不逐字硬翻；忠實對應原句，不增不漏、不用贅詞。寫完照這個順序看兩次：
   - **先只看中文**：不看德文也要讀一次就懂。名詞前面堆了好幾層修飾語，就拆成兩個短分句，地點、時間往前放；搭配要是中文平常的說法；不要有讓人讀錯或明顯累贅的重複（「廚房秤秤一下」會讀錯；「爺爺」、「好好」、「談談」這類稱謂、疊詞、動詞重疊是正常的）。例：`In der Stadtbibliothek gibt es einen kostenlosen Vortrag über gesunde Ernährung.` 譯「市立圖書館有一場免費演講，主題是健康飲食。」，不要譯「有一場在市立圖書館的關於健康飲食的免費演講。」
   - **再對照德文**：原文沒說的場所、動作、原因、結果都不寫，就算很可能是那樣（中文需要的量詞、語序調整不算多寫）。例：`Er ist nicht gekommen.` 譯「他沒有來。」，不要譯「他臨時沒有來。」**誰對誰做什麼也要再對一次**，特別是 `über`、`mit`、`zu`、`für`：`Was steht im Text über die Familie?` 是「文章裡寫了哪些關於這家人的事？」，不是「對這家人說了什麼」。目標字和相近說法不同的那一點要留著：複合詞的每一部分（`Busfahrplan` 是「公車時刻表」，不是「時刻表」）、評價的對象。並列的名詞前面有修飾語時，確認中文只修飾該修飾的那一項；`mehr A als B` 是「比起 B，更…A」，不是「要 A，不要 B」。

   結尾是 `。`、`？` 或 `！`；中文旁的標點用全形。
2. 人稱和原文一致，照德文實際的意思譯（敬稱 `Sie` 譯「您」或「各位」；`sie` 是「她」或「他們」；`ihr` 可能是「你們」「她（與格）」「她的」「他們的」）；動物用「牠」；man 譯成自然的中文。不要為了套簡化的對照改錯譯文或語序。
3. 台灣用語，禁止大陸用語與簡體字（同 `de_prompt_A_word.md` 第六節的清單：軟體、影片、品質、資訊、網路、程式、計程車、馬鈴薯、滑鼠、螢幕、公車、優格、安全帽、塞車、專案、公尺、攝氏、捷運…）。
4. 這幾種地方最容易照字面譯錯，逐一看。下面是辨義的提示，不是固定譯法：照整句的意思與語氣決定，不要整輪都用同一種譯法或句型。
   - `leider`：先找出說話者遺憾的是哪件事。期待落空可用「可惜」，道歉或婉拒可用「不好意思」「很抱歉」，鄭重傳達壞消息可用「很遺憾」，時機不湊巧可用「不巧」；語氣夠強才用「真糟糕」。位置照中文調整，不必都放句首。
   - `sollen` 表示傳聞時譯「聽說」「據說」，和說話者的評價分開，看得出惋惜的是哪件事（聽說明天天氣會變差，真可惜），不要疊成「可惜聽說」。受人指示的 `sollen` 不加「聽說」。
   - `endlich`：等待之後有了結果譯「終於」「總算」；催促或不耐煩譯「快…」「早該…了」。和 `müssen` 同句時看整句：`Wir müssen endlich das Dach reparieren.` 是「我們早就該修屋頂了。」，`Endlich muss ich nicht mehr pendeln!` 是「我終於不用再通勤了！」。目標字的意思是「終於」時，選看得出等到結果的情境。
   - 問句裡的 `eigentlich`：轉換話題可用「對了」，追問可用「到底」，問原先的打算可用「本來」。修飾名詞的形容詞照義項譯（真正的、實際的）。
   - `Termin` 照情境譯「預約」「約定的時間」「指定日期」等；看診、洽公不用「約會」。
   - `mein Freund`、`meine Freundin`（物主詞換人也一樣）可能是伴侶，也可能是朋友。會影響意思時，在德文裡給線索：一般朋友用 `ein Freund von mir`，伴侶加看得出關係的內容。
   - 星期或日期和時刻連著讀會混淆（「星期六七點」）：用停頓或語序分開（「星期六，我們七點見。」）。原文有說時段（`abends um sieben`、`19 Uhr`）才寫「晚上」，單獨的 `um sieben` 不猜早晚。
   - 德國的樓層換成台灣的算法：`Erdgeschoss` 是一樓，`erster Stock` 是二樓。
5. 確定是人名的（`Koch` 也可能是廚師），照這張表譯；表裡沒有的自己音譯，同一輪裡要一致：Anna 安娜、Becker 貝克、Ben 班恩、Braun 布朗、Emma 艾瑪、Eva 艾娃、Jan 揚、Jonas 約拿斯、Julia 茱莉亞、Klein 克萊因、Koch 柯赫、Lea 莉亞、Lena 莉娜、Lisa 莉莎、Lukas 盧卡斯、Maria 瑪麗亞、Max 馬克斯、Mia 米亞、Müller 穆勒、Paul 保羅、Peter 彼得、Sara／Sarah 莎拉、Schmidt 施密特、Schulz 舒爾茨、Tim 提姆、Tom 湯姆、Weber 韋伯、Wolf 沃爾夫。

### 4-5 不重複

同一輪裡、以及和已收的別輪 F 比，句子不能重複。比法：NFC、轉小寫（ß 保留）、標點與符號換成空白、連續空白合併之後完全相同就算重複（`E-Mail` 和 `E Mail` 相同，`Email` 不同）。自檢會抓（`--accepted-dir word/`）。

### 4-6 `lemmas`

1. 列句中**目標字以外**的實詞：名詞、動詞、形容詞、副詞。不列冠詞、代名詞、介系詞、連接詞、小品詞（bitte、ja、doch…）、數字、專有名詞；haben、sein、werden 當助動詞時不列（當主要動詞時列）。先排除目標字、和 `form` 重疊的字、專有名詞，再照下面的約定；約定優先於上面的詞性規則：
   - 一律不列：`nur`、`auch`、`sogar`、`denn`；語氣詞 `mal`（`Komm mal her!`）。名詞 `Mal`、表示次數或乘法的副詞 `mal` 要列。
   - 一律要列：`noch`、`schon`（含安撫語氣的 `Das klappt schon.`）、`erst`、`sehr`、`ganz`、`immer`、`gern`、`viel`，含它們的變化形（`gerne`、`ganze`、`viele`、`vielen`）。
2. 每筆 `{"w":原形,"f":[句中的寫法,…]}`：`w` 寫原形（名詞大寫單數、動詞不定式、形容詞原級；「想要」的 `möchte`、`möchtest`、`möchten` 寫 `mögen`，「上一個、最後的」的 `letzte`、`letzten` 等寫 `letzt`，「下一個」的 `nächste`、`nächsten` 等寫 `nächst`，「最近的」是 `nah` 的最高級、寫 `nah`。這是 `lemmas` 的約定，不影響目標字和 `m`），`f` 逐字照抄句中的寫法；可分動詞拆開時 `f` 寫兩段（`{"w":"aufstehen","f":["steht","auf"]}`）。
3. 照各筆第一段在句中出現的順序排；同一個字出現兩次就列兩筆。`w` 不能是目標字；同一段不能標兩次，也不能和 `form` 重疊：多字詞條所有標進 `form` 的字、affix 所在的整個字（`Hauptbahnhof` 裡的 `Haupt-`）都不要再列進 `lemmas`。
4. 沒有實詞就寫空陣列 `[]`。

## 五、輸出前自檢（不需要回報檢查過程）

1. JSON 語法正確、一個字一行、字串是 NFC、頭尾沒有空白；字數、順序、`word`、`i` 和輪次檔逐字相同。
2. 每個義項剛好 `n` 句；短 1、長 1、其餘中；字數落在 `len` 那一格；每個意思至少一句。
3. `form` 照句中的寫法、照順序（第 4-2 節第 3 點）；目標字一句一次、單獨成詞（affix 除外）。
4. 德文的格式（第 4-3 節第 6 點）、單獨看得懂（第 7 點）；中文照第 4-4 節第 1 點看兩次、第 4 點逐項看，再看人名（第 5 點）、標點、結尾、台灣用語。
5. `lemmas` 的範圍、原形、順序。
6. 跑第一節第 5 點的自檢，兩條都結束碼 0、ERROR 0，才寫 `GATE-A: PASS`。

## 六、範例（只示範格式，內容不要照抄）

輪次檔的兩個字（A1；外層的其他鍵省略）：

<!-- example: e_round_words -->
```json
[
{"seq":222,"word":"fernsehen","level":"A1","senses":[{"i":0,"n":4,"fp":"32cf0d0c2b4516416f5a138e2d0518cb61393d808f8c12145813b18ba2951d25","pos":"v.","zh":["看電視"],"forms":{"pres3":"sieht fern","pret":"sah fern","perf":"hat ferngesehen"},"sep":"fern"}]},
{"seq":1450,"word":"Sache","level":"A1","senses":[{"i":0,"n":4,"fp":"d506eed81aa11053de2e218a926c57370c40c0b29926cd25eff3f00cc456e7f7","pos":"n.","zh":["東西","事情"],"gender":["f"],"plural":"Sachen"}]}
]
```

輸出檔 `word/<輪次>A.json`（A1 的長度：短 3～6、中 7～9、長 10～12 個字）：

<!-- example: e_a_output -->
```json
[
{"word":"fernsehen","senses":[{"i":0,"examples":[{"de":"Wir sehen abends fern.","zh":"我們晚上看電視。","m":1,"form":["sehen","fern"],"len":"短","lemmas":[{"w":"abends","f":["abends"]}]},{"de":"Darfst du am Abend mit deinen Eltern fernsehen?","zh":"你晚上可以和爸媽一起看電視嗎？","m":1,"form":["fernsehen"],"len":"中","lemmas":[{"w":"dürfen","f":["Darfst"]},{"w":"Abend","f":["Abend"]},{"w":"Eltern","f":["Eltern"]}]},{"de":"Mein Opa sieht jeden Tag drei Stunden fern.","zh":"我爺爺每天看三個小時電視。","m":1,"form":["sieht","fern"],"len":"中","lemmas":[{"w":"Opa","f":["Opa"]},{"w":"Tag","f":["Tag"]},{"w":"Stunde","f":["Stunden"]}]},{"de":"Gestern habe ich nach der Arbeit nur kurz ferngesehen und dann geschlafen.","zh":"昨天下班後我只看了一下電視，然後就睡了。","m":1,"form":["ferngesehen"],"len":"長","lemmas":[{"w":"gestern","f":["Gestern"]},{"w":"Arbeit","f":["Arbeit"]},{"w":"kurz","f":["kurz"]},{"w":"dann","f":["dann"]},{"w":"schlafen","f":["geschlafen"]}]}]}]},
{"word":"Sache","senses":[{"i":0,"examples":[{"de":"Wo sind meine Sachen?","zh":"我的東西在哪裡？","m":1,"form":["Sachen"],"len":"短","lemmas":[{"w":"sein","f":["sind"]}]},{"de":"Pack deine Sachen, wir fahren gleich los!","zh":"收拾你的東西，我們馬上出發！","m":1,"form":["Sachen"],"len":"中","lemmas":[{"w":"packen","f":["Pack"]},{"w":"losfahren","f":["fahren","los"]},{"w":"gleich","f":["gleich"]}]},{"de":"Das ist eine wichtige Sache für mich.","zh":"這對我來說是一件重要的事情。","m":2,"form":["Sache"],"len":"中","lemmas":[{"w":"sein","f":["ist"]},{"w":"wichtig","f":["wichtige"]}]},{"de":"Die Rechnung ist falsch und ich will die Sache gleich klären.","zh":"帳單有誤，我想馬上把這件事情弄清楚。","m":2,"form":["Sache"],"len":"長","lemmas":[{"w":"Rechnung","f":["Rechnung"]},{"w":"sein","f":["ist"]},{"w":"falsch","f":["falsch"]},{"w":"wollen","f":["will"]},{"w":"gleich","f":["gleich"]},{"w":"klären","f":["klären"]}]}]}]}
]
```

說明：
- fernsehen 是可分動詞：主句拆開（`sehen … fern`），接在情態動詞後面（`fernsehen`）與完成式（`ferngesehen`）合寫；`form` 照句中的順序寫。只有一個意思，`m` 都是 1。`habe` 是完成式的助動詞，不列進 `lemmas`；情態動詞 `Darfst` 要列（`dürfen`）。
- Sache 有兩個意思：第 1、2 句是「東西」（`m` 1），第 3、4 句是「事情」（`m` 2）。第 1、3 句的 `sind`、`ist` 是主要動詞，要列 `sein`；`fahren … los` 是另一個可分動詞，`f` 寫兩段。

## 七、B、C 會看什麼

B 逐句審：德文文法、自然度、中文、是不是這個義項、`m`、`form`、`lemmas`、難度、內容。C 決定要不要採用 B 的修改。你寫得越乾淨，後面越少來回。

## 八、回報檔 `word_log/<輪次>A_done.md`

檔頭每行 `KEY: value`，到第一條 `---` 為止；KEY 不要重複。

<!-- example: e_a_report -->
```
ROUND: E9901
STAGE: A
AGENT: claude
ATTEMPT: 1
BATCH: trial9
OUTPUT: word/E9901A.json
GATE-A: PASS
MODEL: claude-opus-5-5
REPORTED_AT: 2026-12-20T10:00:00+08:00
---
2 字 8 句全部完成，自檢 ERROR 0、WARN 0。
```

- `ROUND` 照抄 `<輪次>`；`ATTEMPT` 照抄 `state.json` 的 `attempt`；`BATCH` 照抄 `<批次>`；`OUTPUT` 寫 `word/<輪次>A.json`。
- `AGENT` 只寫 `claude`（模型寫在 `MODEL`）。
- `GATE-A:` 後面只寫 `PASS` 或 `FAIL`，原因寫在 `---` 之後的自由文字（不超過 15 行：完成幾字幾句、自檢結果、做不完的原因）。
- `MODEL`：知道自己是哪個模型與思考程度就填，不知道填 unknown。`REPORTED_AT`：台北時間，含時區，到秒。
- `---` 一定要有；例句的回報檔沒有結構化區塊。
