P_CHECK_ID: 63d6c09b7d785fd2

# P 檢查：W0017

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，8 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W6a（要回應） überfliegen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w002 W1（要回應） übersetzen senses[1]：與 given 不同的欄位：forms.pres3、forms.perf（別的義項符合；確認是不是該拆的義項）
- w003 W6a（要回應） verabschieden senses[2]：與 senses[1] 的詞性、形態完全相同（意思相關就該合併）
- w004 W8a verbieten emoji：🚫 已被「verboten」用過（de_used_emoji.txt）
- w005 W6d（要回應） viele senses：hints.pos 的 num. 沒有出現在任何義項
- w006 W6a（要回應） Viertel senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w007 W6a（要回應） vorspielen senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- w008 W1（要回應） Wäsche senses[0]：與 given 不同的欄位：plural（別的義項符合；確認是不是該拆的義項）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Wäsche given.plural＝'Wäschen'，建議 None（A：衣物義通常不可數，Wäschen 只用在「洗滌」義；hints.sg_only 也顯示來源有不同說法）

## B 的 issue（{'applied': 32, 'uncertain': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- wahnsinnig senses[0].comp：比較級 wahnsinniger／am wahnsinnigsten 少用，不確定是否該視為不可比較
- texten senses[0].zh：口語「傳訊息」義未收，不確定 Duden 是否已收
- verschiedene senses[0].comp：「各種的」義不可比較，填 null
- Überraschungsparty senses[0].plural：given 沒給，自己補 Überraschungspartys
