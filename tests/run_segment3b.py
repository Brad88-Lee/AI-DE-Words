#!/usr/bin/env python3
"""第 ③b 段的本機實跑（D0052 6-2）：T9001 一整輪，用真的 git（本機的空遠端）、假的 gh，照 workflow 的步驟用命令列跑。
中途塞一次喚醒失敗（看門狗補喚醒）、一次逾時、一次推送被拒（看門狗重新觸發）。
印出每個事件對 GitHub 做了哪些事（只列會改東西的呼叫）、main 上的提交、最後的 Issue 與工作目錄的狀態。
在真的 GitHub 上跑要等 A5、A6。執行（在 de-words/a4/ 底下）：python3 -I tests/run_segment3b.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seg3b_env as B          # noqa: E402
import de_watchdog as W        # noqa: E402

E, S, G = B.E, B.S, B.G


class Clock:
    def __init__(self, fake, start):
        self.fake, self.t = fake, W.epoch(start)
        self.fake.set(now=start)

    def __call__(self):
        return self.t

    def sleep(self, sec):
        self.t += sec
        self.fake.set(now=S.datetime.fromtimestamp(self.t, S.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))


def writes(env, mark):
    return [c for c in env.fake.calls()[mark:] if not c.startswith("GET")]


def show(env, title, fn):
    mark = len(env.fake.calls())
    ev = fn()
    print(f"### {title}\n")
    if isinstance(ev, dict):
        rc = "、".join(f"{k} {v}" for k, v in ev["rc"].items())
        extra = []
        if ev.get("gate"):
            extra.append(f"pr-gate go={ev['gate']['go']}（{ev['gate']['why']}）")
        if ev.get("result"):
            extra.append(f"verdict {ev['result']['verdict']}")
        if ev.get("tick"):
            extra.append(f"tick did={ev['tick']['did']}")
        bad = [s["step"] for s in (ev.get("report") or {}).get("steps", []) if not s["ok"]]
        if bad:
            extra.append(f"沒做完：{', '.join(bad)}")
        print(f"- 結束碼：{rc}" + (f"；{'；'.join(extra)}" if extra else ""))
    else:
        print(f"- {ev}")
    st = env.state()
    print(f"- main 上的狀態：{st['round']}-{st['stage']} {st['status']} attempt {st['attempt']}"
          f"{' ' + st['pause_reason'] if st['pause_reason'] else ''}，open_issue {st['open_issue']}")
    w = writes(env, mark)
    print("- 對 GitHub 做的事：" + ("（沒有）" if not w else ""))
    for c in w:
        print(f"    - `{c}`")
    print()
    return ev


def main():
    env = B.Env3b(start=False)
    try:
        print("# 第 ③b 段實跑：T9001 一整輪（真的 git、假的 gh）\n")
        show(env, "1. 人工動作 continue", lambda: env.human("continue"))
        n = env.open_pr("A", out=E.a_with_bad([17]))
        env.fake.fail(r"POST repos/o/r/issues$", times=4)
        show(env, f"2. A 第 1 次（PR #{n}）：und 少 topics；喚醒 Issue 開不成", lambda: env.event_pr(n))

        def watchdog():
            clock = Clock(env.fake, "2026-11-23T02:00:00Z")
            log = []
            r = W.loop(W.Ops(env.gh(), read_state=env.state, log=log.append),
                       {"round": "T9001", "stage": "A", "attempt": 2}, clock=clock, sleep=clock.sleep,
                       total_cap=16 * 60, log=log.append)
            return f"看門狗（A attempt 2）結果 {r}；" + "；".join(x.replace("[de_watchdog] ", "") for x in log)
        show(env, "3. 看門狗：15 分鐘沒有動靜，補喚醒", watchdog)
        show(env, "4. 時鐘：過了 deadline_at（逾時，重新派工）",
             lambda: env.event_tick(at=env.later(env.state()["deadline_at"], minutes=1)))
        n = env.open_pr("A", out=E.a_with_bad([0, 17]))
        show(env, f"5. A 第 2 次（PR #{n}）：Haus、und 少 topics", lambda: env.event_pr(n))
        n = env.open_pr("A", out=E.a_with_bad([0, 17]))
        show(env, f"6. A 第 3 次（PR #{n}）：佔位超過 10% → 短暫停（開通知、記回去）", lambda: env.event_pr(n))
        show(env, "7. 時鐘：6 小時後恢復", lambda: env.event_tick(at=env.state()["paused_until"]))
        n = env.open_pr("A")
        show(env, f"8. A 第 4 次（PR #{n}）：通過，但推送被拒（別人先推了一個提交）",
             lambda: env.event_pr(n, after_json=env.push_other))
        show(env, f"9. 看門狗重新觸發（process-pr-auto，PR #{n}）", lambda: B.rerun(env, ("pr", n)))
        for stage in "BC":
            n = env.open_pr(stage)
            show(env, f"{10 if stage == 'B' else 11}. {stage}（PR #{n}）：通過", lambda: env.event_pr(n))
        print("## main 上的提交（新的在上）\n")
        for x in env.remote_log():
            print(f"- {x}")
        print("\n## Issue\n")
        for i in env.fake.issues():
            print(f"- #{i['number']} [{i['state']}] {i['title']}")
        print("\n## 被觸發的 workflow\n")
        for d in env.dispatches():
            print(f"- {d['workflow']} {d['inputs']}")
        print("\n## 判定紀錄（metrics/de_prs.csv）\n")
        for r in B.judged_rows(env):
            print(f"- {', '.join(r[:3])}, {r[3][:7]}, {r[4]}")
        print(f"\n## 工作目錄\n\n- 沒有提交的東西：{env.dirty() or '（沒有，乾淨）'}")
    finally:
        env.close()


if __name__ == "__main__":
    main()
