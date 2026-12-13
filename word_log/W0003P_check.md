P_CHECK_ID: 23f9befb7f4e7237

# P 檢查：W0003

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，7 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W1（要回應） Essen senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w002 W1（要回應） fahren senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- w003 W6a（要回應） frei senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- w004 W1（要回應） Fußball senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w005 W6a（要回應） gehen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W6a（要回應） Geschäft senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w007 W1（要回應） Glas senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Feuer given.sg_only＝True，建議 False（A：Duden 列有複數 Feuer（如 mehrere Feuer brachen aus），已照鎖定寫 plural null、B：火災可按次數計數，例如 mehrere Feuer，複數與單數同形。）

## B 的 issue（{'applied': 43, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- fertig senses[0].comp：fertig 一般視為不可比較，comp、sup 填 null
- Familienname senses[0].gen：依 Name 的屬格 Namens 推得 Familiennamens
- Geburtsort senses[0].plural：given 無複數，自補 Geburtsorte
- Fahrkarte senses[0].parts：首成分 Fahr 取自動詞 fahren，以 fahren 為原形
