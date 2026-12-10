# A 檢查：T9025（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 105 字；ERROR 0、WARN 0（其中要回應 0）
- 每字平均義項 1.03、平均中文 1.69

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：Wörbel、knimpen、fistrig、Gleppe、Plorbe

## A 沒把握的值（unsure，請 B 優先看）

- Schnupfen senses[0].plural：複數用法罕見，寫 null
- weder … noch senses[0].zh：連接詞的中文寫法

## WARN（A 檢查）

- 無

## hints_dropped（A 沒採用的提示）

- Schild zh_hints:1：「告示牌」與「牌子」「招牌」同義，已含
- Arbeitsplatz zh_hints:1：與 zh_hints:0 的「職位」重複
- Schirm zh_hints:1：「傘」與「雨傘」重複
- Straßenbahn zh_hints:0：「電車」已含於「路面電車」

## 回報檔的 WARN

- 無
