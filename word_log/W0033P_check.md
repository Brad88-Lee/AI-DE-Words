P_CHECK_ID: 9e98f88b25a2b7b9

# P 檢查：W0033

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，15 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W1（要回應） Aussprache senses[1]：與 given 不同的欄位：sg_only（別的義項符合；確認是不是該拆的義項）
- w002 W6a（要回應） ausstellen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W8a Bau emoji：🏗️ 已被「bauen」用過（de_used_emoji.txt）
- w004 W1（要回應） Bau senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w005 W6a（要回應） behandeln senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W6a（要回應） behandeln senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w007 W6a（要回應） bemerken senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w008 W6a（要回應） berechnen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W6a（要回應） beschäftigen senses[3]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- w010 W6a（要回應） Besprechung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w011 W6a（要回應） betrügen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w012 W6a（要回應） Blitz senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w013 W6a（要回應） Botschaft senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w014 W1（要回應） brechen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- w015 W6a（要回應） brennen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## 疑義（d###，3 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Bau given.plural＝'Bauten'，建議 'Bauten'（A：hints 標了 sg_only；表示「建造」時沒有複數，Bauten 只用於「建築物」，所以兩個義項拆開）
- d002（要回應） befinden given.refl_use＝'only'，建議 'some'（B：位於或處於時用反身形式，但 für schuldig befinden 等常見固定搭配不需要反身代名詞。）
- d003（要回應） bemühen given.refl_use＝'only'，建議 'some'（B：努力時用 sich bemühen，請別人費心的 jemanden bemühen 等用法可不帶反身代名詞。）

## B 的 issue（{'applied': 33, 'given': 2}）；要注意的：
- 無

## A 沒把握的值（I3）
- Bedarf senses[0].plural：Duden 列有少用的複數 Bedarfe，這裡寫 null
- Betreuung senses[0].plural：複數 Betreuungen 少用，寫 null
- befriedigend senses[0].comp：不確定是否常見比較級
- blind senses[0].comp：填 null，不確定 Duden 是否列為可比較
- begrenzt senses[0].comp：填 null，不確定是否可比較
