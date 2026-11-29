#!/usr/bin/env python3
"""第 ④ 段的本機實跑（D0067 第 10 節）：用真的 100 字樣本與答案檔、正式的計畫檔（8 個做法），
真的 git（本機的空遠端）、假的 gh，合成的交付，從 start 跑到收尾：第一步、排名、第二步、報告。

中途塞：
  V3 第 1 遍的第 1 輪：第 1 次交付有 ERROR（重作一次再過）
  V4 第 1 遍的第 1 輪：連續交截斷的輸出（第 3 次被收下，缺的字被佔位）
  V6 第 1 遍：交付造成的停止（noncount_limit）→ 記 0 分
  V7 第 1 遍：沒交（timeout_limit）→ 不算分，補跑
  V5 第 2 遍、V8 第 1 遍：改錯幾格、佔位
最後印出每個做法的分數、名單、花了幾個事件與幾秒；有任何一項不符就結束碼 1。
在真的 GitHub 上跑要等 A6。執行（在 repo 根目錄）：python3 -I tests/run_b1.py
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import b1_env as X                       # noqa: E402

sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import de_b1_next as NEXT                # noqa: E402

problems = []
expect = {}


def check(cond, what):
    if not cond:
        problems.append(what)
        print(f"  ✗ {what}")


def answer_values(answers):
    out = set()

    def walk(x):
        if isinstance(x, str):
            out.add(x)
        elif isinstance(x, (list, tuple)):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            for y in x.values():
                walk(y)
    walk(answers)
    return {v for v in out if len(v) >= 3}


def wrongable(env, rid, k):
    ws = [w["word"] for w in env.round_words(rid)]
    return [w for w in ws if w in env.answers and "gender" in env.answers[w]][:k]


def expected_lost(env, rid, wrong):
    """這一輪改錯那幾個字之後，對答案該有的錯＋多報格數（直接用檢查程式算，不靠這支腳本猜）。"""
    words = env.round_words(rid)
    g = X.D.check_answers(X.synth_entries(words, env.answers, wrong), env.answers, [w["word"] for w in words])["groups"]["全部欄位"]
    return g["wrong"] + g["extra"] + g["unscored"]


def batch_of(pr, rid):
    return next(b for b in pr["batches"] if rid in b["rounds"])


def main():
    if not os.path.exists(X.ANSWERS):
        print("沒有答案檔（答案檔不進公開 repo），不能跑。請在不公開的環境設定 DE_ANSWERS=<答案檔路徑>。")
        return 2
    t0 = time.time()
    env = X.B1Env()
    plan = env.plan
    print(f"樣本 {plan['sample']['count']} 字，做法 {[v['id'] for v in plan['variants']]}")
    env.start_test()
    done_script = set()
    events, stuck = 0, 0
    for _ in range(600):
        st, pr = env.state(), env.progress()
        if pr["phase"] == "finished":
            break
        if st["status"] == "waiting" and not pr["halted"]:
            b = batch_of(pr, st["round"])
            key = (b["variant"], b["pass"], b["step"], b["id"])
            first = st["round"] == b["rounds"][0]
            if first and b["step"] == 1 and b["pass"] == 1 and key not in done_script and not b["rerun_of"]:
                done_script.add(key)
                if b["variant"] == "V3":                              # 第 1 次交付有 ERROR
                    ents = json.loads(env.good_out("A", st["round"]))
                    del ents[0]["topics"]
                    n = env.open_pr("A", out=X.a_text(ents))
                    env.event_pr(n)
                    events += 1
                elif b["variant"] == "V4":                            # 截斷：連續 3 次缺最後 2 個字（25 字的 8%）
                    for _i in range(3):
                        ents = json.loads(env.good_out("A", st["round"]))[:-2]
                        n = env.open_pr("A", out=X.a_text(ents))
                        env.event_pr(n)
                        events += 1
                elif b["variant"] == "V6":
                    env.force_stop("noncount_limit")
                    env.adv()
                    events += 1
                    continue
                elif b["variant"] == "V7":
                    env.force_stop("timeout_limit")
                    env.adv()
                    events += 1
                    continue
            if first and b["step"] == 1:
                env.minutes[st["round"]] = {"V1": 7, "V2": 6, "V3": 4, "V4": 3, "V5": 8, "V6": 9, "V7": 12, "V8": 11}.get(b["variant"], 5)
                if b["variant"] == "V5" and b["pass"] == 2:
                    env.wrong[st["round"]] = wrongable(env, st["round"], 3)
                    expect["V5"] = expected_lost(env, st["round"], env.wrong[st["round"]])
                if b["variant"] == "V8" and b["pass"] == 1:
                    env.holes[st["round"]] = [w["word"] for w in env.round_words(st["round"])][:4]
            before = len(env.events)
            env.ai_round()
            events += len(env.events) - before
        ev = env.adv()
        events += 1
        stuck = stuck + 1 if (not ev["b1"]["did"] and env.state()["status"] != "waiting") else 0
        if stuck > 3:
            check(False, f"卡住了：{env.state()['round']} {env.state()['status']} {env.state().get('pause_reason')}")
            break
        if ev["rc"]["cmd"] != 0:
            check(False, f"advance 結束碼 {ev['rc']['cmd']}：{ev['err'][:200]}")
            break
    pr = env.progress()
    secs = time.time() - t0
    print(f"\n跑完：phase={pr['phase']}、{len(pr['batches'])} 批、{events} 個事件、{secs:.0f} 秒")
    check(pr["phase"] == "finished", "測試沒有跑到 finished")
    check(env.state()["status"] == "done", "收尾之後 state.json 要留著、停在 done")
    by = {}
    for b in pr["batches"]:
        by.setdefault((b["step"], b["variant"], b["pass"]), []).append(b)
    v6 = by[(1, "V6", 1)][0]
    check((v6["status"], v6["stop"]["reason"]) == ("zero", "noncount_limit"), f"V6 第 1 遍要是 zero：{v6['status']}")
    v7 = by[(1, "V7", 1)]
    check([b["status"] for b in v7] == ["void", "done"] and v7[1]["rerun_of"] == v7[0]["id"], f"V7 第 1 遍要補跑：{[b['status'] for b in v7]}")
    check(all(b["collected"] for b in pr["batches"]), "有批沒有收")
    check(not any(b["status"] in ("pending", "running") for b in pr["batches"]), "有批還在 pending／running")

    # 公開端：每一次提交的進度檔只有白名單欄位；沒有逐字對錯
    c = 0
    for h in env.g(env.remote, "log", "--reverse", "--format=%H", "main").split("\n"):
        r = env.g(env.remote, "show", f"{h}:metrics/de_b1_progress.json") if env.g(env.remote, "ls-tree", "--name-only", h, "metrics/") else None
        if r and "de_b1_progress.json" in env.g(env.remote, "ls-tree", "-r", "--name-only", h, "metrics/"):
            c += 1
            p = json.loads(r)
            check(list(p) == list(NEXT.TOP_KEYS) and all(list(b) == list(NEXT.BATCH_KEYS) for b in p["batches"]), f"提交 {h[:8]} 的進度檔有白名單以外的欄位")
    print(f"  檢查了 {c} 次提交的進度檔")
    tree = env.g(env.remote, "ls-tree", "-r", "--name-only", "main").split("\n")
    check(not [x for x in tree if re.match(r"word/T\d{4}[ABCPF]\.json$", x)], "輸出沒有從 main 移走")
    check(not [x for x in tree if x.startswith(("word_log/T", "attempts/T"))], "word_log／attempts 沒有清乾淨")
    rep_md, rep_js = env.remote_show("metrics/de_b1_report.md"), env.remote_show("metrics/de_b1_report.json")
    vals = answer_values(env.answers)
    leaked = sorted(v for v in vals if re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", rep_md + rep_js))
    check(not leaked, f"報告出現答案的值：{leaked[:5]}")
    rep = json.loads(rep_js)

    # 每個做法在每一步都有 2 個位置的分數（淘汰的除外）
    print("\n第一步名次：", " > ".join(rep["step1"]["order"]), "｜進第二步：", rep["step1"]["finalists"])
    print("| 做法 | 分數 | 位置分數 | 標記 |\n|---|---|---|---|")
    for v in rep["step1"]["variants"]:
        pos = [p["score"] for p in v["positions"]]
        flags = ("淘汰" if v["eliminated"] else "") + ("未完成" if v["incomplete"] else "")
        print(f"| {v['id']} | {v['score']:.1f} | {pos} | {flags} |")
        check(len(v["positions"]) == 2 and all(s is not None for s in pos), f"{v['id']} 的位置分數不齊：{pos}")
    v4 = next(b for b in rep["step1"]["batches"] if b["variant"] == "V4" and b["pass"] == 1)
    check(v4["placeholders"] == 2 and v4["tries"] == [3, 1, 1, 1], f"V4 截斷：placeholders={v4['placeholders']} tries={v4['tries']}")
    v3 = next(b for b in rep["step1"]["batches"] if b["variant"] == "V3" and b["pass"] == 1)
    check(v3["tries"] == [2, 1] and v3["first_errors"][0] == 1, f"V3 第 1 次交付有 ERROR：{v3['tries']} {v3['first_errors']}")
    v5 = next(b for b in rep["step1"]["batches"] if b["variant"] == "V5" and b["pass"] == 2)
    check(v5["lost"] == expect["V5"] and expect["V5"] >= 3, f"V5 第 2 遍要錯 {expect['V5']} 格：{v5['lost']}")
    v8 = next(b for b in rep["step1"]["batches"] if b["variant"] == "V8" and b["pass"] == 1)
    check(v8["placeholders"] == 4, f"V8 佔位 4 個：{v8['placeholders']}")
    check(rep["step2"] is not None and all(b["status"] == "done" for b in rep["step2"]["batches"]), "第二步的批要全部 done")
    print("\n第二步：", " > ".join(rep["step2"]["order"]) if rep["step2"] else "（沒有）")
    print("\n建議：", rep["recommendation"])
    print(f"\n{'全部符合' if not problems else '有 ' + str(len(problems)) + ' 項不符'}；共 {events} 個事件、{secs:.0f} 秒")
    env.close()
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
