#!/usr/bin/env python3
"""de_event.py — 總管 workflow 的串接腳本（A5 第 ③ 段，D0097 2-3、2-8、第 6、7、8 節）。

yml 只做：檢出 main（完整歷史）、裝套件、呼叫這支。一個 job＝一個事件，這裡照 docs/de_pipeline.md 的串法跑：

  python3 -I scripts/de_event.py --action <動作> --tmp <這一次專用、還不存在的資料夾（絕對路徑）> [--source pr|schedule|manual]
        [--repo .] [--pr N] [--sha 40 碼] [--hop N] [--stage X] [--last-round R] [--note …]
        [--finalists V3,V6|none] [--resume] [--now ISO] [--gh-repo owner/repo]
（字串型的值 yml 一律用 --旗標=值 傳；往下一層也是，值以 -- 開頭才不會被當成選項，R06）

動作
  process-pr       先 pr-gate（PR 事件也先跑，不帶 --auto，不消耗看門狗名額；--sha 有給就要對得上）→ go 是 false 就正常結束
                   → 抓 PR 固定的那一版 → pr-json → process-pr → de_finish（--pr-sha 固定這一版，--hop）
  process-pr-auto  同上，pr-gate 帶 --auto（一定要有完整 40 碼 --sha）
  continue、redo   human-action → de_finish
  switch-batch     de_gh delivery-prs（還有開著的交付 PR 或查不到就停）→ human-action --action switch-batch（--batch 必填；
                   --source-commit 是換批前檢出的 main 的 HEAD、--work 在 --tmp 底下）→ de_finish（例句管線換批，D0208 R01、D0218 S02）
  tick             de_clock tick → de_finish
  b1-start         de_b1_next start → did 是 true 才 de_finish
  b1-advance       de_b1_next advance（可帶 --finalists、--resume）→ did 是 true 才 de_finish
每一種做完（pr-gate 的 go 是 false 不算；b1-advance 的第一次 did 是 false 也不算）都接 B1 的 advance 迴圈：最多 3 次
（b1-advance 那一次算第 1 次），不帶參數；did 是 false 就停；de_finish 回 0 或 1 才叫下一次，回 2 或其他值（被訊號中止的負數等）
就立刻停、事件回 2（印出實際值，提示查遠端 main）。de_finish 回 1 時迴圈照樣繼續，但整個事件最後算失敗。
每次進迴圈的下一次 advance 之前，工作目錄先重設成遠端 main 的版本（D0097 S04；抓遠端用完整名稱 refs/heads/main，
同名標籤不會取代分支，R01）：de_finish 回 1 時本機可能留著沒推成功的
提交，不能帶進下一次。重設前 .steward_tx/ 有 journal.json 就停；任何 git 步驟失敗就停（結束碼 2）。

--source：pr、schedule 這兩種入口，main 上沒有 state.json（管線還沒開跑）就印一行說明、正常結束（D0097 1-c）；
manual（預設）不受限（B1 的 start 會自己 init；沒有 state.json 的 continue 等會自己回 2）。

--tmp 底下每一步用新的序號放檔案（actions.json、result.json、work/、pr.json、gate.json…，第 4 條）；
PR 固定的那一版由這裡用 git 匿名抓進 --tmp（不帶憑證、不放工作目錄裡、不執行裡面的任何東西）。fork 的 PR 不抓。
NOW 在這裡取一次（台北時區、含時區、到秒），這個事件的每一步共用（假設 9）；--now 只給測試用。

結束碼：0＝做完（含 go 是 false、沒有 state.json、沒事可做）；1＝已推送，但有動作沒做完（de_finish 回 1）；
2＝某一步失敗、事件停止（那一步沒有推送；同一個事件前面的收尾可能已推送）：de_finish 回 2 或 0、1、2 以外的值，
或用法、環境錯誤。yml 的串接步驟非 0 就失敗，之後嘗試開 [總管失敗] Issue（開不開得出來不保證）。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import de_gh as G  # noqa: E402

TPE = timezone(timedelta(hours=8))
ACTIONS = ("continue", "redo", "process-pr", "process-pr-auto", "tick", "b1-start", "b1-advance",
           "switch-batch")                                                                         # 順序同 yml 的表單
SOURCES = ("pr", "schedule", "manual")
MAX_ADVANCE = 3                         # 一個事件最多連叫幾次 advance（含 b1-advance 那一次）
SHA_RE_LEN = 40
B1_PLAN, B1_SAMPLE = "b1/de_b1_plan.json", "b1/de_sample_100.json"


class Stop(Exception):
    """這個事件不能再往下做。code：2＝失敗。"""

    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def log(msg):
    print(f"[de_event] {msg}", flush=True)


def now_tpe():
    return datetime.now(TPE).replace(microsecond=0).isoformat()


def is_sha(s):
    return bool(s) and len(s) == SHA_RE_LEN and all(c in "0123456789abcdef" for c in s)


class Event:
    def __init__(self, a):
        self.a = a
        self.repo = os.path.abspath(a.repo)
        self.tmp = os.path.abspath(a.tmp)
        self.now = a.now or now_tpe()
        self.seq = 0
        self.failed = 0                 # 0＝都成功；1＝de_finish 回過 1（失敗會丟 Stop，由 main 回 2）

    # --- 小工具 ---
    def path(self, name):
        """這個事件裡新的路徑（序號遞增，不會重複使用）。"""
        self.seq += 1
        return os.path.join(self.tmp, f"{self.seq:02d}_{name}")

    def run(self, script, *args):
        cmd = [sys.executable, "-I", os.path.join(SCRIPTS, script)] + [str(x) for x in args]
        return subprocess.run(cmd, stdin=subprocess.DEVNULL).returncode

    def git(self, *args, cwd=None):
        r = subprocess.run(["git", "-C", cwd or self.repo] + list(args), stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        return r.returncode, r.stdout.strip(), " ".join(r.stderr.split())[:200]

    @staticmethod
    def jload(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError) as e:
            raise Stop(f"讀不到 {os.path.basename(path)}：{e}") from None

    def need(self, rc, what):
        if rc != 0:
            raise Stop(f"{what} 失敗（結束碼 {rc}）；不提交、不往下做")

    # --- 收尾（de_finish）---
    def finish(self, actions, hop=None, pr_sha=None):
        """跑 de_finish。回傳結束碼；2 就丟 Stop（這一次收尾沒有推送；同一個事件前面的收尾可能已推送）；1 記下來、事件最後算失敗。"""
        args = ["--repo", self.repo, "--now", self.now, "--actions", actions, "--report", self.path("finish.json")]
        if hop is not None:
            args += ["--hop", hop]
        if pr_sha:
            args += ["--pr-sha", pr_sha]
        rc = self.run("de_finish.py", *args)
        if rc == 2:
            raise Stop("de_finish 回 2（這一次收尾在推送之前就失敗）；事件停止。同一個事件前面的收尾可能已推送，"
                       "不要整個重跑：先查這次執行已完成的推送與收尾，只補缺的（手冊「重跑與取消」）")
        if rc not in (0, 1):                                   # 被訊號中止（負數）或其他值：不知道卡在哪一步，不往下做（R04）
            raise Stop(f"de_finish 的結束碼是 {rc}（只有 0、1、2 是它會回的）；不知道推送有沒有成功，"
                       "先查遠端 main 的最新提交與 workflow 紀錄，不再往下做")
        if rc != 0:
            log("de_finish 回 1：已推送，但有動作沒做完；這個事件最後算失敗")
            self.failed = max(self.failed, 1)
        return rc

    # --- 各種事件 ---
    def has_state(self):
        return os.path.isfile(os.path.join(self.repo, "state.json"))

    def fetch_pr_head(self, sha):
        """用 git 匿名抓固定的那一版到新資料夾（不用工作目錄的憑證，也不 checkout 到工作目錄裡）。"""
        rc, url, err = self.git("remote", "get-url", "origin")
        if rc != 0 or not url:
            raise Stop(f"讀不到 origin 的網址：{err}")
        d = self.path("pr")
        steps = (("init", "-q", d), ("-C", d, "remote", "add", "origin", url),
                 ("-C", d, "fetch", "-q", "--no-tags", "--depth", "1", "origin", sha),
                 ("-C", d, "checkout", "-q", "--detach", sha))
        for st in steps:
            rc, _, err = self.git(*st, cwd=self.tmp)
            if rc != 0:
                raise Stop(f"抓不到 PR 的那一版 {sha[:12]}（git {st[0] if st[0] != '-C' else st[2]}）：{err}")
        return d

    def pr_event(self, auto):
        a = self.a
        if a.pr is None:
            raise Stop("process-pr 要給 --pr")
        if auto and not is_sha(a.sha):
            raise Stop("process-pr-auto 一定要給完整的 40 碼 --sha（小寫）")
        if a.sha and not is_sha(a.sha):
            raise Stop("--sha 要是完整的 40 個十六進位字元（小寫）")
        gate = self.path("gate.json")
        args = ["pr-gate", "--pr", a.pr, "--out", gate] + (["--sha", a.sha] if a.sha else []) + (["--auto"] if auto else [])
        self.need(self.run("de_gh.py", *args), "pr-gate")
        g = self.jload(gate)
        log(f"pr-gate：go={g.get('go')} {g.get('why', '')}")
        if not g.get("go"):
            return False                                   # 正常結束：不往下做
        head, head_repo, base_repo = g["head_sha"], g["head_repo"], g["base_repo"]
        if head_repo and head_repo == base_repo:
            pr_dir = self.fetch_pr_head(head)
        else:                                              # fork：不抓、不檢查；總管當第 1 類關掉
            pr_dir = self.path("pr")
            os.makedirs(pr_dir)
        pr_json = self.path("pr.json")
        self.need(self.run("de_gh.py", "pr-json", "--repo", self.repo, "--pr", a.pr, "--head-sha", head,
                           "--head-repo", head_repo, "--base-repo", base_repo, "--pr-dir", pr_dir, "--out", pr_json),
                  "pr-json")
        work, result, actions = self.path("work"), self.path("result.json"), self.path("actions.json")
        os.makedirs(work)
        self.need(self.run("de_steward.py", "process-pr", "--repo", self.repo, "--now", self.now, "--pr-json", pr_json,
                           "--pr-dir", pr_dir, "--work", work, "--result", result, "--actions", actions),
                  "process-pr")
        self.finish(actions, hop=a.hop, pr_sha=head)
        return True

    def human(self, action):
        a, actions = self.a, self.path("actions.json")
        args = ["human-action", "--repo", self.repo, "--now", self.now, "--action", action, "--actions", actions]
        for flag, v in (("--stage", a.stage), ("--last-round", a.last_round), ("--note", a.note)):
            if v:
                args.append(f"{flag}={v}")                      # --旗標=值：值以 -- 開頭也不會被當成選項（R06）
        if action == "switch-batch":                            # 來源提交＝這一次檢出的 main（切輪程式會用 git 核對成品與索引在這個提交裡）
            if not a.batch:
                raise Stop("switch-batch 要填 batch（批次名）")
            rc, head, err = self.git("rev-parse", "HEAD")
            if rc != 0:
                raise Stop(f"讀不到 main 的提交（git rev-parse）：{err}")
            out = self.path("delivery_prs.json")                # 換批前交付 PR 要結清（D0208 R01、D0218 S02）；查不到也不換
            self.need(self.run("de_gh.py", "delivery-prs", "--out", out), "查開著的交付 PR（de_gh delivery-prs）")
            prs = self.jload(out).get("prs")
            if not isinstance(prs, list):
                raise Stop("de_gh delivery-prs 的結果格式不對")
            if prs:
                raise Stop("還有開著的交付 PR，先結清再換批：" + "、".join(f"#{p.get('number')}" for p in prs))
            args += [f"--batch-id={a.batch}", f"--source-commit={head}", f"--work={self.path('work')}"]
        self.need(self.run("de_steward.py", *args), f"human-action {action}")
        self.finish(actions)
        return True

    def tick(self):
        actions = self.path("actions.json")
        self.need(self.run("de_clock.py", "tick", "--repo", self.repo, "--now", self.now, "--actions", actions,
                           "--report", self.path("tick.json")), "tick")
        self.finish(actions)
        return True

    def b1(self, cmd, finalists=None, resume=False):
        """start 或 advance。回傳 did（有沒有改東西）；did 是 true 時跑了 de_finish。"""
        actions, report = self.path("actions.json"), self.path("b1.json")
        args = [cmd, "--repo", self.repo, "--now", self.now, "--plan", os.path.join(self.repo, B1_PLAN),
                "--sample", os.path.join(self.repo, B1_SAMPLE), "--actions", actions, "--report", report]
        if cmd == "advance":
            if finalists:
                args.append(f"--finalists={finalists}")
            if resume:
                args += ["--resume"]
        self.need(self.run("de_b1_next.py", *args), f"de_b1_next {cmd}")
        did = bool(self.jload(report).get("did"))
        log(f"b1 {cmd}：did={did}")
        if did:
            self.finish(actions)
        return did

    # --- B1 advance 迴圈 ---
    def reset_to_main(self):
        """下一次 advance 之前：工作目錄重設成遠端 main（D0097 S04）。"""
        tx = os.path.join(self.repo, ".steward_tx")
        if os.path.exists(tx):
            if os.path.isfile(os.path.join(tx, "journal.json")):
                raise Stop(".steward_tx/journal.json 還在（上一次寫到一半被強制中斷）：不接著做")
            shutil.rmtree(tx, ignore_errors=True)          # 沒有 journal.json：只是沒清乾淨的空殼（clean 看不到被忽略的資料夾）
        for st in (("fetch", "-q", "--no-tags", "origin", G.MAIN_REF), ("checkout", "-q", "-f", "-B", G.MAIN, "FETCH_HEAD"),
                   ("clean", "-q", "-fd")):
            rc, _, err = self.git(*st)
            if rc != 0:
                raise Stop(f"把工作目錄重設成遠端 main 失敗（git {st[0]}）：{err}")

    def advance_loop(self, used):
        """used：已經叫過幾次 advance（b1-advance 那一次算 1）。"""
        while used < MAX_ADVANCE:
            self.reset_to_main()
            used += 1
            if not self.b1("advance"):
                return
        log(f"advance 已連叫 {MAX_ADVANCE} 次，這個事件到此為止（之後由時鐘或下一個事件接）")

    # --- 主流程 ---
    def go(self):
        a = self.a
        if a.source in ("pr", "schedule") and not self.has_state():
            log("main 上沒有 state.json（管線還沒開跑）：不處理")
            return 0
        os.makedirs(self.tmp)                              # 每次新的路徑；已經存在就失敗
        used = 0
        if a.action in ("process-pr", "process-pr-auto"):
            ran = self.pr_event(a.action == "process-pr-auto")
        elif a.action in ("continue", "redo", "switch-batch"):
            ran = self.human(a.action)
        elif a.action == "tick":
            ran = self.tick()
        elif a.action == "b1-start":
            ran = True
            self.b1("start")
        else:                                              # b1-advance：這一次就是第 1 次；did 是 false 就到此為止（R02）
            used = 1
            ran = self.b1("advance", a.finalists, a.resume)
        if ran:
            self.advance_loop(used)
        return self.failed


def build_parser():
    ap = argparse.ArgumentParser(description="德語版總管 workflow 的串接腳本")
    ap.add_argument("--action", required=True, choices=ACTIONS)
    ap.add_argument("--tmp", required=True)
    ap.add_argument("--source", default="manual", choices=SOURCES)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--pr", type=int)
    ap.add_argument("--sha")
    ap.add_argument("--hop", type=int, default=0)
    ap.add_argument("--stage")
    ap.add_argument("--last-round")
    ap.add_argument("--note")
    ap.add_argument("--finalists")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--batch")
    ap.add_argument("--now")
    ap.add_argument("--gh-repo")
    return ap


def parse(argv):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.hop < 0:
        ap.error("--hop 不能是負的")
    if a.pr is not None and a.pr < 1:
        ap.error("--pr 要是正整數")
    if a.gh_repo:
        os.environ["GITHUB_REPOSITORY"] = a.gh_repo
    return a


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        a = parse(argv)
    except SystemExit as e:
        return 2 if e.code not in (0, None) else 0
    try:
        return Event(a).go()
    except Stop as e:
        print(f"[de_event] {e}", file=sys.stderr)
        return e.code
    except FileExistsError as e:
        print(f"[de_event] --tmp 已經存在（每次要用新的路徑）：{e.filename}", file=sys.stderr)
        return 2
    except Exception as e:                                           # noqa: BLE001
        print(f"[de_event] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{str(e)[:200]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
