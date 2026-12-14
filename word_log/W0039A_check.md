# A 檢查：W0039（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 6（其中要回應 4）
- 每字平均義項 1.09、平均中文 2.07

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- obere senses[0].sup：只作定語，最高級為 oberste，無 am …sten 形式，填 null
- perfekt senses[0].comp：一般視為不可比較，填 null
- öffentlich senses[0].comp：一般不比較，填 null
- Politik senses[0].plural：Politiken 罕用，填 null

## WARN（A 檢查）

- W6a（要回應） Pension senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） quer senses：hints.pos 的 adj. 沒有出現在任何義項
- W8a Quittung emoji：🧾 已被「Beleg」用過（de_used_emoji.txt）
- W1（要回應） Rat senses[1]：與 given 不同的欄位：sg_only（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） reichen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a rennen emoji：🏃 已被「laufen」用過（de_used_emoji.txt）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w noch mal senses[0].pos：unsure[1]：path 在 A 裡指不到
