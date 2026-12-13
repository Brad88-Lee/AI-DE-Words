ROUND: W0018
STAGE: A
AGENT: claude
ATTEMPT: 1
OUTPUT: word/W0018A.json
GATE-A: PASS
MODEL: claude-opus-5-5
REPORTED_AT: 2026-12-14T00:21:09+08:00
---
100 字全部完成，自檢 ERROR 0，WARN 7（皆為刻意拆分的例外）。
wenden 求助義（sich an jn. wenden）多用 wandte/gewandt，故另立義項；ziehen「搬家」用 ist gezogen 另立，「es zieht 有穿堂風」意思無關另立。
zuwerfen「拋給」與「用力關上」、Artikel「文章／冠詞／商品」意思無關，分立義項。
wohl 的 adj. 用法罕見，未列。輪次檔沒有 parts，不分段。

```json
{"doubts":[{"word":"Zustand","path":"hints.sg_only","given":true,"suggest":"Zustände","reason":"hints 標 sg_only，但 Duden 有複數 Zustände，且 given.plural 已給 Zustände，照 given 寫"}],"unsure":[{"word":"Zahlenschlange","path":"senses[0].zh","reason":"教材用語，指數字接龍或一串數字，譯法沒有把握"},{"word":"Zürcher Geschnetzeltes","path":"senses[0].plural","reason":"菜名，視為無複數"},{"word":"wenden","path":"senses[1].forms.pret","reason":"wandte 與 wendete 皆可，取較常見的 wandte"},{"word":"wirklich","path":"senses[1].comp","reason":"形容詞義視為不可比較"}],"hints_dropped":[]}
```
