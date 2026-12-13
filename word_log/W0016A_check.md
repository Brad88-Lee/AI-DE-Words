# A 檢查：W0016（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 4（其中要回應 3）
- 每字平均義項 1.05、平均中文 1.61

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Starbrille senses[0].zh：Duden 的 Starbrille 是白內障患者用的眼鏡；依同輪 Super-Brille 等廣告用字推測教材指「明星款眼鏡」
- Super-Preis senses[0].zh：可能指超低價或超級大獎，依同輪 Sonderangebot 等字取「價格」
- Tanzkurs senses[0].plural：given 沒有，自己補 Tanzkurse
- Sturm senses[0].gender：given 沒有，自己補 m、Stürme
- Tabelle senses[0].plural：given 沒有，自己補 f、Tabellen

## WARN（A 檢查）

- W1（要回應） Single senses[1]：與 given 不同的欄位：gender（別的義項符合；確認是不是該拆的義項）
- W1（要回應） Spaß senses[1]：與 given 不同的欄位：sg_only（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） stimmen senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a Tablette emoji：💊 已被「Medikament」用過（de_used_emoji.txt）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
