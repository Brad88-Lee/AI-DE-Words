# de_finalize 報告

- 輪次 W0001～W0056（56 輪），詞條 5566 個
- 覆蓋檔 sha256 `3c8f747a2f89bcb4950b4785dfd439a6bb5cc23c730d31198dd717a4ad1f360c`：items 27 筆、given 26 筆
- 成品 de_final.json sha256 `23155aadaddec7cf5d992b81341aaa5f261cfe3ecc7fc73841a46d309b4126f3`
- 輸入 121 個檔的總雜湊 `eab92636cc3180568401877f95785cf138493a514f84d659ffe2f6a1f8333160`（每個檔一行「sha256、兩個空格、路徑」，依路徑排序後串接再算；包含全部輪次檔、定稿、覆蓋檔，以及最後一節列的檔）
- 檢查：56 輪每一輪改之前、改之後各跑一次 F 階段檢查，沒有不能接受的 ERROR（原有的 ERROR 合計 0 個）

## 定稿的修改

- W0003 Frühstück：義項 1 plural：null → "Frühstücke"
- W0029 Stadtbummel：義項 1 plural：null → "Stadtbummel"
- W0029 Stadtrand：義項 1 plural：null → "Stadtränder"
- W0045 Beitritt：義項 1 plural：null → "Beitritte"
- W0050 Luftbrücke：義項 1 plural：null → "Luftbrücken"
- W0008 Begrüßung：義項 1 plural：null → "Begrüßungen"
- W0023 Berufskolleg：義項 1 plural：null → "Berufskollegs"
- W0024 Einkaufsbummel：義項 1 plural：null → "Einkaufsbummel"
- W0026 Kaiserdom：義項 1 plural：null → "Kaiserdome"
- W0027 Motorraum：義項 1 plural：null → "Motorräume"
- W0030 Stirn：義項 1 plural：null → "Stirnen"
- W0054 Umfeld：義項 1 plural：null → "Umfelder"
- W0012 Körperteil：義項 1 gender：["n"] → ["m"]
- W0022 Alzheimer：義項 1 gender：["n"] → ["m"]
- W0043 Virus：義項 1 gender：["m"] → ["n", "m"]
- W0043 Virus：義項 1 note："Duden 標準為 das Virus，口語多用 der" → "生醫專業用 das Virus；一般語境也可說 der Virus。"
- W0010 Fasching：義項 1 plural："Fasching" → "Faschinge"
- W0010 Fasching：義項 1 note："德國南部與奧地利用語" → "德國南部與奧地利用語；複數也可用 Faschings"
- W0027 Mobilität：義項 1 plural："Mobilitäten" → null
- W0035 feststehen：義項 1 forms.perf："ist festgestanden" → "hat festgestanden"
- W0035 feststehen：義項 1 note："德國北部多用 hat festgestanden" → "完成式一般用 hat festgestanden；南德、奧地利和瑞士也用 ist festgestanden。"
- W0036 gewöhnen：義項 1 forms.perf："hat gewöhnt gewöhnt" → "hat gewöhnt"
- W0036 gewöhnen：義項 2 forms.perf："hat gewöhnt gewöhnt" → "hat gewöhnt"
- W0015 Rösti：義項 1 gender：[] → ["f"]
- W0015 Rösti：義項 1 拿掉 plural_only（原 true）
- W0046 Eigeninitiative：義項 1 plural：null → "Eigeninitiativen"
- W0044 zwingen：加第 2 個義項

## 鎖定值的更正（只用在檢查，輪次檔不動）

