#!/usr/bin/env python3
"""第 ③b 段測試共用的架子（D0052 6-1）。在 seg3a_env.Env 的暫存資料夾上再加：

- 真的 git：工作目錄是一個 git repo，origin 是本機的空遠端（bare）；真的提交、真的推送。
- 假的 gh：暫存資料夾裡產生一支叫 gh 的小程式（PATH 最前面），現況在 github.json（見 fake_github.py）。
- AI 的交付：在另一份 clone 開分支、提交、推上遠端，並在假的 GitHub 登記成 PR。
- 「一個事件」＝照 A5 的 workflow 會做的步驟，用命令列依序跑：
    PR 事件：  [pr-gate →] 檢出 PR 的固定版本 → pr-json → process-pr → de_finish
    人工動作：human-action → de_finish
    時鐘：    de_clock tick → de_finish
  每個事件開始前把工作目錄重設成遠端的 main（假設 1：每個事件從 main 已提交的版本開始）。
- drain()：把假的 GitHub 上被觸發的總管 workflow 一個一個跑掉（模擬自我觸發）。
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seg3a_env as E                    # noqa: E402
from fake_github import FakeGitHub       # noqa: E402

S = E.S
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
import de_gh as G                        # noqa: E402

REPO = "o/r"
REAL_GIT = shutil.which("git")
GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}

GIT_WRAPPER = '''#!{py} -I
import json, os, subprocess, sys
REAL, STATE = {real!r}, os.environ["FAKE_GIT_STATE"]
args = sys.argv[1:]
if "push" in args and any(a.startswith(":refs/heads/") for a in args):       # 刪分支的推送（D0097 S03）：另外計
    with open(STATE, encoding="utf-8") as f:
        st = json.load(f)
    st["del"] = st.get("del", 0) + 1
    mode = st.get("del_plan", {{}}).get(str(st["del"]))
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f)
    if mode == "fail":
        sys.stderr.write("fake git：刪分支失敗（模擬）\\n")
        sys.exit(1)
    os.execv(REAL, [REAL] + args)
if "push" in args:
    with open(STATE, encoding="utf-8") as f:
        st = json.load(f)
    st["push"] += 1
    mode = st["plan"].get(str(st["push"]))
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f)
    if mode == "fail":
        sys.stderr.write("fake git：推送失敗（模擬）\\n")
        sys.exit(1)
    rc = subprocess.call([REAL] + args)
    if mode == "lie":
        sys.stderr.write("fake git：推送成功但回報失敗（模擬）\\n")
        sys.exit(1)
    sys.exit(rc)
os.execv(REAL, [REAL] + args)
'''


class Env3b:
    def __init__(self, rounds=("T9001",), last_round=None, start=True):
        self.base = E.Env(rounds, last_round, start=False)
        self.root, self.repo, self.pr_dir, self.work = self.base.root, self.base.repo, self.base.pr, self.base.work
        self.remote, self.ai, self.bin, self.tmp = (os.path.join(self.root, x) for x in ("remote.git", "ai", "bin", "tmp"))
        os.makedirs(self.bin)
        os.makedirs(self.tmp)
        self.fake = FakeGitHub(os.path.join(self.root, "github.json"), REPO)
        with open(os.path.join(self.bin, "gh"), "w", encoding="utf-8") as f:
            f.write(f"#!{sys.executable} -I\nimport sys\nsys.path.insert(0, {HERE!r})\nimport fake_github\n"
                    "sys.exit(fake_github.cli())\n")
        os.chmod(os.path.join(self.bin, "gh"), 0o755)
        self.git_state = os.path.join(self.root, "git_plan.json")
        self.environ = dict(os.environ, **GIT_ENV, PATH=self.bin + os.pathsep + os.environ.get("PATH", ""),
                            FAKE_GH_STATE=self.fake.path, FAKE_GIT_STATE=self.git_state, GITHUB_REPOSITORY=REPO,
                            DE_RETRY_SLEEP="0")
        self.seq = 0
        self.pr_no = 100
        self.events = []                     # 每個事件的紀錄（run_segment3b 用）
        self.g(self.root, "init", "-q", "--bare", "-b", "main", self.remote)
        with open(os.path.join(self.repo, ".gitignore"), "w", encoding="utf-8") as f:
            f.write(".steward_tx/\n")
        self.g(self.repo, "init", "-q", "-b", "main")
        self.g(self.repo, "add", "-A")
        self.g(self.repo, "commit", "-q", "-m", "初始")
        self.g(self.repo, "remote", "add", "origin", self.remote)
        self.g(self.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        self.g(self.root, "clone", "-q", self.remote, self.ai)
        if start:
            self.human("continue")

    def close(self):
        self.base.close()

    # --- 小工具 ---
    def g(self, cwd, *args, check=True):
        r = subprocess.run([REAL_GIT, "-C", cwd] + list(args), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", env=dict(os.environ, **GIT_ENV))
        if check and r.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} 失敗：{r.stderr}")
        return r.stdout.strip()

    def run(self, script, *args, env=None):
        """用命令列跑 scripts/ 的程式（python3 -I）。回傳 (結束碼, stdout, stderr)。"""
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, script)] + [str(a) for a in args],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                           env=dict(self.environ, **(env or {})), cwd=self.root)
        return r.returncode, r.stdout, r.stderr

    def new(self, name):
        self.seq += 1
        return os.path.join(self.tmp, f"{self.seq:04d}_{name}")

    @staticmethod
    def jread(path):
        return E.jread(path) if os.path.exists(path) else None

    @property
    def now(self):
        return self.base.now

    def tick(self, minutes=1):
        return self.base.tick(minutes)

    def fresh(self):
        """把工作目錄重設成遠端的 main（每個事件的起點）。"""
        self.g(self.repo, "fetch", "-q", "--no-tags", "origin", "refs/heads/main")
        self.g(self.repo, "checkout", "-q", "-f", "-B", "main", "FETCH_HEAD")
        self.g(self.repo, "clean", "-q", "-fdx")

    def state(self):
        """遠端 main 上的 state.json。"""
        return json.loads(self.g(self.remote, "show", "refs/heads/main:state.json"))

    def remote_head(self):
        return self.g(self.remote, "rev-parse", "refs/heads/main")

    def remote_branch(self, name):
        """遠端（真的 git）上這個分支的 sha；不在回 None。"""
        out = self.g(self.remote, "for-each-ref", "--format=%(objectname)", f"refs/heads/{name}")
        return out or None

    def remote_log(self):
        return self.g(self.remote, "log", "--format=%s", "refs/heads/main").split("\n")

    def dirty(self):
        """工作目錄裡沒有提交的東西（整輪跑完應該是空的）。"""
        return self.g(self.repo, "status", "--porcelain")

    def gh(self):
        """程式內直接用的 Gh（接假的 GitHub，不等待）。"""
        return G.Gh(REPO, runner=self.fake.runner, sleep=lambda s: None, sleeps=(0, 0, 0))

    def wrap_git(self, del_plan=None, **plan):
        """之後由 scripts/ 的程式發出的第 N 次 push：plan={N: 'fail'（沒推就回失敗）或 'lie'（推了卻回失敗）}。
        刪分支的推送（目的地是 :refs/heads/…）另外數：del_plan={N: 'fail'}（沒刪就回失敗）。"""
        with open(self.git_state, "w", encoding="utf-8") as f:
            json.dump({"push": 0, "plan": {str(k): v for k, v in plan.items()},
                       "del": 0, "del_plan": {str(k): v for k, v in (del_plan or {}).items()}}, f)
        p = os.path.join(self.bin, "git")
        with open(p, "w", encoding="utf-8") as f:
            f.write(GIT_WRAPPER.format(py=sys.executable, real=REAL_GIT))
        os.chmod(p, 0o755)

    def unwrap_git(self):
        p = os.path.join(self.bin, "git")
        if os.path.exists(p):
            os.remove(p)

    def push_other(self, text="別人先推了一個提交"):
        """在遠端的 main 先塞一個提交（讓之後的推送被拒）。"""
        self.g(self.ai, "fetch", "-q", "origin")
        self.g(self.ai, "checkout", "-q", "-B", "tmp-main", "origin/main")
        with open(os.path.join(self.ai, "OTHER.md"), "a", encoding="utf-8") as f:
            f.write(text + "\n")
        self.g(self.ai, "add", "-A")
        self.g(self.ai, "commit", "-q", "-m", text)
        self.g(self.ai, "push", "-q", "origin", "HEAD:refs/heads/main")

    # --- AI 的交付 ---
    def _commit_pr(self, branch, files, base="origin/main", new=True):
        self.g(self.ai, "fetch", "-q", "origin")
        if new:
            self.g(self.ai, "checkout", "-q", "-B", branch, base)
        else:
            self.g(self.ai, "checkout", "-q", branch)
        for rel, data in files.items():
            p = os.path.join(self.ai, rel)
            if data is None:
                if os.path.exists(p):
                    os.remove(p)
                continue
            os.makedirs(os.path.dirname(p) or self.ai, exist_ok=True)
            with open(p, "wb") as f:
                f.write(data.encode("utf-8") if isinstance(data, str) else data)
        self.g(self.ai, "add", "-A")
        self.g(self.ai, "commit", "-q", "--allow-empty", "-m", f"交付 {branch}")
        self.g(self.ai, "push", "-q", "-f", "origin", f"HEAD:refs/heads/{branch}")
        return self.g(self.ai, "rev-parse", "HEAD")

    def files_for(self, stage, out="good", rep="good", rid=None, attempt=None):
        """交付要放的檔：{相對路徑: 內容}。out、rep：'good'＝正確的檔；None＝不放；其他＝照給的內容。"""
        self.fresh()
        st = self.base.state()
        rid = rid or st["round"]
        g_out, g_rep = self.base.good(stage, rid, attempt)
        out_rel, rep_rel = S.paths(rid, stage)
        return {out_rel: g_out if out == "good" else out, rep_rel: g_rep if rep == "good" else rep}

    def open_pr(self, stage, out="good", rep="good", extra=None, branch=None, rid=None, attempt=None, draft=False,
                head_repo=None):
        """AI 開一個交付的 PR。回傳 PR 編號。"""
        files = self.files_for(stage, out, rep, rid, attempt)
        files.update(extra or {})
        rid = rid or self.base.state()["round"]
        branch = branch or f"{S.ACTOR[stage]}/{rid}-{stage}"
        self.pr_no += 1
        sha = self._commit_pr(branch, files)
        listed = [k for k, v in files.items() if v is not None]
        self.fake.add_pr(self.pr_no, sha, branch, listed, head_repo=head_repo, draft=draft)
        self.g(self.remote, "update-ref", f"refs/pull/{self.pr_no}/head", sha)
        return self.pr_no

    def open_plain_pr(self, files, branch="dev/x"):
        """不是交付的 PR（開發、文件）。"""
        self.pr_no += 1
        sha = self._commit_pr(branch, files)
        self.fake.add_pr(self.pr_no, sha, branch, list(files))
        return self.pr_no

    def push_pr(self, number, files):
        """AI 在同一個 PR 再推一個提交。回傳新的 head_sha。"""
        p = self.fake.load()["prs"][str(number)]
        sha = self._commit_pr(p["head_ref"], files, new=False)

        def f(st):
            q = st["prs"][str(number)]
            q["head_sha"] = sha
            q["files"] = sorted(set(q["files"]) | {k for k, v in files.items() if v is not None})
            st["branches"][q["head_ref"]] = {"date": st["now"]}
        self.fake.edit(f)
        self.g(self.remote, "update-ref", f"refs/pull/{number}/head", sha)
        return sha

    def pr(self, number):
        return self.fake.load()["prs"][str(number)]

    def checkout_pr(self, sha):
        shutil.rmtree(self.pr_dir, ignore_errors=True)
        self.g(self.root, "clone", "-q", "--no-checkout", self.remote, self.pr_dir)
        self.g(self.pr_dir, "fetch", "-q", "origin", sha)
        self.g(self.pr_dir, "checkout", "-q", "--detach", sha)

    # --- 事件 ---
    def _finish(self, ev, actions, hop=0, pr_sha=None):
        rep = self.new("finish.json")
        args = ["--repo", self.repo, "--now", self.now, "--actions", actions, "--hop", hop, "--report", rep]
        if pr_sha:
            args += ["--pr-sha", pr_sha]
        ev["rc"]["finish"], ev["out"], ev["err"] = self.run("de_finish.py", *args)
        ev["report"] = self.jread(rep)
        return ev

    def sync_clock(self):
        """假的 GitHub 的時間跟上事件的 --now（只往前，不倒退；看門狗的測試會自己把它撥得更後面）。"""
        utc = S._dt(self.now).astimezone(S.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.fake.edit(lambda st: st.update(now=max(st["now"], utc)))

    def _event(self, kind, **kw):
        self.sync_clock()
        ev = dict({"kind": kind, "now": self.now, "rc": {}, "gate": None, "result": None, "actions": None,
                   "report": None, "out": "", "err": ""}, **kw)
        self.events.append(ev)
        return ev

    def human(self, action, finish=True, **kw):
        self.fresh()
        self.tick()
        ev = self._event("human", action=action)
        actions = self.new("actions.json")
        args = ["human-action", "--repo", self.repo, "--now", self.now, "--action", action, "--actions", actions]
        for k, v in kw.items():
            args += [f"--{k.replace('_', '-')}", v]
        ev["rc"]["cmd"], _, ev["err"] = self.run("de_steward.py", *args)
        ev["actions"] = self.jread(actions)
        if ev["rc"]["cmd"] == 0 and finish:
            self._finish(ev, actions)
        return ev

    def event_pr(self, number, gate=False, sha=None, auto=False, hop=0, finish=True, after_gate=None, after_json=None):
        """處理一個 PR 的事件。gate=False：AI 開 PR 的事件（版本取當下的 head）；gate=True：手動或自我觸發（先 pr-gate）。"""
        self.fresh()
        self.tick()
        ev = self._event("pr", pr=number, hop=hop, auto=auto)
        if gate:
            out = self.new("gate.json")
            args = ["pr-gate", "--pr", number, "--out", out] + (["--sha", sha] if sha else []) + (["--auto"] if auto else [])
            ev["rc"]["gate"], _, ev["err"] = self.run("de_gh.py", *args)
            ev["gate"] = self.jread(out)
            if ev["rc"]["gate"] != 0 or not ev["gate"]["go"]:
                return ev
            head = {k: ev["gate"][k] for k in ("head_sha", "head_repo", "base_repo")}
        else:
            p = self.pr(number)
            if p["draft"]:                                   # 草稿 PR 不處理（5-3 第 12 條，yml 擋掉）
                ev["skipped"] = "draft"
                return ev
            head = {k: p[k] for k in ("head_sha", "head_repo", "base_repo")}
        ev["head_sha"] = head["head_sha"]
        if after_gate:
            after_gate()
        if head["head_repo"] == head["base_repo"]:
            self.checkout_pr(head["head_sha"])
        else:
            shutil.rmtree(self.pr_dir, ignore_errors=True)
            os.makedirs(self.pr_dir)
        pr_json = self.new("pr.json")
        ev["rc"]["pr_json"], _, ev["err"] = self.run(
            "de_gh.py", "pr-json", "--repo", self.repo, "--pr", number, "--head-sha", head["head_sha"],
            "--head-repo", head["head_repo"], "--base-repo", head["base_repo"], "--pr-dir", self.pr_dir, "--out", pr_json)
        if ev["rc"]["pr_json"] != 0:
            return ev
        ev["pr_json"] = self.jread(pr_json)
        if after_json:
            after_json()
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work)
        actions, result = self.new("actions.json"), self.new("result.json")
        ev["rc"]["cmd"], _, ev["err"] = self.run(
            "de_steward.py", "process-pr", "--repo", self.repo, "--now", self.now, "--pr-json", pr_json,
            "--pr-dir", self.pr_dir, "--work", self.work, "--result", result, "--actions", actions)
        ev["result"], ev["actions"] = self.jread(result), self.jread(actions)
        if ev["rc"]["cmd"] == 0 and finish:
            self._finish(ev, actions, hop, head["head_sha"])
        return ev

    def event_tick(self, at=None, finish=True):
        """時鐘的一次排程：tick → de_finish。at：把時間撥到這個時刻（預設往後 1 分鐘）。"""
        self.fresh()
        if at:
            self.base.now = at
        else:
            self.tick()
        ev = self._event("tick")
        actions, rep = self.new("actions.json"), self.new("tick.json")
        ev["rc"]["cmd"], ev["out"], ev["err"] = self.run(
            "de_clock.py", "tick", "--repo", self.repo, "--now", self.now, "--actions", actions, "--report", rep)
        ev["actions"], ev["tick"] = self.jread(actions), self.jread(rep)
        if ev["rc"]["cmd"] == 0 and finish:
            self._finish(ev, actions)
        return ev

    def later(self, iso, minutes=0, hours=0):
        """iso 之後幾分鐘、幾小時（台北時間的 ISO 字串）。"""
        return (S._dt(iso) + S.timedelta(minutes=minutes, hours=hours)).isoformat(timespec="seconds")

    def deliver(self, stage, **kw):
        """AI 交付一次並處理（PR 事件）。回傳事件紀錄。"""
        n = self.open_pr(stage, **kw)
        return self.event_pr(n)

    def drain(self, limit=10):
        """把被觸發的總管 workflow 依序跑掉（看門狗的不跑）。回傳跑了哪些事件。"""
        done = []
        for _ in range(limit):
            st = self.fake.load()
            todo = [d for d in st["dispatches"] if d["workflow"] == G.STEWARD_WORKFLOW and not d.get("ran")]
            if not todo:
                break
            d = todo[0]

            def mark(s, d=d):
                for x in s["dispatches"]:
                    if x == d:
                        x["ran"] = True
                        break
            self.fake.edit(mark)
            i = d["inputs"]
            done.append(self.event_pr(int(i["pr"]), gate=True, sha=i.get("sha"), auto=(i["action"] == "process-pr-auto"),
                                      hop=int(i.get("hop", 0))))
        return done

    def dispatches(self, workflow=None):
        return [d for d in self.fake.load()["dispatches"] if workflow is None or d["workflow"] == workflow]

    def finish_with(self, hop=0, pr_sha=None, before=None, **over):
        """直接給一份 actions.json 跑 de_finish（測單一動作用）。over：要改的鍵。"""
        self.fresh()
        self.tick()
        ev = self._event("finish")
        act = S.new_actions()
        act.update(over)
        path = self.new("actions.json")
        S.jsave(path, act)
        ev["actions"] = act
        if before:
            before()
        return self._finish(ev, path, hop, pr_sha)

    def pause_a(self):
        """A 連續三次有內容錯 → 第 3 次佔位超過 10% → 短暫停（會開通知）。回傳第三次的事件。"""
        self.deliver("A", out=E.a_with_bad([17]))
        self.deliver("A", out=E.a_with_bad([0, 17]))
        return self.deliver("A", out=E.a_with_bad([0, 17]))


def steps(ev):
    """事件裡 de_finish 做了哪些動作：{名稱: 成不成功}。"""
    return {s["step"]: s["ok"] for s in (ev["report"] or {}).get("steps", [])}


# ---------- 整輪（6-2）與隨機失敗（6-3）共用 ----------

ROUND_EVENTS = (("pr", "A", "bad1"), ("pr", "A", "bad2"), ("pr", "A", "bad2"), ("tick_resume", None, None),
                ("pr", "A", "good"), ("pr", "B", "good"), ("pr", "C", "good"))
"""T9001 一整輪：A 失敗兩次 → 第 3 次短暫停（開通知）→ 6 小時後時鐘恢復 → A、B、C 通過、定稿。"""


def run_event(env, kind, stage, out):
    """跑 ROUND_EVENTS 的一項。回傳 (事件紀錄, 要重跑時用的參數)。"""
    if kind == "tick_resume":
        st = env.state()
        at = st["paused_until"] if st["status"] == "paused" else None
        return env.event_tick(at=at), ("tick", None)
    content = {"bad1": E.a_with_bad([17]), "bad2": E.a_with_bad([0, 17]), "good": "good"}[out]
    n = env.open_pr(stage, out=content)
    return env.event_pr(n), ("pr", n)


def rerun(env, how):
    """照規格重跑同一個事件（3-1）：推送之前失敗的 PR 由看門狗重新觸發（process-pr-auto）；時鐘等下一次排程。"""
    kind, n = how
    if kind == "tick":
        return env.event_tick()
    p = env.pr(n)
    if p["state"] != "open":
        return None
    return env.event_pr(n, gate=True, sha=p["head_sha"], auto=True)


def open_deliveries(env):
    out = []
    for p in env.fake.load()["prs"].values():
        if p["state"] == "open" and not p["draft"] and any(S.OUT_RE.match(f) or S.REP_RE.match(f) for f in p["files"]):
            out.append(p["number"])
    return sorted(out)


def sweep(env):
    """把收尾沒做完的事收乾淨（看門狗與人會做的事）：
    還開著的交付 PR → 看門狗提出 process-pr-auto；名額用掉了 → 人手動 process-pr；自我觸發跑完；時鐘補通知。"""
    evs = []
    for _ in range(3):
        for n in open_deliveries(env):
            p = env.pr(n)
            ev = env.event_pr(n, gate=True, sha=p["head_sha"], auto=True)
            evs.append(ev)
            if ev["gate"] and not ev["gate"]["go"] and env.pr(n)["state"] == "open":
                evs.append(env.event_pr(n, gate=True))
        evs += env.drain()
        st = env.state()
        if (st["status"] == "paused" and S.seconds_between(st["paused_until"], env.now) < 0) or st["status"] != "paused":
            evs.append(env.event_tick())
        if not open_deliveries(env) and env.dirty() == "":
            break
    return evs


def judged_rows(env):
    """遠端 main 上的 metrics/de_prs.csv：[(round, stage, pr, head_sha, verdict)]。"""
    text = env.g(env.remote, "show", "main:metrics/de_prs.csv", check=False)
    rows = [r.split(",") for r in text.split("\n")[1:] if r]
    return [tuple(r[:5]) for r in rows]
