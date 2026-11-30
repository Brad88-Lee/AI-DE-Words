#!/usr/bin/env python3
"""第 ③b 段的隨機失敗測試（D0052 6-3）。test_de_segment3b.py 與 run_random3b.py 共用。

每一次：照 seg3b_env.ROUND_EVENTS 跑 T9001 一整輪；每個事件之前隨機挑幾種 gh 呼叫或推送讓它失敗，
跑完照規格重跑同一個事件（推送之前失敗的才要重跑），再把收尾沒做完的事收乾淨（sweep）。
檢查三件事（對應三種擋合併）：
  1. 沒有當掉：每支程式的結束碼只有 0、1、2，沒有 traceback。
  2. 遠端的 state.json 永遠讀得出來；同一個 PR 的同一版只被判定一次（metrics/de_prs.csv）。
  3. 重跑之後會收斂：交付的 PR 都關了、狀態只前進一次（判定結果剛好是 fail 3、pass 3）、最後 done、
     自我觸發的 hop 不超過 2、同一個 hop 只派一次、[短暫停] 通知最多 4 張（不去重，D0062 之後收緊）、
     工作目錄乾淨。
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seg3b_env as B     # noqa: E402

SEED = 20261125
ENDPOINTS = (r"POST repos/o/r/issues$", r"PATCH repos/o/r/issues/\d+$", r"POST repos/o/r/issues/\d+/comments$",
             r"PATCH repos/o/r/pulls/\d+$", r"GET repos/o/r/pulls/\d+$",
             r"GET repos/o/r/issues$", r"GET repos/o/r/issues/\d+/comments$", r"/dispatches$")


def inject(env, rng):
    """隨機挑 0～3 條 gh 失敗規則、可能讓第 1、2 次推送失敗或謊報。回傳注入了什麼（失敗時印出來）。"""
    rules = []
    for _ in range(rng.randint(0, 3)):
        r = {"when": rng.choice(ENDPOINTS), "times": rng.randint(1, 5), "skip": rng.randint(0, 2),
             "mode": rng.choice(("before", "after"))}
        env.fake.fail(r["when"], times=r["times"], skip=r["skip"], mode=r["mode"])
        rules.append(r)
    x, plan = rng.random(), {}
    if x < 0.12:                                   # 第一次推送（含重試）全部失敗 → 結束碼 2，事件要重跑
        plan = {k: "fail" for k in (1, 2, 3, 4)}
    elif x < 0.20:                                 # 推送成功卻回報失敗
        plan = {1: "lie"}
    elif x < 0.28:                                 # 推送失敗一次，重試成功
        plan = {1: "fail"}
    elif x < 0.36:                                 # 第一次推送成功，記回 Issue 的第二次推送（含重試）全部失敗 → 結束碼 1
        plan = {k: "fail" for k in (2, 3, 4, 5)}
    delete = {}
    if rng.random() < 0.12:                        # 刪分支的推送（git，D0097 S03）前幾次失敗：超過重試次數就是結束碼 1
        delete = {k: "fail" for k in range(1, rng.randint(1, 5) + 1)}
    if plan or delete:
        env.wrap_git(del_plan=delete, **{str(k): v for k, v in plan.items()})
    return {"gh": rules, "push": plan, "delete": delete}


def clear(env):
    env.fake.set(fail=[], fail_idx={})
    env.unwrap_git()


def needs_rerun(ev):
    """推送之前就失敗（不做任何外部動作）的事件：de_finish 結束碼 2，或入口的 pr-gate、pr-json 結束碼 2。"""
    if ev is None:
        return False
    rc = ev["rc"]
    return rc.get("finish") == 2 or rc.get("gate") == 2 or rc.get("pr_json") == 2


def check_event(ev, where, problems):
    if ev is None:
        return
    for k, rc in ev["rc"].items():
        if rc not in (0, 1, 2):
            problems.append(f"{where}：{k} 的結束碼 {rc}")
    if "Traceback" in (ev.get("err") or "") or "內部錯誤" in (ev.get("err") or ""):
        problems.append(f"{where}：程式當掉：{ev['err'][-300:]}")
    for s in (ev.get("report") or {}).get("steps", []):
        if "內部錯誤" in s["detail"]:
            problems.append(f"{where}：{s['step']} 內部錯誤：{s['detail']}")


def check_remote(env, where, problems):
    try:
        env.state()
    except (ValueError, RuntimeError) as e:
        problems.append(f"{where}：遠端的 state.json 讀不出來：{e}")
    rows = B.judged_rows(env)
    keys = [(r[2], r[3]) for r in rows if r[3] != "*"]
    if len(keys) != len(set(keys)):
        problems.append(f"{where}：同一版判定了兩次：{rows}")


def one(i):
    """第 i 次（亂數種子 SEED+i）。回傳 (i, [問題], [注入紀錄])。"""
    rng = random.Random(SEED + i)
    env = B.Env3b()
    problems, log = [], []
    stats = {"finish_1": 0, "finish_2": 0, "gate_2": 0, "reruns": 0, "sweep_events": 0}

    def count(ev):
        if ev:
            stats["finish_1"] += ev["rc"].get("finish") == 1
            stats["finish_2"] += ev["rc"].get("finish") == 2
            stats["gate_2"] += ev["rc"].get("gate") == 2
    try:
        for j, (kind, stage, out) in enumerate(B.ROUND_EVENTS):
            where = f"第 {i} 次（種子 {SEED + i}）事件 {j} {kind} {stage or ''}"
            what = inject(env, rng)
            log.append({"event": j, **what})
            ev, how = B.run_event(env, kind, stage, out)
            clear(env)
            check_event(ev, where, problems)
            count(ev)
            check_remote(env, where, problems)
            for k in range(3):                     # 推送之前就失敗：照規格重跑同一個事件（重跑也可能再失敗）
                if not needs_rerun(ev):
                    break
                if k < 2:
                    log.append({"event": j, "rerun": k + 1, **inject(env, rng)})
                ev = B.rerun(env, how)
                clear(env)
                stats["reruns"] += 1
                check_event(ev, where + f"（重跑 {k + 1}）", problems)
                count(ev)
            for ev3 in B.sweep(env):
                stats["sweep_events"] += 1
                check_event(ev3, where + "（收尾）", problems)
                count(ev3)
            check_remote(env, where + "（收尾後）", problems)
            if B.open_deliveries(env):
                problems.append(f"{where}：收尾之後還有開著的交付 PR：{B.open_deliveries(env)}")
        where = f"第 {i} 次（種子 {SEED + i}）整輪結束"
        st = env.state()
        verdicts = sorted(r[4] for r in B.judged_rows(env))
        if verdicts != ["fail"] * 3 + ["pass"] * 3:
            problems.append(f"{where}：判定結果 {verdicts}，應該是 fail 3、pass 3")
        if st["status"] != "done":
            problems.append(f"{where}：最後的狀態 {st['status']}／{st['pause_reason']}，應該是 done")
        sent = [(d["inputs"].get("pr"), d["inputs"].get("sha"), d["inputs"].get("hop", "0"))
                for d in env.dispatches(B.G.STEWARD_WORKFLOW)]
        if any(int(h) > 2 for _, _, h in sent):
            problems.append(f"{where}：hop 超過 2：{sent}")
        if len(sent) != len(set(sent)):                       # D0060 B01：同一個 PR、同一版、同一個 hop 只派一次
            problems.append(f"{where}：同一個 hop 派了不只一次：{sent}")
        if len(env.fake.issues(None, "[短暫停]")) > 4:                  # 不去重：最多到一次開通知的嘗試次數
            problems.append(f"{where}：[短暫停] 開了 {len(env.fake.issues(None, '[短暫停]'))} 張")
        if env.dirty():
            problems.append(f"{where}：工作目錄沒有提交的東西：{env.dirty()}")
    except Exception as e:                                       # noqa: BLE001  測試架子自己出錯也要報出來
        problems.append(f"第 {i} 次（種子 {SEED + i}）：測試中斷 {type(e).__name__}：{e}")
    finally:
        env.close()
    return i, problems, (log if problems else []), stats


def report(results):
    bad = [(i, p, log) for i, p, log, _ in results if p]
    total = {}
    for *_, st in results:
        for k, v in st.items():
            total[k] = total.get(k, 0) + v
    lines = [f"隨機失敗測試：{len(results)} 次，種子 {SEED}～{SEED + len(results) - 1}，有問題的 {len(bad)} 次",
             "合計：de_finish 結束碼 1 有 {finish_1} 次、結束碼 2 有 {finish_2} 次；pr-gate 結束碼 2 有 {gate_2} 次；"
             "重跑 {reruns} 次；收尾的事件 {sweep_events} 個".format(**total)]
    for i, p, log in bad[:5]:
        lines += [f"- 第 {i} 次：", *[f"    {x}" for x in p[:5]], "    注入：" + json.dumps(log, ensure_ascii=False)]
    return "\n".join(lines), len(bad)
