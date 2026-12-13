# A 檢查：W0007（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 7（其中要回應 7）
- 每字平均義項 1.19、平均中文 1.96

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Vorname senses[0].gen：屬格 Vornamens 的寫法（填完整字形）不確定是否符合格式
- Abschiedsparty senses[0].plural：自己補的複數 Abschiedspartys
- viel senses[1].comp：副詞 viel 的比較級 mehr、最高級 am meisten 是否應填
- wenig senses[1].comp：副詞 wenig 的比較級亦可作 minder，只填 weniger

## WARN（A 檢查）

- W1（要回應） umziehen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- W6d（要回應） viel senses：hints.pos 的 num. 沒有出現在任何義項
- W6d（要回應） wenig senses：hints.pos 的 num. 沒有出現在任何義項
- W1（要回應） wiederholen senses[1]：與 given 不同的欄位：forms.pres3、forms.perf（別的義項符合；確認是不是該拆的義項）
- W1（要回應） Wort senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- W6d（要回應） zum Beispiel senses：hints.pos 的 adv. 沒有出現在任何義項
- W6a（要回應） abschließen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
