P_CHECK_ID: b86d0c34b90956db

# P 檢查：W0019

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，18 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W6a（要回應） ausgeben senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w002 W6a（要回應） ausgehen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W6a（要回應） ausgehen senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w004 W1（要回應） Basketball senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w005 W6a（要回應） beraten senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W1（要回應） Besuch senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w007 W6a（要回應） Blatt senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w008 W6a（要回應） Creme senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W6a（要回應） dabei senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w010 W6a（要回應） dabei senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w011 W6d（要回應） derselbe senses：hints.pos 的 pron. 沒有出現在任何義項
- w012 W1（要回應） einziehen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- w013 W6a（要回應） Fach senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w014 W8a Feier emoji：🎉 已被「feiern」用過（de_used_emoji.txt）
- w015 W6a（要回應） fett senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w016 W9b（要回應） gegenüber senses：hints.gov 的 von 沒有出現在任何義項的 gov
- w017 W1（要回應） Gehalt senses[1]：與 given 不同的欄位：gender、plural（別的義項符合；確認是不是該拆的義項）
- w018 W6a（要回應） Gericht senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Erlaubnis given.sg_only＝True，建議 False（B：Erlaubnisse 雖較少用，指不同種類或多項行政許可時仍有複數）

## B 的 issue（{'applied': 36, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- Basketball senses[0].plural：運動義依 Duden 無複數，球的複數另立義項
- Erlaubnis senses[0].plural：given 為 sg_only，Duden 列有罕用複數 Erlaubnisse
- eigen senses[0].comp：「自己的」義不可比較，填 null
- Gericht senses：菜餚與法院的排序依 A2 常用度，菜餚在前
