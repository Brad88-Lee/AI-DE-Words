# A 檢查：T9017（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 105 字；ERROR 0、WARN 1（其中要回應 1）
- 每字平均義項 1.04、平均中文 1.66

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：Wörbel、knimpen、fistrig、Gleppe、Plorbe

## A 沒把握的值（unsure，請 B 優先看）

- orange senses[0].indecl：Duden 標為口語不變化，不確定是否標 indecl
- Parfüm senses[0].plural：複數 Parfüme／Parfüms 並存

## WARN（A 檢查）

- W6d（要回應） genauso … wie senses：hints.pos 的 adv. 沒有出現在任何義項

## hints_dropped（A 沒採用的提示）

- Schirm zh_hints:1：與 zh_hints:0 同義
- Schild zh_hints:1：告示牌與牌子同義，已收其餘三項
- Arbeitsplatz zh_hints:1：與 zh_hints:0 同義
- Klasse zh_hints:1：與 zh_hints:0 重複
- Fest zh_hints:1：與 zh_hints:0 重複
- Straßenbahn zh_hints:1：已收「路面電車」
- selbstständig zh_hints:1：已收「自僱的」

## 回報檔的 WARN

- 無
