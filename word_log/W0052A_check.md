# A 檢查：W0052（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 3（其中要回應 1）
- 每字平均義項 1.03、平均中文 1.48

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- rückfragen senses[0].forms.pres3：rückfragen 多只用不定式與分詞，變位形式少見
- Scherben-Dienst senses[0].zh：非常見詞，依字面推測為清掃碎片的值勤
- Praxiszeit senses[0].zh：可指實習期間或診所看診時間，依教材語境推測
- Radiointerview senses[0].gender：given 為空，依 das Interview 推定中性

## WARN（A 檢查）

- W8b Russland emoji：國旗 🇷🇺 用在不是國名的字
- W8a salzen emoji：🧂 已被「Salz」用過（de_used_emoji.txt）
- W1（要回應） Schöne senses[1]：與 given 不同的欄位：gender（別的義項符合；確認是不是該拆的義項）

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w rechen senses[0].forms：unsure[0]：path 在 A 裡指不到
- S12w Schöne senses[1]：unsure[4]：path 不合語法（不能是 given）
