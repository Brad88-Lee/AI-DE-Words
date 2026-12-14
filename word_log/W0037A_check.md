# A 檢查：W0037（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 3（其中要回應 2）
- 每字平均義項 1.04、平均中文 1.75

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Klima senses[0].plural：Duden 複數作 Klimas，專業用語也作 Klimate
- Intelligenz senses[0].plural：指智慧生物時有複數 Intelligenzen，一般用法無複數，填 null
- komplett senses[0].comp：是否可比較不確定，填 null
- künstlich senses[0].comp：是否可比較不確定，填 null
- Kriminalpolizei senses[0].plural：複數罕用，填 null

## WARN（A 檢查）

- W6d（要回應） jedoch senses：hints.pos 的 adv. 沒有出現在任何義項
- W6a（要回應） Kanal senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a Kuli emoji：🖊️ 已被「Kugelschreiber」用過（de_used_emoji.txt）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
