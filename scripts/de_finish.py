#!/usr/bin/env python3
"""de_finish.py — 總管的收尾（A4 第 ③b 段，D0052 第 3 點與 4-3）：提交並推送，再照 actions.json 執行各個動作。

只在第 ③a 段的命令（process-pr、human-action）或 de_clock.py tick 結束碼 0 之後呼叫：
  python3 -I scripts/de_finish.py --repo . --now $NOW --actions <那一次的 actions.json> \
          [--hop 0] [--pr-sha <這一次事件固定的 head_sha>] [--report finish.json] [--gh-repo owner/repo]

順序（3-1、3-2）
  0. commit_message 不是 null：只把管線的路徑（COMMIT_PATHS）加進去、提交、推上 main。不 pull、不 rebase（3-1）。
     推送失敗（重試之後）→ 結束碼 2，一次 gh 都不呼叫。推送回報失敗但遠端的 main 已經是這個提交 → 當成功。
  1. PR：留言 → 關閉 → 刪分支（用 git 帶預期版本刪：分支已經換版就保留，D0097 S03）
  2. 關舊的喚醒 Issue（連同看門狗開的 [喚醒失敗]、[總管卡住]）
  3. 關舊的通知 Issue
  4. 開新的通知 Issue（不去重；開不成就是結束碼 1，由 A5 的 [總管失敗] 通知人）→ record-issue → 第二次提交並推送
  5. 重新驗證或喚醒（3-4）；自我觸發最多連續 MAX_HOPS 次，到上限改開 [總管卡住]（4-3）
  6. 有 wake 就啟動看門狗
推送之後不回頭（假設 5）：每個動作重試，還是失敗就記下來、繼續做下一個。

結束碼：0＝全部做完；1＝已推送（或不用推送），但有動作沒做完；2＝推送之前就失敗，或用法、環境錯誤。
--report：結束碼、有沒有推送、推送之前失敗在哪一步（error）、每個動作的成敗。讀得懂參數之後的每一條結束路徑都會寫
（D0064 R01）；報告本身寫不出來只印到 stderr，不改結束碼（R10）。看門狗不讀它，看的是 GitHub 上的實際狀態。
"""
import argparse
import json
import os
import subprocess
import sys
import time

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import de_gh as G          # noqa: E402
import de_steward as S     # noqa: E402

COMMIT_PATHS = ("state.json", "jobs.md", "word", "word_log", "metrics", "attempts", "de_used_emoji.txt")
MAX_HOPS = 2                        # 一條鏈最多連續自我觸發幾次（4-3）
GIT_NAME = "github-actions[bot]"
GIT_EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"
ACTION_KEYS = ("pr", "close_pr", "delete_branch", "comment", "wake", "open_issue", "close_issue",
               "close_wake_issues", "revalidate_pr", "commit_message", "refused")


class PushFailed(Exception):
    pass


class StepFailed(Exception):
    """這個動作沒做完（已經記下原因），繼續做下一個。"""


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo] + list(args), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, r.stdout.strip(), " ".join(r.stderr.split())[:200]


def commit_push(repo, message, sleep=time.sleep, sleeps=None):
    """只提交 COMMIT_PATHS，推上 main。回傳提交的 sha；沒有東西要提交回 None。
    推送失敗丟 PushFailed（本機的提交留著，照假設 2 由外面丟棄）；其他 git 錯誤丟 G.Fatal。"""
    sleeps = G.retry_sleeps() if sleeps is None else sleeps
    paths = [p for p in COMMIT_PATHS
             if os.path.lexists(os.path.join(repo, p)) or git(repo, "ls-files", "--", p)[1]]
    if paths:
        rc, _, err = git(repo, "add", "-A", "--", *paths)
        if rc != 0:
            raise G.Fatal(f"git add 失敗：{err}")
    if git(repo, "diff", "--cached", "--quiet")[0] == 0:
        return None
    rc, _, err = git(repo, "-c", f"user.name={GIT_NAME}", "-c", f"user.email={GIT_EMAIL}", "commit", "-q", "-m", message)
    if rc != 0:
        raise G.Fatal(f"git commit 失敗：{err}")
    sha = git(repo, "rev-parse", "HEAD")[1]
    err = ""
    for i in range(len(sleeps) + 1):
        rc, _, err = git(repo, "push", "-q", "origin", f"HEAD:refs/heads/{G.MAIN}")
        if rc == 0:
            return sha
        rc, out, _ = git(repo, "ls-remote", "origin", f"refs/heads/{G.MAIN}")      # 小保險：其實已經推上去了
        if rc == 0 and out.split()[:1] == [sha]:
            return sha
        if i < len(sleeps):
            sleep(sleeps[i])
    raise PushFailed(f"推送 main 失敗：{err}")


