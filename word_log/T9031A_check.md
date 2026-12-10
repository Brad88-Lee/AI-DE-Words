# A 檢查：T9031（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 105 字；ERROR 0、WARN 0（其中要回應 0）
- 每字平均義項 1.06、平均中文 1.75

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：Wörbel、knimpen、fistrig、Gleppe、Plorbe

## A 沒把握的值（unsure，請 B 優先看）

- Skateboard fahren senses[0].forms.perf：助動詞 ist／hat 皆有人用，取 ist
- Parfüm senses[0].plural：Duden 收 Parfüms 與 Parfüme，取 Parfüms
- Abonnement senses[0].plural：Duden 收 Abonnements 與 Abonnemente，取 Abonnements
- Bankleitzahl senses[0].parts：Leit 取原形 leiten，沒有十足把握

## WARN（A 檢查）

- 無

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w medium senses[0]：unsure[3]：path 不合語法（不能是 given）
- S12w Klasse senses[1]：unsure[4]：path 不合語法（不能是 given）
