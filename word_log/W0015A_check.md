# A 檢查：W0015（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 7（其中要回應 5）
- 每字平均義項 1.05、平均中文 1.67

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Rösti senses[0].plural_only：照 given 寫成僅複數，但通常當陰性單數用
- Salsa senses[1].plural：騷莎舞／騷莎音樂的複數不確定，寫 null
- Quadratmeter senses[0].gender：Duden 寫 der，也可用 das，所以兩個都列
- segeln senses[0].forms.perf：hat 與 ist 都有人用，取 ist
- Silvester senses[0].plural：照 given 寫，實際上很少用複數

## WARN（A 檢查）

- W7a Punkt senses[0]：可能是大陸用語：項目
- W1（要回應） Rock senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W1（要回應） Salsa senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W8a schenken emoji：🎁 已被「Geschenk」用過（de_used_emoji.txt）
- W6a（要回應） Schloss senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） Seht mal senses：hints.pos 的 v. 沒有出現在任何義項
- W6d（要回應） selbst senses：hints.pos 的 part. 沒有出現在任何義項

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
