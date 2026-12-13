# A 檢查：W0010（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 6（其中要回應 4）
- 每字平均義項 1.08、平均中文 1.78

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Februar senses[0].plural：Duden 列 Februare，但實際上很少用
- feststecken senses[0].forms.perf：不及物的「卡住」在南德與奧地利也用 ist festgesteckt
- farblos senses[0].comp：不確定是否常用比較級
- freiwillig senses[0].comp：視為不可比較，不完全確定
- Führerschein senses[0].parts：Führer 在此指駕駛者，拆法不完全確定

## WARN（A 檢查）

- W8a Fahrrad fahren emoji：🚴 已被「Rad fahren」用過（de_used_emoji.txt）
- W6a（要回應） faul senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） feststecken senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Föhn senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） furchtbar senses：hints.pos 的 adv. 沒有出現在任何義項
- W8a Fußball spielen emoji：⚽ 已被「Fußball」用過（de_used_emoji.txt）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
