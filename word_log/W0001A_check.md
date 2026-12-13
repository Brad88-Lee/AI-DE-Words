# A 檢查：W0001（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 9（其中要回應 6）
- 每字平均義項 1.16、平均中文 2.06

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Appetit senses[0].plural：Duden 註明複數少用，填 null
- bar senses[0].comp：視為不可比較的形容詞
- automatisch senses[0].comp：視為不可比較的形容詞
- an sein senses[0].forms.perf：多字詞條完成式寫成分開的 ist an gewesen

## WARN（A 檢查）

- W8a Abflug emoji：🛫 與同輪的「abfliegen」重複
- W8a anrufen emoji：📞 與同輪的「Anruf」重複
- W6a（要回應） Anzeige senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） ausmachen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） ausmachen senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W1（要回應） ausziehen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W8a baden emoji：🛁 與同輪的「Bad」重複
- W1（要回應） Bank senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W6d（要回應） beide senses：hints.pos 的 num. 沒有出現在任何義項

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
