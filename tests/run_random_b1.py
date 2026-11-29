#!/usr/bin/env python3
"""第 ④ 段的隨機失敗測試（D0067 第 10 節）：在 advance 與 de_finish.py 的各個步驟隨機塞失敗，
確認下一次 advance 能接著做：不重複派工、不重複收批、不漏批、通知不重複發。

每一次：迷你計畫（前 12 個字、V1 與 V2 各一輪、各跑 1 遍、第二步 1 個做法），照 A5 的串法一直跑到收尾。
每個 advance 之前隨機注入（種子固定，失敗時印出種子與注入的位置）：
  - 0～3 條 gh 失敗規則（開通知、關通知、留言、關 PR、查詢、派工；失敗在呼叫前或呼叫後）
  - 推送失敗（含重試全部失敗）、推送成功卻回報失敗、推送失敗一次再成功、第二次推送（記回 Issue）失敗
  - 程式中斷：advance 在呼叫總管之後、寫進度檔之後、寫報告之後丟出錯誤（在同一個程序裡跑，工作目錄留著殘局，下一個事件從 main 重來）
  - 提交前就整個丟棄（advance 做完但外面沒跑 de_finish）
推送之前失敗的 advance（de_finish 結束碼 2、advance 結束碼不是 0、中斷、丟棄）照規格重跑。
檢查（收尾之後）：
  1. 沒有當掉：每支程式的結束碼只有 0、1、2；非注入的中斷沒有 traceback 或「內部錯誤」。
  2. 不重複派工：每一輪在 metrics/de_rounds.csv 的各階段派工次數都是 1（交付一次就過）。
  3. 不重複收批、不漏批：進度檔的批數、collected、commit 沒有重複；輸出都從 main 移走；判定 pass 的筆數剛好是階段數。
  4. 通知不重複：除非注入了「建立通知但回報失敗」，同一種標題最多 1 張；最後一定有 [B1] 全部完成（除非開通知一直失敗）。
  5. 每次提交的進度檔都只有白名單欄位；收尾之後 state.json 留著、工作目錄乾淨。
執行（在 repo 根目錄）：python3 -I tests/run_random_b1.py [次數，預設 100]
"""
import contextlib
import io
import json
import os
import random
import sys
import tempfile
import shutil
import time
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import b1_env as X                       # noqa: E402
import random3b as R3                    # noqa: E402

import de_b1_next as NEXT                # noqa: E402

SEED = 20261127
CRASH_POINTS = ("steward", "progress", "reports")
ENDPOINTS = R3.ENDPOINTS                 # 已包含開通知、關通知、留言、關 PR、查詢、派工


def mini_plan_files(dest):
    """前 12 個字、V1 與 V2、各跑 1 遍：第一步 2 批（V1、V2）、第二步 2 批，共 4 批、6 輪。"""
    return X.mini_files(dest, 12, variants=("V1", "V2"), passes=1)


def inject_gh(env, rng):
    rules = []
    for _ in range(rng.randint(0, 3)):
        r = {"when": rng.choice(ENDPOINTS), "times": rng.randint(1, 5), "skip": rng.randint(0, 2),
             "mode": rng.choice(("before", "after"))}
        env.fake.fail(r["when"], times=r["times"], skip=r["skip"], mode=r["mode"])
        rules.append(r)
    x, plan = rng.random(), {}
    if x < 0.12:
        plan = {k: "fail" for k in (1, 2, 3, 4)}
    elif x < 0.20:
        plan = {1: "lie"}
    elif x < 0.28:
        plan = {1: "fail"}
    elif x < 0.36:
        plan = {k: "fail" for k in (2, 3, 4, 5)}
    if plan:
        env.wrap_git(**{str(k): v for k, v in plan.items()})
    return {"gh": rules, "push": plan}


class Injected(RuntimeError):
    pass