- W0003 Frühstück：given：{"gender": ["n"], "sg_only": true} → {"gender": ["n"], "plural": "Frühstücke"}
- W0029 Stadtbummel：given：{"gender": ["m"], "sg_only": true} → {"gender": ["m"], "plural": "Stadtbummel"}
- W0029 Stadtrand：given：{"gender": ["m"], "sg_only": true} → {"gender": ["m"], "plural": "Stadtränder"}
- W0045 Beitritt：given：{"gender": ["m"], "sg_only": true} → {"gender": ["m"], "plural": "Beitritte"}
- W0050 Luftbrücke：given：{"gender": ["f"], "sg_only": true} → {"gender": ["f"], "plural": "Luftbrücken"}
- W0008 Begrüßung：given：{"gender": ["f"], "sg_only": true} → {"gender": ["f"], "plural": "Begrüßungen"}
- W0023 Berufskolleg：given：{"gender": ["n"], "sg_only": true} → {"gender": ["n"], "plural": "Berufskollegs"}
- W0024 Einkaufsbummel：given：{"gender": ["m"], "sg_only": true} → {"gender": ["m"], "plural": "Einkaufsbummel"}
- W0026 Kaiserdom：given：{"gender": ["m"], "sg_only": true} → {"gender": ["m"], "plural": "Kaiserdome"}
- W0027 Motorraum：given：{"gender": ["m"], "sg_only": true} → {"gender": ["m"], "plural": "Motorräume"}
- W0030 Stirn：given：{"gender": ["f"], "sg_only": true} → {"gender": ["f"], "plural": "Stirnen"}
- W0054 Umfeld：given：{"gender": ["n"], "sg_only": true} → {"gender": ["n"], "plural": "Umfelder"}
- W0012 Körperteil：given：{"gender": ["n"], "plural": "Körperteile"} → {"gender": ["m"], "plural": "Körperteile"}
- W0022 Alzheimer：given：{"gender": ["n"]} → {"gender": ["m"]}
- W0043 Virus：given：{"gender": ["m"], "plural": "Viren"} → {"gender": ["n", "m"], "plural": "Viren"}
- W0010 Fasching：given：{"gender": ["m"], "plural": "Fasching"} → {"gender": ["m"], "plural": "Faschinge"}
- W0027 Mobilität：given：{"gender": ["f"], "plural": "Mobilitäten"} → {"gender": ["f"], "sg_only": true}
- W0035 feststehen：given：{"sep": "fest", "forms": {"pres3": "steht fest", "pret": "stand fest", "perf": "ist festgestanden"}} → {"sep": "fest", "forms": {"pres3": "steht fest", "pret": "stand fest", "perf": "hat festgestanden"}}
- W0036 gewöhnen：given：{"forms": {"pres3": "gewöhnt", "pret": "gewöhnte", "perf": "hat gewöhnt gewöhnt"}, "refl_use": "some"} → {"forms": {"pres3": "gewöhnt", "pret": "gewöhnte", "perf": "hat gewöhnt"}, "refl_use": "some"}
- W0015 Rösti：given：{"plural_only": true} → {"gender": ["f"]}
- W0043 wundern：given：{"forms": {"pres3": "wundert", "pret": "wunderte", "perf": "hat gewundert"}, "refl_use": "only"} → {"forms": {"pres3": "wundert", "pret": "wunderte", "perf": "hat gewundert"}, "refl_use": "some"}
- W0033 befinden：given：{"forms": {"pres3": "befindet", "pret": "befand", "perf": "hat befunden"}, "refl_use": "only"} → {"forms": {"pres3": "befindet", "pret": "befand", "perf": "hat befunden"}, "refl_use": "some"}
- W0045 Besatzung：given：{"gender": ["f"], "sg_only": true} → {"gender": ["f"]}
- W0031 Wirtschaft：given：{"gender": ["f"], "sg_only": true} → {"gender": ["f"]}
- W0033 Aussprache：given：{"gender": ["f"], "sg_only": true} → {"gender": ["f"]}
- W0050 Kondition：given：{"gender": ["f"], "sg_only": true} → {"gender": ["f"]}

## 套用之後新增的 WARN（不擋，要人看）

- 無

## 輪次檔、定稿以外的輸入

- `de_paradigm.json` `cf0b7ed9b8f5768e6b0461cce5b3b503291ce6bdef2b06a32a40f92d6272a166`
- `de_used_emoji.txt` `e0a935dd0115d161eee5b9fb77f1e50048a0e90417cc0fda3cd961b71b733810`
- `de_word_index.json` `804c6b5ac2330351e7dd2fa6a8f017102f116ccc2d98cfeca456a722f9884a96`
- `scripts/de_check_rules.json` `ad95f9043c15a29bd62fddf29a034a5864d78dff20b563ce1dddba8880b7b149`
- `scripts/de_check_word.py` `b04b847335eb497c86e6fda7fb38b8f9473d8fb3e48db06dd963fab2df455d45`
- `scripts/de_finalize.py` `ced5fabd5c5849f156425473e94490113f6a50c58cbef238ddc37228a314f543`
- `scripts/de_schema.py` `934b6eb4e99b6e39ddd19eca719c24e19136c3dae5f6c974ebfc501cf7ab73b8`
- `scripts/de_taiwan_terms.py` `4b4699fbb0729f8d5b55a840005c276590f92a147452bee1181d66740bcd5c80`
- `（覆蓋檔）` `3c8f747a2f89bcb4950b4785dfd439a6bb5cc23c730d31198dd717a4ad1f360c`
