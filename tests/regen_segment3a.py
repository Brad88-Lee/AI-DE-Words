#!/usr/bin/env python3
"""重產第 ③a 段的預期輸出（tests/fixtures/seg3a/expected/）：照 seg3a_env.scenario_54 跑 T9001 一整輪，把 F 後寫出的八種檔存下來。
規則檔、paradigm、T9001 的基準檔、或 de_round.py 的輸出格式改了之後才需要跑；跑完一定要逐筆看 git diff，確認每個差異都是預期的，再提交。
（de_files.csv 記的是各檔的 sha256，P_check 含 P_CHECK_ID，所以規則檔一改這兩處就會跟著變。）
執行（在 de-words/a4/ 底下）：python3 -I tests/regen_segment3a.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seg3a_env as E   # noqa: E402

env = E.Env()
try:
    E.scenario_54(env)
    if env.state()["status"] != "done":
        sys.exit(f"情境沒有走到定稿：{env.state()['status']}")
    os.makedirs(E.EXPECTED, exist_ok=True)
    for rel in E.BASELINE_FILES:
        with open(env.path(rel), "rb") as f:
            data = f.read()
        with open(os.path.join(E.EXPECTED, rel.replace("/", "__")), "wb") as f:
            f.write(data)
        print("寫入", rel.replace("/", "__"), len(data), "位元組")
finally:
    env.close()