def read_state(repo):
    return S.jload(os.path.join(repo, "state.json"), "state.json ")


class Finish:
    def __init__(self, repo, now, act, gh, hop=0, pr_sha=None, log=print):
        self.repo, self.now, self.act, self.gh = repo, now, act, gh
        self.hop, self.pr_sha, self.log = hop, pr_sha, log
        self.steps = []
        self.commit = None

    def step(self, name, fn):
        try:
            detail, ok = fn(), True
        except Exception as e:                                       # noqa: BLE001  推送之後不回頭：記下來、繼續做
            known = isinstance(e, (G.GhError, StepFailed, PushFailed, S.Fatal, G.Fatal))
            detail, ok = (str(e) if known else f"內部錯誤 {type(e).__name__}：{str(e)[:160]}"), False
        self.steps.append({"step": name, "ok": ok, "detail": detail or ""})
        self.log(f"[de_finish] {'ok ' if ok else '失敗'} {name} {detail or ''}".rstrip())
        return ok

    # --- 各個動作 ---
    def _moved(self, info):
        """這一次事件固定了版本（--pr-sha），而 PR 已經換成別的版本：不關、不刪，留給新版本自己的事件（D0064 R02）。
        沒有 --pr-sha 的（人工動作）照常關整張 PR。"""
        return self.pr_sha is not None and info["state"] == "open" and info["head_sha"] != self.pr_sha

    def _close_pr(self, pr):
        info = self.gh.retry(lambda: self.gh.pr(pr))
        if self._moved(info):
            return f"PR 已經換成 {(info['head_sha'] or '')[:7]}，不關"
        return self.gh.retry(lambda: self.gh.close_pr(pr))

    def _delete_branch(self, pr):
        info = self.gh.retry(lambda: self.gh.pr(pr))
        if not info["head_repo"] or info["head_repo"] != info["base_repo"]:
            return "fork 的分支不刪"
        if self._moved(info):
            return f"PR 已經換成 {(info['head_sha'] or '')[:7]}，分支不刪"
        ref = info["head_ref"]
        if not ref or ref == G.MAIN or ref.startswith("-") or git(self.repo, "check-ref-format", f"refs/heads/{ref}")[0] != 0:
            raise StepFailed(f"不刪這個分支：{ref!r}")
        expect = self.pr_sha or info["head_sha"]                 # 沒有固定版本的人工動作：用 PR 目前的版本
        if not G.SHA_RE.match(expect or ""):
            raise StepFailed(f"{ref}：沒有可以當預期版本的 sha，不刪")
        return f"{ref}：{self._lease_delete(ref, expect)}"

    def _lease_delete(self, ref, expect, sleep=time.sleep):
        """git push --force-with-lease=<分支>:<預期版本> origin :<分支>（D0097 S03）：分支還停在預期版本才刪。
        失敗時先查遠端分支（ls-remote）：已不在＝成功；已換版＝保留（不算失敗）；還在原版或查不到＝重試，
        重試用完才算失敗。"""
        full, sleeps = f"refs/heads/{ref}", G.retry_sleeps()
        err, confirmed = "", False
        for i in range(len(sleeps) + 1):
            rc, _, err = git(self.repo, "push", "-q", f"--force-with-lease={full}:{expect}", "origin", f":{full}")
            if rc == 0:
                return "deleted"
            rc, out, _ = git(self.repo, "ls-remote", "origin", full)
            confirmed = rc == 0                                    # 這一輪有沒有查到遠端的實際狀態
            if confirmed:
                now = [ln.split()[0] for ln in out.splitlines() if ln.split()[1:] == [full]]   # 只認完全相同的名字
                if not now:
                    return "already"
                if now != [expect]:
                    return f"分支已換版（{now[0][:7]}），不刪"
            if i < len(sleeps):
                sleep(sleeps[i])
        if not confirmed:                                          # ls-remote 一直失敗：不知道分支還在不在（R03）
            raise StepFailed(f"{ref}：刪除失敗，而且查不到遠端分支的狀態（無法確認遠端分支）：{err}")
        raise StepFailed(f"{ref}：刪不掉（分支還在原版）：{err}")

    def _close_wake_issues(self):
        prefixes = (G.WAKE_PREFIX, G.WAKE_FAIL_PREFIX, G.STUCK_PREFIX)
        todo = [i["number"] for i in self.gh.retry(lambda: self.gh.issues("open")) if i["title"].startswith(prefixes)]
        bad = []
        for n in todo:
            try:
                self.gh.retry(lambda n=n: self.gh.close_issue(n))
            except G.GhError:
                bad.append(n)
        if bad:
            raise StepFailed(f"沒關成：{bad}")
        return f"關了 {len(todo)} 張"

    def _open_issue(self, oi):
        """開通知（3-3，D0062 之後收緊）：不去重，照樣重試；「建立成功但回報失敗」時會多一張（已知限制）。"""
        self.opened = self.gh.retry(lambda: self.gh.create_issue(oi["title"], oi["body"], oi.get("labels") or []))
        return f"#{self.opened}"

    def _record_issue(self):
        S.record_issue(self.repo, self.now, self.opened)
        commit_push(self.repo, f"總管：記錄 Issue #{self.opened}")
        return f"#{self.opened}"

    def _revalidate(self, pr, sha):
        if self.hop < MAX_HOPS:
            # 只送一次、不重試（D0060 B01）：觸發沒有去重，重送會讓同一個 hop 跑好幾次。
            # 沒送出去時 PR 還開著，由看門狗提出（4-2）；看門狗也不在就由逾時檢查接手。
            self.gh.dispatch(G.workflow_name("steward"), {"action": "process-pr", "pr": pr, "hop": self.hop + 1,
                                                          "sha": sha})
            return f"PR #{pr} hop {self.hop + 1}" + (f" sha {sha[:7]}" if sha else "")
        title = G.stuck_title(pr, sha)
        body = (f"PR #{pr} 已經連續自我觸發 {MAX_HOPS} 次，套用前的檢查還是不符，總管不再自動重試。\n"
                "處理方式：看這個 PR 最近幾次總管執行的紀錄；排除後到 Actions → 總管 → Run workflow，"
                f"`action` 選 `process-pr`、`pr` 填 {pr}。")
        self.gh.ensure_issue(title, body, [G.LABEL], lambda: self.gh.find_open_title(title))
        raise StepFailed(f"PR #{pr} 自我觸發已達上限 {MAX_HOPS} 次，改開 {title}")

    def _watchdog(self):
        st = read_state(self.repo)
        inputs = {"stage": st["stage"], "round": st["round"], "attempt": st["attempt"]}
        self.gh.retry(lambda: self.gh.dispatch(G.workflow_name("watchdog"), inputs))
        return f"{st['round']}-{st['stage']} attempt {st['attempt']}"

    # --- 主流程 ---
    def run(self):
        act, gh = self.act, self.gh
        if act.get("commit_message"):
            self.commit = commit_push(self.repo, act["commit_message"])       # PushFailed 往外丟：結束碼 2
            self.log(f"[de_finish] 已推送 {self.commit}" if self.commit else "[de_finish] 沒有需要提交的變更")
        pr = act.get("pr")
        if pr is not None:
            if act.get("comment"):
                self.step("pr_comment", lambda: gh.retry(lambda: gh.comment(pr, act["comment"])) and None)
            if act.get("close_pr"):
                self.step("pr_close", lambda: self._close_pr(pr))
            if act.get("delete_branch"):
                self.step("pr_delete_branch", lambda: self._delete_branch(pr))
        if act.get("close_wake_issues"):
            self.step("close_wake_issues", self._close_wake_issues)
        if act.get("close_issue") is not None:
            n = act["close_issue"]
            self.step("close_issue", lambda: gh.retry(lambda: gh.close_issue(n)) or f"#{n}")
        if act.get("open_issue"):
            if self.step("open_issue", lambda: self._open_issue(act["open_issue"])):
                self.step("record_issue", self._record_issue)
        reval, wake = act.get("revalidate_pr"), act.get("wake")
        do_wake, sha = bool(wake), None
        if reval is not None and wake:                       # continue 遇到留著的 PR（3-4）
            try:
                info = gh.retry(lambda: gh.pr(reval))
                if info["state"] == "open":
                    do_wake, sha = False, info["head_sha"]
                else:
                    reval = None                             # 已關或已合併：照 wake 喚醒
            except G.GhError as e:
                do_wake = False                              # 查不到：當成還開著，只重新驗證（不帶版本）
                self.log(f"[de_finish] 查不到 PR #{reval} 的狀態，當成還開著：{e}")
        elif reval is not None:
            sha = self.pr_sha if reval == pr else None       # 這一次正在處理的 PR：帶這一次固定的版本
        if reval is not None:
            self.step("revalidate", lambda: self._revalidate(reval, sha))
        if do_wake and wake.get("issue"):
            issue = wake["issue"]
            self.step("wake", lambda: f"#{gh.retry(lambda: gh.create_issue(issue['title'], issue['body']))}")
        if wake:
            self.step("watchdog", self._watchdog)
        return 0 if all(s["ok"] for s in self.steps) else 1


