# A 檢查：T9028（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 105 字；ERROR 0、WARN 2（其中要回應 2）
- 每字平均義項 1.07、平均中文 1.81

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：Wörbel、knimpen、fistrig、Gleppe、Plorbe

## A 沒把握的值（unsure，請 B 優先看）

- Parfüm senses[0].plural：Duden 列 Parfüms 與 Parfüme 兩種複數，取 Parfüms
- Schnupfen senses[0].plural：複數極少用，照 Duden 寫 Schnupfen
- orange senses[0].indecl：標準語不變化，口語常有變化形
- Skateboard fahren senses[0].forms.perf：取 ist；也有人用 hat

## WARN（A 檢查）

- W6a（要回應） verabschieden senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） genauso … wie senses：hints.pos 的 adv. 沒有出現在任何義項

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w medium senses[0]：unsure[2]：path 不合語法（不能是 given）
- S12w irren senses[1]：unsure[5]：path 不合語法（不能是 given）
