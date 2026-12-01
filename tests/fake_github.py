#!/usr/bin/env python3
"""假的 GitHub（D0052 6-1）：只認 de_gh.py 用到的 `gh api` 呼叫。現況存在一個 JSON 檔（PR、Issue、留言、分支、
被觸發的 workflow），每一次呼叫都記下來，可以指定哪幾次回失敗。

兩種用法，同一份實作：
- 命令列入口的測試：seg3b_env 會在暫存資料夾產生一支叫 `gh` 的小程式（放在 PATH 最前面），它呼叫這裡的 cli()。
- 看門狗迴圈等程式內的測試：FakeGitHub(path).runner 直接當 de_gh.Gh 的 runner。

失敗的指定方式（state["fail"] 是一串規則，照順序比對，第一個符合的生效）：
  {"when": "POST repos/o/r/issues$", "skip": 0, "times": 1, "mode": "before", "status": 502}
  when 是對「方法 路徑（不含 query）」的正規表示式；skip＝先放過幾次；times＝之後失敗幾次；
  mode：before＝沒做就回失敗；after＝做了才回失敗（「成功卻回報失敗」）。
state["fail_idx"]：{"第幾次呼叫（從 1 起）": "before" 或 "after"}，給隨機失敗測試用。
"""
import json
import os
import re
import sys

BOT = "github-actions[bot]"


def blank(repo="o/r"):
    return {"repo": repo, "next": 200, "now": "2026-11-23T01:00:00Z", "actor": BOT, "issues": {}, "prs": {},
            "comments": {}, "branches": {}, "dispatches": [], "calls": [], "fail": [], "fail_idx": {}}


