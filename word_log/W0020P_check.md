P_CHECK_ID: 78aa2097de356a2a

# P 檢查：W0020

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，13 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W1（要回應） hängen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- w002 W6a（要回應） kontrollieren senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W8a lügen emoji：🤥 與同輪的「Lüge」重複
- w004 W6a（要回應） Messe senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w005 W6a（要回應） Mittel senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W6a（要回應） Mittel senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w007 W8a Mobiltelefon emoji：📱 已被「Handy」用過（de_used_emoji.txt）
- w008 W6a（要回應） Note senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W6a（要回應） Programm senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w010 W6a（要回應） Programm senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w011 W6a（要回應） Rad senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w012 W6a（要回應） Reinigung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w013 W1（要回應） Rind senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Mineralwasser given.sg_only＝True，建議 'Mineralwässer'（A：Duden 列有複數 Mineralwässer（指不同種類的礦泉水），但日常幾乎只用單數，照鎖定值寫 null、B：日常多用單數，但指不同種類的礦泉水時可用複數 Mineralwässer）

## B 的 issue（{'applied': 39, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- privat senses[0].comp：privat 一般視為不可比較，comp、sup 寫 null；口語偶見 privater
- plötzlich senses[0].comp：視為不可比較，comp、sup 寫 null
- leihen senses[1].refl：借入用 sich（Dat）etwas leihen；不確定 sich 是否應標可省略
- Hauptstadt senses[0].parts：Haupt 不在字表，拆分沒把握
