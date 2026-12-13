# A 檢查：W0025（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 4（其中要回應 3）
- 每字平均義項 1.02、平均中文 1.24

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Geschichten-Lotterie senses[0].zh：教材自創詞，推測為抽籤決定故事元素的課堂活動
- Gurkenkönig senses[0].note：推測出自 Nöstlinger 的兒童小說，依教材語境判斷
- Fußballbild senses[0].zh：指可收集的足球球員貼紙或卡片，譯法不確定
- Golf senses[0].plural：高爾夫運動無複數，輪次檔未給 sg_only

## WARN（A 檢查）

- W6a（要回應） Folge senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a Geldbeutel emoji：👛 已被「Geldbörse」用過（de_used_emoji.txt）
- W3a（要回應） Gummiband senses[0].gender：複合字的性別應同末成分 Band（['f']）：['n']
- W3b（要回應） Gummiband senses[0].plural：複合字的複數應以末成分 Band 的複數「Bands」結尾：Gummibänder

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w Handball senses[1]：unsure[3]：path 不合語法（不能是 given）
