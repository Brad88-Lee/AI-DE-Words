# A 檢查：W0050（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 2（其中要回應 2）
- 每字平均義項 1.02、平均中文 1.51

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- künstlerisch senses[0].comp：偶見 künstlerischer，判為不可比較
- landestypisch senses[0].comp：偶見比較級，判為不可比較
- Kostprobe senses[0].parts：Kost 或 kosten 不確定，沒有填
- kurzhalten senses[0].note：sich kurzhalten 是不是標準寫法不確定
- Koordination senses[0].plural：複數少用

## WARN（A 檢查）

- W6a（要回應） Komplex senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） Konsequenz senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
