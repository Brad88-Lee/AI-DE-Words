P_CHECK_ID: ea32404dcd18e52b

# P 檢查：W0022

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，12 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W6a（要回應） wählen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w002 W1（要回應） Wettbewerb senses[1]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w003 W6a（要回應） abnehmen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w004 W6a（要回應） abnehmen senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w005 W6a（要回應） Absatz senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W1（要回應） Absatz senses[2]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）
- w007 W6d（要回應） all senses：hints.pos 的 pron. 沒有出現在任何義項
- w008 W6a（要回應） ausdrücken senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w009 W6a（要回應） ausfallen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w010 W6a（要回應） ausfallen senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w011 W6a（要回應） ausfallen senses[3]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w012 W6a（要回應） Ausschnitt senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Alzheimer given.gender＝['n']，建議 ['m']（A：Duden 列為 der Alzheimer（Alzheimerkrankheit 的簡稱），陽性、B：疾病簡稱的常用詞形是陽性的 der Alzheimer，鎖定值只列了中性）

## B 的 issue（{'applied': 33, 'given': 1, 'uncertain': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- Auswahlkasten senses[0].zh：教材用語，指練習中供選字的框，中文譯法沒把握
- ausgezeichnet senses[0].comp：Duden 通常不比較，故填 null
- Aus-alt-mach-neu-Markt senses[0].zh：教材自創詞，譯法沒把握
