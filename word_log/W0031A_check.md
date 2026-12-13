# A 檢查：W0031（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 5（其中要回應 4）
- 每字平均義項 1.06、平均中文 1.43

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- walken senses[0].forms.perf：Duden 標 hat/ist 皆可，取 ist gewalkt
- visuell senses[0].comp：視為不可比較
- Vollkornnudel senses[0].plural：given 空白，自行補 f／Vollkornnudeln
- Werbebroschüre senses[0].plural：given 空白，自行補 f／Werbebroschüren
- Wintertyp senses[0].zh：色彩季節分析用語，中文譯法不固定
- Werkstattladen senses[0].zh：中文無固定譯法
- Wüste senses[0].plural：given 空白，自行補 f／Wüsten

## WARN（A 檢查）

- W6a（要回應） Vorstellung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Vorstellung senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a Wanderung emoji：🥾 已被「wandern」用過（de_used_emoji.txt）
- W6a（要回應） Werk senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） Wirtschaft senses[1]：與 given 不同的欄位：sg_only（別的義項符合；確認是不是該拆的義項）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
