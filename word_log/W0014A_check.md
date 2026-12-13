# A 檢查：W0014（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 5（其中要回應 5）
- 每字平均義項 1.07、平均中文 1.65

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Nachbar senses[0].weak：Duden 屬格 des Nachbarn（少數 Nachbars），依 n-Deklination 標 weak
- okay senses[1].indecl：口語形容詞，多作表語；標為不變化、不可比較
- plus senses[1].case：Duden 標接 Gen（商業用語），口語也接 Dat
- Pantomime-Spiel senses[0].plural：依末成分 Spiel 推出 Pantomime-Spiele
- Pech senses[0].plural：「倒楣」義無複數，填 null

## WARN（A 檢查）

- W6d（要回應） nicht mehr senses：hints.pos 的 adv. 沒有出現在任何義項
- W6d（要回應） nicht so senses：hints.pos 的 adv. 沒有出現在任何義項
- W6d（要回應） noch einmal senses：hints.pos 的 adv. 沒有出現在任何義項
- W6a（要回應） Optik senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Pflaster senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- Person zh_hints:0：「（pro Person）每人」是固定搭配的意思，寫進 note，不另立 zh

## 回報檔的 WARN

- 無
