# de_app_export 報告

- 詞條 5566 個、義項 6265 個；輪次 W0001～W0056（56 輪）
- 匯入檔 de_app_import.json sha256 `a807e63800b73d4e213f4190f8286991d66636fabcbedafac90e0c4f8ba4bc71`（1411449 位元組）
- 輸入 `final/de_final.json` sha256 `a41fcae88b441e6661c368c7f230187f68a636854d2ebb62b06ea990ccdcc11d`
- 輸入 `de_word_index.json` sha256 `804c6b5ac2330351e7dd2fa6a8f017102f116ccc2d98cfeca456a722f9884a96`
- 程式 `scripts/de_app_export.py` sha256 `8256661c2ebb28055da88dc8a8f192b8963f93a7d558d943b267812210132505`
- 檢查：詞條不重複、全部字串是 NFC、詞條集合等於索引檔、成品的報告記的 sha256 等於成品

## 匯入後用來核對的數字

- 級別：A1 1787、A2 1323、B1 2456
- 每個詞條的義項數：1 個 4964 字、2 個 520 字、3 個 67 字、4 個 15 字
- 各詞性的義項數：n. 3591、v. 1373、adj. 708、adv. 300、prep. 49、pron. 45、conj. 44、interj. 44、affix 31、det. 28、phr. 26、part. 22、num. 4
- 名詞義項 3591 個，其中 plural 是 null 的 622 個
- emoji 不是 null 的 416 個、image_query 不是 null 的 1887 個
