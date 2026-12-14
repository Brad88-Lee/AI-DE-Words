# A 檢查：W0056（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 66 字；ERROR 0、WARN 5（其中要回應 4）
- 每字平均義項 1.061、平均中文 1.742

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Wetterextrem senses[0].gender：給定為空，自補 n.（das Extrem）
- Wirtsehepaar senses[0].plural：給定為空，自補 n.、複數 Wirtsehepaare
- wissenschaftlich senses[0].comp：偶見比較級，視為不可比較填 null
- Würstchen-Kunde senses[0].zh：罕見的戲稱複合字，依 Kunde（知識）解為香腸知識

## WARN（A 檢查）

- W6a（要回應） Zeche senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） ziehen lassen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a zornig emoji：😠 已被「wütend」用過（de_used_emoji.txt）
- W6d（要回應） zu guter Letzt senses：hints.pos 的 adv. 沒有出現在任何義項
- W1（要回應） Zukünftige senses[1]：與 given 不同的欄位：gender、sg_only（別的義項符合；確認是不是該拆的義項）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w Zukünftige senses[1]：unsure[4]：path 不合語法（不能是 given）
