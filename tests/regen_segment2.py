#!/usr/bin/env python3
"""重產第 ② 段的預期輸出（T9001P.json、T9001F.json、T9001P_check.json）。
規則檔、paradigm、基準檔改了之後才需要跑；跑完一定要逐筆看 git diff，確認每個差異都是預期的，再提交。
執行（在 de-words/a4/ 底下）：python3 -I tests/regen_segment2.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_de_segment2 as T   # noqa: E402

p, _, pc = T.pcheck()
c = T.load("T9001C.json")                        # 決定檔的 p_check_id 跟著 P_CHECK_ID 改（規則檔一改就會變）
c["p_check_id"] = pc["p_check_id"]
with open(os.path.join(T.FIX, "T9001C.json"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write(json.dumps(c, ensure_ascii=False, indent=1) + "\n")
T.C["p_check_id"] = pc["p_check_id"]
f, rep = T.run_c()
if not rep["ok"]:
    sys.exit(f"決定檔基準沒有通過：{rep['errors'][:3]}")
for name, text in (("T9001P.json", T.I.render_entries(p)), ("T9001F.json", T.I.render_entries(f)),
                   ("T9001P_check.json", T.I.dump(pc))):
    with open(os.path.join(T.FIX, name), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print("寫入", name)
