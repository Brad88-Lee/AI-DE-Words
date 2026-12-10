# A 檢查：T9033（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 105 字；ERROR 0、WARN 0（其中要回應 0）
- 每字平均義項 1.05、平均中文 1.71

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：Wörbel、knimpen、fistrig、Gleppe、Plorbe

## A 沒把握的值（unsure，請 B 優先看）

- Parfüm senses[0].plural：Duden 兩種複數 Parfüme、Parfüms 都收，取 Parfüms，另一個寫進 note
- Schnupfen senses[0].plural：複數少用，照 Duden 寫同形 Schnupfen
- orange senses[0].indecl：標準語不變化，但口語常見 oranger 等變化形
- medium senses[0].zh：主要用於牛排熟度與衣服尺寸，B1 是否列入中號有疑

## WARN（A 檢查）

- 無

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w genauso … wie senses[0].pos：unsure[4]：path 在 A 裡指不到
