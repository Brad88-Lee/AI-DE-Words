# de_finalize 報告

- 輪次 W0001～W0056（56 輪），詞條 5566 個
- 覆蓋檔 sha256 `d23f7bfefc1d7d37d05905474ed5944ce7a1cc4b87dc9ab07f3ab37bbf067f8e`：items 27 筆、given 26 筆
- 成品 de_final.json sha256 `23155aadaddec7cf5d992b81341aaa5f261cfe3ecc7fc73841a46d309b4126f3`
- 檢查：22 輪改之前、改之後各跑一次 F 階段檢查，沒有新增的 ERROR（原有的 ERROR 合計 0 個）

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
