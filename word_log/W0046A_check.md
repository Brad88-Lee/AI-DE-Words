# A 檢查：W0046（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 8（其中要回應 4）
- 每字平均義項 1.07、平均中文 1.42

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Callcenteragent senses[0].weak：依 Agent 的 n-變化推定，複數 Callcenteragenten
- Eigeninitiative senses[0].plural：Duden 列複數但極少用，暫填 null
- eigenverantwortlich senses[0].comp：一般不比較，填 null
- brutto senses[0].zh：中文對應依語境而定（稅前、毛重）

## WARN（A 檢查）

- W8a Bundesrepublik Deutschland emoji：🇩🇪 已被「Deutschland」用過（de_used_emoji.txt）
- W8b Bundesrepublik Deutschland emoji：國旗 🇩🇪 用在不是國名的字
- W8a Burger emoji：🍔 已被「Hamburger」用過（de_used_emoji.txt）
- W8a Bushaltestelle emoji：🚏 已被「Haltestelle」用過（de_used_emoji.txt）
- W6a（要回應） Chip senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） eingehen senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） eingehen senses[3]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Einheit senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
