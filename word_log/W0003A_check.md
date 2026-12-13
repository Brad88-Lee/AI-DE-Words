# A 檢查：W0003（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 1（其中要回應 1）
- 每字平均義項 1.08、平均中文 1.9

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- fertig senses[0].comp：fertig 一般視為不可比較，comp、sup 填 null
- Familienname senses[0].gen：依 Name 的屬格 Namens 推得 Familiennamens
- Geburtsort senses[0].plural：given 無複數，自補 Geburtsorte
- Fahrkarte senses[0].parts：首成分 Fahr 取自動詞 fahren，以 fahren 為原形

## WARN（A 檢查）

- W1（要回應） fahren senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）

## hints_dropped（A 沒採用的提示）

- frei zh_hints:1：「免…的」（-frei 字尾用法）zh 已滿 4 個，寫進 note
- Fuß zh_hints:0：「（zu Fuß）步行」是固定搭配，寫進 note
- gegen zh_hints:0：「對抗、針對」zh 已滿 4 個，寫進 note
- gegen zh_hints:1：「違反、對抗」zh 已滿 4 個，寫進 note

## 回報檔的 WARN

- 無
