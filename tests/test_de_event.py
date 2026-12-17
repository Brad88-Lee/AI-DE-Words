#!/usr/bin/env python3
"""A5 第 ③ 段的測試（D0097）：scripts/de_event.py（各種事件的串接）、兩個 workflow 與腳本對得上、
這一段順手改的三支（第 2、3 類刪分支、pr-gate 與看門狗只看目標分支是 main 的 PR、帶預期版本刪分支）。
真的 git（本機空遠端）＋假的 gh；沒有在 GitHub 上跑（A6）。執行：python3 -I -m unittest discover -s tests"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import seg3b_env as B          # noqa: E402
import test_de_segment3b as T3  # noqa: E402  只借 WdClock（TestCase 的類別不從這裡匯入，避免重跑）
import de_event as DE          # noqa: E402
import de_finish as F          # noqa: E402
import de_watchdog as W        # noqa: E402

try:
    import yaml                # noqa: E402
except ImportError:            # 沒裝 PyYAML：yml 對照的測試跳過
    yaml = None

E, S, G = B.E, B.S, B.G
ROOT = os.path.join(HERE, "..")
WF = os.path.join(ROOT, ".github", "workflows")
ANSWERS = os.environ.get("DE_ANSWERS", "")
H1, H2 = "1" * 40, "2" * 40


class Base(unittest.TestCase):
    start = True

    def setUp(self):
        self.env = B.Env3b(start=self.start)
        self.fake = self.env.fake
        self.addCleanup(self.env.close)

    def ev(self, action, *extra, source="manual", tmp=None):
        """跑一個事件：先重設成遠端 main、取一個新時間。回傳 (結束碼, stdout, stderr)。"""
        env = self.env
        env.fresh()
        env.tick()
        env.sync_clock()
        return env.run("de_event.py", "--action", action, "--repo", env.repo, "--source", source, "--now", env.now,
                       "--tmp", tmp or env.new("evt"), *extra)

    def pr_event(self, n, sha=None, **kw):
        return self.ev("process-pr", "--pr", n, "--sha", sha or self.env.pr(n)["head_sha"], "--hop", 0, source="pr", **kw)


# ---------- PR 事件 ----------

class PrEvents(Base):
    def test_delivery_passes_closes_pr_and_deletes_branch(self):
        env = self.env
        n = env.open_pr("A")
        ref = env.pr(n)["head_ref"]
        rc, out, err = self.pr_event(n)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual((env.state()["stage"], env.pr(n)["state"]), ("B", "closed"))
        self.assertIsNone(env.remote_branch(ref))
        self.assertEqual(env.dirty(), "")                       # PR 的檔案不放工作目錄裡

    def test_fork_pr_is_not_fetched_and_only_closed(self):
        env = self.env
        n = env.open_pr("A", head_repo="someone/fork")
        ref = env.pr(n)["head_ref"]
        rc, out, err = self.pr_event(n)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual((env.state()["stage"], env.pr(n)["state"]), ("A", "closed"))
        self.assertIsNotNone(env.remote_branch(ref))            # fork（第 1 類）只關、不刪分支

    def test_pr_head_goes_to_tmp_not_into_the_working_tree(self):
        env = self.env
        n = env.open_pr("A")
        tmp = env.new("evt")
        rc, out, err = self.pr_event(n, tmp=tmp)
        self.assertEqual(rc, 0, out + err)
        heads = [d for d in os.listdir(tmp) if d.endswith("_pr")]
        self.assertEqual(len(heads), 1)
        self.assertFalse(os.path.exists(os.path.join(env.repo, "pr")))
        cfg = env.g(os.path.join(tmp, heads[0]), "config", "--local", "--list")
        self.assertNotIn("extraheader", cfg)                    # 不帶憑證

    # --- S02：排隊期間 PR 變了，收到的那一版不能被收下 ---
    def queued_pr(self):
        env = self.env
        n = env.open_pr("A")
        return n, env.pr(n)["head_sha"], env.remote_head()

    def assert_untouched(self, rc, head, stage="A"):
        self.assertEqual(rc, 0)
        self.assertEqual((self.env.remote_head(), self.env.state()["stage"]), (head, stage))

    def test_queued_then_closed(self):
        n, sha, head = self.queued_pr()
        self.fake.edit(lambda st: st["prs"][str(n)].update(state="closed"))
        self.assert_untouched(self.pr_event(n, sha)[0], head)

    def test_queued_then_turned_into_draft(self):
        n, sha, head = self.queued_pr()
        self.fake.edit(lambda st: st["prs"][str(n)].update(draft=True))
        self.assert_untouched(self.pr_event(n, sha)[0], head)
        self.assertEqual(self.env.pr(n)["state"], "open")

    def test_queued_then_new_version(self):
        n, sha, head = self.queued_pr()
        self.env.push_pr(n, {"docs/y.md": "y\n"})
        self.assert_untouched(self.pr_event(n, sha)[0], head)
        self.assertEqual(self.env.pr(n)["state"], "open")      # 新版本留給自己的事件

    def test_queued_then_base_changed(self):
        n, sha, head = self.queued_pr()
        self.fake.edit(lambda st: st["prs"][str(n)].update(base_ref="dev"))
        rc, out, err = self.pr_event(n, sha)
        self.assert_untouched(rc, head)
        self.assertEqual(self.env.pr(n)["state"], "open")      # 目標分支不是 main：保留開著、不關
        self.assertIn("目標分支", out)

    # --- 手動／自動入口 ---
    def test_process_pr_manual_without_sha(self):
        env = self.env
        n = env.open_pr("A")
        rc, out, err = self.ev("process-pr", "--pr", n)
        self.assertEqual((rc, env.state()["stage"]), (0, "B"), out + err)

    def test_process_pr_auto_needs_full_sha(self):
        n = self.env.open_pr("A")
        for extra in ((), ("--sha", "abc")):
            rc, _, err = self.ev("process-pr-auto", "--pr", n, *extra)
            self.assertEqual(rc, 2, extra)
            self.assertNotIn("Traceback", err)
        self.assertEqual(self.env.state()["stage"], "A")

    def test_process_pr_auto_uses_quota_once(self):
        env = self.env
        n = env.open_plain_pr({"docs/x.md": "x\n"})              # 不是交付：總管不動，PR 留著
        sha = env.pr(n)["head_sha"]
        for _ in range(2):
            rc, out, err = self.ev("process-pr-auto", "--pr", n, "--sha", sha)
            self.assertEqual(rc, 0, out + err)
        recs = [c for c in self.fake.load()["comments"].get(str(n), []) if c["body"].startswith(G.QUOTA_MARK)]
        self.assertEqual(len(recs), 1)

    def test_process_pr_auto_passes_a_stuck_delivery(self):
        env = self.env
        n = env.open_pr("A")
        rc, out, err = self.ev("process-pr-auto", "--pr", n, "--sha", env.pr(n)["head_sha"])
        self.assertEqual((rc, env.state()["stage"]), (0, "B"), out + err)

    def test_pr_must_be_given(self):
        rc, _, err = self.ev("process-pr")
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", err)

    def test_failed_step_before_process_pr_runs_no_finish(self):
        env = self.env
        n = env.open_pr("A")
        bogus = "f" * 40                                         # 遠端沒有這一版：抓不到
        self.fake.edit(lambda st: st["prs"][str(n)].update(head_sha=bogus))
        before = env.remote_head()
        self.fake.clear_calls()
        rc, out, err = self.pr_event(n, bogus)
        self.assertEqual(rc, 2, out + err)
        self.assertNotIn("Traceback", err)
        self.assertEqual((env.remote_head(), env.state()["stage"]), (before, "A"))
        self.assertEqual(env.pr(n)["state"], "open")
        self.assertEqual(self.fake.calls(r"^(POST|PATCH)"), [])        # 一次寫入的 gh 呼叫都沒有

    # --- 1-b：第 2、3 類也刪分支，第 1 類不刪 ---
    def test_class_2_and_3_delete_branch(self):
        env = self.env
        n = env.open_pr("A", extra={"docs/x.md": "x\n"})          # 第 2 類（多了不屬於交付的檔）
        ref = env.pr(n)["head_ref"]
        rc, out, err = self.pr_event(n)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual((env.pr(n)["state"], env.remote_branch(ref)), ("closed", None))
        env2 = B.Env3b()
        self.addCleanup(env2.close)
        ev = env2.deliver("A", out=E.a_with_bad([0, 17]))        # 第 3 類（內容有錯）
        self.assertEqual(ev["result"]["verdict"], "fail")
        self.assertTrue(ev["actions"]["delete_branch"])
        self.assertIsNone(env2.remote_branch(env2.pr(ev["pr"])["head_ref"]))


# ---------- 沒有 state.json、B1、其他動作 ----------

class OtherEvents(Base):
    def test_tick_and_human_actions(self):
        self.assertEqual(self.ev("tick", source="schedule")[0], 0)
        rc, out, err = self.ev("redo", "--stage", "A")
        self.assertEqual(rc, 0, out + err)
        st = self.env.state()
        self.assertEqual((st["stage"], st["status"]), ("A", "waiting"))
        rc, out, err = self.ev("continue", "--note", "測試")
        self.assertEqual(rc, 0, out + err)

    def test_values_starting_with_dashes_are_not_taken_as_options(self):
        """R06：--note=--補記 兩層（yml → de_event → de_steward）都要過；舊寫法第二層會回 2。"""
        rc, out, err = self.ev("continue", "--note=--補記")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("expected one argument", err)
        rc, out, err = self.ev("redo", "--stage=A", "--note=--補記")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.env.state()["stage"], "A")

    def test_bad_human_action_is_exit_2_without_traceback(self):
        rc, _, err = self.ev("redo")                             # redo 要 stage
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", err)

    def test_switch_batch_end_to_end(self):
        """例句管線的換批（D0208 R01）：de_event 帶 main 的 HEAD 當來源提交、--work 在 --tmp 底下；de_finish 推上 main。"""
        env = self.env
        rc, _, err = self.ev("switch-batch")                     # 沒填 batch
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", err)
        rc, _, err = self.ev("switch-batch", "--batch=trial1")   # 不是 done
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", err)
        for rel in ("final/de_final.json", "final/de_final_report.md", "de_word_index.json"):
            os.makedirs(os.path.dirname(os.path.join(env.repo, rel)) or env.repo, exist_ok=True)
            shutil.copy(os.path.join(ROOT, rel), os.path.join(env.repo, rel))
        for rel in S.EXAMPLE_PROMPTS:
            os.makedirs(os.path.dirname(os.path.join(env.repo, rel)), exist_ok=True)
            with open(os.path.join(env.repo, rel), "w", encoding="utf-8") as f:
                f.write("# 佔位\n")
        st = env.state()
        st.update(stage="done", status="done")
        S.jsave(os.path.join(env.repo, "state.json"), st)
        env.g(env.repo, "add", "-A")
        env.g(env.repo, "commit", "-q", "-m", "成品與 prompt")
        env.g(env.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        rc, _, err = self.ev("switch-batch", "--batch=trial1")   # T/done：第一批只從 W/done 換（D0218 S02）
        self.assertEqual(rc, 2)
        st.update(round="W0056", last_round="W0056")
        S.jsave(os.path.join(env.repo, "state.json"), st)
        env.g(env.repo, "commit", "-q", "-am", "單字管線做完")
        env.g(env.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        head = env.g(env.repo, "rev-parse", "HEAD").strip()
        n = env.open_plain_pr({"word/W0056C.json": "{}\n"}, branch="claude/W0056-C")   # 還開著的交付 PR：先結清
        plain = env.open_plain_pr({"docs/y.md": "y\n"}, branch="dev/y")                # 普通的維護 PR 不擋
        rc, out, err = self.ev("switch-batch", "--batch=trial1")
        self.assertEqual(rc, 2)
        self.assertIn(f"#{n}", out + err)
        self.assertNotIn(f"#{plain}", out + err)
        self.assertEqual(env.state()["round"], "W0056")
        self.fake.edit(lambda gh: gh["prs"][str(n)].update(state="closed"))
        self.fake.fail("pulls", times=10)                                # 查不到：也不換
        rc, out, err = self.ev("switch-batch", "--batch=trial1")
        self.assertEqual(rc, 2)
        self.fake.set(fail=[])
        rc, out, err = self.ev("switch-batch", "--batch=trial1")
        self.assertEqual(rc, 0, out + err)
        env.fresh()
        st = env.state()
        self.assertEqual((st["round"], st["stage"], st["status"]), ("E9001", "A", "stopped"))
        self.assertEqual(st["batch"]["source_commit"], head)
        for r in ("E9001", "E9002", "E9003"):
            self.assertTrue(os.path.isfile(os.path.join(env.repo, "word", f"{r}.json")), r)

    def test_no_state_json_pr_and_schedule_end_quietly_manual_does_not(self):
        env = self.env
        env.g(env.repo, "rm", "-q", "state.json")
        env.g(env.repo, "commit", "-q", "-m", "拿掉 state.json")
        env.g(env.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        n = env.open_plain_pr({"docs/x.md": "x\n"})
        tmp = env.new("evt")
        rc, out, _ = self.ev("tick", source="schedule", tmp=tmp)
        self.assertEqual(rc, 0)
        self.assertIn("沒有 state.json", out)
        self.assertFalse(os.path.exists(tmp))
        rc, out, _ = self.pr_event(n)
        self.assertEqual((rc, "沒有 state.json" in out), (0, True))
        self.assertEqual(self.ev("continue")[0], 2)              # 手動不受限：自己回 2
        self.assertEqual(self.ev("tick")[0], 2)

    def test_tmp_must_be_new(self):
        tmp = self.env.new("evt")
        os.makedirs(tmp)
        rc, _, err = self.ev("tick", tmp=tmp)
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", err)

    def test_b1_without_plan_or_progress(self):
        rc, _, err = self.ev("b1-start")                         # 這個 repo 沒有 b1/：start 做不到
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", err)
        shutil.copytree(os.path.join(ROOT, "b1"), os.path.join(self.env.repo, "b1"))
        self.env.g(self.env.repo, "add", "-A")
        self.env.g(self.env.repo, "commit", "-q", "-m", "b1")
        self.env.g(self.env.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        rc, out, err = self.ev("b1-advance")                     # 還沒開始：沒事
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(out.count("did=False"), 1)              # R02：第一次就沒事，不再多叫一次 advance（也不多 fetch 一次）
        self.assertEqual(out.count("b1 advance"), 1)


@unittest.skipUnless(ANSWERS and os.path.isfile(ANSWERS), "沒有答案檔（DE_ANSWERS）：B1 的實跑跳過")
class B1Events(unittest.TestCase):
    def test_b1_start_then_loop_ends_after_one_noop_advance(self):
        import b1_env as B1
        env = B1.B1Env()
        self.addCleanup(env.close)
        shutil.copytree(os.path.join(ROOT, "b1"), os.path.join(env.repo, "b1"))
        env.g(env.repo, "add", "-A")
        env.g(env.repo, "commit", "-q", "-m", "b1")
        env.g(env.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        env.fresh()
        env.tick()
        env.sync_clock()
        rc, out, err = env.run("de_event.py", "--action", "b1-start", "--repo", env.repo, "--now", env.now,
                               "--tmp", env.new("evt"))
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(env.progress()["phase"], "step1")
        self.assertEqual(out.count("b1 advance"), 1)            # 迴圈：第一次 advance 沒事就停
        for extra, want in (("--finalists", 2), ("--resume", 0), (None, 0)):      # 第一步還沒收完：不能給名單
            args = ("--finalists", "V3") if extra == "--finalists" else ((extra,) if extra else ())
            rc, out, err = env.run("de_event.py", "--action", "b1-advance", "--repo", env.repo, "--now", env.now,
                                   "--tmp", env.new("evt"), *args)
            self.assertEqual(rc, want, (extra, out, err))
            self.assertNotIn("Traceback", err)


# ---------- advance 迴圈（用假的 b1 數次數）----------

class FakeEvent(DE.Event):
    def __init__(self, tmp, dids, fail_at=None):
        super().__init__(DE.parse(["--action", "tick", "--tmp", tmp]))
        self.dids, self.calls, self.resets, self.fail_at = list(dids), 0, 0, fail_at

    def reset_to_main(self):
        self.resets += 1

    def b1(self, cmd, finalists=None, resume=False):
        self.calls += 1
        if self.fail_at == self.calls:
            raise DE.Stop("advance 失敗")
        return self.dids.pop(0)


class AdvanceLoop(unittest.TestCase):
    def loop(self, dids, used=0, fail_at=None):
        ev = FakeEvent("/nonexistent/tmp", dids, fail_at)
        ev.advance_loop(used)
        return ev

    def test_stops_when_nothing_to_do(self):
        ev = self.loop([False, True, True])
        self.assertEqual((ev.calls, ev.resets), (1, 1))

    def test_at_most_three_advances_in_total(self):
        self.assertEqual(self.loop([True] * 5).calls, 3)
        self.assertEqual(self.loop([True] * 5, used=1).calls, 2)        # b1-advance 那一次算第 1 次
        self.assertEqual(self.loop([True] * 5, used=3).calls, 0)

    def test_each_advance_starts_from_a_fresh_main(self):
        ev = self.loop([True, True, True])
        self.assertEqual(ev.resets, 3)

    def test_failure_stops_the_loop(self):
        ev = FakeEvent("/nonexistent/tmp", [True, True, True], fail_at=2)
        with self.assertRaises(DE.Stop):
            ev.advance_loop(0)
        self.assertEqual(ev.calls, 2)


# ---------- S04：重設成遠端 main ----------

class ResetToMain(Base):
    def event(self):
        return DE.Event(DE.parse(["--action", "tick", "--tmp", self.env.new("x"), "--repo", self.env.repo]))

    def test_unpushed_commit_and_junk_are_dropped(self):
        env = self.env
        main = env.remote_head()
        with open(os.path.join(env.repo, "word", "T9001A.json"), "w", encoding="utf-8") as f:
            f.write("沒推成功的\n")
        env.g(env.repo, "add", "-A")
        env.g(env.repo, "commit", "-q", "-m", "沒推成功的提交")
        with open(os.path.join(env.repo, "junk.txt"), "w", encoding="utf-8") as f:
            f.write("x\n")
        self.event().reset_to_main()
        self.assertEqual(env.g(env.repo, "rev-parse", "HEAD"), main)
        self.assertEqual(env.dirty(), "")
        self.assertFalse(os.path.exists(os.path.join(env.repo, "junk.txt")))

    def test_journal_left_over_stops(self):
        env = self.env
        os.makedirs(os.path.join(env.repo, ".steward_tx"))
        with open(os.path.join(env.repo, ".steward_tx", "journal.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        with self.assertRaises(DE.Stop):
            self.event().reset_to_main()

    def test_empty_shell_is_cleared(self):
        os.makedirs(os.path.join(self.env.repo, ".steward_tx"))
        self.event().reset_to_main()
        self.assertFalse(os.path.exists(os.path.join(self.env.repo, ".steward_tx")))

    def test_git_failure_stops(self):
        env = self.env
        env.g(env.repo, "remote", "set-url", "origin", os.path.join(env.root, "不存在.git"))
        with self.assertRaises(DE.Stop):
            self.event().reset_to_main()

    # --- R01：遠端有同名標籤時，重設不能被標籤騙走 ---
    def tag_main(self, files):
        """在遠端建 refs/tags/main，指向比 refs/heads/main 多一筆提交的版本。回傳標籤的 sha。"""
        env = self.env
        env.g(env.ai, "fetch", "-q", "origin")
        env.g(env.ai, "checkout", "-q", "-B", "tagwork", "origin/main")
        for name, text in files.items():
            with open(os.path.join(env.ai, name), "w", encoding="utf-8") as f:
                f.write(text)
        env.g(env.ai, "add", "-A")
        env.g(env.ai, "commit", "-q", "-m", "只在標籤上的提交")
        env.g(env.ai, "push", "-q", "origin", "HEAD:refs/tags/main")
        return env.g(env.ai, "rev-parse", "HEAD")

    def test_same_name_tag_does_not_replace_the_branch(self):
        env = self.env
        branch = env.remote_head()
        tag = self.tag_main({"local_fixture.md": "只在標籤上\n"})
        self.assertNotEqual(tag, branch)
        env.g(env.repo, "fetch", "-q", "origin", "main")        # 對照：短名稱會抓到標籤（沒騙到的話，這個測試什麼都沒測）
        self.assertEqual(env.g(env.repo, "rev-parse", "FETCH_HEAD"), tag)
        self.event().reset_to_main()
        self.assertEqual(env.g(env.repo, "rev-parse", "HEAD"), branch)
        self.assertFalse(os.path.exists(os.path.join(env.repo, "local_fixture.md")))
        self.assertNotEqual(env.g(env.repo, "rev-parse", "HEAD"), tag)
        env.g(env.repo, "merge-base", "--is-ancestor", "HEAD", branch)       # 重設後的 HEAD 還是分支上的提交
        self.assertEqual(env.g(env.remote, "rev-parse", "refs/heads/main"), branch)    # 遠端分支沒被動

    def test_watchdog_reads_the_branch_state_not_the_same_name_tag(self):
        env = self.env
        before = env.state()
        env.g(env.ai, "fetch", "-q", "origin")
        env.g(env.ai, "checkout", "-q", "-B", "tagwork", "origin/main")
        path = os.path.join(env.ai, "state.json")
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
        st["attempt"] = st["attempt"] + 7                          # 標籤上的 state 和分支上的不一樣
        with open(path, "w", encoding="utf-8") as f:
            json.dump(st, f)
        env.g(env.ai, "commit", "-q", "-am", "標籤上的 state")
        env.g(env.ai, "push", "-q", "origin", "HEAD:refs/tags/main")
        got = W.Ops(env.gh(), repo=env.repo, log=lambda m: None).read_state()
        self.assertEqual(got["attempt"], before["attempt"])
        self.assertEqual(got, before)

    def test_no_script_fetches_main_by_its_short_name(self):
        """scripts/ 裡抓遠端、讀 main 的地方都要用完整名稱（refs/heads/main）。"""
        bad = []
        for name in sorted(os.listdir(os.path.join(ROOT, "scripts"))):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(ROOT, "scripts", name), encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    if line.lstrip().startswith("#"):
                        continue
                    if re.search(r'"fetch"[^)\n]*"origin"[^)\n]*(?:"main"|G\.MAIN\b(?!_REF))', line) or "origin main" in line and "git" in line:
                        bad.append(f"{name}:{i}")
        self.assertEqual(bad, [])

    # --- R07：de_finish 第二次推送（記錄 Issue 編號）失敗，事件回 1，下一輪從乾淨的 main 開始 ---
    def test_second_push_failure_event_exits_1_and_next_advance_starts_from_clean_main(self):
        env = self.env
        shutil.copytree(os.path.join(ROOT, "b1"), os.path.join(env.repo, "b1"))
        env.g(env.repo, "add", "-A")
        env.g(env.repo, "commit", "-q", "-m", "b1")
        env.g(env.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        for bad in ([17], [0, 17]):                               # 前兩次交付有內容錯，第三次才會短暫停、開通知
            rc, out, err = self.pr_event(env.open_pr("A", out=E.a_with_bad(bad)))
            self.assertEqual(rc, 0, out + err)
        n = env.open_pr("A", out=E.a_with_bad([0, 17]))
        sha = env.pr(n)["head_sha"]
        env.wrap_git(**{"2": "fail", "3": "fail", "4": "fail", "5": "fail"})     # 第 1 次（狀態）推上去、第 2 次以後（記錄 Issue）都失敗
        rc, out, err = self.ev("process-pr", "--pr", n, "--sha", sha, source="pr")
        self.assertEqual(rc, 1, out + err)                        # 已推送、有動作沒做完：事件最後算失敗
        self.assertEqual(E.jread(env.git_state)["push"], 5)       # 第二次推送真的試到底
        self.assertIn("de_finish 回 1", out)
        self.assertIn("b1 advance：did=False", out)               # 迴圈照樣續跑了一次 advance
        self.assertNotIn("Traceback", err)
        self.assertNotIn("記錄 Issue", env.remote_log()[0])       # 沒推上去的提交不在遠端
        self.assertIsNone(env.state()["open_issue"])
        env.unwrap_git()
        self.assertEqual(env.g(env.repo, "rev-parse", "HEAD"), env.remote_head())     # 重設把本機沒推成功的提交丟掉
        self.assertEqual(env.dirty(), "")


# ---------- R04：de_finish 的結束碼 ----------

class FinishExitCodes(unittest.TestCase):
    def event(self, rc):
        ev = DE.Event(DE.parse(["--action", "tick", "--tmp", "/nonexistent/tmp"]))
        ev.run = lambda script, *a: rc
        return ev

    def test_only_0_and_1_continue(self):
        self.assertEqual(self.event(0).finish("a.json"), 0)
        ev = self.event(1)
        self.assertEqual(ev.finish("a.json"), 1)
        self.assertEqual(ev.failed, 1)

    def test_other_codes_stop_at_once_and_say_the_actual_value(self):
        for rc in (2, -15, -9, 3, 137):
            with self.subTest(rc=rc):
                with self.assertRaises(DE.Stop) as cm:
                    self.event(rc).finish("a.json")
                self.assertEqual(cm.exception.code, 2)
                if rc != 2:
                    self.assertIn(str(rc), str(cm.exception))
                    self.assertIn("main", str(cm.exception))      # 提示去查遠端 main

    def test_whole_event_exits_2_and_does_not_run_the_advance_loop(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []

            def run(self, script, *a):
                calls.append(script)
                return -15 if script == "de_finish.py" else 0
            with mock.patch.object(DE.Event, "run", run), \
                    mock.patch.object(DE.Event, "reset_to_main", lambda self: calls.append("reset")):
                rc = DE.main(["--action", "tick", "--tmp", os.path.join(d, "t"), "--repo", d])
        self.assertEqual(rc, 2)
        self.assertEqual(calls, ["de_clock.py", "de_finish.py"])   # 沒有 reset、沒有第二次 advance


# ---------- R03：刪分支時遠端查不到 ----------

class UnknownRemoteState(unittest.TestCase):
    def delete(self, ls_remote):
        def fake_git(repo, *args):
            if args[0] == "push":
                return 1, "", "denied"
            return ls_remote
        with mock.patch.object(F, "git", fake_git):
            f = F.Finish("/x", "2026-12-01T10:00:00+08:00", {}, None, log=lambda m: None)
            with self.assertRaises(F.StepFailed) as cm:
                f._lease_delete("claude/T1-A", "a" * 40, sleep=lambda s: None)
        return str(cm.exception)

    def test_ls_remote_always_failing_says_cannot_confirm(self):
        msg = self.delete((1, "", "network down"))
        self.assertIn("無法確認遠端分支", msg)
        self.assertNotIn("還在原版", msg)

    def test_still_at_original_says_so(self):
        msg = self.delete((0, "a" * 40 + "\trefs/heads/claude/T1-A", ""))
        self.assertIn("還在原版", msg)
        self.assertNotIn("無法確認", msg)


# ---------- 目標分支：pr-gate、看門狗 ----------

class BaseBranch(Base):
    def gate(self, pr, *extra):
        out = self.env.new("gate.json")
        rc, _, _ = self.env.run("de_gh.py", "pr-gate", "--pr", pr, "--out", out, *extra)
        return rc, self.env.jread(out)

    def test_gate_does_not_go_for_other_base_and_leaves_no_quota(self):
        self.fake.add_pr(12, H1, "claude/T9001-A", base="dev")
        self.fake.add_pr(13, H1, "claude/T9001-B")
        for extra in ((), ("--sha", H1), ("--sha", H1, "--auto")):
            rc, out = self.gate(12, *extra)
            self.assertEqual((rc, out["go"], out["base_ref"]), (0, False, "dev"), extra)
        self.assertEqual(self.fake.calls(r"POST repos/o/r/issues/12/comments"), [])      # 先擋目標分支，再處理名額
        self.assertTrue(self.gate(13, "--sha", H1, "--auto")[1]["go"])

    def test_open_prs_lists_only_main(self):
        self.fake.add_pr(12, H1, "a", base="dev")
        self.fake.add_pr(13, H2, "b")
        self.assertEqual([p["number"] for p in self.env.gh().open_prs()], [13])

    def watch(self, cap):
        clock = T3.WdClock(self.fake)
        ops = W.Ops(self.env.gh(), read_state=self.env.state, log=lambda m: None)
        st = self.env.state()
        target = {"round": st["round"], "stage": st["stage"], "attempt": st["attempt"]}
        return W.loop(ops, target, clock=clock, sleep=clock.sleep, total_cap=cap, log=lambda m: None)

    def test_watchdog_ignores_delivery_pr_into_other_base(self):
        env = self.env
        n = env.open_pr("A", branch="x/other")
        self.fake.edit(lambda st: st["prs"][str(n)].update(base_ref="dev"))
        self.watch(40 * 60)
        self.assertEqual(env.dispatches(G.STEWARD_WORKFLOW), [])                         # 不提出
        self.assertEqual(self.fake.issues(None, G.STUCK_PREFIX), [])                     # 不誤報卡住
        self.assertGreaterEqual(len(self.fake.issues(None, "[wake-claude-A] T9001 attempt 1 (重派")), 1)   # 照常補喚醒

    def test_watchdog_still_proposes_for_main(self):
        env = self.env
        n = env.open_pr("A", branch="x/other")
        self.watch(40 * 60)
        self.assertEqual(len(env.dispatches(G.STEWARD_WORKFLOW)), 1)
        self.assertEqual(self.fake.issues(None, "[wake-claude-A] T9001 attempt 1 (重派"), [])
        self.assertTrue(n)


# ---------- S03：帶預期版本刪分支 ----------

class LeaseDelete(Base):
    def plain_pr(self):
        env = self.env
        n = env.open_plain_pr({"docs/x.md": "x\n"})
        return n, env.pr(n)["head_sha"], env.pr(n)["head_ref"]

    def steps(self, ev):
        return {s["step"]: s for s in ev["report"]["steps"]}

    def test_deletes_when_branch_is_still_at_expected_version(self):
        env = self.env
        n, sha, ref = self.plain_pr()
        ev = env.finish_with(pr=n, close_pr=True, delete_branch=True, pr_sha=sha)
        self.assertEqual(ev["rc"]["finish"], 0)
        self.assertIsNone(env.remote_branch(ref))

    def test_keeps_branch_that_moved_after_the_check(self):
        env = self.env
        n, sha, ref = self.plain_pr()
        newer = env._commit_pr(ref, {"docs/z.md": "z\n"}, new=False)            # 查過 PR 之後，AI 又推了
        ev = env.finish_with(pr=n, close_pr=True, delete_branch=True, pr_sha=sha)
        self.assertEqual(ev["rc"]["finish"], 0)                                  # 換版不算失敗
        self.assertEqual(env.remote_branch(ref), newer)
        self.assertIn("已換版", self.steps(ev)["pr_delete_branch"]["detail"])

    def test_already_gone_is_success(self):
        env = self.env
        n, sha, ref = self.plain_pr()
        env.g(env.remote, "update-ref", "-d", f"refs/heads/{ref}")
        ev = env.finish_with(pr=n, close_pr=True, delete_branch=True, pr_sha=sha)
        self.assertEqual(ev["rc"]["finish"], 0)
        self.assertIn("already", self.steps(ev)["pr_delete_branch"]["detail"])

    def test_still_at_original_but_cannot_delete_is_a_failure(self):
        env = self.env
        n, sha, ref = self.plain_pr()
        env.wrap_git(del_plan={1: "fail", 2: "fail", 3: "fail", 4: "fail"})
        ev = env.finish_with(pr=n, close_pr=True, delete_branch=True, pr_sha=sha)
        self.assertEqual(ev["rc"]["finish"], 1)
        self.assertFalse(self.steps(ev)["pr_delete_branch"]["ok"])
        self.assertEqual(env.remote_branch(ref), sha)

    def test_retries_then_succeeds(self):
        env = self.env
        n, sha, ref = self.plain_pr()
        env.wrap_git(del_plan={1: "fail", 2: "fail"})
        ev = env.finish_with(pr=n, close_pr=True, delete_branch=True, pr_sha=sha)
        self.assertEqual(ev["rc"]["finish"], 0)
        self.assertIsNone(env.remote_branch(ref))

    def test_main_and_odd_names_are_never_deleted(self):
        env = self.env
        n, sha, ref = self.plain_pr()
        for bad in ("main", "-x", "a..b", ""):
            self.fake.edit(lambda st, bad=bad: st["prs"][str(n)].update(head_ref=bad))
            ev = env.finish_with(pr=n, close_pr=True, delete_branch=True, pr_sha=sha)
            self.assertEqual(ev["rc"]["finish"], 1, bad)
        self.assertIsNotNone(env.remote_branch("main"))
        self.assertEqual(env.remote_branch(ref), sha)


# ---------- yml 與腳本對得上 ----------

@unittest.skipIf(yaml is None, "沒有 PyYAML：yml 對照的測試跳過")
class Workflows(unittest.TestCase):
    @staticmethod
    def load(name):
        with open(os.path.join(WF, name), encoding="utf-8") as f:
            text = f.read()
        doc = yaml.safe_load(text)
        doc["on"] = doc.pop(True, doc.get("on"))                  # PyYAML 把鍵 on 讀成 True
        return doc, text

    def setUp(self):
        self.st, self.st_text = self.load("de_steward.yml")
        self.wd, self.wd_text = self.load("de_watchdog.yml")

    def test_file_names_match_the_scripts(self):
        self.assertTrue(os.path.isfile(os.path.join(WF, G.STEWARD_WORKFLOW)))
        self.assertTrue(os.path.isfile(os.path.join(WF, G.WATCHDOG_WORKFLOW)))

    def test_steward_form_matches_what_the_scripts_send_and_de_event_accepts(self):
        inputs = self.st["on"]["workflow_dispatch"]["inputs"]
        self.assertEqual(set(inputs), {"action", "stage", "last_round", "note", "pr", "hop", "sha", "finalists", "resume",
                                       "batch"})                   # batch：例句管線的 switch-batch（D0208 R01）
        self.assertLessEqual(len(inputs), 25)
        self.assertTrue(inputs["action"]["required"])
        self.assertEqual([k for k, v in inputs.items() if v.get("required")], ["action"])
        self.assertEqual(inputs["action"]["options"], list(DE.ACTIONS))
        self.assertEqual(inputs["resume"]["type"], "boolean")
        sent = {"action", "pr", "hop", "sha"}                      # de_finish 的重新驗證、看門狗的提出（process-pr-auto）
        self.assertTrue(sent <= set(inputs))
        self.assertNotIn("skip", inputs["action"]["options"])      # 不放 skip

    def test_watchdog_form_matches_de_finish(self):
        inputs = self.wd["on"]["workflow_dispatch"]["inputs"]
        self.assertEqual(set(inputs), {"stage", "round", "attempt"})
        self.assertTrue(all(v["required"] for v in inputs.values()))

    def test_flags_used_in_yml_exist_in_de_event(self):
        known = set(DE.build_parser()._option_string_actions)
        lines = [ln for ln in self.st_text.splitlines() if "args=" in ln or "args+=" in ln]
        used = set(re.findall(r"--[a-z][a-z-]+", " ".join(lines)))
        self.assertTrue({"--action", "--source", "--pr", "--sha", "--hop", "--stage", "--last-round", "--note",
                         "--finalists", "--resume", "--batch", "--tmp"} <= used | {"--tmp"})
        self.assertTrue(used <= known, used - known)
        self.assertIn("--tmp", self.st_text)
        wd_known = {"--stage", "--round", "--attempt", "--report", "--repo", "--gh-repo"}
        used = set(re.findall(r"--[a-z]+", " ".join(ln for ln in self.wd_text.splitlines() if "de_watchdog.py" in ln)))
        self.assertTrue(used <= wd_known, used)

    def test_steward_job_settings(self):
        job = self.st["jobs"]["steward"]
        self.assertEqual(job["concurrency"], {"group": "de-steward", "cancel-in-progress": False, "queue": "max"})
        self.assertEqual(job["timeout-minutes"], 30)
        run = next(s for s in job["steps"] if s.get("name") == "Run event")
        self.assertEqual(run["timeout-minutes"], 25)
        self.assertLess(run["timeout-minutes"], job["timeout-minutes"])
        self.assertEqual(self.st["permissions"], {"contents": "write", "pull-requests": "write", "issues": "write",
                                                  "actions": "write"})
        self.assertEqual(self.st["env"]["GH_TOKEN"], "${{ github.token }}")
        self.assertIn("!github.event.pull_request.draft", job["if"])
        self.assertIn("github.event_name != 'workflow_dispatch' || github.ref == 'refs/heads/main'", job["if"])   # R05
        self.assertTrue(any(s.get("if") == "failure()" for s in job["steps"]))
        self.assertNotIn("concurrency", self.st)                     # 在 job 層級，不在整個 workflow

    def test_steward_triggers(self):
        on = self.st["on"]
        self.assertEqual(on["pull_request_target"]["types"], ["opened", "reopened", "synchronize", "ready_for_review"])
        self.assertEqual(on["pull_request_target"]["branches"], ["main"])
        self.assertNotIn("pull_request", on)
        cron = on["schedule"][0]["cron"].split()
        self.assertEqual(len(cron), 5)
        self.assertNotIn(cron[0], ("0", "30", "*"))                  # 不在整點、半點
        self.assertEqual(cron[1:], ["*", "*", "*", "*"])             # 每小時

    def test_watchdog_settings(self):
        job = self.wd["jobs"]["watch"]
        self.assertGreater(job["timeout-minutes"], W.life_cap("A") / 60)    # 大於存活上限（270 分鐘）
        self.assertLessEqual(job["timeout-minutes"], 360)
        c = self.wd["concurrency"]
        for k in ("inputs.stage", "inputs.round", "inputs.attempt"):
            self.assertIn(k, c["group"])
        self.assertIn("${{ github.ref }}", c["group"])               # N02：別的分支觸發的同一組參數，不能取消 main 的看門狗
        self.assertTrue(c["cancel-in-progress"])
        run = [ln.strip() for ln in self.wd_text.splitlines() if "scripts/de_watchdog.py" in ln]
        self.assertEqual(len(run), 1)
        self.assertTrue(run[0].startswith("python3 -I -u scripts/de_watchdog.py "))   # -u：執行中就看得到進度（-I 不看 PYTHONUNBUFFERED）
        self.assertEqual(self.wd["permissions"], {"contents": "read", "pull-requests": "read", "issues": "write",
                                                  "actions": "write"})
        self.assertTrue(any(s.get("if") == "failure()" for s in job["steps"]))
        self.assertEqual(job["if"], "github.ref == 'refs/heads/main'")     # R05：手動選了別的分支就跳過

    def test_checkouts_are_main_with_full_history_and_actions_are_major_tags(self):
        for doc in (self.st, self.wd):
            for job in doc["jobs"].values():
                co = next(s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout"))
                # R01：完整名稱。短名稱 main 遇到同名標籤時，檢出的是標籤
                self.assertEqual((co["with"]["ref"], co["with"]["fetch-depth"]), ("refs/heads/main", 0))
                for s in job["steps"]:
                    if "uses" in s:
                        self.assertRegex(s["uses"], r"^actions/[a-z-]+@v\d+$")
                        self.assertTrue(s["uses"].endswith("@v7"), s["uses"])      # R08：兩個官方 action 的最新主版本

    def test_string_values_are_passed_as_flag_equals_value(self):
        """R06：值以 -- 開頭也不會被 argparse 當成選項。"""
        for flag, var in (("--stage", "IN_STAGE"), ("--last-round", "IN_LAST_ROUND"), ("--note", "IN_NOTE"),
                          ("--pr", "IN_PR"), ("--hop", "IN_HOP"), ("--sha", "IN_SHA"), ("--finalists", "IN_FINALISTS"),
                          ("--action", "IN_ACTION")):
            self.assertIn(f'"{flag}=${var}"', self.st_text)
            self.assertNotRegex(self.st_text, rf'{flag} "\$')
        self.assertIn('"--tmp=$TMP"', self.st_text)

    def test_no_pythonutf8_env_because_python_dash_I_ignores_it(self):
        for text in (self.st_text, self.wd_text):
            self.assertNotIn("PYTHONUTF8", text)                        # R09

    def test_no_secrets_no_answers_no_untrusted_text_in_shell(self):
        for text in (self.st_text, self.wd_text):
            self.assertNotIn("secrets.", text)
            self.assertNotIn("--answers", text)
            for m in re.finditer(r"run: \|\n((?:[ ]{10,}.*\n?)+)", text):             # run 的內文不直接放 ${{ }}
                self.assertNotIn("${{", m.group(1))
        self.assertIn("github.token", self.st_text)

    def test_watchdog_input_names_are_only_passed_through_env(self):
        self.assertIn("IN_STAGE: ${{ inputs.stage }}", self.wd_text)


if __name__ == "__main__":
    unittest.main()