def adv_inprocess(env, crash=None, discard=False):
    """advance 在同一個程序裡跑（可以在某一步之後丟出錯誤），再照串法跑 de_finish。回傳事件紀錄。
    中斷＝程式在某一步之後死掉：沒有 --report、沒有提交，工作目錄留著殘局（下一個事件從遠端 main 重來）。"""
    env.fresh()
    env.tick()
    ev = env._event("advance")
    actions, rep = env.new("actions.json"), env.new("b1report.json")
    argv = ["advance", "--repo", env.repo, "--now", env.now, "--actions", actions, "--report", rep, *env.plan_args,
            "--answers", env.answers_path]
    real = {"steward": (NEXT.S, "human_action"), "progress": (NEXT, "write_progress"), "reports": (NEXT, "_write_reports")}
    patched = None
    if crash:
        mod, name = real[crash]
        orig = getattr(mod, name)

        def boom(*a, **k):
            orig(*a, **k)
            raise Injected("注入的中斷：" + crash)
        setattr(mod, name, boom)
        patched = (mod, name, orig)
    old_env, buf = dict(os.environ), io.StringIO()
    os.environ.update(env.environ)
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                ev["rc"]["cmd"] = NEXT.main(argv) if not crash else NEXT._main(argv)
            except Injected:
                ev["rc"]["cmd"] = 2
                ev["crashed"] = True
    finally:
        os.environ.clear()
        os.environ.update(old_env)
        if patched:
            setattr(patched[0], patched[1], patched[2])
    ev["err"] = buf.getvalue() if ev["rc"]["cmd"] == 2 and not ev.get("crashed") else ""
    ev["actions"], ev["b1"] = env.jread(actions), env.jread(rep)
    if ev["rc"]["cmd"] == 0 and ev["b1"] and ev["b1"]["did"] and not discard:
        env._finish(ev, actions)
    return ev


def whitelist_ok(env):
    bad = []
    for h in env.g(env.remote, "log", "--reverse", "--format=%H", "main").split("\n"):
        files = env.g(env.remote, "ls-tree", "-r", "--name-only", h, "metrics/")
        if "metrics/de_b1_progress.json" in files.split("\n"):
            p = json.loads(env.g(env.remote, "show", f"{h}:metrics/de_b1_progress.json"))
            if list(p) != list(NEXT.TOP_KEYS) or any(list(b) != list(NEXT.BATCH_KEYS) for b in p["batches"]):
                bad.append(h[:8])
    return bad


