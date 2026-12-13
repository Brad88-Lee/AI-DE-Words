# A 檢查：W0028（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 5（其中要回應 3）
- 每字平均義項 1.05、平均中文 1.41

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Öko-Wellness-Bauernhof senses[0].gender：given 空白，照末成分 Bauernhof 補陽性
- Öko-Wellness-Bauernhof senses[0].plural：照 Bauernhöfe 推得
- Radiomoderator senses[0].plural：given 空白，照 Moderator 推得 Radiomoderatoren
- Oberschule senses[0].zh：各邦學制不同，譯成「中學」較籠統
- Paprikagemüse senses[0].zh：指甜椒做的蔬菜料理，譯「燉甜椒」不完全精確

## WARN（A 檢查）

- W6a（要回應） Pfund senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8a Portemonnaie emoji：👛 已被「Geldbörse」用過（de_used_emoji.txt）
- W6a（要回應） Prozess senses[1]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W6a（要回應） recht senses[2]：與 senses[0] 的詞性、形態完全相同（意思相關就該合併）
- W8b Rumänien emoji：國旗 🇷🇴 用在不是國名的字

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- 無
