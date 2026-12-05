#!/usr/bin/env python3
"""de_watchdog.py — 看門狗（A4 第 ③b 段，D0052 第 4 點）。

  python3 -I scripts/de_watchdog.py --stage A --round W0001 --attempt 1 [--repo .] [--gh-repo owner/repo] [--report wd.json]
由 de_finish.py 在有 wake 時觸發（workflow_dispatch），每個「輪次＋階段＋attempt」一個；新的取代舊的（A5 的 concurrency）。

每 INTERVAL 秒讀一次 main 上已提交的 state.json（git fetch），狀態不再是「這一輪、這個階段、這個 attempt、waiting」就結束。
活著的時候做兩件事：
  4-2  交付的 PR 開了 PR_GRACE 秒沒被處理：
       用 PR 改到的檔案認交付（word/W####X.json、word_log/W####X_done.md；任何輪次、階段都看；草稿不看）。
       版本＝PR 編號＋完整的 head_sha。一個版本看到滿 PR_GRACE 秒還開著：
         PR 上已經有這一版的紀錄（Actions 留的 de-auto 留言）→ 不提出，從紀錄的時間起算；
         沒有 → 觸發總管的 process-pr-auto（帶 pr、sha），從提出的時間起算。同一個看門狗對同一版只提出一次。
       起算之後再滿 PR_GRACE 秒 PR 還開著、還是這一版 → 開 [總管卡住] PR #n <sha 前 7 碼>（同標題、開著的已有就不開），
       開成之後不再為這一版做任何事（開不成就下一圈再試，最多 MAX_ALERT_TRIES 圈）。
       同一版關掉又重開，提出過的照樣算提出過（只提出一次）。留言多到讀不完 → 當成已有紀錄，不提出。名額由總管的 pr-gate 發（4-2），看門狗自己不留言、不記名額。
  4-4  補喚醒（只有 Claude 的 A、C）：WAIT 秒沒有這個階段的交付 PR，而且分支 claude/W####-X 在 ACTIVE_WINDOW 秒內
       沒有新提交 → 動手之前再讀一次狀態，還是同一次派工才關掉這一次派工的舊喚醒 Issue、重開一張（標題加「(重派 k)」）；最多 MAX_REWAKES 次，之後開 [喚醒失敗] 並結束。
       這個階段有交付 PR 開著時絕不補喚醒。Codex 的 B 叫不醒，只做 4-2。
只開關 Issue 和觸發 workflow；不寫 state.json、不提交、不關 PR、不在 PR 上留言（假設 7）。
紀錄：開始印一行設定，之後每 PROGRESS 秒印一行進度（沒事的時候也看得出它還在等）；事件照舊各印一行。
  yml 用 `python3 -I -u` 執行：不加 -u，輸出要到結束才一起送出（-I 會忽略 PYTHONUNBUFFERED，所以用參數）。
存活上限＝階段時限＋90 分鐘（4-1）。連續 MAX_ERRORS 次讀不到就結束。

結束碼：0＝正常結束（done：狀態推進；timeout：存活上限；giveup：補喚醒次數用完）；1＝連續讀不到而結束；2＝用法錯誤。
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import de_gh as G          # noqa: E402
import de_steward as S     # noqa: E402

WAIT = 15 * 60              # 沒有動靜多久算沒被喚醒（4-5）
PR_GRACE = 10 * 60          # PR 多久沒處理（4-5）
ACTIVE_WINDOW = 30 * 60     # 分支多久內有提交算還在做（4-5）
MAX_REWAKES = 3             # 補喚醒最多幾次（4-5）
INTERVAL = 60               # 每 60 秒看一次（4-5）
EXTRA_LIFE = 90 * 60        # 存活上限＝階段時限＋90 分鐘（4-1）
MAX_ERRORS = 10             # 連續幾次讀不到就結束
MAX_ALERT_TRIES = 3         # [總管卡住] 開不成時，同一版最多試幾圈（D0064 R04）
PROGRESS = 5 * 60           # 每隔多久印一行進度（A6 第 ① 段：執行中要看得到它在做什麼）


def life_cap(stage):
    return S.DEADLINE_HOURS[stage] * 3600 + EXTRA_LIFE


def matches(st, target):
    return (isinstance(st, dict) and st.get("status") == "waiting" and st.get("round") == target["round"]
            and st.get("stage") == target["stage"] and st.get("attempt") == target["attempt"])


def branch_for(target):
    return f"{S.ACTOR[target['stage']]}/{target['round']}-{target['stage']}"


def deliveries(files):
    """PR 改到的檔裡的交付：{(輪次, 階段)}。"""
    out = set()
    for f in files or ():
        m = S.OUT_RE.match(f or "") or S.REP_RE.match(f or "")
        if m:
            out.add((m.group(1), m.group(2)))
    return out


def epoch(iso):
    """GitHub 的時間（2026-11-23T01:00:00Z）→ 秒。讀不出來回 None。"""
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# ---------- 純函式 ----------

def decide_version(v, now, grace=PR_GRACE):
    """一個交付 PR 的一個版本（4-2）。v：{"since", "base", "finished"}。
    回傳 idle（不用管了）／wait／check（滿 grace：查紀錄，沒有就提出）／stuck（開 [總管卡住]）。"""
    if v["finished"]:
        return "idle"
    if v["base"] is None:
        return "check" if now - v["since"] >= grace else "wait"
    return "stuck" if now - v["base"] >= grace else "wait"


def decide_wake(st, target, waited, rewakes, stage_pr_open, active, wait=WAIT, max_rewakes=MAX_REWAKES):
    """補喚醒（4-4）。回傳 done／wait／rewake／giveup。"""
    if not matches(st, target):
        return "done"
    if stage_pr_open or S.ACTOR[target["stage"]] != "claude":
        return "wait"
    if waited < wait or active:
        return "wait"
    return "giveup" if rewakes >= max_rewakes else "rewake"


# ---------- 對 GitHub 的那一層 ----------

class Ops:
    """看門狗對外的操作。gh 是 de_gh.Gh（測試時接假的 GitHub）；read_state 預設用 git 讀 main 上的 state.json。"""

    def __init__(self, gh, repo=".", read_state=None, log=print):
        self.gh, self.repo, self.log = gh, repo, log
        self._read_state = read_state
        self.own = []                                   # 自己開的 [總管卡住]（狀態推進時關掉）
        self.files = {}                                 # (pr, sha) → 交付；同一個 PR 同一版只查一次

    def read_state(self):
        if self._read_state:
            return self._read_state()
        for args in (["fetch", "-q", "--no-tags", "origin", G.MAIN_REF], ["show", "FETCH_HEAD:state.json"]):
            r = subprocess.run(["git", "-C", self.repo] + args, stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0:
                raise G.GhError(f"git {args[0]} 失敗：{' '.join(r.stderr.split())[:120]}")
        try:
            return json.loads(r.stdout)
        except ValueError:
            raise G.GhError("main 上的 state.json 讀不出來") from None

    def delivery_prs(self):
        """開著、不是草稿、有交付檔的 PR：[(pr, sha, {(輪次, 階段)})]。"""
        out = []
        for p in self.gh.retry(self.gh.open_prs):
            if p["draft"] or not p["head_sha"]:
                continue
            key = (p["number"], p["head_sha"])
            if key not in self.files:
                files = deliveries(self.gh.retry(lambda n=p["number"]: self.gh.pr_files(n)))
                if self.gh.retry(lambda n=p["number"]: self.gh.pr(n))["head_sha"] != p["head_sha"]:
                    continue                            # 讀檔案清單的時候換版了：不記，下一圈重讀（D0064 R09）
                self.files[key] = files
            if self.files[key]:
                out.append((p["number"], p["head_sha"], self.files[key]))
        return out

    def record_time(self, pr, sha):
        t = self.gh.retry(lambda: self.gh.quota_record(pr, sha))
        return None if t is None else (epoch(t) or 0.0)

    def propose(self, pr, sha):
        """只送一次、不重試（D0060 B01）：重送會讓同一版被提出好幾次。沒送出去就等 [總管卡住]。"""
        self.gh.dispatch(G.workflow_name("steward"), {"action": "process-pr-auto", "pr": pr, "sha": sha})

    def stuck(self, pr, sha, target):
        title = G.stuck_title(pr, sha)
        body = (f"PR #{pr} 的這一版（`{sha}`）開了 {PR_GRACE // 60} 分鐘以上，總管沒有處理完"
                f"（看門狗 {target['round']}-{target['stage']} attempt {target['attempt']}）。\n"
                "常見原因：總管的執行失敗（GitHub 5xx）、自動處理的名額已經用掉、或處理完卻沒關成 PR。\n"
                f"處理方式：Actions → 總管 → Run workflow，`action` 選 `process-pr`、`pr` 填 {pr}。"
                "同一版只會判定一次，重跑是安全的。")
        n, created = self.gh.ensure_issue(title, body, [G.LABEL], lambda: self.gh.find_open_title(title))
        if created:
            self.own.append(n)
        return n

    def branch_active(self, target, since):
        t = self.gh.retry(lambda: self.gh.branch_date(branch_for(target)))
        return t is not None and (epoch(t) or 0.0) >= since

    def rewake(self, st, k):
        """只關這一次派工（輪次、階段、attempt）的喚醒 Issue，不碰別的階段的（D0064 R03）。"""
        w = S.wake_action(st)["issue"]
        for i in self.gh.retry(lambda: self.gh.issues("open")):
            if i["title"] == w["title"] or i["title"].startswith(w["title"] + " (重派 "):
                self.gh.retry(lambda n=i["number"]: self.gh.close_issue(n))
        return self.gh.retry(lambda: self.gh.create_issue(f"{w['title']} (重派 {k})", w["body"]))

    def giveup(self, target, k):
        name = f"{target['round']}-{target['stage']} attempt {target['attempt']}"
        title = f"{G.WAKE_FAIL_PREFIX} {name}"
        body = (f"{name} 已經補喚醒 {k} 次，Claude 還是沒有動作（沒有交付 PR，分支 `{branch_for(target)}` 也沒有新提交）。\n"
                "請檢查 Claude 排程任務的執行紀錄與設定；排除後到 Actions → 總管 → Run workflow 用 `continue` 重新派工。")
        return self.gh.ensure_issue(title, body, [G.LABEL], lambda: self.gh.find_open_title(title))[0]

    def close_own(self):
        for n in self.own:
            try:
                self.gh.retry(lambda n=n: self.gh.close_issue(n))
            except G.GhError as e:
                self.log(f"[de_watchdog] 沒關成 #{n}：{e}")
        self.own = []


# ---------- 迴圈 ----------

def start_line(target, interval, cap):
    """開始時印的那一行：看哪一次派工、多久看一次、補不補喚醒、最多活多久。"""
    who = f"{target['round']}-{target['stage']} attempt {target['attempt']}"
    if S.ACTOR[target["stage"]] == "claude":
        wake = f"{WAIT // 60} 分鐘沒有動靜補喚醒，最多 {MAX_REWAKES} 次"
    else:
        wake = "這個階段不補喚醒"
    return (f"[de_watchdog] 開始看 {who}：每 {int(interval)} 秒看一次；{wake}；"
            f"PR 開了 {PR_GRACE // 60} 分鐘沒被處理就提出；存活上限 {int(cap) // 60} 分鐘")


def progress_line(target, elapsed, cap, prs, stage_pr_open, since_wake, rewakes):
    """每 PROGRESS 秒印的那一行。只放輪次、階段、attempt 與計數（都是 state.json 與 PR 清單上公開的東西）。"""
    who = f"{target['round']}-{target['stage']} attempt {target['attempt']}"
    parts = [f"{who} 還在等", f"開著的交付 PR {len(prs)} 張（這個階段的：{'有' if stage_pr_open else '沒有'}）"]
    if S.ACTOR[target["stage"]] == "claude":
        parts.append(f"距上次喚醒 {int(since_wake) // 60} 分鐘，補喚醒 {rewakes}/{MAX_REWAKES}")
    parts.append(f"離存活上限 {max(0, int(cap - elapsed)) // 60} 分鐘")
    return f"[de_watchdog] 進度 第 {int(elapsed) // 60} 分鐘：" + "；".join(parts)


def loop(ops, target, clock=None, sleep=None, interval=INTERVAL, total_cap=None, log=print, progress=PROGRESS):
    """回傳 done／timeout／giveup／error。"""
    clock, sleep = clock or time.time, sleep or time.sleep
    cap = total_cap if total_cap is not None else life_cap(target["stage"])
    t0 = clock()
    wake_base, rewakes, errors = t0, 0, 0
    last_progress = t0
    log(start_line(target, interval, cap))
    versions = {}                                       # (pr, sha) → {"since", "base", "finished", "alert_tries"}
    proposed = {}                                       # (pr, sha) → 提出的時間；記到結束（D0064 R05）
    stage_key = (target["round"], target["stage"])
    while True:
        now = clock()
        if now - t0 >= cap:
            log("[de_watchdog] 到了存活上限，結束")
            return "timeout"
        try:
            st = ops.read_state()
            if not matches(st, target):
                log("[de_watchdog] 狀態已經推進，結束")
                ops.close_own()
                return "done"
            prs = ops.delivery_prs()
            open_keys = {(n, sha) for n, sha, _ in prs}
            for k in list(versions):                    # 已關或換了版本：舊的版本不用再管
                if k not in open_keys:
                    del versions[k]
            stage_pr_open = False
            for n, sha, owned in prs:
                stage_pr_open = stage_pr_open or stage_key in owned
                if (n, sha) not in versions:
                    versions[(n, sha)] = {"since": now, "base": proposed.get((n, sha)), "finished": False,
                                          "alert_tries": 0}
                v = versions[(n, sha)]
                d = decide_version(v, now)
                if d == "check":
                    try:
                        t = ops.record_time(n, sha)
                    except G.TooMany:                   # 留言讀不完：當成已有紀錄，不提出、照時間開告警（R08）
                        t = now
                        log(f"[de_watchdog] PR #{n} 的留言太多讀不完，當成已有紀錄，不提出")
                    except G.GhError as e:              # 只影響這一張 PR：下一圈再查
                        log(f"[de_watchdog] PR #{n} 查不到紀錄，下一圈再查：{e}")
                        continue
                    if t is not None:
                        v["base"] = t
                        log(f"[de_watchdog] PR #{n} {sha[:7]} 已經有自動處理的紀錄，不再提出")
                        d = decide_version(v, now)
                    else:
                        v["base"] = proposed[(n, sha)] = now
                        log(f"[de_watchdog] PR #{n} {sha[:7]} 開了 {PR_GRACE // 60} 分鐘沒被處理，提出 process-pr-auto")
                        try:
                            ops.propose(n, sha)
                        except G.GhError as e:
                            log(f"[de_watchdog] 提出失敗（這一版不再提出）：{e}")
                if d == "stuck":
                    v["alert_tries"] += 1
                    log(f"[de_watchdog] PR #{n} {sha[:7]} 還是沒處理完，開 [總管卡住]（第 {v['alert_tries']} 次）")
                    try:
                        ops.stuck(n, sha, target)
                        v["finished"] = True
                    except G.GhError as e:              # 真的開成才算完；之後幾圈再試（D0064 R04）
                        v["finished"] = v["alert_tries"] >= MAX_ALERT_TRIES
                        log(f"[de_watchdog] [總管卡住] 沒開成{'，不再試' if v['finished'] else '，下一圈再試'}：{e}")
            if stage_pr_open:
                active = False
            else:
                active = (S.ACTOR[target["stage"]] == "claude" and now - wake_base >= WAIT
                          and ops.branch_active(target, now - ACTIVE_WINDOW))
            errors = 0
        except G.GhError as e:
            errors += 1
            log(f"[de_watchdog] 讀取失敗（連續第 {errors} 次）：{e}")
            if errors >= MAX_ERRORS:
                return "error"
            sleep(interval)
            continue
        if now - last_progress >= progress:             # 沒事的時候也留一行，看得出還在等
            last_progress = now
            log(progress_line(target, now - t0, cap, prs, stage_pr_open, now - wake_base, rewakes))
        d = decide_wake(st, target, now - wake_base, rewakes, stage_pr_open, active)
        if d == "rewake":
            try:                                        # 動手之前再讀一次：狀態推進了就不補（D0064 R03）
                again = ops.read_state()
            except G.GhError as e:
                log(f"[de_watchdog] 補喚醒之前讀不到狀態，下一圈再看：{e}")
                sleep(interval)
                continue
            if not matches(again, target):
                log("[de_watchdog] 狀態已經推進，結束")
                ops.close_own()
                return "done"
            rewakes += 1
            log(f"[de_watchdog] {int(now - wake_base)} 秒沒有動靜，補喚醒（第 {rewakes} 次）")
            try:
                ops.rewake(st, rewakes)
            except G.GhError as e:
                log(f"[de_watchdog] 補喚醒沒做成：{e}")
            wake_base = clock()
        elif d == "giveup":
            log("[de_watchdog] 補喚醒次數用完，開 [喚醒失敗]，結束")
            try:
                ops.giveup(target, rewakes)
            except G.GhError as e:
                log(f"[de_watchdog] [喚醒失敗] 沒開成：{e}")
            return "giveup"
        sleep(interval)


def _main(argv):
    ap = argparse.ArgumentParser(description="德語版的看門狗")
    ap.add_argument("--stage", required=True, choices=list(S.ORDER))
    ap.add_argument("--round", required=True)
    ap.add_argument("--attempt", type=int, required=True)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--gh-repo")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    if not S.ROUND_RE.match(a.round) or a.attempt < 1:
        raise G.Fatal("--round 要是 W#### 的格式，--attempt 要是正整數")
    target = {"stage": a.stage, "round": a.round, "attempt": a.attempt}
    r = loop(Ops(G.Gh(G.gh_repo(a.gh_repo)), a.repo), target)
    print(f"看門狗結果：{r}")
    if a.report:
        G.write_json(a.report, {"result": r})
    return 1 if r == "error" else 0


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
        print(f"[de_watchdog] {e}", file=sys.stderr)
        return 2
    except Exception as e:                                           # noqa: BLE001
        print(f"[de_watchdog] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{str(e)[:200]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
