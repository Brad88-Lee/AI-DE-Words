# A 檢查：W0017（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 2（其中要回應 1）
- 每字平均義項 1.04、平均中文 1.58

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- wahnsinnig senses[0].comp：比較級 wahnsinniger／am wahnsinnigsten 少用，不確定是否該視為不可比較
- texten senses[0].zh：口語「傳訊息」義未收，不確定 Duden 是否已收
- verschiedene senses[0].comp：「各種的」義不可比較，填 null
- Überraschungsparty senses[0].plural：given 沒給，自己補 Überraschungspartys

## WARN（A 檢查）

- W8a verbieten emoji：🚫 已被「verboten」用過（de_used_emoji.txt）
- W6d（要回應） viele senses：hints.pos 的 num. 沒有出現在任何義項

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
