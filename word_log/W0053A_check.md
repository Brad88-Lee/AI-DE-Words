# A 檢查：W0053（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 4（其中要回應 3）
- 每字平均義項 1.06、平均中文 1.43

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- serviceorientiert senses[0].comp：不確定 Duden 是否列為可比較
- spielerisch senses[0].comp：不確定是否可比較，填 null
- Sozialpädagoge senses[0].weak：依 -e 結尾陽性人物名詞判斷為弱變化
- stecken lassen senses[0].forms.perf：Duden 兩種完成式都可，選 hat stecken lassen
- Smog senses[0].plural：照 given，複數 Smogs 罕用

## WARN（A 檢查）

- W8a Smartphone emoji：📱 已被「Handy」用過（de_used_emoji.txt）
- W6a（要回應） Speicher senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） Stand senses[1]：與 given 不同的欄位：sg_only（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） Stärke senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
