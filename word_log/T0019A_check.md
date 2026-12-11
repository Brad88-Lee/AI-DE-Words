# A 檢查：T0019（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 25 字；ERROR 0、WARN 2（其中要回應 2）
- 每字平均義項 1.16、平均中文 2.08

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Schnupfen senses[0].plural：Duden 標複數少用，照寫同形 Schnupfen
- gemeinschaftlich senses[0].comp：視為不可比較，comp、sup 寫 null
- orange senses[0].comp：顏色形容詞視為不可比較
- Motorroller senses[0].parts：Roller 不在字表，仍視為複合字

## WARN（A 檢查）

- W6a（要回應） medium senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） genauso … wie senses：hints.pos 的 adv. 沒有出現在任何義項

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
