# A 檢查：W0043（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 2（其中要回應 2）
- 每字平均義項 1.05、平均中文 1.71

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- verwandt senses[0].comp：Duden 未給比較級，按不可比較寫 null
- vordere senses[0].comp：本身含比較意味，寫 null，最高級 vorderste 寫在 note
- Wirklichkeit senses[0].plural：Duden 有複數 Wirklichkeiten，但很少用

## WARN（A 檢查）

- W6d（要回應） weshalb senses：hints.pos 的 conj. 沒有出現在任何義項
- W6d（要回應） zukünftig senses：hints.pos 的 adv. 沒有出現在任何義項

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w zufällig senses[1]：unsure[3]：path 不合語法（不能是 given）
