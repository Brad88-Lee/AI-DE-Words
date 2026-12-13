P_CHECK_ID: 640dc56121d6ceb0

# P 檢查：W0021

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，8 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W1（要回應） schaffen senses[1]：與 given 不同的欄位：forms.perf（別的義項符合；確認是不是該拆的義項）
- w002 W6a（要回應） Sendung senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w003 W6a（要回應） Stück senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w004 W6a（要回應） surfen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w005 W6a（要回應） Umzug senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w006 W6a（要回應） unterhalten senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- w007 W6a（要回應） verletzen senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- w008 W1（要回應） Volleyball senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Service given.sg_only＝True，建議 False（B：泛稱服務時多用單數，分項指不同服務時則可用複數 Services）

## B 的 issue（{'applied': 34, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- verschieden senses[0].comp：不確定 verschieden 是否視為可比較，暫填 null
- total senses[0].comp：total 一般不比較，暫填 null
- sauer senses[0].attr：定語字幹 saur（saure Milch），不確定是否需要填
- Ski senses[0].plural：照 given 寫 Ski，另有 Skier
