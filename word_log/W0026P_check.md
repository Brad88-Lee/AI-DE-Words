P_CHECK_ID: ce5d76ec228c2243

# P 檢查：W0026

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，12 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W6a（要回應） Hering senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w002 W6a（要回應） Herz senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W6a（要回應） Herz senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w004 W6a（要回應） Hoch senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w005 W6a（要回應） Hoch senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W1（要回應） Import senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w007 W1（要回應） Karton senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w008 W6a（要回應） Kessel senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W6a（要回應） Kommissar senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w010 W6a（要回應） Komplikation senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w011 W1（要回應） Konkurrenz senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w012 W1（要回應） Kontrolle senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）

## 疑義（d###，2 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Kaiserdom given.sg_only＝True，建議 False（B：可指多座與皇帝或帝國有關的主教座堂，複數可用 Kaiserdome）
- d002（要回應） Kilogramm given.sg_only＝True，建議 False（A：Duden 列有複數 Kilogramme；只是在數字後習慣用單數（zwei Kilogramm）、B：數字後常用不變形式 Kilogramm，但其他用法可見複數 Kilogramme）

## B 的 issue（{'applied': 27, 'given': 2, 'uncertain': 2}）；要注意的：
- 無

## A 沒把握的值（I3）
- Kartoffelwesen senses[0].zh：教材用語，不是常見詞，依字面推為用馬鈴薯做的小人偶
- Hoch senses[0].plural：given 沒有複數，依 Duden 補 Hochs
- Keller-Bar senses[0].plural：given 沒有複數，依 Bar 的複數補 Keller-Bars
- historisch senses[0].comp：一般視為不可比較，填 null
