# A 檢查：W0045（ATTEMPT 1，第 1 次嘗試）

- 結果：通過。輪次檔 100 字；ERROR 0、WARN 2（其中要回應 2）
- 每字平均義項 1.07、平均中文 1.89

## 沒有內容的字（已列待補，B 不用提 issue）

- 截斷補的佔位：無
- 內容錯換成佔位：無
- A 自己回 error：無

## A 沒把握的值（unsure，請 B 優先看）

- Berufsfindungstest senses[0].plural：Test 的複數 Tests、Teste 都有，取較常見的 Tests
- augenblicklich senses[0].comp：視為不可比較，comp、sup 寫 null
- barrierefrei senses[0].comp：Duden 少見比較級，寫 null
- Ausbildungsleiter senses[0].fem：自己補陰性形 Ausbildungsleiterin

## WARN（A 檢查）

- W6d（要回應） außer Haus senses：hints.pos 的 adv. 沒有出現在任何義項
- W3b（要回應） Bienenstock senses[0].plural：複合字的複數應以末成分 Stock 的複數「Stock」結尾：Bienenstöcke

## hints_dropped（A 沒採用的提示）

- 無

## 回報檔的 WARN

- S12w außer Haus senses[0].pos：unsure[4]：path 在 A 裡指不到
