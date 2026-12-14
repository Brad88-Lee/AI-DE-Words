# A 檢查：W0035（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 3（其中要回應 3）
- 每字平均義項 1.12、平均中文 1.86

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Ersatz senses[0].plural：Duden 未列複數，填 null
- erschöpft senses[0].comp：是否常比較不確定，依一般用法填 erschöpfter／am erschöpftesten
- fließend senses[0].comp：分詞形容詞，視為不可比較填 null
- erschrecken senses[2].forms.perf：反身用法強弱變化皆可，取 hat erschrocken
- Feierabend senses[0].parts：Feier＋Abend 的拆法依字源，字義非相加

## WARN（A 檢查）

- W1（要回應） frieren senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） Gang senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Gang senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