def load_actions(path):
    try:
        with open(path, encoding="utf-8") as f:
            act = json.load(f)
    except (OSError, ValueError) as e:
        raise G.Fatal(f"讀不到 actions.json：{e}") from None
    if not isinstance(act, dict) or any(k not in act for k in ACTION_KEYS):
        raise G.Fatal("actions.json 的格式不對（缺鍵）")
    return act


def finish(repo, now, actions_path, gh, hop=0, pr_sha=None, report=None, log=print):
    """回傳結束碼。"""
    S._dt(now)
    S.guard(repo)                                    # .steward_tx/journal.json 還在：上一次被強制中斷（假設 2）
    if pr_sha is not None and not G.SHA_RE.match(pr_sha):
        raise G.Fatal("--pr-sha 要是完整的 40 個十六進位字元（小寫）")
    if hop < 0:
        raise G.Fatal("--hop 不能是負的")
    act = load_actions(actions_path)
    f = Finish(repo, now, act, gh, hop, pr_sha, log)
    error = None
    try:
        code, pushed = f.run(), True
    except PushFailed as e:
        log(f"[de_finish] {e}；不做任何外部動作")
        code, pushed, error = 2, False, {"step": "push", "detail": str(e)}
    except (G.Fatal, S.Fatal) as e:              # 提交之前就失敗（git add、git commit；D0064 R01）
        log(f"[de_finish] {e}；不做任何外部動作")
        code, pushed, error = 2, False, {"step": "commit", "detail": str(e)}
    except Exception as e:                       # noqa: BLE001  推送之前的程式內部錯誤：一樣要有報告
        log(f"[de_finish] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{str(e)[:200]}")
        code, pushed, error = 2, False, {"step": "internal", "detail": f"{type(e).__name__}：{str(e)[:200]}"}
    if report:
        try:
            G.write_json(report, {"exit": code, "pushed": pushed, "commit": f.commit, "error": error, "steps": f.steps})
        except OSError as e:                     # 報告寫不出來不改結束碼（D0064 R10）：推送了就是推送了
            print(f"[de_finish] 報告寫不出來：{e}", file=sys.stderr)
    return code


def _main(argv):
    ap = argparse.ArgumentParser(description="德語版總管的收尾：提交並推送、照 actions.json 執行")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--now", required=True)
    ap.add_argument("--actions", required=True)
    ap.add_argument("--hop", type=int, default=0)
    ap.add_argument("--pr-sha")
    ap.add_argument("--report")
    ap.add_argument("--gh-repo")
    a = ap.parse_args(argv)
    return finish(a.repo, a.now, a.actions, G.Gh(G.gh_repo(a.gh_repo)), a.hop, a.pr_sha or None, a.report)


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
        print(f"[de_finish] {e}", file=sys.stderr)
        return 2
    except Exception as e:                                           # noqa: BLE001
        print(f"[de_finish] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{str(e)[:200]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
