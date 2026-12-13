# A 檢查：W0023（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 6（其中要回應 3）
- 每字平均義項 1.07、平均中文 1.5

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Bauteil senses[0].gender：Duden 以 das Bauteil 為標準，建築構件另有 der Bauteil
- Bayerisch senses[0].zh：作為語言名稱通常指方言，譯名沒把握
- Buttermilch senses[0].zh：台灣沒有統一譯名

## WARN（A 檢查）

- W8a Basketball spielen emoji：🏀 已被「Basketball」用過（de_used_emoji.txt）
- W1（要回應） Betrieb senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） beziehen senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） beziehen senses[3]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- W8b Brasilien emoji：國旗 🇧🇷 用在不是國名的字
- W8a Computerspiele spielen emoji：🎮 已被「Computerspiel」用過（de_used_emoji.txt）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
