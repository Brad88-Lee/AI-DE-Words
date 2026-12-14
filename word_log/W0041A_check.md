# A 檢查：W0041（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 11（其中要回應 9）
- 每字平均義項 1.14、平均中文 1.98

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Staub senses[0].plural：Duden 只在專業用語給 Staube/Stäube，B1 寫 null
- Tod senses[0].plural：複數 Tode 罕用，寫 null
- Tempo senses[0].plural：一般用 Tempos，音樂用語是 Tempi
- stumm senses[0].comp：通常不比較，寫 null
- technisch senses[0].comp：通常不比較，寫 null
- treu senses[0].sup：am treusten 與 am treuesten 都有，寫 am treuesten

## WARN（A 檢查）

- W1（要回應） starten senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W1（要回應） Steuer senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） Stimme senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） stoßen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W8a Tanz emoji：💃 已被「tanzen」用過（de_used_emoji.txt）
- W1（要回應） tauchen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W8a Tram emoji：🚊 已被「Straßenbahn」用過（de_used_emoji.txt）
- W1（要回應） treiben senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W1（要回應） treten senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W1（要回應） trocknen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） überholen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
