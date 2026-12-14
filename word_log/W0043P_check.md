P_CHECK_ID: 18d6db15a81a628c

# P 檢查：W0043

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，17 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W1（要回應） Verwaltung senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w002 W1（要回應） Wahl senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w003 W1（要回應） Weiterbildung senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w004 W1（要回應） Werbung senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w005 W6a（要回應） Wert senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W6a（要回應） Wert senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w007 W6d（要回應） weshalb senses：hints.pos 的 conj. 沒有出現在任何義項
- w008 W6a（要回應） wirken senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W1（要回應） wundern senses[1]：與 given 不同的欄位：refl_use（別的義項符合；確認是不是該拆的義項）
- w010 W6a（要回應） Zeichen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w011 W6a（要回應） Zugang senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w012 W6a（要回應） zugänglich senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w013 W6a（要回應） zugänglich senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w014 W6a（要回應） zugehen senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- w015 W6d（要回應） zukünftig senses：hints.pos 的 adv. 沒有出現在任何義項
- w016 W6a（要回應） zusammenfassen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w017 W6a（要回應） Zuschlag senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## 疑義（d###，2 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Virus given.gender＝['m']，建議 ['n', 'm']（A：Duden 標準為 das Virus，der Virus 為口語用法；已照 given 寫 m，並在 note 說明、B：生物與醫療語境通常用中性 das Virus，鎖定值只有陽性而漏了最常用的性別。）
- d002（要回應） wundern given.refl_use＝'only'，建議 'some'（B：sich wundern 表示感到意外，但 Das wundert mich 表示某事使人意外，這是不帶反身代名詞的常見用法。）

## B 的 issue（{'applied': 25, 'given': 2}）；要注意的：
- 無

## A 沒把握的值（I3）
- verwandt senses[0].comp：Duden 未給比較級，按不可比較寫 null
- vordere senses[0].comp：本身含比較意味，寫 null，最高級 vorderste 寫在 note
- Wirklichkeit senses[0].plural：Duden 有複數 Wirklichkeiten，但很少用
