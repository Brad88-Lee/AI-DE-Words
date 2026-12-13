P_CHECK_ID: 88d54956a006f8c1

# P 檢查：W0012

決定檔頂層的 p_check_id 要照抄上面那一行的值。

## F 會擋的（e###，0 筆；不處理 F 就會失敗）
- 無

## WARN（w###，2 筆；標「要回應」的要在 warn_views 逐筆回應）
- w001 W8a Kamera emoji：📷 已被「Fotoapparat」用過（de_used_emoji.txt）
- w002 W6a（要回應） Kostüm senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）

## 疑義（d###，1 筆；標「要回應」的要在 doubt_views 逐筆回應）
- d001（要回應） Körperteil given.gender＝['n']，建議 ['n', 'm']（B：身體部位義有中性和陽性用法，鎖定值只列了中性）

## B 的 issue（{'applied': 14, 'given': 1}）；要注意的：
- 無

## A 沒把握的值（I3）
- Kontakt senses[0].zh：「聯絡人」為補充意思，常用度依判斷排序
- Körperteil senses[0].gender：Duden 另列陽性，照 given 只寫 n
- Karneval senses[0].note：複數 Karnevale 的使用頻率不確定
