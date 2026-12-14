# A 檢查：W0038（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 6（其中要回應 4）
- 每字平均義項 1.1、平均中文 1.8

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Mehrwertsteuer senses[0].plural：複數 Mehrwertsteuern 少用，也可能應寫 null
- Migration senses[0].plural：複數 Migrationen 少用
- Literatur senses[0].plural：填 null，Duden 有罕用複數 Literaturen
- Margarine senses[0].plural：填 null，種類複數 Margarinen 少用
- Müllabfuhr senses[0].plural：填 null，複數罕用
- Langeweile emoji：🥱 為 Emoji 12.0，確認可用

## WARN（A 檢查）

- W8a Laster emoji：🚛 已被「Lkw」用過（de_used_emoji.txt）
- W1（要回應） Leiter senses[1]：與 given 不同的欄位：plural、fem（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） Leitung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） mehrere senses：hints.pos 的 num. 沒有出現在任何義項
- W8a Möhre emoji：🥕 已被「Karotte」用過（de_used_emoji.txt）
- W6a（要回應） Nagel senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
