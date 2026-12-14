# A 檢查：W0033（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 6（其中要回應 3）
- 每字平均義項 1.13、平均中文 1.87

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Bedarf senses[0].plural：Duden 列有少用的複數 Bedarfe，這裡寫 null
- Betreuung senses[0].plural：複數 Betreuungen 少用，寫 null
- befriedigend senses[0].comp：不確定是否常見比較級
- blind senses[0].comp：填 null，不確定 Duden 是否列為可比較
- begrenzt senses[0].comp：填 null，不確定是否可比較

## WARN（A 檢查）

- W1（要回應） Bau senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W8a Bau emoji：🏗️ 已被「bauen」用過（de_used_emoji.txt）
- W6a（要回應） Botschaft senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） brechen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W8a Brieftasche emoji：👛 已被「Geldbörse」用過（de_used_emoji.txt）
- W8a Burg emoji：🏰 已被「Schloss」用過（de_used_emoji.txt）

## hints_dropped（A 沒採用的提示）

- besetzen zh_hints:0：「佔線」是形容詞 besetzt 的用法（Die Leitung ist besetzt），不是動詞 besetzen 的意思

## 回報檔的 WARN

- 無
