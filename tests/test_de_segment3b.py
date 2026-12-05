#!/usr/bin/env python3
"""第 ③b 段的測試（D0052 6-2）。執行（在 repo 根目錄）：python3 -I -m unittest discover -s tests
命令列入口用假的 gh 執行檔（fake_github.py）；git 是真的（本機的空遠端）。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seg3b_env as B          # noqa: E402
import de_watchdog as W        # noqa: E402
import random3b as RND         # noqa: E402

E, S, G = B.E, B.S, B.G
H1 = "1" * 40
H2 = "2" * 40


class Base(unittest.TestCase):
    start = True

    def setUp(self):
        self.env = B.Env3b(start=self.start)
        self.fake = self.env.fake
        self.addCleanup(self.env.close)

    def gate(self, pr, *extra):
        out = self.env.new("gate.json")
        rc, _, err = self.env.run("de_gh.py", "pr-gate", "--pr", pr, "--out", out, *extra)
        return rc, self.env.jread(out), err

    def records(self, pr):
        return [c for c in self.fake.load()["comments"].get(str(pr), []) if c["body"].startswith(G.QUOTA_MARK + " ")]


# ---------- de_gh.py ----------

class GhRetry(unittest.TestCase):
    """重試（3-3）：不接 GitHub，runner 直接給結果。"""

    def gh(self, results):
        self.calls, self.slept = [], []

        def runner(args, stdin=None):
            self.calls.append(args)
            return results[min(len(self.calls), len(results)) - 1]
        return G.Gh("o/r", runner=runner, sleep=self.slept.append, sleeps=G.RETRY_SLEEPS)

    def test_retry_until_success(self):
        gh = self.gh([(1, "", "gh: Bad Gateway (HTTP 502)")] * 2 + [(0, '{"number": 7, "state": "open"}', "")])
        self.assertEqual(gh.retry(lambda: gh.pr(7))["number"], 7)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.slept, [5, 15])

    def test_retry_gives_up_after_four_tries(self):
        gh = self.gh([(1, "", "gh: Bad Gateway (HTTP 502)")])
        with self.assertRaises(G.GhError) as c:
            gh.retry(lambda: gh.pr(7))
        self.assertEqual(c.exception.status, 502)
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self.slept, [5, 15, 30])

    def test_not_found_is_not_retried(self):
        gh = self.gh([(1, '{"message":"Not Found"}', "gh: Not Found (HTTP 404)")])
        with self.assertRaises(G.GhError):
            gh.retry(lambda: gh.pr(7))
        self.assertEqual(len(self.calls), 1)

    def test_garbage_reply_is_an_error_not_a_crash(self):
        gh = self.gh([(0, "<html>", "")])
        with self.assertRaises(G.GhError):
            gh.pr(7)

    def test_long_lists_are_paged_and_never_silently_cut(self):
        full = [{"number": k, "title": f"t{k}", "body": ""} for k in range(100)]
        pages = {1: full, 2: full, 3: full[:7]}

        def runner(args, stdin=None):
            page = int(args[3].rsplit("page=", 1)[1])
            return 0, G.json.dumps(pages.get(page, [])), ""
        gh = G.Gh("o/r", runner=runner, sleep=lambda s: None)
        self.assertEqual(len(gh.issues("all")), 207)
        self.assertEqual(gh.find_open_title("t3", None), 3)
        pages.update({k: full for k in range(1, G.MAX_PAGES + 1)})
        with self.assertRaises(G.GhError):
            gh.issues("all")
        self.assertIsNone(gh.find_open_title("沒有這個", None))      # 讀不完：當成沒找到（照樣開）

    def test_repo_must_be_owner_slash_repo(self):
        for bad in ("", "nope", "a/b/c", None):
            with self.assertRaises(G.Fatal):
                G.Gh(bad)



class PrGate(Base):
    start = False

    def setUp(self):
        super().setUp()
        self.fake.add_pr(12, H1, "claude/T9001-A")

    def test_closed_and_draft_do_not_go(self):
        self.fake.add_pr(13, H1, "b13", state="closed")
        self.fake.add_pr(14, H1, "b14", draft=True)
        for n in (13, 14):
            rc, out, _ = self.gate(n)
            self.assertEqual((rc, out["go"]), (0, False), n)
        rc, out, _ = self.gate(12)
        self.assertEqual((rc, out["go"], out["head_sha"], out["head_repo"], out["base_repo"], out["state"], out["draft"]),
                         (0, True, H1, "o/r", "o/r", "open", False))

    def test_sha_given_but_head_differs(self):
        rc, out, _ = self.gate(12, "--sha", H2)
        self.assertEqual((rc, out["go"]), (0, False))
        rc, out, _ = self.gate(12, "--sha", H2, "--auto")
        self.assertEqual((rc, out["go"]), (0, False))
        self.assertEqual(self.records(12), [])                       # 版本不符：沒有查寫名額（S04）
        rc, out, _ = self.gate(12, "--sha", H1)
        self.assertEqual((rc, out["go"]), (0, True))

    def test_auto_without_record_leaves_one_and_goes(self):
        rc, out, _ = self.gate(12, "--sha", H1, "--auto")
        self.assertEqual((rc, out["go"]), (0, True))
        rec = self.records(12)
        self.assertEqual(len(rec), 1)
        self.assertEqual(rec[0]["body"].split("\n")[0], f"de-auto pr=12 sha={H1}")
        self.assertEqual(rec[0]["user"], "github-actions[bot]")

    def test_auto_with_record_does_not_go(self):
        self.assertTrue(self.gate(12, "--sha", H1, "--auto")[1]["go"])
        rc, out, _ = self.gate(12, "--sha", H1, "--auto")
        self.assertEqual((rc, out["go"]), (0, False))
        self.assertEqual(len(self.records(12)), 1)
        self.assertTrue(self.gate(12, "--sha", H1)[1]["go"])         # 人的手動入口不受名額限制

    def test_auto_record_failure_is_exit_2_without_output(self):
        self.fake.fail(r"POST repos/o/r/issues/12/comments", times=9)
        rc, out, err = self.gate(12, "--sha", H1, "--auto")
        self.assertEqual((rc, out), (2, None))
        self.assertNotIn("Traceback", err)
        self.assertEqual(self.records(12), [])
        self.assertEqual(len(self.fake.calls(r"POST repos/o/r/issues/12/comments")), 4)   # 試了 4 次
        self.fake.set(fail=[])
        self.assertTrue(self.gate(12, "--sha", H1, "--auto")[1]["go"])   # 沒留下紀錄，名額還在

    def test_auto_record_posted_but_reported_failed_counts_once(self):
        self.fake.fail(r"POST repos/o/r/issues/12/comments", times=1, mode="after")
        rc, out, _ = self.gate(12, "--sha", H1, "--auto")
        self.assertEqual((rc, out["go"]), (0, True))
        self.assertEqual(len(self.records(12)), 1)

    def test_same_text_from_someone_else_is_not_a_record(self):
        self.fake.add_comment(12, f"de-auto pr=12 sha={H1}\n", user="claude[bot]")
        self.fake.add_comment(12, f"de-auto pr=12 sha={H1}\n", user="Brad88-Lee")
        self.fake.add_comment(12, f"前面有字\nde-auto pr=12 sha={H1}\n")           # 不在第一行
        self.fake.add_comment(12, f"de-auto pr=12 sha={H2}\n")                     # 別的版本
        rc, out, _ = self.gate(12, "--sha", H1, "--auto")
        self.assertEqual((rc, out["go"]), (0, True))

    def test_usage_and_lookup_errors_are_exit_2(self):
        for extra in (("--auto",), ("--sha", "abc"), ("--sha", H1.upper().replace("1", "A"))):
            self.assertEqual(self.gate(12, *extra)[:2], (2, None), extra)
        self.assertEqual(self.gate(99)[:2], (2, None))                # 查不到 PR
        self.fake.fail(r"GET repos/o/r/pulls/12", times=9)
        self.assertEqual(self.gate(12)[:2], (2, None))
        self.fake.set(fail=[])
        self.fake.fail(r"GET repos/o/r/issues/12/comments", times=9)   # 查不到紀錄：不往下做，也不留
        self.assertEqual(self.gate(12, "--sha", H1, "--auto")[:2], (2, None))
        self.assertEqual(self.records(12), [])


class PrJson(Base):
    def pr_json(self, number, sha, pr_dir=None, repo=None, head_repo="o/r"):
        out = self.env.new("pr.json")
        rc, _, err = self.env.run("de_gh.py", "pr-json", "--repo", repo or self.env.repo, "--pr", number,
                                  "--head-sha", sha, "--head-repo", head_repo, "--base-repo", "o/r",
                                  "--pr-dir", pr_dir or self.env.pr_dir, "--out", out)
        return rc, self.env.jread(out), err

    def test_list_is_from_the_fixed_version_even_if_pr_moved(self):
        """S01：取得 head_sha 之後 PR 換了版本，清單與內容仍是固定的那一版。"""
        env = self.env
        n = env.open_pr("A")
        h1 = env.pr(n)["head_sha"]
        ev = env.event_pr(n, after_gate=lambda: env.push_pr(n, {"docs/extra.md": "夾帶\n"}))
        self.assertNotEqual(env.pr(n)["head_sha"], h1)
        self.assertEqual(sorted(ev["pr_json"]["files"]), ["word/T9001A.json", "word_log/T9001A_done.md"])
        self.assertEqual(ev["pr_json"]["head_sha"], h1)
        self.assertEqual(ev["result"]["verdict"], "pass")
        self.assertEqual(env.state()["stage"], "B")

    def test_version_with_extra_file_is_class_2(self):
        n = self.env.open_pr("A", extra={"docs/extra.md": "夾帶\n"})
        ev = self.env.event_pr(n)
        self.assertIn("docs/extra.md", ev["pr_json"]["files"])
        self.assertEqual(ev["result"]["verdict"], "noncount")
        self.assertEqual(self.env.state()["stage"], "A")

    def test_deleted_and_renamed_files_are_listed(self):
        env = self.env
        n = env.open_pr("A", extra={"jobs.md": None, "docs/new.md": "x\n"})
        env.fresh()
        env.checkout_pr(env.pr(n)["head_sha"])
        rc, out, _ = self.pr_json(n, env.pr(n)["head_sha"])
        self.assertEqual(rc, 0)
        self.assertEqual(sorted(out["files"]), ["docs/new.md", "jobs.md", "word/T9001A.json", "word_log/T9001A_done.md"])

    def test_pr_dir_at_another_version_is_exit_2(self):
        env = self.env
        n = env.open_pr("A")
        h1 = env.pr(n)["head_sha"]
        h2 = env.push_pr(n, {"docs/extra.md": "x\n"})
        env.fresh()
        env.checkout_pr(h2)
        rc, out, err = self.pr_json(n, h1)
        self.assertEqual((rc, out), (2, None))
        self.assertNotIn("Traceback", err)
        plain = os.path.join(env.root, "plain")                      # 不是 git 檢出的資料夾
        os.makedirs(plain)
        self.assertEqual(self.pr_json(n, h1, pr_dir=plain)[:2], (2, None))
        inside = os.path.join(env.repo, "pr_inside")                 # 放在工作目錄裡面、自己不是檢出
        os.makedirs(inside)
        self.assertEqual(self.pr_json(n, env.g(env.repo, "rev-parse", "HEAD"), pr_dir=inside)[:2], (2, None))

    def test_no_common_ancestor_is_exit_2(self):
        env = self.env
        n = env.open_pr("A")
        h1 = env.pr(n)["head_sha"]
        env.push_other()                                              # main 往前走一步
        shallow = os.path.join(env.root, "shallow")                  # 歷史不夠的工作目錄（只有最新一個提交）
        env.g(env.root, "clone", "-q", "--depth", "1", "file://" + env.remote, shallow)
        env.checkout_pr(h1)
        self.assertEqual(self.pr_json(n, h1, repo=shallow)[:2], (2, None))
        env.fresh()
        self.assertEqual(self.pr_json(n, h1)[0], 0)                   # 完整歷史就可以
        self.assertEqual(self.pr_json(n, "9" * 40)[:2], (2, None))    # 抓不到的版本

    def test_fork_gets_empty_list_and_is_dropped(self):
        env = self.env
        n = env.open_pr("A", head_repo="someone/fork")
        rc, out, _ = self.pr_json(n, env.pr(n)["head_sha"], pr_dir=os.path.join(env.root, "nowhere"),
                                  head_repo="someone/fork")
        self.assertEqual((rc, out["files"]), (0, []))
        ev = env.event_pr(n)
        self.assertEqual(ev["result"]["verdict"], "drop")
        self.assertEqual(B.steps(ev), {"pr_comment": True, "pr_close": True})
        self.assertEqual(env.pr(n)["state"], "closed")


# ---------- de_finish.py ----------

class Finish(Base):
    def test_null_commit_message_makes_no_commit(self):
        env = self.env
        n = env.open_plain_pr({"docs/x.md": "x\n"})                    # 不是交付的 PR：不處理
        head = env.remote_head()
        self.fake.clear_calls()
        ev = env.event_pr(n)
        self.assertEqual(ev["result"]["verdict"], "ignored")
        self.assertIsNone(ev["actions"]["commit_message"])
        self.assertEqual((ev["rc"]["finish"], ev["report"]["commit"], ev["report"]["steps"]), (0, None, []))
        self.assertEqual((env.remote_head(), self.fake.calls(), env.pr(n)["state"]), (head, [], "open"))

    def test_same_version_again_only_closes_the_pr(self):
        """關 PR 沒成功、同一版再被處理：第 1 類，只補關（3-3）。"""
        env = self.env
        n = env.open_pr("A")
        self.assertEqual(env.event_pr(n)["result"]["verdict"], "pass")
        self.fake.edit(lambda st: st["prs"][str(n)].update(state="open"))
        ev = env.event_pr(n)
        self.assertEqual((ev["result"]["verdict"], ev["rc"]["finish"]), ("drop", 0))
        self.assertEqual((env.state()["stage"], env.pr(n)["state"]), ("B", "closed"))
        self.assertNotIn("wake", B.steps(ev))

    def test_only_pipeline_paths_are_committed(self):
        env = self.env

        def before():
            for rel, text in (("junk.txt", "x"), ("scripts_x/a.py", "x"), ("jobs.md", env.base.jobs() + "多一行\n"),
                              ("attempts/keep/a.txt", "x")):
                os.makedirs(os.path.dirname(env.base.path(rel)) or env.repo, exist_ok=True)
                with open(env.base.path(rel), "w", encoding="utf-8") as f:
                    f.write(text)
        ev = env.finish_with(before=before, commit_message="總管：測試")
        self.assertEqual(ev["rc"]["finish"], 0)
        changed = env.g(env.remote, "show", "--name-only", "--format=", "main").split("\n")
        self.assertEqual(sorted(changed), ["attempts/keep/a.txt", "jobs.md"])
        self.assertEqual(env.remote_log()[0], "總管：測試")
        self.assertIn("junk.txt", env.dirty())

    def test_rejected_push_is_exit_2_with_no_gh_call(self):
        env = self.env
        n = env.open_pr("A")
        self.fake.clear_calls()
        ev = env.event_pr(n, after_json=env.push_other)
        self.assertEqual(ev["rc"]["finish"], 2)
        self.assertEqual((ev["report"]["pushed"], ev["report"]["steps"]), (False, []))
        self.assertEqual(self.fake.calls(), [])
        self.assertEqual((env.state()["stage"], env.pr(n)["state"]), ("A", "open"))
        self.assertNotIn("Traceback", ev["err"])
        ev = env.event_pr(n)                                          # 重跑同一個事件（看門狗或人重新觸發）
        self.assertEqual((ev["result"]["verdict"], ev["rc"]["finish"]), ("pass", 0))
        self.assertEqual((env.state()["stage"], env.pr(n)["state"]), ("B", "closed"))

    def test_push_done_but_reported_failed_counts_as_done(self):
        env = self.env
        n = env.open_pr("A")
        env.wrap_git(**{"1": "lie"})
        ev = env.event_pr(n)
        self.assertEqual((ev["rc"]["finish"], ev["report"]["pushed"]), (0, True))
        self.assertEqual(env.remote_head(), ev["report"]["commit"])
        self.assertEqual(E.jread(env.git_state)["push"], 1)   # 沒有再推第二次
        self.assertEqual(env.state()["stage"], "B")

    def test_push_retries_then_succeeds(self):
        env = self.env
        n = env.open_pr("A")
        env.wrap_git(**{"1": "fail", "2": "fail"})
        ev = env.event_pr(n)
        self.assertEqual(ev["rc"]["finish"], 0)
        self.assertEqual(E.jread(env.git_state)["push"], 3)

    def crafted(self, **over):
        """一份什麼動作都有的 actions（順序與失敗測試用）。"""
        env = self.env
        n = env.open_plain_pr({"docs/x.md": "x\n"})
        old = env.fake.add_issue("[停止] 舊的通知", labels=["needs-human"])
        act = dict(pr=n, close_pr=True, delete_branch=True, comment="說明", close_wake_issues=True, close_issue=old,
                   open_issue={"title": "[短暫停] 新的通知", "body": "內文", "labels": ["needs-human"]},
                   wake=S.wake_action(env.state()))
        act.update(over)
        return n, old, act

    ALL = ["pr_comment", "pr_close", "pr_delete_branch", "close_wake_issues", "close_issue", "open_issue",
           "record_issue", "wake", "watchdog"]

    def test_order_follows_3_2(self):
        env = self.env
        n, old, act = self.crafted()
        wake0 = self.fake.issues("open", G.WAKE_PREFIX)[0]["number"]
        self.fake.clear_calls()
        ev = env.finish_with(**act)
        self.assertEqual(ev["rc"]["finish"], 0, ev["err"])
        self.assertEqual([s["step"] for s in ev["report"]["steps"]], self.ALL)
        writes = [c for c in self.fake.calls() if not c.startswith("GET")]
        self.assertEqual(writes, [
            f"POST repos/o/r/issues/{n}/comments", f"PATCH repos/o/r/pulls/{n}",
            f"PATCH repos/o/r/issues/{wake0}", f"PATCH repos/o/r/issues/{old}", "POST repos/o/r/issues",
            "POST repos/o/r/issues", "POST repos/o/r/actions/workflows/de_watchdog.yml/dispatches"])
        self.assertEqual(env.remote_branch("dev/x"), None)             # 分支用 git 帶預期版本刪掉（D0097 S03），不走 REST
        new = self.fake.issues("open", "[短暫停]")[0]["number"]
        wake1 = self.fake.issues("open", G.WAKE_PREFIX)[0]["number"]
        self.assertLess(new, wake1)                                   # 先開通知、後喚醒
        self.assertEqual(env.state()["open_issue"], new)              # record-issue 與第二次推送
        self.assertEqual(env.remote_log()[0], f"總管：記錄 Issue #{new}")
        self.assertEqual(env.dirty(), "")

    def test_each_action_failing_is_recorded_and_the_rest_still_run(self):
        rules = {"pr_comment": (r"POST repos/o/r/issues/\d+/comments", 0), "pr_close": (r"PATCH repos/o/r/pulls/", 0),
                 "pr_delete_branch": (r"DELETE repos/o/r/git/refs", 0), "close_wake_issues": (r"PATCH repos/o/r/issues/200$", 0),
                 "close_issue": (r"PATCH repos/o/r/issues/201$", 0), "open_issue": (r"POST repos/o/r/issues$", 0),
                 "wake": (r"POST repos/o/r/issues$", 1), "watchdog": (r"POST repos/o/r/actions/workflows/de_watchdog", 0)}
        for name, (when, skip) in rules.items():
            with self.subTest(step=name):
                env = B.Env3b()
                try:
                    self.env = env
                    n, old, act = self.crafted()
                    self.assertEqual((env.fake.issues("open", G.WAKE_PREFIX)[0]["number"], old), (200, 201))
                    if name == "pr_delete_branch":                  # 刪分支走 git：讓刪分支的推送全部失敗
                        env.wrap_git(del_plan={1: "fail", 2: "fail", 3: "fail", 4: "fail"})
                    else:
                        env.fake.fail(when, times=4, skip=skip)
                    ev = env.finish_with(**act)
                    got = B.steps(ev)
                    want = [s for s in self.ALL if not (name == "open_issue" and s == "record_issue")]
                    self.assertEqual(list(got), want)
                    self.assertEqual([k for k, ok in got.items() if not ok], [name])
                    self.assertEqual(ev["rc"]["finish"], 1)
                    self.assertNotIn("Traceback", ev["err"])
                finally:
                    env.close()

    def test_already_closed_and_already_deleted_count_as_done(self):
        env = self.env
        n, old, act = self.crafted()

        def f(st):
            st["prs"][str(n)]["state"] = "closed"
            st["issues"][str(old)]["state"] = "closed"
        self.fake.edit(f)
        env.g(env.remote, "update-ref", "-d", "refs/heads/dev/x")           # 分支已經不在
        ev = env.finish_with(**act)
        self.assertEqual(ev["rc"]["finish"], 0)
        self.assertTrue(all(B.steps(ev).values()))
        self.assertEqual(self.fake.calls(r"PATCH repos/o/r/pulls/"), [])          # 已經關了就不再關

    def test_comment_only_keeps_pr_open(self):
        env = self.env
        n = env.open_plain_pr({"docs/x.md": "x\n"})
        ev = env.finish_with(pr=n, comment="停止了，這個 PR 先留著")
        self.assertEqual((ev["rc"]["finish"], B.steps(ev)), (0, {"pr_comment": True}))
        self.assertEqual(env.pr(n)["state"], "open")
        self.assertIsNotNone(env.remote_branch("dev/x"))

    def test_fork_branch_is_not_deleted(self):
        env = self.env
        n = env.open_plain_pr({"docs/x.md": "x\n"})
        self.fake.edit(lambda st: st["prs"][str(n)].update(head_repo="someone/fork"))
        ev = env.finish_with(pr=n, close_pr=True, delete_branch=True)
        self.assertEqual(ev["rc"]["finish"], 0)
        self.assertIsNotNone(env.remote_branch("dev/x"))                           # fork 的分支不刪

    def test_short_pause_opens_notice_records_it_and_pushes_twice(self):
        env = self.env
        ev = env.pause_a()
        st = env.state()
        self.assertEqual((st["status"], st["pause_reason"]), ("paused", "a_placeholder_over"))
        self.assertEqual(ev["rc"]["finish"], 0, ev["report"])
        notice = self.fake.issues("open", "[短暫停]")
        self.assertEqual(len(notice), 1)
        self.assertEqual(st["open_issue"], notice[0]["number"])
        self.assertEqual(notice[0]["labels"], ["needs-human"])
        self.assertNotIn("de-notice", notice[0]["body"])                     # D0062 之後沒有身分記號
        self.assertEqual(env.remote_log()[0], f"總管：記錄 Issue #{notice[0]['number']}")
        self.assertNotIn("wake", B.steps(ev))
        self.assertNotIn("watchdog", B.steps(ev))                     # 沒有 wake 就不啟動看門狗
        self.assertEqual(env.dirty(), "")

    def test_notice_created_but_reported_failed_may_add_one(self):
        """D0062 之後收緊：通知不去重。「建立成功但回報失敗」會多一張；記回 state.json 的是重試成功的那張，處理照常。"""
        env = self.env
        self.fake.fail(r"POST repos/o/r/issues$", times=1, skip=2, mode="after")   # 前 2 次是喚醒 Issue
        ev = env.pause_a()
        self.assertEqual(ev["rc"]["finish"], 0)
        notice = self.fake.issues(None, "[短暫停]")
        self.assertEqual(len(notice), 2)
        self.assertEqual(env.state()["open_issue"], notice[-1]["number"])
        self.assertEqual(env.event_tick(at=env.state()["paused_until"])["tick"]["did"], "resume")

    def test_second_push_failure_is_exit_1_and_leaves_issue_unrecorded(self):
        env = self.env
        env.deliver("A", out=E.a_with_bad([17]))
        env.deliver("A", out=E.a_with_bad([0, 17]))
        n = env.open_pr("A", out=E.a_with_bad([0, 17]))
        env.wrap_git(**{str(k): "fail" for k in range(2, 6)})          # 第 1 次推送成功，之後（記錄 Issue）都失敗
        ev = env.event_pr(n)
        self.assertEqual(ev["rc"]["finish"], 1)
        self.assertEqual({k: v for k, v in B.steps(ev).items() if k in ("open_issue", "record_issue")},
                         {"open_issue": True, "record_issue": False})
        self.assertEqual(len(self.fake.issues("open", "[短暫停]")), 1)
        st = env.state()
        self.assertEqual((st["status"], st["open_issue"]), ("paused", None))       # 沒有補記：那張要人手動關
        self.assertEqual(env.event_tick()["tick"]["did"], "none")

    def test_old_wake_and_watchdog_issues_are_closed_but_notices_are_not(self):
        env = self.env
        keep = [self.fake.add_issue("[短暫停] T9001-A x", labels=["needs-human"]),
                self.fake.add_issue(G.notice_2h_title("T9001", "2026-11-23T09:01:00+08:00"), labels=["needs-human"]),
                self.fake.add_issue("別的 Issue")]
        gone = [self.fake.add_issue("[喚醒失敗] T9001-A", labels=["needs-human"]),
                self.fake.add_issue("[總管卡住] PR #5 abcdef0", labels=["needs-human"]),
                self.fake.add_issue("[wake-claude-A] T9001 attempt 1 (重派 1)"), 200]
        ev = env.finish_with(close_wake_issues=True)
        self.assertEqual(ev["rc"]["finish"], 0)
        state = {i["number"]: i["state"] for i in self.fake.issues()}
        self.assertEqual({state[n] for n in keep}, {"open"})
        self.assertEqual({state[n] for n in gone}, {"closed"})

    # --- 3-4：revalidate_pr 與 wake 同時出現 ---
    def both(self, **pr_state):
        env = self.env
        n = env.open_pr("A")
        self.fake.edit(lambda st: st["prs"][str(n)].update(pr_state))
        self.fake.clear_calls()
        ev = env.finish_with(revalidate_pr=n, wake=S.wake_action(env.state()), close_wake_issues=True)
        return n, ev

    def test_held_pr_still_open_revalidates_without_waking(self):
        n, ev = self.both()
        self.assertEqual((ev["rc"]["finish"], B.steps(ev)),
                         (0, {"close_wake_issues": True, "revalidate": True, "watchdog": True}))
        self.assertEqual(self.fake.issues("open", G.WAKE_PREFIX), [])
        d = self.env.dispatches(G.STEWARD_WORKFLOW)
        self.assertEqual(d, [{"workflow": "de_steward.yml", "ref": "refs/heads/main", "inputs": {
            "action": "process-pr", "pr": str(n), "hop": "1", "sha": self.env.pr(n)["head_sha"]}}])

    def test_held_pr_already_closed_wakes_instead(self):
        n, ev = self.both(state="closed")
        self.assertEqual((ev["rc"]["finish"], B.steps(ev)),
                         (0, {"close_wake_issues": True, "wake": True, "watchdog": True}))
        self.assertEqual(self.env.dispatches(G.STEWARD_WORKFLOW), [])
        self.assertEqual(len(self.fake.issues("open", G.WAKE_PREFIX)), 1)

    def test_held_pr_unknown_is_treated_as_open_without_sha(self):
        self.fake.fail(r"GET repos/o/r/pulls/\d+$", times=9)
        n, ev = self.both()
        self.assertEqual(B.steps(ev), {"close_wake_issues": True, "revalidate": True, "watchdog": True})
        self.assertEqual(self.env.dispatches(G.STEWARD_WORKFLOW)[0]["inputs"],
                         {"action": "process-pr", "pr": str(n), "hop": "1"})
        self.assertEqual(self.fake.issues("open", G.WAKE_PREFIX), [])

    # --- 4-3：自我觸發的次數上限 ---
    def refused(self, hop, n=None, sha=H1):
        n = n or self.env.open_plain_pr({"docs/x.md": "x\n"})
        return n, self.env.finish_with(hop=hop, pr_sha=sha, pr=n, revalidate_pr=n, refused="套用前的檢查不符")

    def test_hop_0_and_1_trigger_with_next_hop_and_fixed_sha(self):
        for hop in (0, 1):
            n, ev = self.refused(hop)
            self.assertEqual((ev["rc"]["finish"], B.steps(ev)), (0, {"revalidate": True}))
            self.assertEqual(self.env.dispatches(G.STEWARD_WORKFLOW)[-1]["inputs"],
                             {"action": "process-pr", "pr": str(n), "hop": str(hop + 1), "sha": H1})
        self.assertEqual(self.fake.issues(None, G.STUCK_PREFIX), [])

    def test_hop_2_does_not_trigger_and_opens_one_stuck_issue(self):
        n, ev = self.refused(2)
        self.assertEqual((ev["rc"]["finish"], B.steps(ev)), (1, {"revalidate": False}))
        self.assertEqual(self.env.dispatches(G.STEWARD_WORKFLOW), [])
        stuck = self.fake.issues(None, G.STUCK_PREFIX)
        self.assertEqual([(i["title"], i["labels"]) for i in stuck], [(f"[總管卡住] PR #{n} 1111111", ["needs-human"])])
        self.refused(2, n)                                            # 再來一次：開著的同標題已經有了，不再開
        self.assertEqual(len(self.fake.issues(None, G.STUCK_PREFIX)), 1)
        self.fake.edit(lambda st: st["issues"][str(stuck[0]["number"])].update(state="closed"))
        self.refused(2, n)                                            # 人關掉之後：可以再開一張（D0062 之後收緊）
        self.assertEqual([i["state"] for i in self.fake.issues(None, G.STUCK_PREFIX)], ["closed", "open"])

    def test_revalidating_another_pr_carries_no_sha(self):
        env = self.env
        n = env.open_plain_pr({"docs/x.md": "x\n"})
        ev = env.finish_with(pr_sha=H1, pr=None, revalidate_pr=n)
        self.assertEqual(ev["rc"]["finish"], 0)
        self.assertEqual(env.dispatches(G.STEWARD_WORKFLOW)[0]["inputs"], {"action": "process-pr", "pr": str(n), "hop": "1"})

    def test_chain_breaks_when_version_changes(self):
        """重新驗證綁在同一版上：觸發之後 PR 換了版本，入口就不處理（4-3）。"""
        env = self.env
        n = env.open_pr("A")
        h1 = env.pr(n)["head_sha"]
        self.refused(0, n, h1)
        env.push_pr(n, {"docs/extra.md": "x\n"})
        done = env.drain()
        self.assertEqual(len(done), 1)
        self.assertEqual((done[0]["rc"], done[0]["gate"]["go"]), ({"gate": 0}, False))
        self.assertEqual(env.state()["stage"], "A")

    def test_chain_runs_when_version_is_the_same(self):
        env = self.env
        n = env.open_pr("A")
        self.refused(0, n, env.pr(n)["head_sha"])
        done = env.drain()
        self.assertEqual([(d["hop"], d["result"]["verdict"], d["rc"]["finish"]) for d in done], [(1, "pass", 0)])
        self.assertEqual(env.state()["stage"], "B")

    # --- 喚醒與看門狗 ---
    def test_wake_failure_is_exit_1_and_watchdog_still_starts(self):
        env = self.env
        n = env.open_pr("A", out=E.a_with_bad([17]))                  # 內容失敗 → 重作 → 要喚醒 Claude
        self.fake.fail(r"POST repos/o/r/issues$", times=4)
        ev = env.event_pr(n)
        self.assertEqual(ev["result"]["verdict"], "fail")
        self.assertEqual((ev["rc"]["finish"], B.steps(ev)["wake"], B.steps(ev)["watchdog"]), (1, False, True))
        self.assertEqual(env.state()["attempt"], 2)                   # 狀態已經推上去了，不回頭
        self.assertEqual(env.dispatches(G.WATCHDOG_WORKFLOW)[-1]["inputs"], {"stage": "A", "round": "T9001", "attempt": "2"})

    def test_codex_stage_starts_watchdog_without_wake_issue(self):
        env = self.env
        ev = env.deliver("A")
        self.assertEqual(B.steps(ev).get("wake"), None)               # B 是 Codex：叫不醒，沒有喚醒 Issue
        self.assertTrue(B.steps(ev)["watchdog"])
        self.assertEqual(self.fake.issues("open", G.WAKE_PREFIX), [])
        self.assertEqual(env.dispatches(G.WATCHDOG_WORKFLOW)[-1]["inputs"], {"stage": "B", "round": "T9001", "attempt": "1"})

    def test_a6_dispatch_sends_the_full_ref(self):
        env = self.env
        env.deliver("A")
        sent = env.dispatches()
        self.assertTrue(sent)
        self.assertEqual({d["ref"] for d in sent}, {"refs/heads/main"})    # 短名稱 main 遇到同名標籤會落在哪裡，文件沒寫
        self.assertEqual(G.MAIN_REF, "refs/heads/main")

    # --- 用法與環境 ---
    def test_usage_and_environment_errors_are_exit_2_before_anything(self):
        env = self.env
        head = env.remote_head()
        self.fake.clear_calls()
        os.makedirs(env.base.path(".steward_tx"))
        with open(env.base.path(".steward_tx/journal.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        bad = env.new("bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write('{"pr": 1}')
        good = env.new("good.json")
        S.jsave(good, dict(S.new_actions(), commit_message="x", close_wake_issues=True))
        base = ["--repo", env.repo, "--now", env.now]
        for args in (base + ["--actions", good],                                    # .steward_tx 還在
                     ["--repo", env.repo, "--now", "不是時間", "--actions", good],
                     base + ["--actions", bad], base + ["--actions", os.path.join(env.tmp, "沒有這個檔")],
                     base + ["--actions", good, "--pr-sha", "abc"], base + ["--actions", good, "--hop", "-1"],
                     base + ["--actions", good, "--gh-repo", "不是 repo"], base):
            rc, _, err = env.run("de_finish.py", *args)
            self.assertEqual(rc, 2, args)
            self.assertNotIn("Traceback", err)
        self.assertEqual((env.remote_head(), self.fake.calls()), (head, []))



# ---------- de_clock.py ----------

class Clock(Base):
    def tick_at(self, **kw):
        """從目前這一輪的計時起點往後撥（hours、minutes），跑一次時鐘。"""
        st = self.env.state()
        return self.env.event_tick(at=self.env.later(st["round_stats"]["timer_from"], **kw))

    def did(self, ev):
        return ev["tick"]["did"]

    def test_nothing_to_do_is_exit_0_without_commit(self):
        env = self.env
        head = env.remote_head()
        ev = env.event_tick()
        self.assertEqual((ev["rc"], self.did(ev), ev["actions"]["commit_message"]), ({"cmd": 0, "finish": 0}, "none", None))
        self.assertEqual(env.remote_head(), head)

    def test_resume_when_paused_until_reached(self):
        env = self.env
        env.pause_a()
        until = env.state()["paused_until"]
        self.assertEqual(self.did(env.event_tick(at=env.later(until, minutes=-1))), "none")
        ev = env.event_tick(at=until)
        self.assertEqual((self.did(ev), ev["rc"]["finish"]), ("resume", 0))
        st = env.state()
        self.assertEqual((st["status"], st["round_stats"]["timer_from"]), ("waiting", until))
        self.assertTrue(B.steps(ev)["wake"])

    def test_resume_even_if_notice_is_missing(self):
        env = self.env
        self.fake.fail(r"POST repos/o/r/issues$", times=8, skip=2)   # 通知開不成（之後的喚醒也開不成）
        env.pause_a()
        st = env.state()
        self.assertEqual((st["status"], st["open_issue"]), ("paused", None))
        self.fake.set(fail=[])
        ev = env.event_tick(at=st["paused_until"])
        self.assertEqual(self.did(ev), "resume")
        self.assertEqual(self.fake.issues(None, "[短暫停]"), [])

    def test_daily_limit_resumes_without_notice(self):
        env = self.env
        tomorrow = env.later(env.now, hours=20)

        def f(st):
            st.update(status="paused", pause_reason="daily_limit", paused_until=tomorrow, open_issue=None)
        self.set_remote_state(f)
        ev = env.event_tick()
        self.assertEqual((self.did(ev), self.fake.issues(None, "[短暫停]")), ("none", []))
        self.assertEqual(self.did(env.event_tick(at=tomorrow)), "resume")

    def set_remote_state(self, fn):
        """直接改遠端 main 上的 state.json（造情境用）。"""
        env = self.env
        env.fresh()
        st = env.base.state()
        fn(st)
        S.jsave(env.base.path("state.json"), st)
        env.g(env.repo, "commit", "-q", "-am", "測試：改 state.json")
        env.g(env.repo, "push", "-q", "origin", "HEAD:refs/heads/main")

    def test_4h_short_pause(self):
        ev = self.tick_at(hours=4)
        self.assertEqual((self.did(ev), ev["rc"]["finish"]), ("round_4h", 0))
        st = self.env.state()
        self.assertEqual((st["status"], st["pause_reason"]), ("paused", "round_4h"))
        self.assertEqual(st["open_issue"], self.fake.issues("open", "[短暫停]")[0]["number"])

    def test_4h_wins_over_timeout(self):
        st = self.env.state()
        self.assertLess(S._dt(st["deadline_at"]), S._dt(self.env.later(st["round_stats"]["timer_from"], hours=4)))
        self.assertEqual(self.did(self.tick_at(hours=5)), "round_4h")
        self.assertEqual(self.env.state()["timeouts"], 0)

    def test_timeout_redispatches(self):
        st = self.env.state()
        ev = self.env.event_tick(at=self.env.later(st["deadline_at"], minutes=1))
        self.assertEqual((self.did(ev), ev["rc"]["finish"]), ("timeout", 0))
        st2 = self.env.state()
        self.assertEqual((st2["status"], st2["timeouts"], st2["attempt"]), ("waiting", 1, st["attempt"]))
        self.assertTrue(B.steps(ev)["wake"])
        ev = self.env.event_tick()                                             # 連跑兩次：不會再算一次逾時
        self.assertEqual((self.did(ev), self.env.state()["timeouts"]), ("notice_2h", 1))   # 已經超過 2 小時
        self.assertEqual(self.did(self.env.event_tick()), "none")

    def test_2h_notice_once_and_replaced_when_timer_resets(self):
        env = self.env
        self.assertEqual(self.did(self.tick_at(hours=1, minutes=59)), "none")
        ev = self.tick_at(hours=2)
        self.assertEqual((self.did(ev), ev["actions"]["commit_message"]), ("notice_2h", None))
        first = self.fake.issues("open", G.NOTICE_2H_PREFIX)
        self.assertEqual([(i["labels"], i["number"]) for i in first], [(["needs-human"], ev["tick"]["issue"])])
        self.assertEqual(self.did(self.tick_at(hours=2, minutes=30)), "none")      # 已經有了：不再開
        self.fake.edit(lambda st: st["issues"][str(first[0]["number"])].update(state="closed"))
        self.assertEqual(self.did(self.tick_at(hours=2, minutes=40)), "notice_2h")  # 人關掉之後會再開（D0062 之後收緊）
        self.assertEqual(len(self.fake.issues("open", G.NOTICE_2H_PREFIX)), 1)
        self.assertEqual(self.did(self.tick_at(hours=4)), "round_4h")             # 短暫停 → 6 小時後恢復（計時重設）
        ev = env.event_tick(at=env.state()["paused_until"])
        self.assertEqual(self.did(ev), "resume")                                   # 這一次還看推送之前的計時起點
        self.assertEqual(len(self.fake.issues("open", G.NOTICE_2H_PREFIX)), 1)
        self.assertEqual(self.did(env.event_tick()), "none")
        self.assertEqual(self.fake.issues("open", G.NOTICE_2H_PREFIX), [])         # 下一次：舊的計時起點，關掉
        self.assertEqual(self.did(self.tick_at(hours=2)), "notice_2h")
        self.assertEqual(len(self.fake.issues("open", G.NOTICE_2H_PREFIX)), 1)

    def test_2h_notice_lookup_failure_skips(self):
        self.fake.fail(r"GET repos/o/r/issues$", times=99)
        ev = self.tick_at(hours=2)
        self.assertEqual((ev["rc"]["cmd"], self.did(ev)), (0, "none"))
        self.assertEqual(self.fake.issues(None, G.NOTICE_2H_PREFIX), [])
        self.assertTrue(ev["tick"]["notes"])

    def test_nothing_right_after_init(self):
        env = B.Env3b(start=False)
        try:
            ev = env.event_tick()
            self.assertEqual((ev["rc"]["cmd"], ev["tick"]["did"]), (0, "none"))
            self.assertEqual(env.fake.issues(), [])
        finally:
            env.close()

    def test_leftover_tx_dir_is_exit_2(self):
        env = self.env
        env.fresh()
        os.makedirs(env.base.path(".steward_tx"))
        with open(env.base.path(".steward_tx/journal.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        actions = env.new("actions.json")
        rc, _, err = env.run("de_clock.py", "tick", "--repo", env.repo, "--now", env.now, "--actions", actions)
        self.assertEqual((rc, os.path.exists(actions)), (2, False))
        self.assertNotIn("Traceback", err)
        for args in (["--now", "x"], ["--now", "2026-11-23T10:00:00"]):     # 時間格式不對、沒有時區
            env.fresh()
            rc, _, err = env.run("de_clock.py", "tick", "--repo", env.repo, "--actions", actions, *args)
            self.assertEqual(rc, 2, args)
            self.assertNotIn("Traceback", err)



# ---------- de_watchdog.py ----------

class WdClock:
    """看門狗的假時鐘：sleep 只把時間往後撥，順便更新假的 GitHub 的時間；hooks 在指定的秒數（從開始算）執行一次。"""

    def __init__(self, fake, start="2026-11-23T02:00:00Z", hooks=None):
        self.fake, self.t0 = fake, W.epoch(start)
        self.t = self.t0
        self.hooks = sorted((hooks or {}).items())
        self.set()

    def iso(self):
        return S.datetime.fromtimestamp(self.t, S.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def set(self):
        self.fake.set(now=self.iso())

    def __call__(self):
        return self.t

    def sleep(self, sec):
        self.t += sec
        self.set()
        while self.hooks and self.t - self.t0 >= self.hooks[0][0]:
            self.hooks.pop(0)[1]()


class Watchdog(Base):
    def target(self):
        st = self.env.state()
        return {"round": st["round"], "stage": st["stage"], "attempt": st["attempt"]}

    def watch(self, clock=None, cap=None, target=None, hooks=None):
        """跑一個看門狗（程式內的迴圈，換掉對 GitHub 的那一層與時鐘）。回傳 (結果, ops, log)。"""
        clock = clock or WdClock(self.fake, hooks=hooks)
        ops = W.Ops(self.env.gh(), read_state=self.env.state, log=lambda m: None)
        log = []
        r = W.loop(ops, target or self.target(), clock=clock, sleep=clock.sleep, total_cap=cap, log=log.append)
        return r, ops, log

    def proposals(self):
        return [d["inputs"] for d in self.env.dispatches(G.STEWARD_WORKFLOW)]

    def ai_pr(self, files, branch="x/anything"):
        """AI 開 PR（時間跟著假時鐘；不登記成交付以外的東西）。"""
        return self.env.open_plain_pr(files, branch)

    def a_files(self):
        return self.env.files_for("A")

    # --- 純函式 ---
    def test_decide_version(self):
        v = {"since": 0, "base": None, "finished": False}
        self.assertEqual([W.decide_version(v, t) for t in (0, 599, 600)], ["wait", "wait", "check"])
        v["base"] = 600
        self.assertEqual([W.decide_version(v, t) for t in (1199, 1200)], ["wait", "stuck"])
        v["finished"] = True
        self.assertEqual(W.decide_version(v, 9999), "idle")

    def test_decide_wake(self):
        t = {"round": "T9001", "stage": "A", "attempt": 2}
        st = dict(t, status="waiting")
        self.assertEqual(W.decide_wake(dict(st, attempt=3), t, 9999, 0, False, False), "done")
        self.assertEqual(W.decide_wake(dict(st, status="paused"), t, 9999, 0, False, False), "done")
        self.assertEqual(W.decide_wake(st, t, 899, 0, False, False), "wait")
        self.assertEqual(W.decide_wake(st, t, 900, 0, False, False), "rewake")
        self.assertEqual(W.decide_wake(st, t, 900, 0, False, True), "wait")         # 分支有新提交
        self.assertEqual(W.decide_wake(st, t, 9999, 0, True, False), "wait")        # 有這個階段的交付 PR
        self.assertEqual(W.decide_wake(st, t, 900, 3, False, False), "giveup")
        tb, stb = dict(t, stage="B"), dict(st, stage="B")
        self.assertEqual(W.decide_wake(stb, tb, 9999, 0, False, False), "wait")     # B 叫不醒
        self.assertEqual(W.life_cap("A"), 4.5 * 3600)
        self.assertEqual(W.life_cap("B"), 3.5 * 3600)

    def test_deliveries_by_files_not_branch_name(self):
        self.assertEqual(W.deliveries(["word/W0001A.json", "word_log/W0002C_done.md", "word/W0001.json",
                                       "word_log/W0001A_raw.json", "docs/word/W0001A.json"]), {("W0001", "A"), ("W0002", "C")})

    # --- 4-2 ---
    def test_delivery_pr_is_proposed_once_then_stuck_once(self):
        clock = WdClock(self.fake)
        n = self.ai_pr(self.a_files(), branch="some/other-name")              # 分支名不對也認得出來
        r, ops, log = self.watch(clock, cap=40 * 60)
        self.assertEqual(r, "timeout")
        sha = self.env.pr(n)["head_sha"]
        self.assertEqual(self.proposals(), [{"action": "process-pr-auto", "pr": str(n), "sha": sha}])
        stuck = self.fake.issues(None, G.STUCK_PREFIX)
        self.assertEqual([(i["title"], i["labels"]) for i in stuck], [(f"[總管卡住] PR #{n} {sha[:7]}", ["needs-human"])])
        self.assertEqual(self.records(n), [])                                  # 看門狗自己不留紀錄
        self.assertEqual(self.fake.issues(None, G.WAKE_PREFIX + "-A] T9001 attempt 1 (重派"), [])   # 有交付 PR：不補喚醒

    def test_other_rounds_and_stages_are_watched_drafts_and_plain_prs_are_not(self):
        clock = WdClock(self.fake)
        other = self.ai_pr({"word_log/T9001C_done.md": "x\n"}, branch="claude/T9001-C")
        draft = self.ai_pr(self.a_files(), branch="d")
        self.fake.edit(lambda st: st["prs"][str(draft)].update(draft=True))
        plain = self.ai_pr({"docs/x.md": "x\n"}, branch="claude/T9001-A")    # 分支名像交付，但沒有交付檔
        self.watch(clock, cap=12 * 60)
        self.assertEqual([p["pr"] for p in self.proposals()], [str(other)])
        self.assertNotIn(str(draft), [p["pr"] for p in self.proposals()])
        self.assertNotIn(str(plain), [p["pr"] for p in self.proposals()])
        files_calls = self.fake.calls(r"GET repos/o/r/pulls/\d+/files")
        self.assertEqual(len(files_calls), 2)                                  # 同一版只查一次檔案清單；草稿不查

    def test_existing_record_means_no_proposal(self):
        clock = WdClock(self.fake)
        n = self.ai_pr(self.a_files())
        sha = self.env.pr(n)["head_sha"]
        self.fake.add_comment(n, G.quota_marker(n, sha) + "\n")
        r, _, _ = self.watch(clock, cap=11 * 60)
        self.assertEqual(self.proposals(), [])
        self.assertEqual(len(self.fake.issues(None, G.STUCK_PREFIX)), 1)        # 紀錄早就留了：一查到就滿 10 分鐘

    def test_s02_two_watchdogs_after_close_failure_open_one_stuck_issue(self):
        """S02：第一個看門狗提出、總管處理通過但關 PR 失敗 → 狀態推進；接著的看門狗看到紀錄，不再提出，只開一張 [總管卡住]。"""
        env = self.env
        clock = WdClock(self.fake)
        n = self.ai_pr(self.a_files())

        def process():
            self.fake.fail(rf"PATCH repos/o/r/pulls/{n}$", times=99)
            done = env.drain()
            self.assertEqual([d["result"]["verdict"] for d in done], ["pass"])
            self.fake.set(fail=[])
        clock.hooks = [(11 * 60, process)]
        r1, _, _ = self.watch(clock, cap=60 * 60)
        self.assertEqual(r1, "done")                                           # 狀態推進到 B：第一個看門狗結束
        self.assertEqual(env.pr(n)["state"], "open")
        self.assertEqual(len(self.records(n)), 1)
        for _ in range(2):                                                     # B 的看門狗，接著再一個
            clock.hooks = []
            self.watch(clock, cap=30 * 60)
        self.assertEqual(len(self.proposals()), 1)
        self.assertEqual(len(self.fake.issues(None, G.STUCK_PREFIX)), 1)
        self.assertEqual(env.state()["stage"], "B")

    def test_s05_two_proposals_are_processed_once(self):
        """S05：兩個看門狗都先讀到「沒有紀錄」→ 各提出一次；接上真的 pr-gate 之後只有一次往下處理。"""
        env = self.env
        n = self.ai_pr(self.a_files())
        for _ in range(2):
            self.watch(WdClock(self.fake), cap=11 * 60)
        self.assertEqual(len(self.proposals()), 2)
        done = env.drain()
        self.assertEqual([d["gate"]["go"] for d in done], [True, False])
        self.assertEqual(done[0]["result"]["verdict"], "pass")
        self.assertEqual(len(self.records(n)), 1)
        self.assertEqual((env.state()["stage"], env.pr(n)["state"]), ("B", "closed"))

    def test_s04_version_changes_before_the_entry_runs(self):
        """S04：替 H1 提出之後、入口開始之前 PR 換成 H2 → 入口不處理，H1 的名額沒有用在 H2 上；H2 可以另外被提出。"""
        env = self.env
        n = self.ai_pr(self.a_files())
        h1 = env.pr(n)["head_sha"]
        self.watch(WdClock(self.fake), cap=11 * 60)
        h2 = env.push_pr(n, {"word_log/T9001A_done.md": E.report("T9001", "A", 1) + "\n"})
        done = env.drain()
        self.assertEqual((done[0]["gate"]["go"], self.records(n)), (False, []))
        self.watch(WdClock(self.fake, start="2026-11-23T03:00:00Z"), cap=11 * 60)
        self.assertEqual([p["sha"] for p in self.proposals()], [h1, h2])
        done = env.drain()
        self.assertEqual((done[0]["gate"]["go"], done[0]["result"]["verdict"]), (True, "pass"))
        self.assertEqual([r["body"].split("\n")[0] for r in self.records(n)], [G.quota_marker(n, h2)])

    def test_new_commit_can_be_proposed_again_by_the_same_watchdog(self):
        env = self.env
        clock = WdClock(self.fake)
        n = self.ai_pr(self.a_files())
        h1 = env.pr(n)["head_sha"]
        holder = {}
        clock.hooks = [(12 * 60, lambda: holder.update(h2=env.push_pr(n, {"docs/y.md": "y\n"})))]
        self.watch(clock, cap=25 * 60)
        self.assertEqual([p["sha"] for p in self.proposals()], [h1, holder["h2"]])

    # --- 4-4 ---
    def test_rewake_three_times_then_give_up(self):
        clock = WdClock(self.fake)
        r, _, log = self.watch(clock)
        self.assertEqual(r, "giveup")
        titles = [i["title"] for i in self.fake.issues(None, G.WAKE_PREFIX)]
        self.assertEqual(titles, ["[wake-claude-A] T9001 attempt 1"] + [f"[wake-claude-A] T9001 attempt 1 (重派 {k})"
                                                                        for k in (1, 2, 3)])
        self.assertEqual([i["state"] for i in self.fake.issues(None, G.WAKE_PREFIX)], ["closed"] * 3 + ["open"])
        fail = self.fake.issues(None, G.WAKE_FAIL_PREFIX)
        self.assertEqual([(i["title"], i["labels"]) for i in fail], [("[喚醒失敗] T9001-A attempt 1", ["needs-human"])])
        self.assertEqual(round((clock.t - clock.t0) / 60), 60)                 # 15 分鐘 × 4

    def test_recent_branch_commit_waits(self):
        env = self.env
        clock = WdClock(self.fake)

        def commit():
            env._commit_pr("claude/T9001-A", {"word/T9001A.json": "還沒寫完\n"})
            self.fake.edit(lambda st: st["branches"].update({"claude/T9001-A": {"date": st["now"]}}))
        clock.hooks = [(10 * 60, commit)]
        self.watch(clock, cap=40 * 60 + 30)
        self.assertEqual(self.fake.issues(None, G.WAKE_PREFIX + "-A] T9001 attempt 1 (重派"), [])   # 10 分＋30 分之內
        self.watch(WdClock(self.fake, start=clock.iso()), cap=16 * 60)
        self.assertEqual(len(self.fake.issues(None, "[wake-claude-A] T9001 attempt 1 (重派")), 1)

    def test_a6_start_line_and_progress_every_five_minutes(self):
        clock = WdClock(self.fake)
        r, _, log = self.watch(clock)
        self.assertEqual(r, "giveup")
        self.assertIn("開始看 T9001-A attempt 1", log[0])
        self.assertIn("15 分鐘沒有動靜補喚醒，最多 3 次", log[0])
        prog = [m for m in log if m.startswith("[de_watchdog] 進度 第 ")]
        mins = [int(m.split("第 ")[1].split(" 分鐘")[0]) for m in prog]
        self.assertEqual(mins, list(range(5, 61, 5)))                          # 每 5 分鐘一行，到結束（60 分鐘）為止
        self.assertTrue(all("T9001-A attempt 1 還在等" in m and "開著的交付 PR 0 張" in m for m in prog))
        self.assertIn("補喚醒 0/3", prog[0])                                   # 第 5 分鐘：還沒補過
        self.assertIn("補喚醒 3/3", prog[-1])                                  # 第 60 分鐘：三次都用完
        self.assertEqual(len(log), 1 + len(prog) + 3 + 1)                      # 開始、進度、三次補喚醒、結束；沒有別的

    def test_a6_progress_can_be_slower_and_says_no_rewake_for_codex(self):
        self.env.deliver("A")                                                  # 現在等的是 B（Codex）
        clock = WdClock(self.fake)
        ops = W.Ops(self.env.gh(), read_state=self.env.state, log=lambda m: None)
        log = []
        r = W.loop(ops, self.target(), clock=clock, sleep=clock.sleep, total_cap=31 * 60, log=log.append, progress=10 * 60)
        self.assertEqual(r, "timeout")
        self.assertIn("這個階段不補喚醒", log[0])
        prog = [m for m in log if m.startswith("[de_watchdog] 進度 第 ")]
        self.assertEqual([int(m.split("第 ")[1].split(" 分鐘")[0]) for m in prog], [10, 20, 30])
        self.assertFalse(any("補喚醒" in m for m in prog))

    def test_stage_b_never_rewakes(self):
        self.env.deliver("A")
        r, _, _ = self.watch()
        self.assertEqual(r, "timeout")
        self.assertEqual([i["title"] for i in self.fake.issues(None, G.WAKE_PREFIX)], ["[wake-claude-A] T9001 attempt 1"])
        self.assertEqual(self.fake.issues(None, G.WAKE_FAIL_PREFIX), [])

    def test_progress_ends_and_closes_own_issues(self):
        env = self.env
        clock = WdClock(self.fake)
        n = self.ai_pr(self.a_files())
        clock.hooks = [(25 * 60, lambda: env.event_pr(n))]
        r, _, _ = self.watch(clock)
        self.assertEqual(r, "done")
        self.assertEqual([i["state"] for i in self.fake.issues(None, G.STUCK_PREFIX)], ["closed"])

    def test_read_failures(self):
        clock = WdClock(self.fake)
        self.fake.fail(r"GET repos/o/r/pulls$", times=4 * 3)                  # 連續 3 次讀不到：撐過去
        r, _, log = self.watch(clock, cap=5 * 60)
        self.assertEqual(r, "timeout")
        self.fake.set(fail=[])
        self.fake.fail(r"GET repos/o/r/pulls$", times=999)
        r, _, log = self.watch(WdClock(self.fake), cap=99 * 60)
        self.assertEqual(r, "error")
        self.assertEqual(sum("讀取失敗" in x for x in log), W.MAX_ERRORS)

    def test_command_line_usage_errors(self):
        for args in ([], ["--stage", "X", "--round", "T9001", "--attempt", "1"],
                     ["--stage", "A", "--round", "nope", "--attempt", "1"],
                     ["--stage", "A", "--round", "T9001", "--attempt", "0"],
                     ["--stage", "A", "--round", "T9001", "--attempt", "1", "--gh-repo", "x"]):
            rc, _, err = self.env.run("de_watchdog.py", *args, env={"GITHUB_REPOSITORY": ""})
            self.assertEqual(rc, 2, args)
            self.assertNotIn("Traceback", err)



# ---------- 整輪（6-2）與隨機失敗（6-3） ----------

class Round(Base):
    def run_round(self):
        env = self.env
        for kind, stage, out in B.ROUND_EVENTS:
            B.run_event(env, kind, stage, out)

    def check_final(self):
        env = self.env
        st = env.state()
        self.assertEqual((st["status"], st["round"]), ("done", "T9001"))
        self.assertEqual(sorted(r[4] for r in B.judged_rows(env)), ["fail"] * 3 + ["pass"] * 3)
        self.assertEqual(B.open_deliveries(env), [])
        self.assertEqual(env.dirty(), "")                                 # 提交路徑清單沒有漏列
        for rel in ("word/T9001F.json", "word_log/T9001F_check.md", "metrics/de_rounds.csv", "de_used_emoji.txt"):
            env.g(env.remote, "cat-file", "-e", f"main:{rel}")

    def test_plain_round(self):
        env = self.env
        self.run_round()
        self.check_final()
        self.assertTrue(all(ev["rc"].get("finish") == 0 for ev in env.events), [ev["rc"] for ev in env.events])
        pause = self.fake.issues(None, "[短暫停]")
        self.assertEqual([i["state"] for i in pause], ["closed"])           # 通過之後關掉
        self.assertEqual(self.fake.issues("open"), [])

    def test_round_with_rejected_push_wake_failure_and_timeout(self):
        env = self.env
        n = env.open_pr("A", out=E.a_with_bad([17]))
        self.fake.fail(r"POST repos/o/r/issues$", times=4)                  # 喚醒 Issue 開不成
        ev = env.event_pr(n)
        self.assertEqual((ev["result"]["verdict"], ev["rc"]["finish"], B.steps(ev)["wake"]), ("fail", 1, False))
        clock = WdClock(self.fake)                                         # 看門狗補喚醒
        r = W.loop(W.Ops(env.gh(), read_state=env.state, log=lambda m: None),
                         {"round": "T9001", "stage": "A", "attempt": 2}, clock=clock, sleep=clock.sleep,
                         total_cap=16 * 60, log=lambda m: None)
        self.assertEqual(r, "timeout")
        self.assertEqual(len(self.fake.issues("open", "[wake-claude-A] T9001 attempt 2 (重派 1)")), 1)
        ev = env.event_tick(at=env.later(env.state()["deadline_at"], minutes=1))   # 逾時
        self.assertEqual((ev["tick"]["did"], env.state()["timeouts"]), ("timeout", 1))
        n = env.open_pr("A", out=E.a_with_bad([0, 17]))
        env.event_pr(n)
        n = env.open_pr("A", out=E.a_with_bad([0, 17]))
        self.assertEqual(env.event_pr(n)["result"]["verdict"], "fail")
        self.assertEqual(env.state()["status"], "paused")
        env.event_tick(at=env.state()["paused_until"])
        n = env.open_pr("A")
        ev = env.event_pr(n, after_json=env.push_other)                    # 推送被拒
        self.assertEqual((ev["rc"]["finish"], env.state()["stage"]), (2, "A"))
        ev = B.rerun(env, ("pr", n))                                       # 看門狗重新觸發
        self.assertEqual((ev["gate"]["go"], ev["result"]["verdict"], ev["rc"]["finish"]), (True, "pass", 0))
        for stage in "BC":
            self.assertEqual(env.deliver(stage)["result"]["verdict"], "pass")
        self.check_final()
        self.assertIn("別人先推了一個提交", env.remote_log())

    def test_unclosed_pr_is_closed_by_the_watchdog_path(self):
        env = self.env
        n = env.open_pr("A")
        self.fake.fail(rf"PATCH repos/o/r/pulls/{n}$", times=4)
        ev = env.event_pr(n)
        self.assertEqual((ev["result"]["verdict"], ev["rc"]["finish"], env.pr(n)["state"]), ("pass", 1, "open"))
        evs = B.sweep(env)
        self.assertEqual(evs[0]["result"]["verdict"], "drop")              # 同一版判定過：第 1 類，只補關
        self.assertEqual((env.pr(n)["state"], env.state()["stage"]), ("closed", "B"))
        self.assertEqual(len(B.judged_rows(env)), 1)

    def test_random_failures(self):
        """隨機失敗測試的前 N 次（預設 10；全部 200 次用 tests/run_random3b.py）。"""
        n = int(os.environ.get("DE_RANDOM3B_N", "10"))
        results = [RND.one(i) for i in range(n)]
        text, bad = RND.report(results)
        self.assertEqual(bad, 0, text)



# ---------- D0060 的回歸測試 ----------

class D0060(Base):
    """B01：觸發總管的 workflow 只送一次（「觸發成功但回報失敗」也不重送）。
    B02：歷史 Issue 很多時，通知、[總管卡住]、[喚醒失敗] 還是開得出來。"""

    def test_b01_revalidate_dispatch_is_sent_once(self):
        env = self.env
        n = env.open_pr("A")
        self.fake.fail(r"/dispatches$", times=3, mode="after")              # 觸發成功卻回報失敗
        ev = env.finish_with(revalidate_pr=n, wake=S.wake_action(env.state()), close_wake_issues=True)
        d = env.dispatches(G.STEWARD_WORKFLOW)
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0]["inputs"]["hop"], ev["rc"]["finish"], B.steps(ev)["revalidate"]), ("1", 1, False))
        self.assertEqual(len(env.dispatches(G.WATCHDOG_WORKFLOW)), 1 + 3)   # 啟動看門狗照樣重試：剩下的兩次失敗＋成功
                                                                            # 那一次（重複的看門狗由 concurrency 取代）
        done = env.drain()
        self.assertEqual([(x["hop"], x["result"]["verdict"]) for x in done], [(1, "pass")])

    def test_b01_refused_chain_from_auto_entry_is_bounded(self):
        """自動入口 → hop 0、1 各觸發一次，每一次都「成功卻回報失敗」：整條鏈最多處理 3 次。"""
        env = self.env
        n = env.open_plain_pr({"docs/x.md": "x\n"})
        sha = env.pr(n)["head_sha"]
        self.fake.fail(r"/dispatches$", times=99, mode="after")
        for hop in (0, 1, 2):
            env.finish_with(hop=hop, pr_sha=sha, pr=n, revalidate_pr=n, refused="套用前的檢查不符")
        hops = sorted(d["inputs"]["hop"] for d in env.dispatches(G.STEWARD_WORKFLOW))
        self.assertEqual(hops, ["1", "2"])                                   # hop 2 不再觸發，改開 [總管卡住]
        self.assertEqual(len(self.fake.issues(None, G.STUCK_PREFIX)), 1)

    def test_b01_watchdog_proposes_once_even_if_dispatch_reports_failure(self):
        clock = WdClock(self.fake)
        n = self.env.open_plain_pr(self.env.files_for("A"))
        self.fake.fail(r"/dispatches$", times=3, mode="after")
        ops = W.Ops(self.env.gh(), read_state=self.env.state, log=lambda m: None)
        W.loop(ops, {"round": "T9001", "stage": "A", "attempt": 1}, clock=clock, sleep=clock.sleep,
               total_cap=25 * 60, log=lambda m: None)
        self.assertEqual([d["inputs"]["pr"] for d in self.env.dispatches(G.STEWARD_WORKFLOW)], [str(n)])
        self.assertEqual(len(self.fake.issues(None, G.STUCK_PREFIX)), 1)     # 10 分鐘後照樣開 [總管卡住]

    def history(self, count=3000):
        self.fake.add_history(count)
        self.assertGreaterEqual(len(self.fake.issues("closed", "[停止] 舊的通知")), count)

    def test_b02_stop_notice_with_3000_old_issues(self):
        env = self.env
        self.history()
        env.fresh()
        env.g(env.repo, "rm", "-q", "word/T9001.json")
        env.g(env.repo, "commit", "-q", "-m", "測試：拿掉輪次檔")
        env.g(env.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        ev = env.human("continue")                                          # 停在 no_round_file：開通知
        self.assertEqual((ev["rc"]["finish"], B.steps(ev)["open_issue"]), (0, True))
        st = env.state()
        stop = self.fake.issues("open", "[停止] T9001")
        self.assertEqual((len(stop), st["open_issue"]), (1, stop[0]["number"]))
        self.assertEqual(env.event_tick()["tick"]["did"], "none")

    def test_b02_watchdog_stuck_and_giveup_with_3000_old_issues(self):
        self.history()
        clock = WdClock(self.fake, start="2026-11-23T03:00:00Z")
        n = self.env.open_plain_pr(self.env.files_for("A"))
        ops = W.Ops(self.env.gh(), read_state=self.env.state, log=lambda m: None)
        W.loop(ops, {"round": "T9001", "stage": "A", "attempt": 1}, clock=clock, sleep=clock.sleep,
               total_cap=25 * 60, log=lambda m: None)
        self.assertEqual(len(self.fake.issues(None, f"[總管卡住] PR #{n}")), 1)
        self.fake.edit(lambda st: st["prs"][str(n)].update(state="closed"))
        r = W.loop(ops, {"round": "T9001", "stage": "A", "attempt": 1}, clock=clock, sleep=clock.sleep,
                   log=lambda m: None)
        self.assertEqual(r, "giveup")
        self.assertEqual(len(self.fake.issues(None, G.WAKE_FAIL_PREFIX)), 1)

    def test_b02_2h_notice_with_3000_old_issues(self):
        env = self.env
        self.history()
        st = env.state()
        for minutes in (0, 30):
            ev = env.event_tick(at=env.later(st["round_stats"]["timer_from"], hours=2, minutes=minutes))
            self.assertEqual(ev["rc"]["cmd"], 0)
        self.assertEqual(len(self.fake.issues(None, G.NOTICE_2H_PREFIX)), 1)




class D0062(Base):
    """D0062 之後收緊（使用者 2026-11-26 選 A）：沒有補通知與身分記號；跨執行的去重只查開著、同標題的 Issue。
    B03：查詢範圍內有很多 Issue 也開得出來；B04：GitHub 的時鐘和 runner 差多少都不影響。"""

    def many_open(self, count=3000):
        self.fake.add_history(count)
        self.fake.edit(lambda st: [i.update(state="open") for i in st["issues"].values()
                                   if i["title"].startswith("[停止] 舊的通知")])

    def test_b03_stop_notice_with_3000_recently_updated_issues(self):
        env = self.env
        self.fake.add_history(3000, at="2026-11-23T00:59:00Z")             # 很早建立，但剛剛才更新過
        env.fresh()
        env.g(env.repo, "rm", "-q", "word/T9001.json")
        env.g(env.repo, "commit", "-q", "-m", "測試：拿掉輪次檔")
        env.g(env.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        ev = env.human("continue")
        self.assertEqual((ev["rc"]["finish"], B.steps(ev)["open_issue"]), (0, True))
        self.assertEqual(env.state()["open_issue"], self.fake.issues("open", "[停止] T9001")[0]["number"])

    def test_b03_too_many_open_issues_still_opens_alerts(self):
        """開著、帶 needs-human 的 Issue 超過 3,000 張（清單讀不完）：當成沒找到、照樣開。"""
        env = self.env
        self.many_open()
        clock = WdClock(self.fake, start="2026-11-23T03:00:00Z")
        n = env.open_plain_pr(env.files_for("A"))
        ops = W.Ops(env.gh(), read_state=env.state, log=lambda m: None)
        W.loop(ops, {"round": "T9001", "stage": "A", "attempt": 1}, clock=clock, sleep=clock.sleep,
               total_cap=25 * 60, log=lambda m: None)
        self.assertEqual(len(self.fake.issues(None, f"[總管卡住] PR #{n}")), 1)
        st = env.state()
        ev = env.event_tick(at=env.later(st["round_stats"]["timer_from"], hours=2))
        self.assertEqual((ev["rc"]["cmd"], ev["tick"]["did"]), (0, "notice_2h"))

    def test_b04_github_clock_far_behind_does_not_matter(self):
        """GitHub 的時鐘比 runner 慢 61 分鐘（D0062 B04）：沒有時間下限，通知照樣開、記回去、通過後關掉。"""
        env = self.env

        def slow():
            utc = (S._dt(env.now) - S.timedelta(minutes=61)).astimezone(S.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            self.fake.set(now=utc)
        env.sync_clock = slow
        env.pause_a()
        st = env.state()
        notice = self.fake.issues("open", "[短暫停]")
        self.assertEqual((len(notice), st["open_issue"]), (1, notice[0]["number"]))
        env.event_tick(at=st["paused_until"])
        for stage in "ABC":
            self.assertEqual(env.deliver(stage)["result"]["verdict"], "pass")
        self.assertEqual(self.fake.issues("open", "[短暫停]"), [])

    def test_no_marker_or_renotice_left(self):
        for name in ("notice_marker", "find_notice", "find_title", "notice_since", "since", "is_notice", "has_line"):
            self.assertFalse(hasattr(G, name), name)
        import de_clock as C
        self.assertFalse(hasattr(C.Tick, "renotice"))



class D0064(Base):
    """D0064（Codex 總檢查）的回歸測試：R01、R02、R03、R04、R05、R08、R09、R10。"""

    def target(self):
        st = self.env.state()
        return {"round": st["round"], "stage": st["stage"], "attempt": st["attempt"]}

    def run_wd(self, ops=None, cap=25 * 60, hooks=None, start="2026-11-23T03:00:00Z", target=None):
        clock = WdClock(self.fake, start=start, hooks=hooks)
        ops = ops or W.Ops(self.env.gh(), read_state=self.env.state, log=lambda m: None)
        log = []
        r = W.loop(ops, target or self.target(), clock=clock, sleep=clock.sleep, total_cap=cap, log=log.append)
        return r, ops, log

    def steward_dispatches(self):
        return [d["inputs"] for d in self.env.dispatches(G.STEWARD_WORKFLOW)]

    # --- R01：提交之前失敗也有報告 ---
    def test_r01_git_add_failure_writes_report(self):
        env = self.env
        self.fake.clear_calls()

        def lock():
            with open(os.path.join(env.repo, ".git", "index.lock"), "w") as f:
                f.write("")
        ev = env.finish_with(before=lock, commit_message="總管：測試", close_wake_issues=True)
        self.assertEqual(ev["rc"]["finish"], 2)
        rep = ev["report"]
        self.assertEqual((rep["exit"], rep["pushed"], rep["error"]["step"], rep["steps"]), (2, False, "commit", []))
        self.assertIn("git add", rep["error"]["detail"])
        self.assertEqual(self.fake.calls(), [])
        self.assertNotIn("Traceback", ev["err"])

    # --- R10：推送之後報告寫不出來，結束碼不變 ---
    def test_r10_report_write_failure_keeps_exit_code(self):
        env = self.env
        n = env.open_pr("A")
        env.fresh()
        env.tick()
        actions, result, pr_json = env.new("actions.json"), env.new("result.json"), env.new("pr.json")
        env.checkout_pr(env.pr(n)["head_sha"])
        env.run("de_gh.py", "pr-json", "--repo", env.repo, "--pr", n, "--head-sha", env.pr(n)["head_sha"],
                "--head-repo", "o/r", "--base-repo", "o/r", "--pr-dir", env.pr_dir, "--out", pr_json)
        os.makedirs(env.work, exist_ok=True)
        env.run("de_steward.py", "process-pr", "--repo", env.repo, "--now", env.now, "--pr-json", pr_json,
                "--pr-dir", env.pr_dir, "--work", env.work, "--result", result, "--actions", actions)
        bad = os.path.join(env.root, "沒有這個資料夾", "finish.json")
        rc, _, err = env.run("de_finish.py", "--repo", env.repo, "--now", env.now, "--actions", actions,
                             "--pr-sha", env.pr(n)["head_sha"], "--report", bad)
        self.assertEqual(rc, 0)
        self.assertIn("報告寫不出來", err)
        self.assertEqual(env.state()["stage"], "B")

    # --- R02：舊版的收尾不關新版的 PR ---
    def test_r02_old_version_does_not_close_or_delete_new_version(self):
        env = self.env
        n = env.open_pr("A")
        holder = {}
        ev = env.event_pr(n, after_json=lambda: holder.update(h2=env.push_pr(n, {"docs/fix.md": "x\n"})))
        self.assertEqual((ev["result"]["verdict"], ev["rc"]["finish"]), ("pass", 0))
        self.assertEqual(env.pr(n)["state"], "open")                         # 已經換成 H2：不關
        self.assertIsNotNone(env.remote_branch(env.pr(n)["head_ref"]))      # 分支不刪
        self.assertIn("不關", {s["step"]: s["detail"] for s in ev["report"]["steps"]}["pr_close"])
        ev2 = env.event_pr(n)                                                # H2 自己的事件（多了 docs/：第 2 類），關掉
        self.assertEqual((ev2["result"]["verdict"], env.pr(n)["state"]), ("noncount", "closed"))
        self.assertEqual(env.state()["stage"], "B")

    def test_r02_manual_action_without_sha_still_closes(self):
        env = self.env
        n = env.open_plain_pr({"docs/x.md": "x\n"})
        env.push_pr(n, {"docs/y.md": "y\n"})
        ev = env.finish_with(pr=n, close_pr=True, delete_branch=True)
        self.assertEqual((ev["rc"]["finish"], env.pr(n)["state"]), (0, "closed"))
        self.assertIsNone(env.remote_branch("dev/x"))

    # --- R03：舊階段的看門狗不碰新階段的喚醒 ---
    def test_r03_rewake_rechecks_state_and_only_touches_its_own_wake(self):
        env = self.env
        mine = self.fake.issues("open", "[wake-claude-A] T9001 attempt 1")[0]["number"]
        test = self

        class Racing(W.Ops):
            def branch_active(self, target, since):
                if not getattr(self, "moved", False):
                    self.moved = True
                    test.assertEqual(env.deliver("A")["result"]["verdict"], "pass")   # 查分支的時候，總管推進了
                return False
        ops = Racing(env.gh(), read_state=env.state, log=lambda m: None)
        r, _, _ = self.run_wd(ops, target={"round": "T9001", "stage": "A", "attempt": 1})
        self.assertEqual(r, "done")
        self.assertEqual(self.fake.issues(None, "[wake-claude-A] T9001 attempt 1 (重派"), [])   # 沒有補喚醒
        self.assertEqual({i["number"]: i["state"] for i in self.fake.issues()}[mine], "closed")  # A 通過時總管關的

    def test_r03_rewake_closes_only_this_dispatch(self):
        other = self.fake.add_issue("[wake-claude-C] T9001 attempt 1")
        old = self.fake.add_issue("[wake-claude-A] T9001 attempt 1 (重派 9)")
        self.run_wd(cap=16 * 60)
        state = {i["number"]: i["state"] for i in self.fake.issues()}
        self.assertEqual((state[other], state[old]), ("open", "closed"))
        self.assertEqual(len(self.fake.issues("open", "[wake-claude-A] T9001 attempt 1 (重派 1)")), 1)

    # --- R04：[總管卡住] 開不成，之後再試 ---
    def test_r04_stuck_alert_retried_after_failure(self):
        n = self.env.open_plain_pr(self.env.files_for("A"))
        self.fake.fail(r"POST repos/o/r/issues$", times=4, skip=0)          # 第一次開（含重試）全部失敗
        r, _, log = self.run_wd(cap=23 * 60)
        self.assertEqual(len(self.fake.issues(None, f"[總管卡住] PR #{n}")), 1)
        self.assertTrue(any("下一圈再試" in x for x in log))

    def test_r04_stuck_alert_gives_up_after_three_rounds(self):
        n = self.env.open_plain_pr(self.env.files_for("A"))
        self.fake.fail(r"POST repos/o/r/issues$", times=99)
        r, _, log = self.run_wd(cap=30 * 60)
        self.assertEqual(sum("開 [總管卡住]" in x for x in log), W.MAX_ALERT_TRIES)
        self.assertEqual(self.fake.issues(None, f"[總管卡住] PR #{n}"), [])

    # --- R05：關掉又重開的同一版不再提出 ---
    def test_r05_reopened_same_version_is_not_proposed_again(self):
        n = self.env.open_plain_pr(self.env.files_for("A"))

        def state(v):
            self.fake.edit(lambda st: st["prs"][str(n)].update(state=v))
        self.run_wd(cap=25 * 60, hooks={11 * 60: lambda: state("closed"), 12 * 60: lambda: state("open")})
        self.assertEqual(len(self.steward_dispatches()), 1)
        self.assertEqual(len(self.fake.issues(None, f"[總管卡住] PR #{n}")), 1)   # 從提出的時間起算

    # --- R08：留言很多 ---
    def many_comments(self, n, first=None, count=3000):
        def f(st):
            lst = st["comments"].setdefault(str(n), [])
            if first:
                lst.append({"user": "github-actions[bot]", "body": first, "created_at": st["now"]})
            lst.extend({"user": "someone", "body": f"留言 {k}", "created_at": st["now"]} for k in range(count))
        self.fake.edit(f)

    def test_r08_record_on_first_page_is_found(self):
        n = self.env.open_plain_pr(self.env.files_for("A"))
        sha = self.env.pr(n)["head_sha"]
        self.many_comments(n, first=G.quota_marker(n, sha) + "\n")
        out = self.env.new("gate.json")
        rc, _, _ = self.env.run("de_gh.py", "pr-gate", "--pr", n, "--sha", sha, "--auto", "--out", out)
        self.assertEqual((rc, self.env.jread(out)["go"]), (0, False))

    def test_r08_unreadable_comments_keep_quota_protection(self):
        n = self.env.open_plain_pr(self.env.files_for("A"))
        sha = self.env.pr(n)["head_sha"]
        self.many_comments(n)
        out = self.env.new("gate.json")
        rc, _, err = self.env.run("de_gh.py", "pr-gate", "--pr", n, "--sha", sha, "--auto", "--out", out)
        self.assertEqual((rc, self.env.jread(out)), (2, None))              # 讀不完：不處理，也不留紀錄
        self.assertNotIn("Traceback", err)
        r, _, log = self.run_wd(cap=21 * 60)
        self.assertEqual(self.steward_dispatches(), [])                      # 看門狗：當成已有紀錄，不提出
        self.assertEqual(len(self.fake.issues(None, f"[總管卡住] PR #{n}")), 1)

    # --- R09：讀檔案清單時換版，不把新版的清單記到舊版名下 ---
    def test_r09_version_change_while_reading_files_is_not_cached(self):
        env = self.env
        n = env.open_plain_pr(env.files_for("A"))
        h1 = env.pr(n)["head_sha"]
        gh = env.gh()
        real = gh.pr_files
        holder = {}

        def racing(number):
            out = real(number)
            if "h2" not in holder:
                holder["h2"] = env.push_pr(number, {"docs/only.md": "x\n"})
            return out
        gh.pr_files = racing
        ops = W.Ops(gh, read_state=env.state, log=lambda m: None)
        self.assertEqual(ops.delivery_prs(), [])                             # 這一圈不算
        self.assertNotIn((n, h1), ops.files)
        got = ops.delivery_prs()                                             # 下一圈：讀 H2 自己的清單
        self.assertEqual([(x[0], x[1]) for x in got], [(n, holder["h2"])])


if __name__ == "__main__":
    unittest.main()
