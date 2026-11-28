#!/usr/bin/env python3
"""第 ③a 段的本機實跑（D0041 5-4）：用 T9001 模擬一整輪，含 A 失敗重作、一次短暫停與恢復、C 的救援。
真的用命令列跑第 ①、② 段的程式；repo、PR、暫存產物都在暫存資料夾裡，跑完就刪。
印出每一步的結果、jobs.md、最後的 state.json、F 後寫出的檔。在真的 GitHub 上跑要等 A5、A6。
執行（在 de-words/a4/ 底下）：python3 -I tests/run_segment3a.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seg3a_env as E   # noqa: E402

env = E.Env()
try:
    print("## 每一步\n")
    for what, verdict, where in E.scenario_54(env):
        print(f"- {what}\n    → verdict {verdict}；{where}")
    print("\n## jobs.md\n")
    print(env.jobs())
    print("## 最後的 state.json\n")
    print(env.text("state.json"))
    print("## F 後寫出的檔\n")
    for rel in E.BASELINE_FILES:
        print(f"### {rel}\n")
        print(env.text(rel))
    print("## 工作目錄裡的檔\n")
    for base, _, names in sorted(os.walk(env.repo)):
        for n in sorted(names):
            p = os.path.join(base, n)
            print(f"- {os.path.relpath(p, env.repo)}（{os.path.getsize(p)} 位元組）")
finally:
    env.close()
