P_CHECK_ID: 5260f466e104715a

# P 檢查：W0038

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，17 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W6a（要回應） landen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w002 W8a Laster emoji：🚛 已被「Lkw」用過（de_used_emoji.txt）
- w003 W1（要回應） Laster senses[1]：與 given 不同的欄位：gender（別的義項符合；確認是不是該拆的義項）
- w004 W6a（要回應） Leistung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w005 W6a（要回應） Leistung senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W1（要回應） Leiter senses[1]：與 given 不同的欄位：plural、fem（別的義項符合；確認是不是該拆的義項）
- w007 W6a（要回應） Leitung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w008 W6a（要回應） löschen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W6a（要回應） Maler senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w010 W6a（要回應） Medizin senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w011 W6d（要回應） mehrere senses：hints.pos 的 num. 沒有出現在任何義項
- w012 W6a（要回應） meinetwegen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w013 W6a（要回應） Meister senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w014 W6a（要回應） Meister senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w015 W8a Möhre emoji：🥕 已被「Karotte」用過（de_used_emoji.txt）
- w016 W6a（要回應） Nadel senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w017 W6a（要回應） Nagel senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Nachhilfe given.plural＝'Nachhilfen'，建議 None（A：Nachhilfe 實際上幾乎只用單數，hints 也標 sg_only；已照鎖定值寫 Nachhilfen、B：Nachhilfe 表示補習或課後輔導時通常只用單數，輪次提示也標示 sg_only。）

## B 的 issue（{'applied': 34, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- Mehrwertsteuer senses[0].plural：複數 Mehrwertsteuern 少用，也可能應寫 null
- Migration senses[0].plural：複數 Migrationen 少用
- Literatur senses[0].plural：填 null，Duden 有罕用複數 Literaturen
- Margarine senses[0].plural：填 null，種類複數 Margarinen 少用
- Müllabfuhr senses[0].plural：填 null，複數罕用
- Langeweile emoji：🥱 為 Emoji 12.0，確認可用
