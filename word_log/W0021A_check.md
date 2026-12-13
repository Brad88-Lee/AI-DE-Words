# A 檢查：W0021（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 3（其中要回應 3）
- 每字平均義項 1.08、平均中文 1.82

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- verschieden senses[0].comp：不確定 verschieden 是否視為可比較，暫填 null
- total senses[0].comp：total 一般不比較，暫填 null
- sauer senses[0].attr：定語字幹 saur（saure Milch），不確定是否需要填
- Ski senses[0].plural：照 given 寫 Ski，另有 Skier

## WARN（A 檢查）

- W1（要回應） schaffen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） Sendung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Umzug senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
