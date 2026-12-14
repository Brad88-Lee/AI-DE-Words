P_CHECK_ID: 1d2857a70fe016b6

# P 檢查：W0056

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，6 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W6a（要回應） Zauberei senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w002 W6a（要回應） Zeche senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W6a（要回應） ziehen lassen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w004 W8a zornig emoji：😠 已被「wütend」用過（de_used_emoji.txt）
- w005 W6d（要回應） zu guter Letzt senses：hints.pos 的 adv. 沒有出現在任何義項
- w006 W1（要回應） Zukünftige senses[1]：與 given 不同的欄位：gender、sg_only（別的義項符合；確認是不是該拆的義項）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Wochenstunden given.plural_only＝True，建議 False（A：Duden 收有單數 die Wochenstunde（每週一小時課），複數 Wochenstunden，不是僅複數名詞）

## B 的 issue（{'applied': 20}）；要注意的：
- 無

## A 沒把握的值（I3）
- Wetterextrem senses[0].gender：給定為空，自補 n.（das Extrem）
- Wirtsehepaar senses[0].plural：給定為空，自補 n.、複數 Wirtsehepaare
- wissenschaftlich senses[0].comp：偶見比較級，視為不可比較填 null
- Würstchen-Kunde senses[0].zh：罕見的戲稱複合字，依 Kunde（知識）解為香腸知識
