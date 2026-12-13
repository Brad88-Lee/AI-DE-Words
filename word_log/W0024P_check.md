P_CHECK_ID: 8919e7374df34adb

# P 檢查：W0024

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，10 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W6a（要回應） drehen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w002 W6a（要回應） einbrechen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W6a（要回應） einrichten senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w004 W6a（要回應） einrichten senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w005 W6a（要回應） einschlagen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W6a（要回應） Engagement senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w007 W6a（要回應） erhalten senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w008 W6a（要回應） Erinnerung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W6a（要回應） Feld senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w010 W6a（要回應） Feld senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## 疑義（d###，4 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Einkaufsbummel given.sg_only＝True，建議 False（B：可數不同次的購物行程，複數與單數同形 Einkaufsbummel）
- d002（要回應） Erholung given.plural＝'Erholungen'，建議 None（A：Duden 標 Erholung 無複數，hints 也標 sg_only、B：表示休養或放鬆時通常作不可數名詞，這些常用義一般無複數）
- d003（要回應） Extra-Service given.sg_only＝True，建議 False（B：分別指多項額外服務時可用複數 Extra-Services）
- d004（要回應） Fahrzeugklasse given.sg_only＝True，建議 'Fahrzeugklassen'（A：Klasse 可數，不同車輛等級常用複數 Fahrzeugklassen、B：可數不同車輛等級，複數是 Fahrzeugklassen）

## B 的 issue（{'applied': 30, 'given': 4, 'uncertain': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- Domizil-Redaktion senses[0].zh：Domizil 推測是教材中居家雜誌的名稱，譯義沒把握
- durchschnittlich senses[0].comp：「平均的」不可比較；「普通的」可比較，取 null
- entlang senses[0].case：後置接 Akk，前置接 Dat／Gen，三格都列
- einbrechen senses[0].forms.perf：闖入某處時 hat／ist 都有人用
- Fakt senses[0].gender：Duden 列 der／das Fakt
