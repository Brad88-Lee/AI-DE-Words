# A 檢查：W0042（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 8（其中要回應 8）
- 每字平均義項 1.16、平均中文 2.12

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Umtausch senses[0].plural：Duden 列 Umtausche，但很少用
- Umwelt senses[0].plural：Duden 列複數 Umwelten 但很少用，這裡寫 null
- Verdacht senses[0].plural：複數 Verdachte／Verdächte 都很少用
- umgekehrt senses[0].comp：判斷為不可比較
- ursprünglich senses[0].comp：指「原始、自然」時可比較，這裡以「原本的」為主寫 null

## WARN（A 檢查）

- W6a（要回應） Überweisung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） umgehen senses[1]：與 given 不同的欄位：sep、forms.pres3、forms.pret、forms.perf（別的義項符合；確認是不是該拆的義項）
- W6d（要回應） umso senses：hints.pos 的 adv. 沒有出現在任何義項
- W6a（要回應） umsonst senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） Unterhaltung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） verbrennen senses[2]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W1（要回應） verlaufen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W6a（要回應） versichern senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
