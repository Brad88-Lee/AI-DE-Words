# A 檢查：W0026（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 1（其中要回應 1）
- 每字平均義項 1.03、平均中文 1.37

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Kartoffelwesen senses[0].zh：教材用語，不是常見詞，依字面推為用馬鈴薯做的小人偶
- Hoch senses[0].plural：given 沒有複數，依 Duden 補 Hochs
- Keller-Bar senses[0].plural：given 沒有複數，依 Bar 的複數補 Keller-Bars
- historisch senses[0].comp：一般視為不可比較，填 null

## WARN（A 檢查）

- W6a（要回應） Hering senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
