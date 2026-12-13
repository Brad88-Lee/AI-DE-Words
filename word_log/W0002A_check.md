# A 檢查：W0002（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 7（其中要回應 6）
- 每字平均義項 1.12、平均中文 1.88

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Buchstabe senses[0].weak：屬格 -ns 的混合變化，是否算弱變化名詞沒把握
- Bogen senses[0].plural：標準複數 Bogen，南德奧地利作 Bögen
- besser senses[0].comp：本身是比較級，comp、sup 寫 null
- beste senses[0].comp：本身是最高級，comp、sup 寫 null

## WARN（A 檢查）

- W6a（要回應） Birne senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） bis senses：hints.pos 的 adv. 沒有出現在任何義項
- W6a（要回應） Bogen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6b（要回應） der senses：同時有 det. 與 pron. 義項（意思相同只立 det.，代名詞用法寫 note）
- W6d（要回應） durch senses：hints.pos 的 adv. 沒有出現在任何義項
- W8a duschen emoji：🚿 與同輪的「Dusche」重複
- W6a（要回應） einladen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