class Reply(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


class FakeGitHub:
    def __init__(self, path, repo="o/r"):
        self.path = path
        if not os.path.exists(path):
            self.save(blank(repo))

    # --- 現況 ---
    def load(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def save(self, st):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def edit(self, fn):
        st = self.load()
        out = fn(st)
        self.save(st)
        return out

    # --- 測試用的捷徑 ---
    def add_pr(self, number, head_sha, head_ref, files=(), head_repo=None, draft=False, state="open", base="main"):
        def f(st):
            st["prs"][str(number)] = {"number": number, "state": state, "draft": draft, "merged": False,
                                      "head_sha": head_sha, "head_ref": head_ref,
                                      "head_repo": head_repo or st["repo"], "base_repo": st["repo"],
                                      "created_at": st["now"], "files": list(files), "base_ref": base}
            st["branches"][head_ref] = {"date": st["now"]}
        self.edit(f)

    def add_issue(self, title, body="", labels=(), state="open", at=None):
        def f(st):
            n = st["next"]
            st["next"] += 1
            st["issues"][str(n)] = {"number": n, "title": title, "body": body, "state": state, "labels": list(labels),
                                    "created_at": at or st["now"], "user": st["actor"]}
            return n
        return self.edit(f)

    def add_history(self, count, label="needs-human", at="2026-10-01T00:00:00Z"):
        """很久以前的、已關的 Issue（D0060 B02：歷史 Issue 很多的 repo）。"""
        def f(st):
            for _ in range(count):
                n = st["next"]
                st["next"] += 1
                st["issues"][str(n)] = {"number": n, "title": f"[停止] 舊的通知 {n}", "body": "舊的", "state": "closed",
                                        "labels": [label], "created_at": at, "user": st["actor"]}
        self.edit(f)

    def add_comment(self, number, body, user=BOT):
        def f(st):
            st["comments"].setdefault(str(number), []).append({"user": user, "body": body, "created_at": st["now"]})
        self.edit(f)

    def fail(self, when, times=1, skip=0, mode="before", status=502):
        self.edit(lambda st: st["fail"].append({"when": when, "skip": skip, "times": times, "mode": mode,
                                                "status": status}))

    def set(self, **kw):
        self.edit(lambda st: st.update(kw))

    def issues(self, state=None, prefix=""):
        return [i for i in sorted(self.load()["issues"].values(), key=lambda x: x["number"])
                if (state is None or i["state"] == state) and i["title"].startswith(prefix)]

    def calls(self, pattern=""):
        return [c for c in self.load()["calls"] if re.search(pattern, c)]

    def clear_calls(self):
        self.edit(lambda st: st.update(calls=[]))

    # --- gh api ---
    def runner(self, args, stdin=None):
        """和 de_gh.run_gh 同樣的介面：(rc, stdout, stderr)。"""
        st = self.load()
        try:
            method, path, body = self._parse(args, stdin)
            route = path.split("?")[0]
            call = f"{method} {route}"
            st["calls"].append(call)
            mode, status = self._should_fail(st, call)
            if mode == "before":
                raise Reply(status, "Injected failure")
            out = self._handle(st, method, path, body)
            if mode == "after":
                raise Reply(status, "Injected failure (after)")
            self.save(st)
            return 0, ("" if out is None else json.dumps(out, ensure_ascii=False)), ""
        except Reply as r:
            self.save(st)
            return 1, json.dumps({"message": r.message}), f"gh: {r.message} (HTTP {r.status})\n"

    @staticmethod
    def _parse(args, stdin):
        if not args or args[0] != "api":
            raise Reply(400, f"fake gh 只支援 api：{args[:1]}")
        method, path, has_input, i = "GET", None, False, 1
        while i < len(args):
            a = args[i]
            if a == "-X":
                method, i = args[i + 1], i + 2
            elif a == "-H":
                i += 2
            elif a == "--input":
                has_input, i = True, i + 2
            else:
                path, i = a, i + 1
        if path is None:
            raise Reply(400, "沒有路徑")
        return method, path, (json.loads(stdin) if has_input and stdin else None)

    @staticmethod
    def _should_fail(st, call):
        n = str(len(st["calls"]))
        if n in st["fail_idx"]:
            return st["fail_idx"][n], 502
        for rule in st["fail"]:
            if re.search(rule["when"], call):
                if rule["skip"] > 0:
                    rule["skip"] -= 1
                    return None, None
                if rule["times"] > 0:
                    rule["times"] -= 1
                    return rule["mode"], rule["status"]
        return None, None

    @staticmethod
    def _query(path):
        q = {}
        if "?" in path:
            for kv in path.split("?", 1)[1].split("&"):
                k, _, v = kv.partition("=")
                q[k] = v
        return q

    @staticmethod
    def _page(items, q):
        per, page = int(q.get("per_page", 30)), int(q.get("page", 1))
        return items[(page - 1) * per: page * per]

    def _pr_view(self, p):
        return {"number": p["number"], "state": p["state"], "draft": p["draft"], "merged": p["merged"],
                "created_at": p["created_at"],
                "head": {"sha": p["head_sha"], "ref": p["head_ref"], "repo": {"full_name": p["head_repo"]}},
                "base": {"ref": p.get("base_ref", "main"), "repo": {"full_name": p["base_repo"]}}}

    def _handle(self, st, method, path, body):
        route, q = path.split("?")[0], self._query(path)
        base = f"repos/{st['repo']}/"
        if not route.startswith(base):
            raise Reply(404, "Not Found")
        r = route[len(base):]
        m = re.fullmatch(r"pulls/(\d+)", r)
        if m:
            p = st["prs"].get(m.group(1))
            if p is None:
                raise Reply(404, "Not Found")
            if method == "PATCH":
                if body.get("state") == "closed":
                    p["state"] = "closed"
            return self._pr_view(p)
        if r == "pulls" and method == "GET":
            want = q.get("state", "open")
            items = [self._pr_view(p) for p in sorted(st["prs"].values(), key=lambda x: -x["number"])
                     if (want == "all" or p["state"] == want) and (not q.get("base") or p.get("base_ref", "main") == q["base"])]
            return self._page(items, q)
        m = re.fullmatch(r"pulls/(\d+)/files", r)
        if m:
            p = st["prs"].get(m.group(1))
            if p is None:
                raise Reply(404, "Not Found")
            return self._page([{"filename": f} for f in p["files"]], q)
        if r == "issues" and method == "GET":
            want, label = q.get("state", "open"), q.get("labels")
            items = []
            for i in sorted(st["issues"].values(), key=lambda x: -x["number"]):
                if (want == "all" or i["state"] == want) and (not label or label in i["labels"]):
                    items.append({"number": i["number"], "title": i["title"], "body": i["body"], "state": i["state"],
                                  "created_at": i["created_at"], "user": {"login": i["user"]},
                                  "labels": [{"name": x} for x in i["labels"]]})
            if not label:                                  # 真的 GitHub 會把 PR 也列在 issues 裡
                for p in st["prs"].values():
                    if want == "all" or p["state"] == want:
                        items.append({"number": p["number"], "title": f"PR {p['number']}", "body": "",
                                      "state": p["state"], "created_at": p["created_at"], "pull_request": {}})
            return self._page(items, q)
        if r == "issues" and method == "POST":
            n = st["next"]
            st["next"] += 1
            st["issues"][str(n)] = {"number": n, "title": body["title"], "body": body.get("body", ""),
                                    "state": "open", "labels": list(body.get("labels") or []),
                                    "created_at": st["now"], "user": st["actor"]}
            return {"number": n, "html_url": f"https://github.example/{st['repo']}/issues/{n}"}
        m = re.fullmatch(r"issues/(\d+)", r)
        if m and method == "PATCH":
            i = st["issues"].get(m.group(1))
            if i is None:
                raise Reply(404, "Not Found")
            if body.get("state"):
                i["state"] = body["state"]
            return {"number": i["number"], "state": i["state"]}
        m = re.fullmatch(r"issues/(\d+)/comments", r)
        if m:
            if m.group(1) not in st["prs"] and m.group(1) not in st["issues"]:
                raise Reply(404, "Not Found")
            lst = st["comments"].setdefault(m.group(1), [])
            if method == "POST":
                lst.append({"user": st["actor"], "body": body["body"], "created_at": st["now"]})
                return {"id": len(lst)}
            return self._page([{"user": {"login": c["user"], "type": "Bot" if c["user"].endswith("[bot]") else "User"},
                                "body": c["body"], "created_at": c["created_at"]} for c in lst], q)
        m = re.fullmatch(r"git/refs/heads/(.+)", r)
        if m and method == "DELETE":
            if m.group(1) not in st["branches"]:
                raise Reply(422, "Reference does not exist")
            del st["branches"][m.group(1)]
            return None
        m = re.fullmatch(r"git/ref/heads/(.+)", r)
        if m and method == "GET":
            if m.group(1) not in st["branches"]:
                raise Reply(404, "Not Found")
            return {"ref": f"refs/heads/{m.group(1)}"}
        m = re.fullmatch(r"branches/(.+)", r)
        if m and method == "GET":
            b = st["branches"].get(m.group(1))
            if b is None:
                raise Reply(404, "Branch not found")
            return {"name": m.group(1), "commit": {"commit": {"committer": {"date": b["date"]}}}}
        m = re.fullmatch(r"actions/workflows/([^/]+)/dispatches", r)
        if m and method == "POST":
            st["dispatches"].append({"workflow": m.group(1), "ref": body.get("ref"), "inputs": body.get("inputs") or {}})
            return None
        raise Reply(404, f"fake gh 不認得：{method} {route}")


def cli(argv=None):
    """假的 gh 執行檔的進入點。現況檔的位置由 FAKE_GH_STATE 給。"""
    fake = FakeGitHub(os.environ["FAKE_GH_STATE"])
    rc, out, err = fake.runner(list(sys.argv[1:] if argv is None else argv), sys.stdin.read() if not sys.stdin.isatty() else None)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return rc


if __name__ == "__main__":
    sys.exit(cli())
