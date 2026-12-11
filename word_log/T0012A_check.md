# A 檢查：T0012（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 1（其中要回應 1）
- 每字平均義項 1.06、平均中文 1.87

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Parfüm senses[0].plural：Duden 列 Parfüme 與 Parfüms 兩種，取 Parfüms
- Schnupfen senses[0].plural：複數少用，照 Duden 寫同形 Schnupfen
- mithilfe senses[0].case：亦可接 von + Dat
- Bankleitzahl senses[0].parts：Leitzahl 不在字表，拆法沒把握

## WARN（A 檢查）

- W6a（要回應） verabschieden senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w Klasse senses[1]：unsure[2]：path 不合語法（不能是 given）
