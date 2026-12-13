# A 檢查：W0022（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 5（其中要回應 5）
- 每字平均義項 1.09、平均中文 1.74

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Auswahlkasten senses[0].zh：教材用語，指練習中供選字的框，中文譯法沒把握
- ausgezeichnet senses[0].comp：Duden 通常不比較，故填 null
- Aus-alt-mach-neu-Markt senses[0].zh：教材自創詞，譯法沒把握

## WARN（A 檢查）

- W6a（要回應） abnehmen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Absatz senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） all senses：hints.pos 的 pron. 沒有出現在任何義項
- W6a（要回應） ausdrücken senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Ausschnitt senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
