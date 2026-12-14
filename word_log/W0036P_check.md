P_CHECK_ID: e90f9965769c96af

# P 檢查：W0036

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，16 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W1（要回應） Gefängnis senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w002 W6a（要回應） Geschmack senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W6a（要回應） Gesellschaft senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w004 W1（要回應） Gesellschaft senses[2]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w005 W1（要回應） Gewalt senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w006 W6a（要回應） Gewalt senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- w007 W6a（要回應） Gewinn senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w008 W8a Golfspiel emoji：⛳ 已被「Golf」用過（de_used_emoji.txt）
- w009 W1（要回應） Gott senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w010 W6a（要回應） greifen senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w011 W1（要回應） Heim senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w012 W6a（要回應） herunterfahren senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w013 W1（要回應） herunterfahren senses[2]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- w014 W6a（要回應） Hof senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w015 W6a（要回應） Hof senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w016 W1（要回應） Hörer senses[1]：與 given 不同的欄位：fem（別的義項符合；確認是不是該拆的義項）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） gewöhnen given.forms.perf＝'hat gewöhnt gewöhnt'，建議 'hat gewöhnt'（A：分詞重複出現，應是資料合併錯誤；Duden 完成式為 hat gewöhnt（反身 hat sich gewöhnt）、B：完成式只需要一次分詞 gewöhnt，當前鎖定值把分詞重複了。）

## B 的 issue（{'applied': 24, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- Gehsteig senses[0].plural：自補 Gehsteige
- Geschmack senses[0].plural：Duden 複數 Geschmäcke，口語 Geschmäcker
- Gewissen senses[0].plural：Duden 列複數 Gewissen 但極少用，填 null
- gewohnt senses[0].comp：視為不可比較，填 null
- Honig senses[0].plural：Duden 複數 Honige，少用
- Haut senses[0].plural：自補 Häute
- Grill senses[0].plural：自補 Grills
