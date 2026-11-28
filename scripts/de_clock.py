#!/usr/bin/env python3
"""de_clock.py — 時鐘入口（A4 第 ③b 段，D0052 第 2 點）。

  python3 -I scripts/de_clock.py tick --repo . --now $NOW --actions <新的路徑> [--report tick.json] [--gh-repo owner/repo]
之後照常呼叫 de_finish.py（commit_message 是 null 就什麼都不做）。

一次最多做一件會改狀態的事（假設 1），照這個順序找第一件（2-2、3-3）：
  1. paused，而且到了 paused_until                       → de_steward.on_resume_due（恢復並派工）
  2. waiting，從 round_stats.timer_from 起滿 4 小時      → de_steward.pause_for("round_4h")
  3. waiting，過了 deadline_at                           → de_steward.on_timeout
  4. waiting，從 timer_from 起滿 2 小時                  → 開 2 小時通知（不改 state.json）
  5. 其他                                                → 不做事
另外每次都把「不是目前這一輪、這個計時起點」的 2 小時通知關掉（不改 state.json，不算那一件事）。

本程式直接呼叫 gh 的只有 2 小時通知的開與關：不改 state.json；開之前先查開著、同標題的（D0062 之後收緊，
沒有補通知與身分記號）。

結束碼：0＝完成（含沒事可做；gh 失敗只記進 --report，下一次排程再試）；2＝用法或環境錯誤。
--report：{"did": resume｜round_4h｜timeout｜notice_2h｜none, "issue", "closed", "notes"}。
"""
import argparse
import os
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import de_gh as G          # noqa: E402
import de_steward as S     # noqa: E402

ROUND_NOTICE_HOURS = 2      # 一輪多久開通知（2-3）
ROUND_PAUSE_HOURS = 4       # 一輪多久短暫停（2-2）


def hours_since(start, now):
    return S.seconds_between(start, now) / 3600


def notice_2h_text(st):
    title = G.notice_2h_title(st["round"], st["round_stats"]["timer_from"])
    body = (f"輪次 {st['round']} 從 {st['round_stats']['timer_from']} 起已經超過 {ROUND_NOTICE_HOURS} 小時還沒定稿"
            f"（目前階段 {st['stage']}，attempt {st['attempt']}）。\n"
            f"不用處理也會繼續；滿 {ROUND_PAUSE_HOURS} 小時會自動短暫停。這張通知會在換輪或重新計時之後自動關閉。")
    return title, body


class Tick:
    def __init__(self, repo, now, actions_path, gh):
        self.repo, self.now, self.actions_path, self.gh = repo, now, actions_path, gh
        self.out = {"did": "none", "issue": None, "closed": [], "notes": []}

    def note(self, text):
        self.out["notes"].append(text)

    def close(self, number):
        try:
            self.gh.retry(lambda: self.gh.close_issue(number))
            self.out["closed"].append(number)
        except G.GhError as e:
            self.note(f"沒關成 #{number}：{e}")

    def stale_2h(self, st):
        """關掉不是目前這一輪、這個計時起點的 2 小時通知（2-3；不分狀態都做）。"""
        keep = G.notice_2h_title(st["round"], st["round_stats"]["timer_from"])
        try:
            todo = [i["number"] for i in self.gh.retry(lambda: self.gh.issues("open", G.LABEL))
                    if i["title"].startswith(G.NOTICE_2H_PREFIX + " ") and i["title"] != keep]
        except G.GhError as e:
            return self.note(f"查不到 2 小時通知，這次不關：{e}")
        for n in todo:
            self.close(n)

    def notice_2h(self, st):
        title, body = notice_2h_text(st)
        try:
            n, created = self.gh.ensure_issue(title, body, [G.LABEL], lambda: self.gh.find_open_title(title))
        except G.GhError as e:
            return self.note(f"2 小時通知沒開成，下一次再試：{e}")
        if created:
            self.out.update(did="notice_2h", issue=n)
        else:
            self.note(f"2 小時通知已經有了（#{n}）")

    def run(self):
        S.guard(self.repo)
        st = S.load_state(self.repo)
        self.stale_2h(st)
        status, now = st["status"], self.now
        done = False
        if status == "paused" and st.get("paused_until") and S.seconds_between(st["paused_until"], now) >= 0:
            S.on_resume_due(self.repo, now, self.actions_path)
            self.out["did"], done = "resume", True
        elif status == "waiting":
            age = hours_since(st["round_stats"]["timer_from"], now)
            if age >= ROUND_PAUSE_HOURS:
                S.pause_for(self.repo, now, "round_4h", f"這一輪從 {st['round_stats']['timer_from']} 起已滿 "
                            f"{ROUND_PAUSE_HOURS} 小時", self.actions_path)
                self.out["did"], done = "round_4h", True
            elif st.get("deadline_at") and S.seconds_between(st["deadline_at"], now) > 0:
                S.on_timeout(self.repo, now, self.actions_path)
                self.out["did"], done = "timeout", True
            elif age >= ROUND_NOTICE_HOURS:
                self.notice_2h(st)
        if not done:
            S.emit(S.new_actions(), self.actions_path)            # 沒有要提交的：commit_message 是 null
        return self.out


def tick(repo, now, actions_path, gh, report=None):
    S._dt(now)
    out = Tick(repo, now, actions_path, gh).run()
    if report:
        G.write_json(report, out)
    return out


def _main(argv):
    ap = argparse.ArgumentParser(description="德語版的時鐘入口")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("tick")
    p.add_argument("--repo", default=".")
    p.add_argument("--now", required=True)
    p.add_argument("--actions", required=True)
    p.add_argument("--report")
    p.add_argument("--gh-repo")
    a = ap.parse_args(argv)
    out = tick(a.repo, a.now, a.actions, G.Gh(G.gh_repo(a.gh_repo)), a.report)
    print(f"did={out['did']}", *out["notes"][:3])
    return 0


def main(argv=None):
    """外框：用法、環境、程式內部錯誤都不出現 traceback；結束碼 2。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        return _main(argv)
    except SystemExit as e:
        return 2 if e.code not in (0, None) else 0
    except (G.Fatal, S.Fatal) as e:
        print(f"[de_clock] {e}", file=sys.stderr)
        return 2
    except Exception as e:                                           # noqa: BLE001
        print(f"[de_clock] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{str(e)[:200]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
