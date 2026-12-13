P_CHECK_ID: 6d0576fbbca50b9a

# P 檢查：W0010

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，14 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W1（要回應） Einrichtung senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w002 W6a（要回應） Eis senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W6a（要回應） erscheinen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w004 W8a Fahrrad fahren emoji：🚴 已被「Rad fahren」用過（de_used_emoji.txt）
- w005 W6a（要回應） Fall senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W1（要回應） Familiengeschichte senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w007 W6a（要回應） faul senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w008 W6a（要回應） Fernsehen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W6a（要回應） feststecken senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w010 W1（要回應） Figur senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w011 W6a（要回應） Figur senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- w012 W6a（要回應） Föhn senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w013 W6a（要回應） Form senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w014 W8a Fußball spielen emoji：⚽ 已被「Fußball」用過（de_used_emoji.txt）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Fasching given.plural＝'Fasching'，建議 'Faschinge'（A：Duden 的複數是 Faschinge 或 Faschings，複數與單數同形不符合 Duden、B：Duden 所列的複數形式包括 Faschinge 和 Faschings，與鎖定的同形複數不同。）

## B 的 issue（{'applied': 39, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- Februar senses[0].plural：Duden 列 Februare，但實際上很少用
- feststecken senses[0].forms.perf：不及物的「卡住」在南德與奧地利也用 ist festgesteckt
- farblos senses[0].comp：不確定是否常用比較級
- freiwillig senses[0].comp：視為不可比較，不完全確定
- Führerschein senses[0].parts：Führer 在此指駕駛者，拆法不完全確定
