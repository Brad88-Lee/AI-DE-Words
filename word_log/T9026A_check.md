# A 檢查：T9026（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 105 字；ERROR 0、WARN 0（其中要回應 0）
- 每字平均義項 1.05、平均中文 1.84

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：Wörbel、knimpen、fistrig、Gleppe、Plorbe

## A 沒把握的值（unsure，請 B 優先看）

- Parfüm senses[0].plural：Duden 列 Parfüms 與 Parfüme 兩種複數，取 Parfüms，另一種寫進 note
- aussuchen senses[0].refl：sich (Dat) etwas aussuchen 常見但可省略，標為 dat 且 refl_optional
- Abonnement senses[0].plural：德國標準複數 Abonnements，瑞士另有 Abonnemente

## WARN（A 檢查）

- 無

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w genauso … wie senses[0].pos：unsure[2]：path 在 A 裡指不到
