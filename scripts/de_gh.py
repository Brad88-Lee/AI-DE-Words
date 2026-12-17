#!/usr/bin/env python3
"""de_gh.py — 第 ③b 段共用的小模組（D0052 5-1）：對 GitHub 的操作、重試、名額紀錄，加兩支小命令。

de_finish.py、de_clock.py、de_watchdog.py 都經由這裡呼叫 gh；一律用 `gh api`（REST），不用 `gh issue`／`gh pr`
（那些走 GraphQL，欄位寫法不同；例如留言的作者，REST 是 `github-actions[bot]`）。

子命令
  pr-gate   自我觸發與手動重跑的入口第一步（5-2、4-2、4-3）：查 PR 現況，決定這一次要不要往下做，寫出
            {"go", "why", "state", "draft", "head_repo", "base_repo", "head_sha", "base_ref"}。
            PR 的目標分支不是 main 也不往下做（A5 ③，D0097 S02）；先查這一項，再處理 --auto 的名額。
            --auto（看門狗提出的）：一定要有 --sha；PR 上已有這一版的紀錄就不往下做，沒有就先留下紀錄（名額）。
            結束碼：0＝已經決定（看 go）；2＝查不到 PR、留紀錄失敗、用法錯誤（不往下做）。
  pr-json   寫出 process-pr 要的 pr.json。檔案清單不問 GitHub，用 git 從固定的那一版（--head-sha）算（D0053 S01）。
            任何一步做不到 → 結束碼 2、不寫檔。fork 的 PR 不抓、不檢查資料夾，files 是空的。

給其他程式用的：Gh（對 GitHub 的那一層，測試時換掉 runner）、quota_marker（自動入口的名額紀錄，4-2）、
  stuck_title、notice_2h_title。
找 Issue 去重只查「開著的」同標題（D0062 之後收緊，使用者 2026-11-26 選 A）：開著的 Issue 會被管線關掉、不會累積；
  清單讀不完就當成沒找到、照樣開（寧可多一張，不要不通知）。通知（[短暫停]、[停止]）不去重，直接開。

運作假設見 D0052 第 0 節。本模組只保證「gh 回什麼，程式就怎麼做」（假設 8）。
gh 要的環境變數（GH_TOKEN）由 workflow 給；repo 由 --gh-repo 或 GITHUB_REPOSITORY 給（owner/repo）。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from urllib.parse import quote

RETRY_SLEEPS = (5, 15, 30)          # 每個動作重試的間隔（秒）；共試 4 次（3-3，沿用英文版 gh_retry.sh）
                                    # 例外：觸發總管的 workflow 只送一次、不重試（D0060 B01；觸發沒有去重）
NO_RETRY = (404, 410, 422)          # 重試也不會變的回應
MAIN = "main"
MAIN_REF = f"refs/heads/{MAIN}"        # 抓遠端一律用完整名稱：同名標籤存在時，短名稱會解析到標籤（D0097 R01）
STEWARD_WORKFLOW = "de_steward.yml"     # 總管的 workflow 檔名（A5 要照這個名字；可用環境變數 DE_STEWARD_WORKFLOW 改）
WATCHDOG_WORKFLOW = "de_watchdog.yml"   # 看門狗的 workflow 檔名（同上，DE_WATCHDOG_WORKFLOW）
BOT = "github-actions[bot]"         # Actions 權杖留言時 REST 回的 user.login（A5、A6 要在真的 GitHub 上確認）
LABEL = "needs-human"
WAKE_PREFIX = "[wake-claude"
STUCK_PREFIX = "[總管卡住]"
WAKE_FAIL_PREFIX = "[喚醒失敗]"
NOTICE_2H_PREFIX = "[一輪超過 2 小時]"
QUOTA_MARK = "de-auto"              # 自動入口的名額紀錄（留言的第一行）
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
DELIVERY_RE = re.compile(r"^(?:word/[A-Z][0-9]{4}[ABC]\.json|word_log/[A-Z][0-9]{4}[ABC]_done\.md)$")   # 同 de_steward 的 OUT_RE、REP_RE
MAX_PAGES = 30                      # 清單最多讀幾頁（每頁 100 筆）；超過就當成失敗，不默默截斷


class Fatal(Exception):
    """用法或環境錯誤：結束碼 2。"""


class GhError(Exception):
    """一次 gh 呼叫失敗。status 是 HTTP 狀態碼（讀不出來就是 None）。"""

    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


class TooMany(GhError):
    """清單讀完 MAX_PAGES 頁還有（不是 GitHub 的錯；重試也一樣）。"""

    def __init__(self, msg):
        super().__init__(msg, 422)


def workflow_name(kind):
    if kind == "steward":
        return os.environ.get("DE_STEWARD_WORKFLOW") or STEWARD_WORKFLOW
    return os.environ.get("DE_WATCHDOG_WORKFLOW") or WATCHDOG_WORKFLOW


def run_gh(args, stdin=None):
    """真的呼叫 gh。回傳 (結束碼, stdout, stderr)。"""
    try:
        kw = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
        r = subprocess.run(["gh"] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           **kw)
    except OSError as e:
        return 127, "", f"執行不了 gh：{e}"
    return r.returncode, r.stdout, r.stderr


def retry_sleeps():
    """測試時用 DE_RETRY_SLEEP（秒）把間隔改短。"""
    v = os.environ.get("DE_RETRY_SLEEP")
    if v is None:
        return RETRY_SLEEPS
    try:
        return (float(v),) * len(RETRY_SLEEPS)
    except ValueError:
        return RETRY_SLEEPS


class Gh:
    """對 GitHub 的那一層。runner(args, stdin) → (rc, stdout, stderr)；測試時換成假的。"""

    def __init__(self, repo, runner=None, sleep=None, sleeps=None):
        if not repo or not re.match(r"^[\w.-]+/[\w.-]+$", repo):
            raise Fatal(f"repo 要寫成 owner/repo：{repo!r}（--gh-repo 或 GITHUB_REPOSITORY）")
        self.repo = repo
        self.runner = runner or run_gh
        self.sleep = sleep or time.sleep
        self.sleeps = tuple(sleeps) if sleeps is not None else retry_sleeps()

    # --- 底層 ---
    def api(self, method, path, body=None):
        """一次呼叫（不重試）。成功回傳解析後的 JSON（沒有內容是 None）。"""
        args = ["api", "-X", method, path, "-H", "Accept: application/vnd.github+json"]
        data = None
        if body is not None:
            args += ["--input", "-"]
            data = json.dumps(body, ensure_ascii=False)
        rc, out, err = self.runner(args, data)
        if rc != 0:
            m = re.search(r"\(HTTP (\d{3})\)", err or "")
            status = int(m.group(1)) if m else None
            tail = " ".join((err or "").split())[:160]
            raise GhError(f"gh {method} {path.split('?')[0]} 失敗（{status or f'結束碼 {rc}'}）：{tail}", status)
        if not (out or "").strip():
            return None
        try:
            return json.loads(out)
        except ValueError:
            raise GhError(f"gh {method} {path.split('?')[0]} 的回應不是 JSON") from None

    def retry(self, fn):
        """重試到成功或放棄（共 len(sleeps)+1 次）；404、410、422 不重試。放棄時把最後一次的錯誤往外丟。"""
        last = None
        for i in range(len(self.sleeps) + 1):
            try:
                return fn()
            except GhError as e:
                last = e
                if e.status in NO_RETRY:
                    break
            if i < len(self.sleeps):
                self.sleep(self.sleeps[i])
        raise last

    def each(self, path):
        """一頁一頁讀清單（每頁 100 筆）。讀完 MAX_PAGES 頁還有就丟 GhError（不默默截斷）。"""
        sep = "&" if "?" in path else "?"
        for page in range(1, MAX_PAGES + 1):
            got = self.api("GET", f"{path}{sep}per_page=100&page={page}")
            if not isinstance(got, list):
                raise GhError(f"gh GET {path.split('?')[0]} 的回應不是清單")
            yield from got
            if len(got) < 100:
                return
        raise TooMany(f"gh GET {path.split('?')[0]} 超過 {MAX_PAGES * 100} 筆")

    def pages(self, path):
        return list(self.each(path))

    # --- PR ---
    def pr(self, number):
        d = self.api("GET", f"repos/{self.repo}/pulls/{int(number)}")
        if not isinstance(d, dict) or "number" not in d:
            raise GhError(f"PR #{number} 的回應缺欄位")
        head, base = d.get("head") or {}, d.get("base") or {}
        return {"number": d["number"], "state": d.get("state"), "draft": bool(d.get("draft")),
                "merged": bool(d.get("merged")), "head_sha": head.get("sha"), "head_ref": head.get("ref"),
                "head_repo": (head.get("repo") or {}).get("full_name"),
                "base_repo": (base.get("repo") or {}).get("full_name"), "base_ref": base.get("ref")}

    def open_prs(self):
        """開著、目標分支是 main 的 PR（A5 ③，D0097 §8）：看門狗和總管看同一批；其他分支的 PR 不是交付。"""
        out = []
        for d in self.pages(f"repos/{self.repo}/pulls?state=open&base={MAIN}"):
            if (d.get("base") or {}).get("ref") != MAIN:         # 保險：GitHub 沒照 base 過濾時自己擋
                continue
            head = d.get("head") or {}
            out.append({"number": d["number"], "draft": bool(d.get("draft")), "head_sha": head.get("sha"),
                        "head_ref": head.get("ref")})
        return out

    def pr_files(self, number):
        return [f.get("filename") for f in self.pages(f"repos/{self.repo}/pulls/{int(number)}/files")]


    def comment(self, number, body):
        return self.api("POST", f"repos/{self.repo}/issues/{int(number)}/comments", {"body": body})

    def close_pr(self, number):
        """關 PR；已經關掉（或已合併）算成功（3-3）。回傳 'closed' 或 'already'。"""
        if self.pr(number)["state"] != "open":
            return "already"
        self.api("PATCH", f"repos/{self.repo}/pulls/{int(number)}", {"state": "closed"})
        return "closed"

    def branch_date(self, ref):
        """分支最後一個提交的時間（ISO 字串）；分支不存在回 None。"""
        try:
            d = self.api("GET", f"repos/{self.repo}/branches/{quote(ref, safe='/')}")
        except GhError as e:
            if e.status == 404:
                return None
            raise
        return (((d or {}).get("commit") or {}).get("commit") or {}).get("committer", {}).get("date")

    # --- Issue ---
    def each_issue(self, state="open", label=None):
        """Issue（不含 PR），新的在前。state：open、closed、all。"""
        path = f"repos/{self.repo}/issues?state={state}" + (f"&labels={quote(label)}" if label else "")
        for i in self.each(path):
            if "pull_request" not in i:
                yield {"number": i["number"], "title": i.get("title") or "", "body": i.get("body") or "",
                       "state": i.get("state"), "created_at": i.get("created_at")}

    def issues(self, state="open", label=None):
        return list(self.each_issue(state, label))

    def create_issue(self, title, body, labels=()):
        d = self.api("POST", f"repos/{self.repo}/issues", {"title": title, "body": body, "labels": list(labels)})
        if not isinstance(d, dict) or not isinstance(d.get("number"), int):
            raise GhError("開 Issue 的回應沒有編號")
        return d["number"]

    def close_issue(self, number):
        """關 Issue；已經關掉也算成功（PATCH 成同一個狀態）。"""
        self.api("PATCH", f"repos/{self.repo}/issues/{int(number)}", {"state": "closed"})

    def find_open_title(self, title, label=LABEL):
        """開著、同標題的 Issue；沒有回 None。清單讀不完（TooMany）也當成沒有：照樣開，寧可多一張。"""
        try:
            for i in self.each_issue("open", label):
                if i["title"] == title:
                    return i["number"]
        except TooMany:
            return None
        return None

    def ensure_issue(self, title, body, labels, find):
        """先找再開：第一次建立之前、每一次重試之前都先 find()（建立成功但回報失敗時，重試會找到剛開的那張）。
        find 本身失敗（GitHub 的錯）就不開，算這一次失敗。回傳 (編號, 是不是這次新開的)。"""
        def once():
            n = find()
            if n is not None:
                return n, False
            return self.create_issue(title, body, labels), True
        return self.retry(once)

    # --- workflow ---
    def dispatch(self, workflow, inputs):
        """workflow_dispatch（跑 main 上的版本）。inputs 的值一律轉成字串。
        ref 送完整名稱 refs/heads/main：短名稱 main 遇到同名標籤時會落在哪一個，GitHub 文件沒寫；落在標籤，
        兩個 workflow 的 if 會把執行跳過，等於沒觸發（A6 第 ① 段實測：API 接受完整名稱，run 落在 main、不被跳過）。
        GitHub 不會替觸發去重：「觸發成功但回報失敗」時重送會多一次執行。觸發總管的呼叫端只送一次（D0060 B01）。"""
        body = {"ref": MAIN_REF, "inputs": {k: str(v) for k, v in inputs.items() if v is not None}}
        self.api("POST", f"repos/{self.repo}/actions/workflows/{workflow}/dispatches", body)

    # --- 自動入口的名額紀錄（4-2） ---
    def quota_record(self, pr, sha):
        """PR 上這一版的紀錄（只認 Actions 自己留的留言）；回傳那則留言的時間，沒有回 None。
        讀完 MAX_PAGES 頁都沒找到就丟 TooMany（不當成「沒有紀錄」：名額的保護要留著）。"""
        mark = quota_marker(pr, sha)
        for c in self.each(f"repos/{self.repo}/issues/{int(pr)}/comments"):    # 逐頁找、找到就停（D0064 R08）
            if (c.get("user") or {}).get("login") == BOT and first_line(c.get("body")) == mark:
                return c.get("created_at") or ""
        return None


def first_line(text):
    return (text or "").lstrip("﻿").split("\n", 1)[0].strip()


def quota_marker(pr, sha):
    return f"{QUOTA_MARK} pr={int(pr)} sha={sha}"


def stuck_title(pr, sha=None):
    return f"{STUCK_PREFIX} PR #{int(pr)}" + (f" {sha[:7]}" if sha else "")


def notice_2h_title(rid, timer_from):
    return f"{NOTICE_2H_PREFIX} {rid} 起算 {timer_from}"


def write_json(path, data):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


# ---------- pr-gate ----------

def pr_gate(gh, pr, sha=None, auto=False):
    """回傳要寫出去的 dict。查不到 PR 或留紀錄失敗丟 GhError（結束碼 2）。"""
    if sha is not None and not SHA_RE.match(sha):
        raise Fatal("--sha 要是完整的 40 個十六進位字元（小寫）")
    if auto and not sha:
        raise Fatal("--auto 一定要有 --sha")
    info = gh.retry(lambda: gh.pr(pr))
    out = {"go": False, "why": "", "state": info["state"], "draft": info["draft"], "head_repo": info["head_repo"],
           "base_repo": info["base_repo"], "head_sha": info["head_sha"],
           "base_ref": info["base_ref"]}
    if info["state"] != "open":
        out["why"] = "PR 已經關了"
    elif info["draft"]:
        out["why"] = "草稿 PR 不處理"
    elif not info["head_sha"]:
        raise GhError(f"PR #{pr} 讀不到 head 的版本")
    elif info["base_ref"] != MAIN:
        out["why"] = f"PR 的目標分支是 {info['base_ref']}，不是 {MAIN}；不處理（保留開著）"
    elif sha and info["head_sha"] != sha:
        out["why"] = "PR 目前的版本不是指定的那一版；留給新版本自己的事件"
    elif auto:
        if gh.retry(lambda: gh.quota_record(pr, sha)) is not None:
            out["why"] = "這一版已經有自動處理的紀錄（名額用掉了）"
        else:
            _leave_quota(gh, pr, sha)
            out.update(go=True, why="已留下這一版的紀錄，往下處理")
    else:
        out.update(go=True, why="往下處理")
    return out


def delivery_prs(gh):
    """開著、目標分支是 main、改到交付檔的 PR（草稿也算：換批之前要結清，D0218 S02）。回傳 {"prs": [...]}；查詢失敗丟 GhError。"""
    out = []
    for p in gh.retry(gh.open_prs):
        files = gh.retry(lambda n=p["number"]: gh.pr_files(n))
        hit = sorted(f for f in files if isinstance(f, str) and DELIVERY_RE.match(f))
        if hit:
            out.append({"number": p["number"], "draft": p["draft"], "head_sha": p["head_sha"], "files": hit[:10]})
    return {"prs": out}


def _leave_quota(gh, pr, sha):
    """留下名額紀錄。重試之前先看紀錄是不是其實已經留下了（留言成功但回報失敗）。"""
    body = (f"{quota_marker(pr, sha)}\n\n總管：看門狗提出重新處理 PR #{int(pr)} 的這一版（`{sha}`），自動入口已受理。"
            "同一版不會再自動處理；需要時請到 Actions 手動執行 `process-pr`。")
    state = {"first": True}

    def once():
        if not state["first"] and gh.quota_record(pr, sha) is not None:
            return
        state["first"] = False
        gh.comment(pr, body)
    gh.retry(once)


# ---------- pr-json ----------

def _git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd] + list(args), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, r.stdout, r.stderr


def pr_files_from_git(repo, head_sha):
    """固定那一版相對於「它和工作目錄目前提交的共同祖先」改到的檔（新增、修改、刪除都算；改名算刪一個、加一個）。"""
    if _git(repo, "cat-file", "-e", f"{head_sha}^{{commit}}")[0] != 0:
        rc, _, err = _git(repo, "fetch", "-q", "--no-tags", "origin", head_sha)
        if rc != 0 or _git(repo, "cat-file", "-e", f"{head_sha}^{{commit}}")[0] != 0:
            raise Fatal(f"抓不到 {head_sha[:12]} 這一版：{' '.join(err.split())[:120]}")
    rc, base, _ = _git(repo, "merge-base", "HEAD", head_sha)
    base = base.strip()
    if rc != 0 or not SHA_RE.match(base):
        raise Fatal("找不到 PR 和 main 的共同祖先（工作目錄要有完整的歷史）")
    rc, out, err = _git(repo, "-c", "core.quotepath=off", "diff", "--name-only", "--no-renames", "-z", base, head_sha)
    if rc != 0:
        raise Fatal(f"算不出檔案清單：{' '.join(err.split())[:120]}")
    return [x for x in out.split("\0") if x]


def pr_json(repo, number, head_sha, head_repo, base_repo, pr_dir):
    if not SHA_RE.match(head_sha or ""):
        raise Fatal("--head-sha 要是完整的 40 個十六進位字元（小寫）")
    out = {"number": int(number), "head_repo": head_repo, "base_repo": base_repo, "head_sha": head_sha, "files": []}
    if not head_repo or head_repo != base_repo:           # fork：不抓、不檢查資料夾；process-pr 會當第 1 類關掉
        return out
    out["files"] = pr_files_from_git(repo, head_sha)
    rc, top, _ = _git(pr_dir, "rev-parse", "--show-toplevel")
    if rc != 0 or os.path.realpath(top.strip()) != os.path.realpath(pr_dir):
        raise Fatal("PR 檢出資料夾不是獨立的 git 檢出")
    rc, at, _ = _git(pr_dir, "rev-parse", "HEAD")
    if rc != 0 or at.strip() != head_sha:
        raise Fatal(f"PR 檢出資料夾的版本（{at.strip()[:12]}）不是 --head-sha（{head_sha[:12]}）")
    return out


# ---------- 命令列 ----------

def gh_repo(arg):
    return arg or os.environ.get("GITHUB_REPOSITORY") or ""


def _main(argv):
    ap = argparse.ArgumentParser(description="德語版第 ③b 段：pr-gate、pr-json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pr-gate")
    p.add_argument("--pr", type=int, required=True)
    p.add_argument("--sha")
    p.add_argument("--auto", action="store_true")
    p.add_argument("--out", required=True)
    p.add_argument("--gh-repo")
    p = sub.add_parser("delivery-prs")
    p.add_argument("--out", required=True)
    p.add_argument("--gh-repo")
    p = sub.add_parser("pr-json")
    p.add_argument("--repo", default=".")
    p.add_argument("--pr", type=int, required=True)
    for x in ("--head-sha", "--head-repo", "--base-repo", "--pr-dir", "--out"):
        p.add_argument(x, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "pr-gate":
        out = pr_gate(Gh(gh_repo(a.gh_repo)), a.pr, a.sha or None, a.auto)
        write_json(a.out, out)
        print(f"go={'true' if out['go'] else 'false'} {out['why']}")
    elif a.cmd == "delivery-prs":
        out = delivery_prs(Gh(gh_repo(a.gh_repo)))
        write_json(a.out, out)
        print(f"delivery_prs={[p['number'] for p in out['prs']]}")
    else:
        out = pr_json(a.repo, a.pr, a.head_sha, a.head_repo, a.base_repo, a.pr_dir)
        write_json(a.out, out)
        print(f"files={len(out['files'])}")
    return 0


def main(argv=None):
    """外框：用法、環境、gh 的錯誤都不出現 traceback；結束碼 2。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        return _main(argv)
    except SystemExit as e:
        return 2 if e.code not in (0, None) else 0
    except (Fatal, GhError) as e:
        print(f"[de_gh] {e}", file=sys.stderr)
        return 2
    except Exception as e:                                           # noqa: BLE001
        print(f"[de_gh] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{str(e)[:200]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
