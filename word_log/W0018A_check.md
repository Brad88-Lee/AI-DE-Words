# A 檢查：W0018（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 7（其中要回應 7）
- 每字平均義項 1.16、平均中文 1.93

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Zahlenschlange senses[0].zh：教材用語，指數字接龍或一串數字，譯法沒有把握
- Zürcher Geschnetzeltes senses[0].plural：菜名，視為無複數
- wenden senses[1].forms.pret：wandte 與 wendete 皆可，取較常見的 wandte
- wirklich senses[1].comp：形容詞義視為不可比較

## WARN（A 檢查）

- W1（要回應） wenden senses[1]：與 given 不同的欄位：forms.pret、forms.perf（別的義項符合；確認是不是該拆的義項）
- W6d（要回應） wohl senses：hints.pos 的 adj. 沒有出現在任何義項
- W1（要回應） ziehen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） ziehen senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） zuwerfen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Artikel senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Artikel senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w Zustand given.hints.sg_only：doubts[0]：path 不是 given 裡有的欄位
