# A 檢查：W0036（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 9（其中要回應 8）
- 每字平均義項 1.12、平均中文 1.72

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Gehsteig senses[0].plural：自補 Gehsteige
- Geschmack senses[0].plural：Duden 複數 Geschmäcke，口語 Geschmäcker
- Gewissen senses[0].plural：Duden 列複數 Gewissen 但極少用，填 null
- gewohnt senses[0].comp：視為不可比較，填 null
- Honig senses[0].plural：Duden 複數 Honige，少用
- Haut senses[0].plural：自補 Häute
- Grill senses[0].plural：自補 Grills

## WARN（A 檢查）

- W6a（要回應） Gesellschaft senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Gesellschaft senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a Golfspiel emoji：⛳ 已被「Golf」用過（de_used_emoji.txt）
- W6a（要回應） handeln senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） herunterfahren senses[2]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） herunterfahren senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Hof senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Hof senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） Hörer senses[1]：與 given 不同的欄位：fem（別的義項符合；確認是不是該拆的義項）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
