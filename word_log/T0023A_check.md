# A 檢查：T0023（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 75 字；ERROR 0、WARN 2（其中要回應 2）
- 每字平均義項 1.08、平均中文 1.92

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Parfüm senses[0].plural：Duden 列 Parfüme 與 Parfüms 兩種，取 Parfüms，另一種寫進 note
- Schnupfen senses[0].plural：複數極少用，照 Duden 寫 Schnupfen
- orange senses[0].indecl：標準語不變化，口語常變化

## WARN（A 檢查）

- W6a（要回應） verabschieden senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） medium senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w genauso … wie senses[0].pos：unsure[3]：path 在 A 裡指不到
