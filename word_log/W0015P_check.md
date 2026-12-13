P_CHECK_ID: cf769d92d20631e2

# P 檢查：W0015

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，8 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W7a Punkt senses[0]：可能是大陸用語：項目
- w002 W6a（要回應） Rezept senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W1（要回應） Rock senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w004 W1（要回應） Salsa senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w005 W8a schenken emoji：🎁 已被「Geschenk」用過（de_used_emoji.txt）
- w006 W6a（要回應） Schloss senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w007 W6d（要回應） Seht mal senses：hints.pos 的 v. 沒有出現在任何義項
- w008 W6d（要回應） selbst senses：hints.pos 的 part. 沒有出現在任何義項

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Rösti given.plural_only＝True，建議 False（A：Duden 收 die Rösti（陰性單數，瑞士），一般不視為僅有複數、B：瑞士標準德語可用 die Rösti 指一份薯餅，並非僅有複數）

## B 的 issue（{'applied': 35, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- Rösti senses[0].plural_only：照 given 寫成僅複數，但通常當陰性單數用
- Salsa senses[1].plural：騷莎舞／騷莎音樂的複數不確定，寫 null
- Quadratmeter senses[0].gender：Duden 寫 der，也可用 das，所以兩個都列
- segeln senses[0].forms.perf：hat 與 ist 都有人用，取 ist
- Silvester senses[0].plural：照 given 寫，實際上很少用複數
