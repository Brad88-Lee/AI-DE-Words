# F 檢查（例句）：E0021

- F 檢查 452 句：ERROR 0、WARN 5；F 有、P 沒有的 WARN 0 筆（D0208 R08）
- 要回應的 WARN：P 的 5 筆（fix 0、accept 5 中含 F 新出現的 0 組）；都由 de_example_issue.py c 照 F 的實際檢查驗過（D0221 BC03）


## D 檢查的完整報告

# 例句檢查報告：E0021F.json

- 輪次 E0021，階段 F，第 1 次；輪次檔 98 字 452 句；收到 98 字 452 句，其中 452 句格式對、做了內容檢查
- 結果：**PASS**；ERROR 0、WARN 5（其中 C 要回應 5）
- 錯誤簽章：none；規則檔版本 1；正規化第 1 版
- 每 100 句（分母是做了內容檢查的句數）：ERROR 0.0、WARN 1.11；整份的錯 0；lemmas 56105 位元組；輸出檔 127994 位元組
- 輪次檔核對：檔名、預期輪次、預期批次、來源、級別涵蓋、清冊
- 跨輪重複：查了 23 輪已收的 F、9472 句

| 級別 | 長度 | 句數 | 最少 | 最多 | 平均 |
|---|---|---|---|---|---|
| A2 | 短 | 113 | 3 | 7 | 4.74 |
| A2 | 中 | 226 | 8 | 10 | 8.66 |
| A2 | 長 | 113 | 11 | 14 | 12.05 |

| 範圍 | 收到字 | 應有句 | 檢查句 | ERROR | WARN |
|---|---|---|---|---|---|
| 1–25 | 25 | 112 | 112 | 0 | 0 |
| 26–50 | 25 | 112 | 112 | 0 | 0 |
| 51–75 | 25 | 116 | 116 | 0 | 0 |
| 76–98 | 23 | 112 | 112 | 0 | 5 |

## ERROR

- 無

## WARN（C 要逐筆回應）

- #2083 unterwegs sein｜E9m｜senses[0].examples[0]｜詞條的「sein」在 form 裡找不到一對一相像的字（可能缺了固定部件，例如 so … wie 少了 genauso，或用了別的字：Ski fahren 標成 fuhr … Rad；不規則的變化如 bin 對 sein 也會報，交 B）
- #2084 verabredet sein｜E9m｜senses[0].examples[0]｜詞條的「sein」在 form 裡找不到一對一相像的字（可能缺了固定部件，例如 so … wie 少了 genauso，或用了別的字：Ski fahren 標成 fuhr … Rad；不規則的變化如 bin 對 sein 也會報，交 B）
- #2084 verabredet sein｜E9m｜senses[0].examples[1]｜詞條的「sein」在 form 裡找不到一對一相像的字（可能缺了固定部件，例如 so … wie 少了 genauso，或用了別的字：Ski fahren 標成 fuhr … Rad；不規則的變化如 bin 對 sein 也會報，交 B）
- #2084 verabredet sein｜E9m｜senses[0].examples[2]｜詞條的「sein」在 form 裡找不到一對一相像的字（可能缺了固定部件，例如 so … wie 少了 genauso，或用了別的字：Ski fahren 標成 fuhr … Rad；不規則的變化如 bin 對 sein 也會報，交 B）
- #2084 verabredet sein｜E9m｜senses[0].examples[3]｜詞條的「sein」在 form 裡找不到一對一相像的字（可能缺了固定部件，例如 so … wie 少了 genauso，或用了別的字：Ski fahren 標成 fuhr … Rad；不規則的變化如 bin 對 sein 也會報，交 B）

## WARN（不需回應）

- 無

## 略過的檢查

- lemmas 的 w 不在字表的統計（沒有 --lexicon）
- 私有端的比對（D0208 R06：匯入 App 前做，不在公開端）
