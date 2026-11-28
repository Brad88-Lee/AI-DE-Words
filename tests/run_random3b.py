#!/usr/bin/env python3
"""第 ③b 段的隨機失敗測試，跑滿 200 次（D0052 6-3；亂數種子固定，失敗時印出種子與注入的位置）。
一次約 5～8 秒，兩個程序並行約 10～15 分鐘。單元測試裡只跑前 DE_RANDOM3B_N 次（預設 10）。
執行（在 de-words/a4/ 底下）：python3 -I tests/run_random3b.py [次數]
"""
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import random3b as R      # noqa: E402

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    t = time.time()
    with ProcessPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 1))) as ex:
        results = list(ex.map(R.one, range(n)))
    text, bad = R.report(results)
    print(text)
    print(f"費時 {time.time() - t:.0f} 秒")
    sys.exit(1 if bad else 0)
