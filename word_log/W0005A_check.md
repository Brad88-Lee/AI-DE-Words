# A 檢查：W0005（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 3（其中要回應 2）
- 每字平均義項 1.03、平均中文 1.92

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Praxis senses[1].plural：「實踐」義一般不用複數，所以拆出義項並寫 null
- männlich senses[0].comp：「男性的」義視為不可比較
- oft senses[0].sup：am öftesten 較少用，口語多用 am häufigsten

## WARN（A 檢查）

- W6d（要回應） meiste senses：hints.pos 的 adj. 沒有出現在任何義項
- W1（要回應） Praxis senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W8a regnen emoji：🌧 與同輪的「Regen」重複

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w meiste senses[0].pos：unsure[0]：path 在 A 裡指不到
