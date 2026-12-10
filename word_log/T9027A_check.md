# A 檢查：T9027（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 105 字；ERROR 0、WARN 1（其中要回應 1）
- 每字平均義項 1.05、平均中文 1.77

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：Wörbel、knimpen、fistrig、Gleppe、Plorbe

## A 沒把握的值（unsure，請 B 優先看）

- Parfüm senses[0].plural：Duden 列 Parfüms 與 Parfüme 兩種，取 Parfüms，另一種寫進 note
- Schnupfen senses[0].plural：複數少用，照名詞變化寫與單數同形
- gemeinschaftlich senses[0].comp：視為不可比較
- Haltestelle senses[0].parts：前段 Halte 取自動詞 halten，沒把握是否算複合字

## WARN（A 檢查）

- W6d（要回應） genauso … wie senses：hints.pos 的 adv. 沒有出現在任何義項

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w genauso … wie senses[0].pos：unsure[3]：path 在 A 裡指不到
