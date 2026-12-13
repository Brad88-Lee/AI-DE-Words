# A 檢查：W0013（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 4（其中要回應 3）
- 每字平均義項 1.07、平均中文 1.52

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Mai senses[0].plural：Duden 標複數罕用 Maie，不確定是否該寫 null
- Lieblingstageszeit senses[0].parts：Tageszeit 拆成 Tag＋Zeit，也可只拆成 Lieblings-＋Tageszeit

## WARN（A 檢查）

- W1（要回應） Lust senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W8a Mail emoji：📧 已被「E-Mail」用過（de_used_emoji.txt）
- W6a（要回應） Marke senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） mehr als senses：hints.pos 的 adv. 沒有出現在任何義項

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w Mist senses[0].pos：unsure[2]：path 在 A 裡指不到
