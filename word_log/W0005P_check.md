P_CHECK_ID: 84db7a03b3d20636

# P 檢查：W0005

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，20 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W1（要回應） Licht senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w002 W6a（要回應） machen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W6a（要回應） machen senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w004 W6a（要回應） Maschine senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w005 W6d（要回應） meiste senses：hints.pos 的 adj. 沒有出現在任何義項
- w006 W6a（要回應） mitkommen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w007 W6a（要回應） mögen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w008 W6a（要回應） müssen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W6d（要回應） nicht senses：hints.pos 的 adv. 沒有出現在任何義項
- w010 W6d（要回應） nur senses：hints.pos 的 adv. 沒有出現在任何義項
- w011 W1（要回應） Öl senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w012 W1（要回應） Papier senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w013 W6a（要回應） Plan senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w014 W6a（要回應） Platz senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w015 W6a（要回應） Platz senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w016 W1（要回應） Praxis senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w017 W6a（要回應） Preis senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w018 W6a（要回應） rauchen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w019 W6a（要回應） Rechnung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w020 W8a regnen emoji：🌧 與同輪的「Regen」重複

## 疑義（d###，0 筆；標「要回應」的要在 doubt_views 逐筆回應）
- 無

## B 的 issue（{'applied': 47}）；要注意的：
- 無

## A 沒把握的值（I3）
- Praxis senses[1].plural：「實踐」義一般不用複數，所以拆出義項並寫 null
- männlich senses[0].comp：「男性的」義視為不可比較
- oft senses[0].sup：am öftesten 較少用，口語多用 am häufigsten
