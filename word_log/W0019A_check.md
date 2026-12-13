# A 檢查：W0019（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 10（其中要回應 9）
- 每字平均義項 1.14、平均中文 1.82

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Basketball senses[0].plural：運動義依 Duden 無複數，球的複數另立義項
- Erlaubnis senses[0].plural：given 為 sg_only，Duden 列有罕用複數 Erlaubnisse
- eigen senses[0].comp：「自己的」義不可比較，填 null
- Gericht senses：菜餚與法院的排序依 A2 常用度，菜餚在前

## WARN（A 檢查）

- W6a（要回應） ausgehen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） Basketball senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） Blatt senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） dabei senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） dabei senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） derselbe senses：hints.pos 的 pron. 沒有出現在任何義項
- W6a（要回應） Fach senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a Feier emoji：🎉 已被「feiern」用過（de_used_emoji.txt）
- W9b（要回應） gegenüber senses：hints.gov 的 von 沒有出現在任何義項的 gov
- W6a（要回應） Gericht senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
