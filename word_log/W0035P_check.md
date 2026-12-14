P_CHECK_ID: 255cdf93ce20b40b

# P 檢查：W0035

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，15 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W6a（要回應） Erklärung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w002 W6a（要回應） Faktor senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W1（要回應） Fantasie senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w004 W6a（要回應） fassen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w005 W6a（要回應） fassen senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W6a（要回應） festhalten senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w007 W6a（要回應） festsetzen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w008 W6a（要回應） Forderung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W1（要回應） Förderung senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w010 W1（要回應） frieren senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- w011 W6a（要回應） führen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w012 W6a（要回應） führen senses[3]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w013 W6a（要回應） Gang senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w014 W6a（要回應） Gang senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w015 W6a（要回應） Gang senses[3]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） feststehen given.forms.perf＝'ist festgestanden'，建議 'hat festgestanden'（A：Duden 標準德語用 hat festgestanden，ist 屬德國南部、奧地利、瑞士用法、B：德國多用 hat festgestanden，鎖定的 ist festgestanden 是南德、奧地利及瑞士常見的變體。）

## B 的 issue（{'applied': 32, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- Ersatz senses[0].plural：Duden 未列複數，填 null
- erschöpft senses[0].comp：是否常比較不確定，依一般用法填 erschöpfter／am erschöpftesten
- fließend senses[0].comp：分詞形容詞，視為不可比較填 null
- erschrecken senses[2].forms.perf：反身用法強弱變化皆可，取 hat erschrocken
- Feierabend senses[0].parts：Feier＋Abend 的拆法依字源，字義非相加
