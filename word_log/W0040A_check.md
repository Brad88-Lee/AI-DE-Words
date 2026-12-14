# A 檢查：W0040（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 4（其中要回應 4）
- 每字平均義項 1.05、平均中文 1.61

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Sand senses[0].plural：Duden 有專業用語複數 Sande，一般用法沒有複數，所以寫 null
- Schreck senses[0].plural：複數 Schrecke 很少用，寫 null
- Schuld senses[0].plural：過錯義沒有複數；複數 Schulden 是另一個詞條（債務）
- Sinn senses[0].plural：意義義很少用複數，Sinne 主要指感官，所以合在一個義項
- Spielzeug senses[0].parts：第一個組成字可以看成 Spiel 或 spielen

## WARN（A 檢查）

- W6a（要回應） Rolle senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Schlange senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6d（要回應） selber senses：hints.pos 的 adv. 沒有出現在任何義項
- W6a（要回應） Spur senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w selber senses[0].pos：unsure[4]：path 在 A 裡指不到
