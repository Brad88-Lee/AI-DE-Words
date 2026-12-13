# A 檢查：W0020（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 5（其中要回應 3）
- 每字平均義項 1.08、平均中文 1.81

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- privat senses[0].comp：privat 一般視為不可比較，comp、sup 寫 null；口語偶見 privater
- plötzlich senses[0].comp：視為不可比較，comp、sup 寫 null
- leihen senses[1].refl：借入用 sich（Dat）etwas leihen；不確定 sich 是否應標可省略
- Hauptstadt senses[0].parts：Haupt 不在字表，拆分沒把握

## WARN（A 檢查）

- W1（要回應） hängen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W8a lügen emoji：🤥 與同輪的「Lüge」重複
- W6a（要回應） Messe senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a Mobiltelefon emoji：📱 已被「Handy」用過（de_used_emoji.txt）
- W6a（要回應） Note senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w online senses[0].pos：unsure[2]：path 在 A 裡指不到