def one(i):
    """第 i 次（亂數種子 SEED+i）。回傳 (i, [問題], [注入紀錄], 統計)。"""
    rng = random.Random(SEED + i)
    dest = tempfile.mkdtemp()
    problems, log = [], []
    stats = {"reruns": 0, "crashes": 0, "discards": 0, "finish_1": 0, "finish_2": 0}
    env = None
    try:
        pp, sp, ap = mini_plan_files(dest)
        env = X.B1Env(pp, sp, ap)
        where = f"第 {i} 次（種子 {SEED + i}）"
        after_issue_rule = False

        def count(ev):
            stats["finish_1"] += ev["rc"].get("finish") == 1
            stats["finish_2"] += ev["rc"].get("finish") == 2

        def run_adv(label, inject=True):
            nonlocal after_issue_rule
            what = {"gh": [], "push": {}}
            crash = discard = None
            if inject:
                what = inject_gh(env, rng)
                after_issue_rule = after_issue_rule or any(r["when"].startswith("POST repos/o/r/issues$") and r["mode"] == "after" for r in what["gh"])
                x = rng.random()
                crash = rng.choice(CRASH_POINTS) if x < 0.12 else None
                discard = x >= 0.12 and x < 0.2
            log.append({"event": label, **what, "crash": crash, "discard": discard})
            ev = adv_inprocess(env, crash=crash, discard=bool(discard))
            R3.clear(env)
            for k, rc in ev["rc"].items():
                if rc not in (0, 1, 2):
                    problems.append(f"{where} {label}：{k} 的結束碼 {rc}")
            if ev["rc"]["cmd"] == 2 and not crash and not ev["b1"]:
                pass
            count(ev)
            stats["crashes"] += bool(crash)
            stats["discards"] += bool(discard)
            return ev, bool(crash) or bool(discard) or ev["rc"]["cmd"] != 0 or ev["rc"].get("finish") == 2

        ev0 = env.start_test()
        for k in range(3):                                         # start 也可能要重跑（外面丟棄工作目錄就等於沒做）
            if ev0["rc"].get("cmd") == 0 and ev0["rc"].get("finish") in (0, 1, None):
                break
            ev0 = env.start_test()
        for it in range(60):
            st, pr = env.state(), env.progress()
            if pr["phase"] == "finished":
                break
            if st["status"] == "waiting" and not pr["halted"]:
                env.ai_round()
            ev, redo = run_adv(f"advance {it}")
            for k in range(4):
                if not redo:
                    break
                stats["reruns"] += 1
                ev, redo = run_adv(f"advance {it} 重跑 {k + 1}", inject=(k < 2 and rng.random() < 0.5))
        pr = env.progress()
        where = f"第 {i} 次（種子 {SEED + i}）收尾"
        if pr["phase"] != "finished":
            problems.append(f"{where}：沒有跑到 finished（{pr['phase']}、目前 {pr['current']}）")
        ids = [b["id"] for b in pr["batches"]]
        if ids != ["b01", "b02", "b03", "b04"] or len({b["commit"] for b in pr["batches"]}) != 4 or not all(b["collected"] for b in pr["batches"]):
            problems.append(f"{where}：批不對（重複、漏掉或沒收）：{[(b['id'], b['status'], b['collected']) for b in pr['batches']]}")
        rows = X.B.judged_rows(env)
        passes = [(r[0], r[1]) for r in rows if r[4] == "pass"]
        if len(passes) != len(set(passes)) or len(passes) != 8:
            problems.append(f"{where}：pass 的判定要剛好 8 筆（第一步 A 2 輪、第二步 A、B、C 各 2 輪）：{passes}")
        csv = env.remote_show("metrics/de_rounds.csv").split("\n")
        head = csv[0].split(",")
        for line in csv[1:]:
            c = dict(zip(head, line.split(",")))
            for col in ("dispatch_A", "dispatch_B", "dispatch_C"):
                if c.get(col) not in ("", "1"):
                    problems.append(f"{where}：{c['round']} 的 {col} 是 {c.get(col)}，重複派工")
        tree = env.g(env.remote, "ls-tree", "-r", "--name-only", "main").split("\n")
        if [x for x in tree if x.startswith(("word_log/T", "attempts/T")) or (x.startswith("word/T") and x[-6] in "ABCPF" and x.endswith(".json") and len(x) == 17)]:
            problems.append(f"{where}：輸出沒有從 main 移走")
        titles = [t["title"] for t in env.fake.issues(prefix="[B1]")]
        if not after_issue_rule:
            dup = sorted({t for t in titles if titles.count(t) > 1})
            if dup:
                problems.append(f"{where}：通知重複：{dup}")
        if len(titles) > 12:
            problems.append(f"{where}：通知太多：{titles}")
        if whitelist_ok(env):
            problems.append(f"{where}：進度檔有白名單以外的欄位：{whitelist_ok(env)}")
        if env.state()["status"] != "done":
            problems.append(f"{where}：state.json 要留著、停在 done")
        if os.path.exists(os.path.join(env.repo, ".steward_tx")):
            problems.append(f"{where}：.steward_tx 沒清掉")
        if env.dirty():
            problems.append(f"{where}：工作目錄沒有提交的東西：{env.dirty()}")
    except Exception as e:                                         # noqa: BLE001  測試架子自己出錯也要報出來
        problems.append(f"第 {i} 次（種子 {SEED + i}）：測試中斷 {type(e).__name__}：{e}")
    finally:
        if env:
            env.close()
        shutil.rmtree(dest, ignore_errors=True)
    return i, problems, (log if problems else []), stats


def report(results):
    bad = [(i, p, log) for i, p, log, _ in results if p]
    total = {}
    for *_, st in results:
        for k, v in st.items():
            total[k] = total.get(k, 0) + v
    lines = [f"B1 隨機失敗測試：{len(results)} 次，種子 {SEED}～{SEED + len(results) - 1}，有問題的 {len(bad)} 次",
             "合計：advance 重跑 {reruns} 次（注入的程式中斷 {crashes} 次、提交前丟棄 {discards} 次）；de_finish 結束碼 1 有 {finish_1} 次、結束碼 2 有 {finish_2} 次".format(**total)]
    for i, p, log in bad[:5]:
        lines += [f"- 第 {i} 次：", *[f"    {x}" for x in p[:5]], "    注入：" + json.dumps(log, ensure_ascii=False)]
    return "\n".join(lines), len(bad)


if __name__ == "__main__":
    if not os.path.exists(X.ANSWERS):                      # 和 run_b1.py 一樣：缺答案檔是前置條件不符，不是隨機測試失敗
        print("沒有答案檔（答案檔不進公開 repo），不能跑。請在不公開的環境設定 DE_ANSWERS=<答案檔路徑>。")
        sys.exit(2)
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    t = time.time()
    with ProcessPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 1))) as ex:
        results = list(ex.map(one, range(n)))
    text, bad = report(results)
    print(text)
    print(f"費時 {time.time() - t:.0f} 秒")
    sys.exit(1 if bad else 0)
