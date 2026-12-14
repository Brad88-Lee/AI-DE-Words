# A 檢查：W0034（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 3（其中要回應 3）
- 每字平均義項 1.09、平均中文 1.9

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Druck senses[0].plural：壓力義複數 Drücke 少用，依 Duden 填寫
- Dauer senses[0].plural：複數極少用，填 null
- Erde senses[0].plural：複數 Erden 少用，填 null
- einfallen senses[0].gov：人用與格表示，非介系詞

## WARN（A 檢查）

- W6a（要回應） Decke senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） eilen senses[0]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） Einnahme senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
