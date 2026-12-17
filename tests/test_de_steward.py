#!/usr/bin/env python3
"""A4 第 ③a 段的測試：de_steward.py、de_round.py，以及 de_validate.py report 的 --identity-only。規格：D0041 第 5 點。

執行（在 repo 根目錄）：python3 -I -m unittest discover -s tests -v
- 架子在 tests/seg3a_env.py：暫存資料夾當 repo、PR 檢出資料夾、暫存產物；模擬「交付 → 驗證 → 套用」。
- 5-2 的情況都真的用命令列跑第 ①、② 段的程式；只有工具本身出錯（結束碼 2、沒有報告、回 upstream…）與 5-3 的隨機事件
  用假的檢查結果（Fake），因為這些情況沒辦法用真的檔案穩定做出來，或真的跑太慢。
- 壞的交付都用程式從 T9001 的正確檔改出來（seg3a_env 的 a_with_bad、c_lockbreak…），不另存壞檔。
- F 後寫檔的預期輸出在 tests/fixtures/seg3a/expected/，逐位元比對；重產用 tests/regen_segment3a.py（跑完逐筆看 diff）。
"""
import copy
import json
import os
import random
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seg3a_env as E   # noqa: E402

S, R, D = E.S, E.R, E.D
STEWARD = os.path.join(E.SCRIPTS, "de_steward.py")
VERDICTS = ("ignored", "drop", "noncount", "fail", "halt", "pass")


# ---------- 假的檢查結果（5-3；以及工具本身出錯的情況） ----------

_REC = {}


def kind_of(script, argv):
    if script == "de_check_word.py":
        return "check_" + argv[argv.index("--stage") + 1]
    if script == "de_pcheck.py":
        return "pcheck"
    if argv[0] == "report":
        return "identity" if "--identity-only" in argv else "report_" + argv[argv.index("--stage") + 1]
    return argv[0]                                               # norm、p、b、c


def recorded():
    """真的跑一整輪 T9001，把每種命令的 JSON 報告與輸出檔錄下來，給 Fake 當「通過」時的內容。"""
    if not _REC:
        e, real = E.Env(), S.run_tool

        def tool(script, argv):
            code, err = real(script, argv)
            with open(argv[argv.index("--json") + 1], encoding="utf-8") as f:
                _REC.setdefault(kind_of(script, argv), json.load(f))
            for flag in ("--out-a", "--out-p", "--out-f"):
                if flag in argv:
                    with open(argv[argv.index(flag) + 1], "rb") as f:
                        _REC[flag] = f.read()
            return code, err
        S.run_tool = tool
        try:
            verdicts = e.run_round()
        finally:
            S.run_tool = real
        assert verdicts == ["pass"] * 3, verdicts
        _REC["C_text"] = e.text("word/T9001C.json")
        e.close()
    return _REC


class Fake:
    """換掉 de_steward.run_tool。plan：{命令: 結果}；沒列的命令有 fallback 就真的跑，沒有就回「通過」。
    命令：identity、report_A／B／C、check_A（A 原檔）、final_A（正規化 A）、norm、b、p、pcheck、c、rescue1、rescue2、check_F。"""

    def __init__(self, env, plan=None, fallback=None):
        self.env, self.plan, self.fallback, self.seen = env, plan or {}, fallback, []

    def __call__(self, script, argv):
        key = kind_of(script, argv)
        if key == "check_A" and "check_A" in self.seen:
            key = "final_A"
        if key == "c" and any(a.startswith(("--keep-a=", "--placeholder-f=")) for a in argv):
            key = "rescue2" if "rescue1" in self.seen else "rescue1"
        self.seen.append(key)
        how = self.plan.get(key)
        if how is None:
            if self.fallback:
                return self.fallback(script, argv)
            how = "ok"
        return self.fake(key, how, argv)

    def fake(self, key, how, argv):
        if how == "code2":
            return 2, "[假] 壞掉"
        jp = argv[argv.index("--json") + 1]
        os.makedirs(os.path.dirname(jp), exist_ok=True)
        if how == "nojson":
            return 1, ""
        if how == "garbage":
            with open(jp, "w", encoding="utf-8") as f:
                f.write("{不是 JSON")
            return 0, ""
        rec, st = recorded(), self.env.state()
        base = {"final_A": "check_A", "rescue1": "c", "rescue2": "c"}.get(key, key)
        rep = copy.deepcopy(rec[base])
        code = [0]

        def bad(fc, rule, word="(整體)", path=""):
            code[0] = 1
            rep.update({"ok": False, "fail_class": fc,
                        "errors": [{"rule": rule, "word": word, "path": path, "msg": "假的錯誤"}]})
        if key == "identity" or key.startswith("report_"):
            stage = argv[argv.index("--stage") + 1]
            rep["fields"] = dict(rep.get("fields") or {}, ROUND=st["round"], STAGE=stage, ATTEMPT=str(st["attempt"]))
            if how == "old":
                bad("stale", "R2")
                rep["fields"]["ATTEMPT"] = str(st["attempt"] - 1)
            elif how == "new":
                bad("stale", "R2")
                rep["fields"]["ATTEMPT"] = str(st["attempt"] + 3)
            elif how == "noncompliant":
                bad("noncompliant", "R1")
            elif how in ("content", "content_b"):
                bad("content", "S12a" if how == "content" else "S12b")
        elif key in ("check_A", "final_A", "check_F"):
            errs = {"fail": [("S2b", "Haus")], "fail_b": [("S2b", "und")], "fail2": [("S2b", "Haus"), ("S2b", "und")],
                    "fail_file": [("S1a", "(整體)")]}.get(how)
            if errs:
                code[0] = 1
                rep["gate"] = "FAIL"
                rep["errors"] = [{"rule": r, "word": w, "seq": None, "path": "", "msg": "假的錯誤"} for r, w in errs]
                rep["counts"]["ERROR"] = len(errs)
        elif key == "norm":
            rep["placeholders"] = [a.split("=", 1)[1] for a in argv if a.startswith("--placeholder=")]
            if how == "refused":
                bad("refused", "-")
                rep["reasons"] = ["假的拒絕"]
            elif how in ("cut1", "cut2"):
                rep["pending"] = ["und"] if how == "cut1" else ["Plan", "und"]
        elif key in ("b", "p"):
            if how in ("file", "file_b"):
                bad("file", "B2" if how == "file" else "B3")
            elif how == "upstream":
                bad("upstream", "U1")
        elif key == "pcheck":
            if how == "p_mismatch":
                bad("p_mismatch", "U2")
            elif how == "upstream":
                bad("upstream", "S12a")
        elif how in ("structure", "structure_b"):
            bad("structure", "C7", *(("Haus", "senses[0].zh") if how == "structure" else ("und", "topics")))
        elif how == "stale":
            bad("stale", "C3")
        elif how == "upstream":
            bad("upstream", "U3")
        elif how == "weird":
            bad("???", "C0")
        elif how == "refused":
            bad("rescue_refused", "C17")
        elif how in ("f_only", "f_only_many", "f_only_anon"):
            words = {"f_only": ["gut"], "f_only_many": ["gut", "und"], "f_only_anon": []}[how]
            bad("f_only", "C16")
            rep["errors"] = [{"rule": "C16", "word": w, "path": "given.sup", "msg": "假的錯誤"} for w in words or ["(整體)"]]
            fc = {"gate": "FAIL", "counts": {"ERROR": len(rep["errors"])}, "signature": "x", "error_words": words,
                  "errors": [{"rule": "L", "word": w, "path": "given.sup", "msg": "假的錯誤"} for w in words]}
            rep["f_check"] = fc
            if key != "c":
                rep["f_check_rescued"] = fc
        if how == "lie":                                           # 結束碼說通過，報告說沒過
            rep["ok"], rep["gate"] = False, "FAIL"
        with open(jp, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False)
        with open(argv[argv.index("--out") + 1], "w", encoding="utf-8") as f:
            f.write("（假的報告）\n")
        if code[0] == 0:
            for flag in ("--out-a", "--out-p", "--out-f"):
                if flag in argv:
                    with open(argv[argv.index(flag) + 1], "wb") as f:
                        f.write(rec[flag])
        return code[0], ""


# ---------- 架子 ----------

class Base(unittest.TestCase):
    rounds = ("T9001",)
    last_round = None

    def setUp(self):
        self.e = E.Env(self.rounds, self.last_round)
        self.addCleanup(self.e.close)
        self._real = S.run_tool
        self.addCleanup(lambda: setattr(S, "run_tool", self._real))

    def const(self, name, value):
        old = getattr(S, name)
        setattr(S, name, value)
        self.addCleanup(lambda: setattr(S, name, old))

    def fake(self, plan=None, real_rest=True):
        """下一次驗證用假的結果（plan 沒列的命令照 real_rest 決定真的跑或回通過）。"""
        recorded()
        S.run_tool = Fake(self.e, plan, self._real if real_rest else None)

    def real(self):
        S.run_tool = self._real

    def st(self):
        return self.e.state()

    def check(self, **want):
        st = self.st()
        for k, v in want.items():
            self.assertEqual(st[k], v, f"{k}：{json.dumps({x: st[x] for x in ('round', 'stage', 'status', 'attempt', 'tries', 'pause_level', 'pause_reason', 'noncount_streak', 'timeouts')}, ensure_ascii=False)}")

    def to(self, stage):
        """交正確的檔，走到指定的階段。"""
        for s in "ABC"[:"ABC".index(stage)]:
            self.assertEqual(self.e.deliver(s)["verdict"], "pass")
        self.check(stage=stage, status="waiting")

    def pause_now(self, reason="round_4h"):
        self.e.act = S.pause_for(self.e.repo, self.e.tick(1), reason)
        return self.e.act

    def resume(self):
        self.e.now = self.st()["paused_until"]
        self.e.act = S.on_resume_due(self.e.repo, self.e.now)
        return self.e.act

    def timeout(self):
        self.e.now = S.add_hours(self.st()["deadline_at"], 1)
        self.e.act = S.on_timeout(self.e.repo, self.e.now)
        return self.e.act


# ---------- 整輪（6） ----------

class FullRound(Base):
    rounds = ("T9001", "T9002")

    def test_one_round_files_and_jobs(self):
        e = self.e
        e.set_state(last_round="T9001")
        self.assertEqual(e.run_round(), ["pass"] * 3)
        self.check(stage="done", status="done", round="T9001", last_ok_round="T9001")
        for rel in ("word/T9001A.json", "word/T9001B.json", "word/T9001C.json", "word/T9001P.json", "word/T9001F.json",
                    "word_log/T9001A_raw.json", "word_log/T9001A_check.md", "word_log/T9001P_check.json",
                    "word_log/T9001P_check.md", "word_log/T9001F_check.md", "word_log/de_doubts.jsonl",
                    "metrics/de_rounds.csv", "metrics/de_fields.csv", "metrics/de_files.csv"):
            self.assertTrue(e.exists(rel), rel)
        self.assertEqual(e.text("word/T9001F.json"), E.read(E.fixture("T9001", "T9001F.json")))
        self.assertEqual(e.text("word/T9001P.json"), E.read(E.fixture("T9001", "T9001P.json")))
        self.assertIn("T9001 整輪正確", e.jobs())
        self.assertIn("全部完成", e.jobs())
        self.assertIsNone(e.act["wake"])
        self.assertTrue(e.act["close_pr"] and e.act["delete_branch"])

    def test_two_rounds_to_done(self):
        e = self.e
        self.assertEqual(e.run_round(), ["pass"] * 3)
        self.check(round="T9002", stage="A", status="waiting", attempt=1, tries=1, last_ok_round="T9001")
        self.assertIn("[wake-claude-A] T9002", e.act["wake"]["issue"]["title"])
        self.assertEqual(e.run_round(), ["pass"] * 3)
        self.check(stage="done", status="done", round="T9002", last_ok_round="T9002")
        rows = e.text("metrics/de_rounds.csv").splitlines()
        self.assertEqual([r.split(",")[0] for r in rows], ["round", "T9001", "T9002"])
        self.assertIn("📖(Buch)", e.text("de_used_emoji.txt"))

    def test_last_round_then_extend(self):
        e = self.e
        e.set_state(last_round="T9001")
        e.run_round()
        self.check(status="done", round="T9001")
        act = e.human("continue", last_round="T9002")
        self.check(round="T9002", stage="A", status="waiting", last_round="T9002", attempt=1)
        self.assertIn("T9002", act["wake"]["issue"]["title"])
        self.assertEqual(e.run_round(), ["pass"] * 3)
        self.check(status="done", round="T9002")

    def test_done_needs_bigger_last_round(self):
        e = self.e
        e.set_state(last_round="T9001")
        e.run_round()
        before = e.snapshot()
        for kw in ({}, {"last_round": "T9001"}):
            with self.assertRaises(S.Fatal):
                e.human("continue", **kw)
        self.assertEqual(e.snapshot(), before)

    def test_last_round_must_be_valid(self):
        e = self.e
        before = e.snapshot()
        for bad in ("W9002", "T9000", "T9003", "9002", "T90021"):       # 字母不同、比目前小、輪次檔不存在、格式不對
            with self.assertRaises(S.Fatal, msg=bad):
                e.human("continue", last_round=bad)
        self.assertEqual(e.snapshot(), before)


class MissingNextRound(Base):
    last_round = "T9002"                                                # 只放 T9001 的輪次檔

    def test_B04_stops_at_next_round_then_continue(self):
        e = self.e
        self.assertEqual(e.run_round(), ["pass"] * 3)
        self.check(round="T9002", stage="A", status="stopped", pause_reason="no_round_file", pause_level=2,
                   last_ok_round="T9001", attempt=1, tries=1)
        self.assertIsNone(e.act["wake"])
        self.assertIn("[停止]", e.act["open_issue"]["title"])
        e.human("continue")                                            # 輪次檔還是沒有：維持停止
        self.check(status="stopped", pause_reason="no_round_file")
        self.assertIsNone(e.act["wake"])
        shutil.copy(E.fixture("T9002", "T9002.json"), e.path("word/T9002.json"))
        act = e.human("continue")
        self.check(round="T9002", stage="A", status="waiting")
        self.assertIn("[wake-claude-A] T9002", act["wake"]["issue"]["title"])
        # 上一輪的定稿紀錄只有一份
        self.assertEqual(e.text("metrics/de_rounds.csv").count("\nT9001,"), 1)
        self.assertEqual(e.text("metrics/de_files.csv").count("word/T9001F.json"), 1)
        self.assertEqual(e.jobs().count("T9001 整輪正確"), 1)
        self.assertEqual(e.run_round(), ["pass"] * 3)
        self.check(status="done", round="T9002")


# ---------- 交付四類（14） ----------

class Classes(Base):
    def deliver_only(self, files, **kw):
        self.e.tick(5)
        res = self.e.validate(files, **kw)
        self.e.apply()
        return res

    def good_files(self, stage, rid=None, attempt=None):
        st = self.st()
        rid = rid or st["round"]
        out, rep = self.e.good(stage, rid, attempt)
        o, r = S.paths(rid, stage)
        return {o: out, r: rep}

    def test_fork_is_dropped_without_counting(self):
        before = self.st()
        res = self.e.deliver("A", head_repo="someone/fork")
        self.assertEqual(res["verdict"], "drop")
        self.assertTrue(self.e.act["close_pr"])
        self.assertIsNone(self.e.act["wake"])
        self.assertEqual(self.st(), before)                             # 不計數、不重新喚醒
        self.assertIn("過期交付", self.e.jobs())

    def test_dev_pr_is_ignored(self):
        before = self.e.snapshot()
        res = self.deliver_only({"scripts/x.py": "print(1)\n", "README.md": "x"})
        self.assertEqual(res["verdict"], "ignored")
        self.assertEqual(self.e.act, S.new_actions(res["pr"]))
        self.assertEqual(self.e.snapshot(), before)

    def test_past_stage_and_past_round_are_dropped(self):
        self.to("B")
        before = self.st()
        res = self.deliver_only(self.good_files("A", attempt=1))       # 已經過去的階段
        self.assertEqual(res["verdict"], "drop", res["reasons"])
        self.assertEqual(self.st(), before)
        self.e.set_state(round="T9002")                                 # 假裝已經到下一輪
        before = self.st()
        res = self.deliver_only(self.good_files("C", rid="T9001", attempt=1))
        self.assertEqual(res["verdict"], "drop", res["reasons"])
        self.assertEqual(self.st(), before)

    def test_smaller_attempt_is_dropped(self):
        self.e.deliver("A", out=E.a_with_bad([0]))
        self.check(attempt=2)
        before = self.st()
        res = self.e.deliver("A", attempt=1)                            # 晚到的舊交付（內容其實是對的）
        self.assertEqual(res["verdict"], "drop", res["reasons"])
        self.assertEqual([c["name"] for c in res["commands"]], ["a_identity"])   # 沒有先跑 A 檢查白算一次
        self.assertEqual(self.st(), before)
        self.assertIsNone(self.e.act["wake"])

    def test_stopped_and_done_drop_everything(self):
        self.e.set_state(status="stopped", pause_level=2, pause_reason="tool_error")
        before = self.st()
        self.assertEqual(self.e.deliver("A")["verdict"], "drop")
        self.assertEqual(self.st(), before)
        self.e.set_state(status="done", stage="done")
        before = self.st()
        self.assertEqual(self.deliver_only(self.good_files("A", rid="T9001", attempt=1))["verdict"], "drop")
        self.assertEqual(self.st(), before)

    def test_bad_agent_is_noncount_and_rewakes(self):
        res = self.e.deliver("A", rep=E.report("T9001", "A", 1, agent="gemini"))
        self.assertEqual(res["verdict"], "noncount", res["reasons"])
        self.check(noncount_streak=1, attempt=1, tries=1, status="waiting")
        self.assertTrue(self.e.act["close_pr"])
        self.assertIn("[wake-claude-A]", self.e.act["wake"]["issue"]["title"])
        self.assertFalse(self.e.exists("attempts/T9001A-try1"))

    def test_wrong_round_stage_or_bigger_attempt_is_noncount(self):
        for n, rep in enumerate((E.report("T9002", "A", 1), E.report("T9001", "C", 1), E.report("T9001", "A", 2),
                                 E.report("T9001", "A", "x"), E.report("T9001", "A", 1).replace("ATTEMPT: 1\n", "")), 1):
            self.e.set_state(noncount_streak=0, status="waiting", pause_level=0)
            res = self.e.deliver("A", rep=rep)
            self.assertEqual(res["verdict"], "noncount", (n, res["reasons"]))
            self.check(noncount_streak=1, attempt=1)

    def test_outside_paths_and_mixed_files_are_noncount(self):
        files = self.good_files("A")
        res = self.deliver_only(dict(files, **{"scripts/de_steward.py": "x"}))
        self.assertEqual(res["verdict"], "noncount", res["reasons"])
        self.check(noncount_streak=1)
        res = self.deliver_only(dict(files, **{"word/T9001.json": "{}"}))          # 想改輪次檔
        self.assertEqual(res["verdict"], "noncount", res["reasons"])
        res = self.deliver_only(self.good_files("B", attempt=1))                   # 還沒到的階段
        self.assertEqual(res["verdict"], "noncount", res["reasons"])
        self.to("B")
        res = self.deliver_only(dict(self.good_files("B"), **self.good_files("A", attempt=1)))   # 夾了過去階段的檔
        self.assertEqual(res["verdict"], "noncount", res["reasons"])

    def test_symlink_is_noncount(self):
        e = self.e
        files = self.good_files("A")
        e.put(files)
        target = os.path.join(e.root, "secret.json")
        with open(target, "w", encoding="utf-8") as f:
            f.write(files["word/T9001A.json"])
        os.remove(os.path.join(e.pr, "word/T9001A.json"))
        os.symlink(target, os.path.join(e.pr, "word/T9001A.json"))
        res = S._validate_pr(e.repo, {"number": 9, "head_repo": "o/r", "base_repo": "o/r", "head_sha": "a" * 40,
                                     "files": list(files)}, e.pr, e.work, e.tick())
        self.assertEqual(res["verdict"], "noncount", res["reasons"])
        self.assertEqual(res["commands"], [])

    def test_mentions_are_defused_in_comments_and_issues(self):
        bad = E.report("T9001", "A", 1, agent="@codex 請幫忙")
        for _ in range(3):
            self.e.deliver("A", rep=bad)
        act = self.e.act
        self.assertIn("＠codex", act["comment"])
        self.assertNotIn("@", act["comment"] + act["open_issue"]["title"] + act["open_issue"]["body"])

    def test_three_noncount_in_a_row_pause_and_streak_resets(self):
        bad = E.report("T9001", "A", 1, agent="gemini")
        self.e.deliver("A", rep=bad)
        self.e.deliver("A", rep=bad)
        self.check(noncount_streak=2, status="waiting")
        self.e.deliver("A", out=E.a_with_bad([0]))                      # 中間夾一次內容失敗：要「連續」才算
        self.check(noncount_streak=0, attempt=2)
        bad = E.report("T9001", "A", 2, agent="gemini")
        for _ in range(2):
            self.e.deliver("A", rep=bad)
        self.check(status="waiting", noncount_streak=2)
        self.e.deliver("A", rep=bad)
        self.check(status="paused", pause_reason="noncount_limit", pause_level=1, noncount_streak=3, attempt=2)
        self.assertIsNone(self.e.act["wake"])
        self.assertIn("[短暫停]", self.e.act["open_issue"]["title"])

    def test_missing_files_are_content_failures(self):
        res = self.e.deliver("A", out=None)
        self.assertEqual((res["verdict"], [x["rule"] for x in res["errors"]]), ("fail", ["G1"]))
        self.check(attempt=2, tries=2, last_fail_class="missing")
        res = self.e.deliver("A", rep=None)
        self.assertEqual((res["verdict"], [x["rule"] for x in res["errors"]]), ("fail", ["G2"]))
        self.assertEqual(sorted(os.listdir(self.e.path("attempts/T9001A-try2"))), ["T9001A.json", "check_report.md"])
        self.check(attempt=3, tries=3)

    def test_self_reported_fail_is_content_failure(self):
        res = self.e.deliver("A", out=None, rep=E.report("T9001", "A", 1, gate="FAIL", block=False))
        self.assertEqual(res["verdict"], "fail")
        self.assertIn("G1", [x["rule"] for x in res["errors"]])        # A：身分過了、沒有輸出檔
        self.to_b_report_fail()

    def to_b_report_fail(self):
        self.e.deliver("A")
        res = self.e.deliver("B", out=None, rep=E.report("T9001", "B", 1, gate="FAIL"))
        self.assertEqual((res["verdict"], [x["rule"] for x in res["errors"]]), ("fail", ["S12f"]))
        self.check(stage="B", attempt=2)

    def test_tool_errors_halt_and_keep_pr(self):
        for plan, reason in (({"check_A": "code2"}, "tool_error"), ({"check_A": "nojson"}, "tool_error"),
                             ({"norm": "garbage"}, "tool_error"), ({"identity": "lie"}, "inconsistent"),
                             ({"final_A": "fail"}, "inconsistent")):
            e = self.e
            e.set_state(status="waiting", pause_level=0, pause_reason=None, held_pr=None, open_issue=None)
            self.fake(plan)
            res = e.deliver("A")
            self.real()
            self.assertEqual((res["verdict"], res["halt"]), ("halt", reason), plan)
            self.check(status="stopped", pause_level=2, pause_reason=reason, held_pr=res["pr"], attempt=1, tries=1)
            self.assertFalse(e.act["close_pr"])                         # PR 留著不關
            self.assertTrue(e.act["comment"])
            self.assertIn("[停止]", e.act["open_issue"]["title"])
            self.assertIsNone(e.act["wake"])

    def test_upstream_p_mismatch_and_unknown_class_halt(self):
        self.to("B")
        for plan, reason in (({"b": "upstream"}, "upstream"), ({"pcheck": "p_mismatch"}, "p_mismatch"),
                             ({"p": "file"}, "inconsistent")):
            self.e.set_state(status="waiting", pause_level=0, pause_reason=None, held_pr=None)
            self.fake(plan)
            res = self.e.deliver("B")
            self.real()
            self.assertEqual((res["verdict"], res["halt"]), ("halt", reason), plan)
            self.check(status="stopped", pause_reason=reason, stage="B", attempt=1)
        self.e.set_state(status="waiting", pause_level=0, pause_reason=None, held_pr=None)
        self.assertEqual(self.e.deliver("B")["verdict"], "pass")
        self.fake({"c": "weird"})
        res = self.e.deliver("C")
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "tool_error"))

    def test_real_upstream_when_main_a_is_broken(self):
        self.to("B")
        with open(self.e.path("word/T9001A.json"), "w", encoding="utf-8") as f:   # main 上的 A 被改壞（上一階段不該放行的資料）
            f.write(E.a_with_bad([0]))
        res = self.e.deliver("B")
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "upstream"), res["reasons"])
        self.check(status="stopped", pause_reason="upstream")


# ---------- A（10） ----------

class StageA(Base):
    def test_fail_then_redo(self):
        e = self.e
        res = e.deliver("A", out=E.a_with_bad([0]))
        self.assertEqual((res["verdict"], res["fail_class"], res["limit"]), ("fail", "check", None))
        self.check(attempt=2, tries=2, status="waiting", last_failure_report="attempts/T9001A-try1/check_report.md",
                   last_error_signature=res["signature"], last_fail_class="check")
        rep = e.text("attempts/T9001A-try1/check_report.md")
        self.assertIn("## 必修", rep)
        self.assertIn("S2b Haus", rep)
        self.assertEqual(sorted(os.listdir(e.path("attempts/T9001A-try1"))),
                         ["T9001A.json", "T9001A_done.md", "check_report.md"])
        self.assertEqual(e.act["wake"]["issue"]["title"], "[wake-claude-A] T9001 attempt 2")
        self.assertTrue(e.act["close_pr"])
        self.assertFalse(e.exists("word/T9001A.json"))                  # 失敗的交付不進 word/
        self.assertEqual(e.deliver("A")["verdict"], "pass")
        self.check(stage="B", attempt=1, tries=1, last_failure_report=None)
        self.assertEqual(self.st()["round_stats"]["a_tries"], ["1/0", "0/0"])

    def test_same_signature_does_not_shortcut(self):
        bad = E.a_with_bad([0])
        r1 = self.e.deliver("A", out=bad)
        r2 = self.e.deliver("A", out=bad)
        self.assertEqual(r1["signature"], r2["signature"])
        self.assertIsNone(r2["limit"])                                  # A 固定做滿 3 次，不用「同簽章兩次」提前
        self.check(status="waiting", attempt=3, tries=3, pause_level=0)

    def test_third_try_one_bad_word_becomes_placeholder(self):
        e = self.e
        e.deliver("A", out=E.a_with_bad([0]))
        e.deliver("A", out=E.a_with_bad([17]))
        raw = E.a_with_bad([17])
        res = e.deliver("A", out=raw)
        self.assertEqual(res["verdict"], "pass", res["errors"])
        self.check(stage="B", status="waiting")
        a = json.loads(e.text("word/T9001A.json"))
        self.assertEqual(a[17], {"word": "und", "error": "待補：A 檢查未通過"})
        self.assertEqual(len(a), 18)
        ctx = self.st()["round_ctx"]["A"]
        self.assertEqual((ctx["a_attempt"], ctx["a_tries"], ctx["a_cut"], list(ctx["a_placeholders"])), (3, 3, [], ["und"]))
        self.assertIn("內容錯換成佔位：und", e.text("word_log/T9001A_check.md"))
        self.assertEqual(e.text("word_log/T9001A_raw.json"), raw)

    def test_third_try_two_bad_words_is_over_ten_percent(self):
        e = self.e
        e.set_state(attempt=3, tries=3)
        res = e.deliver("A", out=E.a_with_bad([0, 17]), attempt=3)
        self.assertEqual((res["verdict"], res["limit"]), ("fail", "a_placeholder_over"))
        self.assertIn("G3", [x["rule"] for x in res["errors"]])
        self.check(status="paused", pause_reason="a_placeholder_over", pause_level=1, attempt=4, tries=4, stage="A")
        self.assertFalse(e.exists("word/T9001A.json"))
        self.assertTrue(e.exists("attempts/T9001A-try3/check_report.md"))

    def test_truncated_one_word_accepted_on_third_try_only(self):
        e = self.e
        cut = E.a_truncated(17)
        self.assertEqual(e.deliver("A", out=cut)["verdict"], "fail")    # 第 1 次：截斷不收
        e.set_state(attempt=3, tries=3)
        res = e.deliver("A", out=cut, attempt=3)
        self.assertEqual(res["verdict"], "pass", res["errors"])
        a = json.loads(e.text("word/T9001A.json"))
        self.assertEqual(a[17], {"word": "und", "error": "待補：截斷"})
        self.assertEqual(self.st()["round_ctx"]["A"]["a_cut"], ["und"])
        self.assertIn("截斷補的佔位：und", e.text("word_log/T9001A_check.md"))

    def test_truncated_two_words_is_over(self):
        self.e.set_state(attempt=3, tries=3)
        res = self.e.deliver("A", out=E.a_truncated(16), attempt=3)
        self.assertEqual((res["verdict"], res["limit"]), ("fail", "a_placeholder_over"), res["errors"])
        self.check(status="paused", pause_reason="a_placeholder_over")

    def test_third_try_file_level_errors_pause(self):
        for out, why in (("這不是 JSON", "a_file_error"), (E.a_text(E.a_lines()[:10] + E.a_lines()[11:]), "a_file_error"),
                         (None, "a_file_error")):
            self.e.set_state(attempt=3, tries=3, status="waiting", pause_level=0, pause_reason=None)
            res = self.e.deliver("A", out=out, attempt=3)
            self.assertEqual((res["verdict"], res["limit"]), ("fail", why), res["errors"])
            self.check(status="paused", pause_reason=why, pause_level=1)

    def test_report_content_errors(self):
        e = self.e
        bad = E.report("T9001", "A", 1, block="{壞掉")
        res = e.deliver("A", rep=bad)
        self.assertEqual((res["verdict"], res["fail_class"], res["limit"]), ("fail", "content", None), res["errors"])
        self.assertIn("S12b", [x["rule"] for x in res["errors"]])
        self.check(attempt=2, status="waiting")
        e.set_state(attempt=3, tries=3)
        res = e.deliver("A", rep=E.report("T9001", "A", 3, block="{壞掉"))
        self.assertEqual((res["verdict"], res["limit"]), ("fail", "a_report_error"))
        self.check(status="paused", pause_reason="a_report_error")

    def test_norm_refused_on_third_try_pauses(self):
        self.e.set_state(attempt=3, tries=3)
        self.fake({"norm": "refused"})
        res = self.e.deliver("A", out=E.a_with_bad([17]), attempt=3)
        self.assertEqual((res["verdict"], res["limit"]), ("fail", "a_norm_refused"))
        self.assertIn("G4", [x["rule"] for x in res["errors"]])
        self.check(status="paused", pause_reason="a_norm_refused")

    def test_raw_saved_first_then_normalized(self):
        e = self.e
        pretty = json.dumps(json.loads(E.a_text(E.a_lines())), ensure_ascii=False, indent=2) + "\n"   # 內容相同、排版不同
        res = e.deliver("A", out=pretty)
        self.assertEqual(res["verdict"], "pass", res["errors"])
        self.assertEqual(e.text("word_log/T9001A_raw.json"), pretty)
        self.assertEqual(e.text("word/T9001A.json"), E.read(E.fixture("T9001", "T9001A.json")))
        dests = [a["dest"] for a in res["artifacts"]]
        self.assertLess(dests.index("word_log/T9001A_raw.json"), dests.index("word/T9001A.json"))
        rows = [r.split(",") for r in e.text("metrics/de_files.csv").splitlines()[1:]]
        by = {r[1]: r[2] for r in rows}
        self.assertEqual(by["word_log/T9001A_raw.json"], S.sha256_bytes(pretty.encode("utf-8")))
        self.assertEqual(by["word/T9001A.json"], S.sha256_file(e.path("word/T9001A.json")))

    def test_own_error_entry_is_not_a_placeholder(self):
        e = self.e
        lines = E.a_lines()
        lines[17] = json.dumps({"word": "und", "error": "查不到可靠的資料"}, ensure_ascii=False)
        res = e.deliver("A", out=E.a_text(lines))
        self.assertEqual(res["verdict"], "pass", res["errors"])
        self.assertEqual(self.st()["round_ctx"]["A"]["a_placeholders"], {})
        self.assertIn("A 自己回 error：und", e.text("word_log/T9001A_check.md"))
        e.deliver("B")
        self.assertEqual(e.deliver("C")["verdict"], "pass")
        line = json.loads(e.text("word_log/de_pending.jsonl").strip())
        self.assertEqual((line["word"], line["stage"], line["reason"], line["signature"]), ("und", "A", "a_error", None))

    def test_hyphen_words_survive_the_command_line(self):
        self.assertEqual(S.words_args("--placeholder", ["-mal", "zu Hause"]), ["--placeholder=-mal", "--placeholder=zu Hause"])
        e = self.e
        out = os.path.join(e.work, "n.json")
        e.put({"word/T9001A.json": E.a_with_bad([0, 17])})
        code, err = S.run_tool("de_apply.py", ["norm", os.path.join(e.pr, "word/T9001A.json"), e.path("word/T9001.json"),
                                               "--attempt", "3", "--out-a", out] + S.words_args("--placeholder", ["Haus", "und"])
                               + S.Tools(e.repo, e.work, "T9001").data + ["--json", out + ".rep"])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(E.jread(out + ".rep")["placeholders"], ["Haus", "und"])
        code, err = S.run_tool("de_apply.py", ["norm", os.path.join(e.pr, "word/T9001A.json"), e.path("word/T9001.json"),
                                               "--attempt", "3", "--out-a", out, "--placeholder=-mal"]
                               + S.Tools(e.repo, e.work, "T9001").data + ["--json", out + ".rep"])
        self.assertEqual(code, 2)
        self.assertIn("不在輪次檔", err)                                 # 有讀到 -mal 這個字，不是被當成選項


# ---------- B（6） ----------

class StageB(Base):
    def setUp(self):
        super().setUp()
        self.to("B")

    def test_fail_then_redo_codex_not_woken(self):
        res = self.e.deliver("B", out=E.b_broken())
        self.assertEqual((res["verdict"], res["fail_class"], res["limit"]), ("fail", "file", None), res["errors"])
        self.check(stage="B", attempt=2, tries=2, status="waiting")
        self.assertEqual(self.e.act["wake"], {"actor": "codex", "issue": None})    # 叫不醒，等下次輪詢
        self.assertTrue(self.e.exists("attempts/T9001B-try1/T9001B.json"))
        self.assertEqual(self.e.deliver("B")["verdict"], "pass")
        self.check(stage="C", attempt=1)

    def test_same_signature_twice_pauses(self):
        self.e.deliver("B", out=E.b_broken())
        res = self.e.deliver("B", out=E.b_broken())
        self.assertEqual((res["verdict"], res["limit"]), ("fail", "b_fail_limit"))
        self.check(status="paused", pause_reason="b_fail_limit", pause_level=1, attempt=3, tries=3, stage="B")

    def test_three_different_failures_pause(self):
        self.e.deliver("B", out=E.b_broken(how="issues"))
        self.e.deliver("B", out=E.b_broken(how="gate"))                 # 簽章不同：不提前
        self.check(status="waiting", tries=3)
        res = self.e.deliver("B", out="不是 JSON")
        self.assertEqual((res["verdict"], res["limit"]), ("fail", "b_fail_limit"), res["errors"])
        self.check(status="paused", pause_reason="b_fail_limit", stage="B")            # 不跳過 B

    def test_gate_false_and_report_errors_count_too(self):
        res = self.e.deliver("B", out=E.b_broken(how="gate"))
        self.assertEqual(res["verdict"], "fail", res["errors"])
        res = self.e.deliver("B", rep=E.report("T9001", "B", 2).replace("GATE-B: PASS\n", "GATE-B: PASS｜全部完成\n"))
        self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "content"), res["errors"])
        res = self.e.deliver("B", out=None)
        self.assertEqual((res["verdict"], res["limit"], [x["rule"] for x in res["errors"]]), ("fail", "b_fail_limit", ["G1"]))

    def test_products_written_to_the_right_places(self):
        e = self.e
        res = e.deliver("B")
        self.assertEqual(res["verdict"], "pass")
        self.assertEqual(e.text("word/T9001P.json"), E.read(E.fixture("T9001", "T9001P.json")))
        pc = E.jread(e.path("word_log/T9001P_check.json"))
        self.assertEqual(self.st()["round_ctx"]["B"], {"p_check_id": pc["p_check_id"]})
        self.assertEqual(e.text("word_log/T9001P_check.md").splitlines()[0], f"P_CHECK_ID: {pc['p_check_id']}")
        self.assertEqual(e.text("word/T9001B.json"), E.read(E.fixture("T9001", "T9001B.json")))
        self.assertTrue(e.exists("word_log/T9001B_done.md"))
        self.assertFalse(e.exists("word/T9001F.json"))
        self.assertEqual(self.st()["round_stats"]["b"]["b_invalid"], 7)

    def test_resume_after_pause_gives_one_more_chance(self):
        self.e.deliver("B", out=E.b_broken())
        self.e.deliver("B", out=E.b_broken())
        self.check(status="paused", attempt=3, tries=3)
        act = self.resume()
        self.check(status="waiting", attempt=3, tries=3, pause_level=1)
        self.assertEqual(act["wake"]["actor"], "codex")
        res = self.e.deliver("B", out=E.b_broken(how="reviewed"))
        self.assertEqual((res["verdict"], res["limit"]), ("fail", "b_fail_limit"))
        self.check(status="stopped", pause_level=2, pause_reason="b_fail_limit", attempt=4)
        self.assertIn("[停止]", self.e.act["open_issue"]["title"])


# ---------- C（10） ----------

class StageC(Base):
    def setUp(self):
        super().setUp()
        self.to("C")

    def test_p_check_id_mismatch_is_noncount(self):
        c = json.loads(self.e.good("C")[0])
        c["p_check_id"] = "0" * 16
        bad = json.dumps(c, ensure_ascii=False)
        res = self.e.deliver("C", out=bad)
        self.assertEqual(res["verdict"], "noncount", res["reasons"])
        self.check(noncount_streak=1, attempt=1, tries=1, status="waiting")
        self.e.deliver("C", out=bad)
        self.e.deliver("C", out=bad)
        self.check(status="paused", pause_reason="noncount_limit")

    def test_decision_errors_fail_then_structure_limit(self):
        r1 = self.e.deliver("C", out=E.c_missing_decision(self.e))
        self.assertEqual((r1["verdict"], r1["fail_class"], r1["limit"]), ("fail", "structure", None), r1["errors"])
        self.check(attempt=2, tries=2, status="waiting")
        r2 = self.e.deliver("C", out=E.c_missing_decision(self.e))
        self.assertEqual((r2["verdict"], r2["limit"]), ("fail", "c_structure_limit"))
        self.check(status="paused", pause_reason="c_structure_limit", stage="C")
        self.assertFalse(self.e.exists("word/T9001F.json"))

    def test_f_only_below_limit_is_redo(self):
        res = self.e.deliver("C", out=E.c_lockbreak(self.e))
        self.assertEqual((res["verdict"], res["fail_class"], res["limit"]), ("fail", "f_only", None))
        self.assertEqual([c["name"] for c in res["commands"]], ["c_report", "c_check"])   # 還沒到上限：不救援
        self.check(attempt=2, tries=2, status="waiting")

    def test_rescue_step1_keep_a_on_same_signature(self):
        e = self.e
        e.deliver("C", out=E.c_lockbreak(e))
        res = e.deliver("C", out=E.c_lockbreak(e))                     # 同簽章第二次 → 到上限 → 救援
        self.assertEqual(res["verdict"], "pass", res["errors"])
        self.assertEqual(res["ctx"], {"keep_a": ["gut"], "placeholder_f": []})
        self.assertEqual([c["name"] for c in res["commands"]], ["c_report", "c_check", "c_rescue1", "f_check"])
        self.check(status="done")
        f = json.loads(e.text("word/T9001F.json"))
        a = json.loads(e.text("word/T9001A.json"))
        self.assertEqual(f[3], a[3])                                    # gut 退回 A 版
        line = json.loads(e.text("word_log/de_pending.jsonl").strip())
        self.assertEqual((line["word"], line["stage"], line["reason"]), ("gut", "F", "f_keep_a"))
        self.assertRegex(line["signature"], r"^[0-9a-f]{16}$")
        self.assertIn("退回 A 版：gut", e.text("word_log/T9001F_check.md"))
        self.assertEqual(e.text("word/T9001C.json"), E.c_lockbreak(e))   # 交付照收（決定檔本身是對的）

    def test_rescue_over_ten_percent(self):
        self.fake({"c": "f_only_many"})
        self.e.set_state(tries=3)
        res = self.e.deliver("C")
        self.assertEqual((res["verdict"], res["limit"]), ("fail", "c_rescue_over"))
        self.assertIn("G3", [x["rule"] for x in res["errors"]])
        self.check(status="paused", pause_reason="c_rescue_over")

    def test_rescue_failures_pause(self):
        for plan in ({"c": "f_only_anon"},                              # 沒有具名的字可救
                     {"c": "f_only", "rescue1": "refused"},             # 救援被拒絕
                     {"c": "f_only", "rescue1": "f_only_many"},         # 名單外的字出錯
                     {"c": "f_only", "rescue1": "f_only", "rescue2": "f_only"}):   # 換佔位之後仍不過
            self.e.set_state(tries=3, status="waiting", pause_level=0, pause_reason=None)
            self.fake(plan)
            res = self.e.deliver("C")
            self.assertEqual((res["verdict"], res["limit"]), ("fail", "c_rescue_failed"), plan)
            self.assertIn("G5", [x["rule"] for x in res["errors"]])
            self.check(status="paused", pause_reason="c_rescue_failed")
            self.assertFalse(self.e.exists("word/T9001F.json"))

    def test_B03_third_try_self_fail_or_missing_file_is_structure_limit(self):
        e = self.e
        for kw in ({"out": None, "rep": "FAIL"}, {"out": None}, {"rep": None}):
            e.set_state(tries=3, status="waiting", pause_level=0, pause_reason=None, last_error_signature=None)
            if kw.get("rep") == "FAIL":
                kw["rep"] = E.report("T9001", "C", self.st()["attempt"], gate="FAIL")
            res = e.deliver("C", **kw)
            self.assertEqual((res["verdict"], res["limit"]), ("fail", "c_structure_limit"), kw)
            self.assertNotIn("c_rescue1", [c["name"] for c in res["commands"]])
            self.check(status="paused", pause_reason="c_structure_limit")
            self.assertIn("必修", e.text(self.st()["last_failure_report"]))        # 原本的診斷照樣寫進報告

    def test_f_only_at_third_try_with_report_error_is_not_rescued(self):
        self.e.set_state(tries=3)
        res = self.e.deliver("C", out=E.c_lockbreak(self.e),
                             rep=E.report("T9001", "C", 1).replace("GATE-C: PASS\n", ""))
        self.assertEqual((res["verdict"], res["limit"]), ("fail", "c_structure_limit"), res["errors"])
        self.assertEqual([c["name"] for c in res["commands"]], ["c_report"])

    def test_f_check_must_pass_after_c(self):
        self.fake({"check_F": "fail"})
        res = self.e.deliver("C")
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))
        self.check(status="stopped", pause_reason="inconsistent", stage="C")
        self.assertFalse(self.e.exists("word/T9001F.json"))

    def test_pass_writes_f_and_moves_on_in_one_apply(self):
        e = self.e
        e.tick(5)
        out, rep = e.good("C")
        res = e.validate({"word/T9001C.json": out, "word_log/T9001C_done.md": rep})
        self.assertEqual(res["verdict"], "pass")
        for rel in ("word/T9001F.json", "word/T9001C.json", "metrics/de_rounds.csv", "word_log/de_doubts.jsonl"):
            self.assertFalse(e.exists(rel), rel)                       # 驗證是唯讀的
        self.check(stage="C")
        e.apply()
        self.check(stage="done", status="done", last_ok_round="T9001")
        self.assertEqual(e.text("word/T9001F.json"), E.read(E.fixture("T9001", "T9001F.json")))
        self.assertIn("p_check_id", e.text("word_log/T9001F_check.md"))


class StageCPlaceholder(Base):
    def test_rescue_step2_placeholder_f(self):
        e = self.e
        self.assertEqual(e.deliver("A", out=E.a_long_note(17))["verdict"], "pass")     # note 61 字：A 只是 WARN
        self.assertEqual(e.deliver("B")["verdict"], "pass")
        r1 = e.deliver("C")
        self.assertEqual((r1["verdict"], r1["fail_class"]), ("fail", "f_only"), r1["errors"])
        e.deliver("C")                                                  # 同簽章第二次 → 到上限 → 退回 A 版仍不過 → 換佔位
        self.check(status="done")
        ctx = self.st()["round_ctx"]["C"]
        self.assertEqual(ctx, {"keep_a": [], "placeholder_f": ["und"]})
        f = json.loads(e.text("word/T9001F.json"))
        self.assertEqual(f[17], {"word": "und", "error": "待補：F 檢查未通過"})
        line = json.loads(e.text("word_log/de_pending.jsonl").strip())
        self.assertEqual((line["word"], line["stage"], line["reason"]), ("und", "F", "f_placeholder"))
        self.assertIn("換成佔位：und", e.text("word_log/T9001F_check.md"))
        self.assertNotIn("(und)", e.text("de_used_emoji.txt"))


# ---------- 暫停與恢復（12） ----------

class Pauses(Base):
    def test_short_pause_fields_and_issue(self):
        e = self.e
        act = self.pause_now()
        st = self.st()
        self.assertEqual((st["status"], st["pause_level"], st["pause_reason"]), ("paused", 1, "round_4h"))
        self.assertEqual(st["paused_until"], S.add_hours(e.now, 6))
        self.assertEqual(st["round_stats"]["pauses"], 1)
        self.assertIsNone(act["wake"])
        self.assertIn("[短暫停] T9001-A round_4h", act["open_issue"]["title"])
        self.assertIn("短暫停", e.jobs())

    def test_second_trigger_stops(self):
        self.pause_now()
        self.resume()
        act = self.pause_now()
        self.check(status="stopped", pause_level=2, pause_reason="round_4h", paused_until=None)
        self.assertIn("[停止]", act["open_issue"]["title"])
        self.assertEqual(S.on_resume_due(self.e.repo, self.e.tick(600)), S.new_actions())   # 停止後時鐘入口不會恢復
        self.check(status="stopped")

    def test_resume_only_when_due_and_keeps_counters(self):
        e = self.e
        e.set_state(attempt=3, tries=3)
        e.deliver("A", out=E.a_with_bad([0, 17]), attempt=3)
        self.check(status="paused", attempt=4, tries=4)
        before = e.snapshot()
        self.assertEqual(S.on_resume_due(e.repo, e.tick(60)), S.new_actions())     # 還沒到期
        self.assertEqual(e.snapshot(), before)
        act = self.resume()
        self.check(status="waiting", attempt=4, tries=4, pause_level=1, pause_reason=None, paused_until=None)
        self.assertEqual(act["wake"]["issue"]["title"], "[wake-claude-A] T9001 attempt 4")
        e.deliver("A", out=E.a_with_bad([0, 17]))                       # 只多給一次機會
        self.check(status="stopped", pause_level=2, attempt=5)

    def test_delivery_while_paused_pass_unpauses(self):
        self.pause_now()
        res = self.e.deliver("A")
        self.assertEqual(res["verdict"], "pass")
        self.check(stage="B", status="waiting", pause_level=1, pause_reason=None, paused_until=None)
        self.assertEqual(self.e.act["wake"]["actor"], "codex")

    def test_delivery_while_paused_fail_counts_without_dispatch(self):
        self.pause_now()
        until = self.st()["paused_until"]
        res = self.e.deliver("A", out=E.a_with_bad([0]))
        self.assertEqual(res["verdict"], "fail")
        self.check(status="paused", attempt=2, tries=2, paused_until=until, pause_level=1)
        self.assertIsNone(self.e.act["wake"])
        self.e.deliver("A", rep=E.report("T9001", "A", 2, agent="gemini"))
        self.check(status="paused", noncount_streak=1)
        self.assertIsNone(self.e.act["wake"])
        self.e.deliver("A", out=E.a_with_bad([0]))
        self.check(status="paused", tries=3)
        self.e.deliver("A", out=E.a_with_bad([0, 17]))                  # 第 3 次失敗：到上限 → 已短暫停過 → 停止
        self.check(status="stopped", pause_level=2, pause_reason="a_placeholder_over")

    def test_daily_limit_pauses_without_using_a_level(self):
        e = self.e
        e.set_state(daily_dispatch=S.DAILY_DISPATCH_LIMIT)
        e.deliver("A", out=E.a_with_bad([0]))
        st = self.st()
        self.assertEqual((st["status"], st["pause_reason"], st["pause_level"], st["attempt"]), ("paused", "daily_limit", 0, 2))
        self.assertEqual(st["paused_until"], "2026-11-24T00:00:00+08:00")
        self.assertIsNone(e.act["wake"])
        self.assertIsNone(e.act["open_issue"])
        act = self.resume()
        self.check(status="waiting", daily_dispatch=1, daily_date="2026-11-24", pause_level=0)
        self.assertIn("attempt 2", act["wake"]["issue"]["title"])

    def test_daily_limit_blocks_next_stage_after_pass(self):
        self.e.set_state(daily_dispatch=S.DAILY_DISPATCH_LIMIT)
        self.assertEqual(self.e.deliver("A")["verdict"], "pass")
        self.check(stage="B", status="paused", pause_reason="daily_limit", attempt=1)
        self.assertTrue(self.e.exists("word/T9001A.json"))

    def test_round_dispatch_limit(self):
        e = self.e
        st = self.st()
        st["round_stats"]["dispatches"] = S.ROUND_DISPATCH_LIMIT
        e.set_state(round_stats=st["round_stats"])
        e.deliver("A", out=E.a_with_bad([0]))
        self.check(status="paused", pause_reason="round_dispatch_limit", pause_level=1, attempt=2)
        self.resume()                                                   # 恢復的那一次不檢查一輪上限
        self.check(status="waiting")
        self.assertEqual(self.st()["round_stats"]["dispatches"], S.ROUND_DISPATCH_LIMIT + 1)
        e.deliver("A", out=E.a_with_bad([17]))
        self.check(status="stopped", pause_reason="round_dispatch_limit", pause_level=2)

    def test_round_gap(self):
        self.const("ROUND_GAP_MINUTES", 10)
        e = E.Env(("T9001", "T9002"))
        self.addCleanup(e.close)
        e.run_round()
        st = e.state()
        self.assertEqual((st["round"], st["stage"], st["status"], st["pause_reason"], st["pause_level"]),
                         ("T9002", "A", "paused", "round_gap", 0))
        self.assertEqual(st["paused_until"], "2026-11-23T09:26:00+08:00")       # 09:16 定稿，間隔 10 分鐘
        self.assertIsNone(e.act["wake"])
        self.assertEqual(S.on_resume_due(e.repo, e.tick(5)), S.new_actions())
        act = S.on_resume_due(e.repo, e.tick(5))
        self.assertIn("[wake-claude-A] T9002", act["wake"]["issue"]["title"])
        self.assertEqual(e.state()["status"], "waiting")
        e2 = E.Env(("T9001", "T9002"))
        self.addCleanup(e2.close)
        e2.run_round()
        act = e2.human("continue")                                      # continue 可以提早恢復
        self.assertEqual(e2.state()["status"], "waiting")
        self.assertIn("T9002", act["wake"]["issue"]["title"])

    def test_timeouts(self):
        e = self.e
        before = e.snapshot()
        self.assertEqual(S.on_timeout(e.repo, e.tick(30)), S.new_actions())        # 還沒過時限
        self.assertEqual(e.snapshot(), before)
        act = self.timeout()
        self.check(timeouts=1, attempt=1, tries=1, status="waiting")               # 不計 attempt，重新喚醒
        self.assertIn("attempt 1", act["wake"]["issue"]["title"])
        self.assertEqual(self.st()["deadline_at"], S.add_hours(e.now, 3))
        self.timeout()
        act = self.timeout()
        self.check(timeouts=3, status="paused", pause_reason="timeout_limit", pause_level=1)
        self.assertIsNone(act["wake"])
        self.assertEqual(self.st()["round_stats"]["timeouts"]["A"], 3)
        self.resume()
        self.timeout()                                                  # 計數不歸零：再一次就再觸發
        self.check(timeouts=4, status="stopped", pause_level=2)

    def test_pause_for_only_when_waiting_and_known_reason(self):
        with self.assertRaises(S.Fatal):
            S.pause_for(self.e.repo, self.e.tick(), "隨便")
        self.e.set_state(status="stopped", pause_level=2)
        before = self.e.snapshot()
        self.assertEqual(S.pause_for(self.e.repo, self.e.tick(), "round_4h"), S.new_actions())
        self.assertEqual(self.e.snapshot(), before)

    def test_only_one_notice_issue(self):
        e = self.e
        act = self.pause_now()
        self.assertIsNone(act["close_issue"])
        S.record_issue(e.repo, e.tick(), 7)
        self.check(open_issue=7)
        self.resume()
        act = self.pause_now()                                          # 升級成停止：舊的 Issue 先關、開新的
        self.assertEqual(act["close_issue"], 7)
        self.assertIn("[停止]", act["open_issue"]["title"])
        self.check(open_issue=None)
        S.record_issue(e.repo, e.tick(), 8)
        e.human("continue")
        self.assertEqual(e.act["close_issue"], 8)
        S.record_issue(e.repo, e.tick(), 9)
        e.deliver("A")                                                  # 任何通過都表示問題已解
        self.assertEqual(e.act["close_issue"], 9)
        self.check(open_issue=None)

    def test_timer_from_is_reset(self):
        e = self.e
        t0 = self.st()["round_stats"]["timer_from"]
        self.pause_now()
        self.resume()
        t1 = self.st()["round_stats"]["timer_from"]
        self.assertEqual(t1, e.now)
        self.assertNotEqual(t0, t1)
        e.human("continue")
        self.assertEqual(self.st()["round_stats"]["timer_from"], e.now)
        e.human("redo", stage="A")
        self.assertEqual(self.st()["round_stats"]["timer_from"], e.now)


# ---------- 人工動作（11） ----------

class Human(Base):
    def test_continue_while_waiting_redispatches(self):
        e = self.e
        e.tick(120)
        act = e.human("continue", note="手動加速")
        self.check(status="waiting", attempt=1, tries=1)
        self.assertEqual(self.st()["deadline_at"], S.add_hours(e.now, 3))
        self.assertIn("[wake-claude-A]", act["wake"]["issue"]["title"])
        self.assertIn("手動加速", e.jobs())
        self.assertEqual(self.st()["round_stats"]["dispatches"], 2)

    def test_continue_from_paused_and_stopped(self):
        self.pause_now()
        self.e.human("continue")
        self.check(status="waiting", pause_level=0, pause_reason=None, paused_until=None)
        self.pause_now()
        self.resume()
        self.pause_now()
        self.check(status="stopped")
        act = self.e.human("continue")
        self.check(status="waiting", pause_level=0)
        self.assertIsNotNone(act["wake"])

    def test_continue_is_not_blocked_by_limits(self):
        st = self.st()
        st["round_stats"]["dispatches"] = S.ROUND_DISPATCH_LIMIT + 5
        self.e.set_state(daily_dispatch=S.DAILY_DISPATCH_LIMIT + 5, round_stats=st["round_stats"], status="stopped",
                         pause_level=2)
        act = self.e.human("continue")
        self.check(status="waiting", pause_level=0)
        self.assertIsNotNone(act["wake"])
        self.e.deliver("A", out=E.a_with_bad([0]))                      # 之後的自動派工照常檢查
        self.check(status="paused", pause_reason="daily_limit")

    def test_continue_keeps_counters(self):
        self.e.set_state(noncount_streak=2, timeouts=2, attempt=3, tries=3, status="stopped", pause_level=2)
        self.e.human("continue")
        self.check(noncount_streak=2, timeouts=2, attempt=3, tries=3, status="waiting", pause_level=0)

    def test_continue_revalidates_held_pr(self):
        e = self.e
        self.fake({"check_A": "code2"})
        res = e.deliver("A")
        self.real()
        self.check(status="stopped", held_pr=res["pr"])
        act = e.human("continue")
        self.assertEqual(act["revalidate_pr"], res["pr"])
        self.assertIsNotNone(act["wake"])                               # PR 已關的話照這個喚醒（③b 判斷）
        self.check(status="waiting", held_pr=None)
        res2 = S._validate_pr(e.repo, e.pr_json, e.pr, e.work, e.tick())   # ③b 重新驗證同一個 PR
        self.assertEqual(res2["verdict"], "pass")
        S._apply_result(e.repo, res2, e.pr, e.work, e.now)
        self.check(stage="B", status="waiting")

    def test_redo_a_from_c(self):
        e = self.e
        self.to("C")
        act = e.human("redo", stage="A", note="想重跑")
        self.check(stage="A", status="waiting", attempt=2, tries=1, pause_level=0)
        self.assertEqual(act["wake"]["issue"]["title"], "[wake-claude-A] T9001 attempt 2")
        rb = [d for d in os.listdir(e.path("attempts")) if "rollback" in d]
        self.assertEqual(len(rb), 1)
        self.assertEqual(sorted(os.listdir(e.path("attempts/" + rb[0]))),
                         ["T9001A.json", "T9001A_check.md", "T9001A_done.md", "T9001A_raw.json", "T9001B.json",
                          "T9001B_done.md", "T9001P.json", "T9001P_check.json", "T9001P_check.md"])
        self.assertEqual(sorted(os.listdir(e.path("word"))), ["T9001.json"])
        ctx = self.st()["round_ctx"]
        self.assertEqual(ctx, {"max_attempt": {"A": 2, "B": 1, "C": 1}})            # 下游的值清掉，用過的最大 attempt 不清
        self.assertEqual(e.deliver("A")["verdict"], "pass")
        self.check(stage="B", attempt=2, tries=1)                       # 下游階段之後開始時也接著編
        self.assertEqual(e.deliver("B")["verdict"], "pass")
        self.check(stage="C", attempt=2, tries=1)
        self.assertEqual(e.deliver("C")["verdict"], "pass")
        self.check(status="done")

    def test_redo_current_stage_resets_counters(self):
        e = self.e
        self.to("B")
        e.deliver("B", out=E.b_broken())
        e.deliver("B", out=E.b_broken())
        self.check(status="paused", attempt=3, tries=3, pause_level=1)
        e.set_state(timeouts=2, noncount_streak=2)
        e.human("redo", stage="B")
        st = self.st()
        self.assertEqual((st["stage"], st["status"], st["attempt"], st["tries"]), ("B", "waiting", 4, 1))   # 接著編，不回頭
        self.assertEqual((st["timeouts"], st["noncount_streak"], st["pause_level"], st["last_failure_report"],
                          st["last_error_signature"], st["round_stats"]["dispatches"]), (0, 0, 0, None, None, 1))
        self.assertTrue(e.exists("word/T9001A.json"))                   # 上游的檔不動
        self.assertEqual(e.deliver("B")["verdict"], "pass")

    def test_redo_invalid_requests(self):
        e = self.e
        before = e.snapshot()
        for kw in ({"stage": "B"}, {"stage": "C"}, {"stage": None}, {"stage": "D"}):
            with self.assertRaises(S.Fatal, msg=kw):
                e.human("redo", **kw)
        with self.assertRaises(S.Fatal):
            e.human("skip")
        self.assertEqual(e.snapshot(), before)
        e.run_round()
        with self.assertRaises(S.Fatal):
            e.human("redo", stage="A")                                  # done 不行

    def test_B02_old_pr_after_redo_is_dropped(self):
        e = self.e
        e.deliver("A", out=E.a_with_bad([0]))                           # attempt 2 已派出去
        self.check(attempt=2)
        e.human("redo", stage="A")
        self.check(attempt=3, tries=1)
        before = self.st()
        res = e.deliver("A", attempt=2)                                 # redo 之前派的工作晚到
        self.assertEqual(res["verdict"], "drop", res["reasons"])
        self.assertEqual(self.st(), before)
        self.assertEqual(e.deliver("A")["verdict"], "pass")
        self.assertEqual(self.st()["round_ctx"]["A"]["a_attempt"], 3)
        self.assertEqual(e.deliver("B")["verdict"], "pass")             # 下游用 A 通過的 attempt 比對回報檔
        self.assertEqual(e.deliver("C")["verdict"], "pass")

    def test_redo_closes_held_pr(self):
        self.fake({"check_A": "code2"})
        res = self.e.deliver("A")
        self.real()
        held = dict(self.e.pr_json)
        act = self.e.human("redo", stage="A")
        self.assertEqual((act["pr"], act["close_pr"]), (res["pr"], True))
        self.check(held_pr=None, status="waiting")
        for sha in (held["head_sha"], "e" * 40):                        # 作廢的 PR 之後不管哪一版都只關不看
            again = S._validate_pr(self.e.repo, dict(held, head_sha=sha), self.e.pr, self.e.work, self.e.tick())
            self.assertEqual(again["verdict"], "drop", again["reasons"])

    def test_redo_without_round_file_stops(self):
        os.remove(self.e.path("word/T9001.json"))
        act = self.e.human("redo", stage="A")
        self.check(status="stopped", pause_reason="no_round_file", pause_level=2)
        self.assertIsNone(act["wake"])

    def test_redo_respects_daily_limit(self):
        self.e.set_state(daily_dispatch=S.DAILY_DISPATCH_LIMIT)
        self.e.human("redo", stage="A")
        self.check(status="paused", pause_reason="daily_limit", attempt=2, tries=1)


# ---------- 綁定與一次提交（3-11） ----------

class Binding(Base):
    def test_two_prs_same_stage(self):
        e = self.e
        out, rep = e.good("A")
        files = {"word/T9001A.json": out, "word_log/T9001A_done.md": rep}
        r1 = e.validate(files)
        r2 = copy.deepcopy(e.validate(files))                           # 第二個 PR 在第一個套用之前就驗完
        self.assertEqual((r1["verdict"], r2["verdict"]), ("pass", "pass"))
        e.apply(r1)
        self.check(stage="B")
        before = e.snapshot()
        act = e.apply(r2)
        self.assertIn("state.json 和驗證當時不同", act["refused"])
        self.assertEqual(act["revalidate_pr"], r2["pr"])
        self.assertIsNone(act["commit_message"])
        self.assertEqual(e.snapshot(), before)                          # 不寫任何檔
        r3 = e.validate(files)                                          # 重新驗證：階段已過
        self.assertEqual(r3["verdict"], "drop")

    def test_pr_updated_after_validation(self):
        e = self.e
        e.deliver("A", apply=False)
        with open(os.path.join(e.pr, "word/T9001A.json"), "a", encoding="utf-8") as f:
            f.write("\n")                                               # 驗證之後 PR 又推了新 commit
        before = e.snapshot()
        act = e.apply()
        self.assertIn("交付檔和驗過的不同", act["refused"])
        self.assertEqual(e.snapshot(), before)

    def test_upstream_changed_after_validation(self):
        e = self.e
        self.to("B")
        e.deliver("B", apply=False)
        with open(e.path("word_log/T9001A_done.md"), "a", encoding="utf-8") as f:
            f.write("\n")
        before = e.snapshot()
        act = e.apply()
        self.assertIn("上游檔在驗證之後變了", act["refused"])
        self.assertEqual(e.snapshot(), before)

    def test_artifact_changed_after_validation(self):
        e = self.e
        e.deliver("A", apply=False)
        with open(os.path.join(e.work, "out/T9001A.json"), "a", encoding="utf-8") as f:
            f.write("\n")
        before = e.snapshot()
        act = e.apply()
        self.assertIn("產物和驗證當時的不同", act["refused"])
        self.assertEqual(e.snapshot(), before)
        e.apply(e.deliver("A", apply=False))                            # 重新驗證就能套用
        self.check(stage="B")

    def test_rerun_before_push_gives_same_result(self):
        e = self.e
        out, rep = e.good("A")
        files = {"word/T9001A.json": out, "word_log/T9001A_done.md": rep}
        r1 = copy.deepcopy(e.validate(files))
        before = e.snapshot()                                           # 推送之前中斷：main 沒有任何變化
        r2 = e.validate(files)
        self.assertEqual(e.snapshot(), before)
        for k in ("verdict", "state", "deliver", "upstream", "artifacts", "ctx", "stats", "signature"):
            self.assertEqual(r1[k], r2[k], k)
        e.apply(r2)
        self.check(stage="B")

    def test_revalidated_after_push_is_dropped(self):
        e = self.e
        e.deliver("A")                                                  # 推送成功，關 PR 之前中斷
        self.check(stage="B")
        before = self.st()
        res = S._validate_pr(e.repo, e.pr_json, e.pr, e.work, e.tick())
        self.assertEqual(res["verdict"], "drop")
        act = S._apply_result(e.repo, res, e.pr, e.work, e.now)
        self.assertTrue(act["close_pr"])
        self.assertEqual(self.st(), before)

    def test_rules_changed_mid_round_then_redo_b(self):
        e = self.e
        self.to("C")
        rules = os.path.join(e.root, "rules.json")
        with open(os.path.join(E.SCRIPTS, "de_check_rules.json"), encoding="utf-8") as f:
            text = f.read()
        with open(rules, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace('"about":"', '"about":"（改過）', 1))
        e.rules = rules                                                 # 一輪中途改了規則檔
        res = e.deliver("C")
        self.assertEqual(res["verdict"], "noncount", res["reasons"])    # p_check_id 對不上
        self.check(stage="C", noncount_streak=1)
        e.human("redo", stage="B")                                      # 沒有任何前置步驟會擋它
        self.check(stage="B", status="waiting", attempt=2, tries=1)
        self.assertEqual(e.deliver("B")["verdict"], "pass")
        self.assertEqual(e.deliver("C")["verdict"], "pass")
        self.check(status="done")


# ---------- Codex 審查 D0046（B01～B04）、D0048（B05～B07）的回歸測試 ----------

def failing(fn, k):
    """包一層：第 k 次呼叫丟 OSError（注入寫入錯誤），其他次照常。"""
    n = [0]

    def wrapper(*a, **kw):
        n[0] += 1
        if n[0] == k:
            raise OSError("注入的寫入錯誤")
        return fn(*a, **kw)
    return wrapper


class Review(Base):
    rounds = ("T9001", "T9002")

    def touch(self, rel):
        with open(rel if os.path.isabs(rel) else self.e.path(rel), "ab") as f:
            f.write(b"\n")

    def cli(self, *args):
        r = subprocess.run([sys.executable, "-I", STEWARD, *args], capture_output=True, text=True, encoding="utf-8")
        self.assertNotIn("Traceback", r.stdout + r.stderr, args)
        return r.returncode, r.stdout + r.stderr

    def process_args(self, actions=None):
        """把目前 PR 檢出資料夾裡的交付交給 process-pr 的命令列參數。"""
        e = self.e
        pr = os.path.join(e.root, "pr.json")
        S.jsave(pr, e.pr_json)
        return ["process-pr", "--repo", e.repo, "--now", e.now, "--pr-json", pr, "--pr-dir", e.pr, "--work", e.work,
                "--result", os.path.join(e.root, "result.json"), "--actions", actions or os.path.join(e.root, "actions.json")]

    def test_B01_B05_one_command_no_stale_result(self):
        e = self.e
        e.set_state(last_round="T9001")
        self.to("C")
        old = e.deliver("C", apply=False)                               # 交付是對的，先驗一次看結果
        self.assertEqual(old["verdict"], "pass")
        for gone in ("validate-pr", "apply-result"):                    # 沒有「先驗、之後再拿結果來套用」的入口
            self.assertEqual(self.cli(gone, "--repo", e.repo, "--now", e.now)[0], 2)
        d = e.path("word/T9002.json")                                   # D0048 B05：輪次檔的位置變成一個資料夾
        os.remove(d)
        os.makedirs(d)
        with open(os.path.join(d, "README.md"), "w", encoding="utf-8") as f:
            f.write("fixture\n")
        code, text = self.cli(*self.process_args())                     # 處理這個 PR：用的是現在的資料，不是舊結果
        self.assertEqual(code, 0, text)
        self.assertIn("verdict=halt", text)
        self.check(stage="C", status="stopped", pause_reason="tool_error")
        self.assertFalse(e.exists("word/T9001F.json"))
        self.assertEqual(E.jread(os.path.join(e.root, "result.json"))["halt"], "tool_error")
        shutil.rmtree(d)
        e.human("continue")
        self.touch("de_used_emoji.txt")                                 # D0046 B01：emoji 清單變了
        res, act = S.process_pr(e.repo, e.pr_json, e.pr, e.work, e.tick())
        self.assertEqual(res["verdict"], "noncount", res["reasons"])    # p_check_id 對不上，不會定稿
        self.assertTrue(act["close_pr"])
        self.check(stage="C", noncount_streak=1)
        self.assertFalse(e.exists("word/T9001F.json"))

    def test_B01_process_pr_validates_and_applies_in_one_go(self):
        e = self.e
        out, rep = e.good("A")
        e.tick(5)
        e.put({"word/T9001A.json": out, "word_log/T9001A_done.md": rep})
        pr = {"number": 7, "head_repo": "o/r", "base_repo": "o/r", "head_sha": "a" * 40,
              "files": ["word/T9001A.json", "word_log/T9001A_done.md"]}
        result, actions = os.path.join(e.root, "r.json"), os.path.join(e.root, "a.json")
        res, act = S.process_pr(e.repo, pr, e.pr, e.work, e.now, actions_path=actions, result_path=result)
        self.assertEqual((res["verdict"], act["close_pr"], act["wake"]["actor"]), ("pass", True, "codex"))
        self.assertEqual((E.jread(result)["verdict"], E.jread(actions)["pr"]), ("pass", 7))
        self.check(stage="B", status="waiting")
        self.assertEqual(e.text("metrics/de_prs.csv"),
                         "round,stage,pr,head_sha,verdict,at\n" + f"T9001,A,7,{'a' * 40},pass,{e.now}\n")

    def test_B02_any_write_failure_rolls_everything_back(self):
        e = self.e
        e.set_state(last_round="T9001")
        self.to("C")
        res = e.deliver("C", apply=False)
        before = e.snapshot()
        points = [(S, "jsave", 1)] + [(R, "append_lines", k) for k in range(1, 7)] + [(S, "write_bytes", k) for k in range(1, 5)]
        for mod, name, k in points:
            with mock.patch.object(mod, name, failing(getattr(mod, name), k)):
                with self.assertRaises(OSError, msg=(name, k)):
                    e.apply(res)
            self.assertEqual(e.snapshot(), before, (name, k))           # 包含 state.json、jobs.md、附加到一半的檔
            self.assertFalse(e.exists(S.TX_DIR), (name, k))
        e.apply(res)                                                    # 同一個工作目錄、同一份結果重試
        self.check(status="done")
        ids = [json.loads(x)["id"] for x in e.text("word_log/de_doubts.jsonl").splitlines()]
        self.assertEqual(ids, ["T9001-d001", "T9001-d002"])             # 疑義只有一份
        self.assertEqual(len(e.text("metrics/de_rounds.csv").splitlines()), 2)
        self.assertEqual(len(e.text("metrics/de_files.csv").splitlines()), 14)
        self.assertEqual(e.jobs().count("整輪正確"), 1)
        self.assertEqual(e.text("de_used_emoji.txt").count("(Haus)"), 1)

    def test_B02_actions_file_failure_keeps_state(self):
        e = self.e
        e.deliver("A", apply=False)
        actions = os.path.join(e.root, "actions.json")
        os.makedirs(actions)                                            # actions.json 寫不出來
        cmd = [sys.executable, "-I", STEWARD] + self.process_args(actions)
        before = e.snapshot()
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(e.snapshot(), before)                          # 結束碼 2：state.json 沒有推進
        self.check(stage="A")
        os.rmdir(actions)
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        act = E.jread(actions)
        self.assertEqual((act["refused"], act["close_pr"], act["wake"]["actor"]), (None, True, "codex"))
        self.check(stage="B")
        for fn in (lambda p: S.human_action(e.repo, e.tick(), "continue", actions_path=p),
                   lambda p: S.on_timeout(e.repo, S.add_hours(self.st()["deadline_at"], 1), actions_path=p)):
            os.makedirs(actions + ".d")
            before = e.snapshot()
            with self.assertRaises(OSError):
                fn(actions + ".d")
            self.assertEqual(e.snapshot(), before)
            os.rmdir(actions + ".d")
            self.assertIsNotNone(fn(actions)["commit_message"])
            self.assertEqual(E.jread(actions)["wake"]["actor"], "codex")

    def test_B06_after_forced_interruption_every_entry_refuses(self):
        e = self.e
        e.set_state(last_round="T9001")
        self.to("C")
        res = e.deliver("C", apply=False)
        committed = os.path.join(e.root, "committed")                   # 已提交的版本（丟棄工作目錄之後從這裡重來）
        shutil.copytree(e.repo, committed)
        with mock.patch.object(S, "jsave", failing(S.jsave, 1)), \
                mock.patch.object(S, "_tx_undo", side_effect=OSError("模擬被強制結束：來不及還原")):
            with self.assertRaises(OSError):
                e.apply(res)
        self.assertTrue(e.exists(S.TX_DIR + "/journal.json"))
        dirty = e.snapshot()
        self.assertIn("word/T9001F.json", dirty)                        # 工作目錄寫到一半
        for fn in (lambda: S.on_timeout(e.repo, e.tick(1)), lambda: S.on_resume_due(e.repo, e.tick(1)),
                   lambda: S.pause_for(e.repo, e.tick(1), "round_4h"), lambda: e.human("continue"),
                   lambda: e.human("redo", stage="A"), lambda: S.record_issue(e.repo, e.tick(1), 5),
                   lambda: S.process_pr(e.repo, e.pr_json, e.pr, e.work, e.tick(1)), lambda: e.apply(res)):
            with self.assertRaises(S.Fatal):                            # 每個入口都拒絕，不會悄悄接著用
                fn()
        self.assertEqual(e.snapshot(), dirty)
        code, text = self.cli(*self.process_args())
        self.assertEqual(code, 2, text)
        self.assertIn("強制中斷", text)
        self.assertFalse(os.path.exists(os.path.join(e.root, "actions.json")))
        shutil.rmtree(e.repo)                                           # 照運作假設：丟棄工作目錄，從已提交的版本重來
        shutil.copytree(committed, e.repo)
        res2, act = S.process_pr(e.repo, e.pr_json, e.pr, e.work, e.tick(1))
        self.assertEqual((res2["verdict"], act["refused"]), ("pass", None))
        self.check(status="done")
        self.assertEqual(len(e.text("word_log/de_doubts.jsonl").splitlines()), 2)
        os.makedirs(e.path(S.TX_DIR))                                   # 沒有 journal.json 的空殼：清掉就好，不擋
        self.assertEqual(S.on_timeout(e.repo, e.tick(1)), S.new_actions())
        self.assertFalse(e.exists(S.TX_DIR))

    def test_B06_killed_before_the_commit_point(self):
        e = self.e                                                      # D0048 的重現：actions 寫好、還沒過提交點就被結束
        res = e.deliver("A", apply=False)
        actions = os.path.join(e.root, "actions.json")
        pid = os.fork()
        if pid == 0:
            remove = os.remove

            def interrupt(path, *a, **kw):
                if os.path.basename(path) == "journal.json":
                    os._exit(91)
                return remove(path, *a, **kw)
            with mock.patch.object(S.os, "remove", interrupt):
                S._apply_result(e.repo, res, e.pr, e.work, e.now, actions)
            os._exit(0)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 91)
        self.assertTrue(os.path.exists(actions))                        # 留下的 actions 是那次沒做完的，照假設 2 不能用
        with self.assertRaises(S.Fatal):                                # 之後沒有任何一次執行會接著做下去
            S.process_pr(e.repo, e.pr_json, e.pr, e.work, e.now)
        code, text = self.cli(*self.process_args(os.path.join(e.root, "actions2.json")))
        self.assertEqual(code, 2, text)
        self.assertFalse(os.path.exists(os.path.join(e.root, "actions2.json")))

    def test_B02_redo_is_rolled_back_too(self):
        e = self.e
        self.to("C")
        before = e.snapshot()
        with mock.patch.object(S, "jsave", failing(S.jsave, 1)):
            with self.assertRaises(OSError):
                e.human("redo", stage="A")
        self.assertEqual(e.snapshot(), before)                          # 搬走的檔搬回來了
        e.human("redo", stage="A")
        self.check(stage="A", attempt=2)
        e.human("redo", stage="A")                                      # 連按兩次也不會蓋掉上一次搬走的檔
        self.assertEqual(len([d for d in os.listdir(e.path("attempts")) if "rollback" in d]), 1)

    def test_B03_round_file_id_must_match_state(self):
        e = self.e
        p = e.path("word/T9001.json")
        good = E.read(p)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(good.replace('"T9001"', '"T9002"', 1))              # 檔名是 T9001，裡面寫 T9002
        _, rep = e.good("A")
        res = e.deliver("A", rep=rep.replace("T9001", "T9002"))
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "tool_error"), res["reasons"])
        self.assertEqual(res["commands"], [])                           # 一支檢查都還沒跑就停
        self.check(stage="A", status="stopped", pause_reason="tool_error")
        self.assertFalse(e.exists("word_log/T9001A_done.md"))
        e.human("continue")                                             # 輪次檔沒修好：維持停止
        self.check(status="stopped", pause_reason="no_round_file")
        self.assertIsNone(e.act["wake"])
        e.human("redo", stage="A")
        self.check(status="stopped", pause_reason="no_round_file")
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(good)
        e.human("continue")
        self.check(status="waiting")
        self.assertEqual(e.deliver("A")["verdict"], "pass")
        self.assertTrue(e.text("word_log/T9001A_done.md").startswith("ROUND: T9001\n"))

    def test_B03_next_round_and_last_round_files_are_checked(self):
        e = self.e
        with open(e.path("word/T9002.json"), "w", encoding="utf-8", newline="") as f:
            f.write(E.read(E.fixture("T9002", "T9002.json")).replace('"T9002"', '"T9009"', 1))
        with self.assertRaises(S.Fatal):
            e.human("continue", last_round="T9002")
        e.run_round()
        self.check(round="T9002", stage="A", status="stopped", pause_reason="no_round_file", last_ok_round="T9001")
        self.assertIsNone(e.act["wake"])

    def test_B04_replayed_delivery_is_counted_once(self):
        e = self.e
        _, rep = e.good("A")
        res = e.deliver("A", rep=rep.replace("AGENT: claude", "AGENT: codex"))
        self.assertEqual(res["verdict"], "noncount")
        self.check(noncount_streak=1)
        for _ in range(3):                                              # 狀態已推送、PR 還沒關：同一個事件重播
            again = S._validate_pr(e.repo, e.pr_json, e.pr, e.work, e.tick())
            self.assertEqual(again["verdict"], "drop", again["reasons"])
            act = S._apply_result(e.repo, again, e.pr, e.work, e.now)
            self.assertTrue(act["close_pr"])                            # 只補關 PR
            self.assertIsNone(act["wake"])
        self.check(noncount_streak=1, status="waiting", attempt=1, pause_level=0)
        self.assertEqual(self.st()["round_stats"]["dispatches"], 2)
        rows = e.text("metrics/de_prs.csv").splitlines()                # 判定只記一筆，重播不再記
        self.assertEqual((rows[0], len(rows)), ("round,stage,pr,head_sha,verdict,at", 2))
        self.assertTrue(rows[1].startswith(f"T9001,A,{e.pr_json['number']},{e.pr_json['head_sha']},noncount,"))
        e.pr_json["head_sha"] = "f" * 40                                # 同一個 PR 推了新的 commit：是新的交付，照常計數
        again = S._validate_pr(e.repo, e.pr_json, e.pr, e.work, e.tick())
        self.assertEqual(again["verdict"], "noncount")
        S._apply_result(e.repo, again, e.pr, e.work, e.now)
        self.check(noncount_streak=2)

    def test_B04_replayed_failure_without_report_is_counted_once(self):
        e = self.e
        res = e.deliver("A", rep=None)                                  # 缺回報檔：沒有 ATTEMPT 可以比
        self.assertEqual((res["verdict"], [x["rule"] for x in res["errors"]]), ("fail", ["G2"]))
        self.check(attempt=2, tries=2)
        again = S._validate_pr(e.repo, e.pr_json, e.pr, e.work, e.tick())
        self.assertEqual(again["verdict"], "drop")
        S._apply_result(e.repo, again, e.pr, e.work, e.now)
        self.check(attempt=2, tries=2)
        old = dict(e.pr_json)
        e.human("redo", stage="A")                                      # redo、換輪都不清：判定過就是判定過
        self.assertEqual(S._validate_pr(e.repo, old, e.pr, e.work, e.tick())["verdict"], "drop")
        e.run_round()
        self.check(round="T9002", stage="A")
        self.assertEqual(S._validate_pr(e.repo, old, e.pr, e.work, e.tick())["verdict"], "drop")
        self.assertNotIn("handled", self.st()["round_ctx"])             # 不放在 state.json 裡（不會越來越大）

    def test_B07_early_delivery_stays_rejected_after_round_change(self):
        e = self.e                                                      # D0048 的重現
        files = dict(zip(S.paths("T9002", "A"), e.good("A", rid="T9002", attempt=1)))
        first = e.validate(files)                                       # 還在 T9001 就交了 T9002 的 A
        early = dict(e.pr_json)
        self.assertEqual(first["verdict"], "noncount")
        self.assertTrue(e.apply(first)["close_pr"])
        self.assertEqual(e.run_round(), ["pass"] * 3)
        self.check(round="T9002", stage="A", attempt=1)
        e.put(files)
        again = S._validate_pr(e.repo, early, e.pr, e.work, e.tick())   # 換輪之後同一個 PR 的同一版重播
        self.assertEqual(again["verdict"], "drop", again["reasons"])
        act = S._apply_result(e.repo, again, e.pr, e.work, e.now)
        self.assertTrue(act["close_pr"])
        self.assertIsNone(act["wake"])
        self.check(round="T9002", stage="A", attempt=1, noncount_streak=0)
        self.assertEqual(e.validate(files)["verdict"], "pass")          # 新的 PR（或推了新的 commit）才會再被看
        e.apply()
        self.check(stage="B")

    def test_B04_replayed_held_pr_is_left_open(self):
        e = self.e
        self.fake({"check_A": "code2"})
        res = e.deliver("A")
        self.real()
        self.check(status="stopped", held_pr=res["pr"])
        before = e.snapshot()
        again = S._validate_pr(e.repo, e.pr_json, e.pr, e.work, e.tick())     # 同一個事件重播：PR 要留著
        self.assertEqual(again["verdict"], "ignored")
        self.assertEqual(S._apply_result(e.repo, again, e.pr, e.work, e.now), S.new_actions(res["pr"]))
        self.assertEqual(e.snapshot(), before)
        self.assertEqual(e.deliver("A")["verdict"], "drop")             # 別的 PR 在停止時照樣當過期
        e.human("continue")
        self.assertNotIn(f",{res['pr']},", e.text("metrics/de_prs.csv"))   # 留著的 PR 不記成判定過


# ---------- F 後寫檔（10） ----------

class AfterF(unittest.TestCase):
    def test_baseline_eight_files(self):
        e = E.Env()
        self.addCleanup(e.close)
        E.scenario_54(e)
        self.assertEqual(e.state()["status"], "done")
        for rel in E.BASELINE_FILES:
            with open(os.path.join(E.EXPECTED, rel.replace("/", "__")), "rb") as f:
                want = f.read()
            with open(e.path(rel), "rb") as f:
                self.assertEqual(f.read(), want, f"{rel} 和基準檔不同（規則檔或基準改了就跑 tests/regen_segment3a.py）")

    def test_files_csv_matches_real_files(self):
        e = E.Env()
        self.addCleanup(e.close)
        e.run_round()
        rows = [r.split(",") for r in e.text("metrics/de_files.csv").splitlines()]
        self.assertEqual(rows[0], R.FILES_HEADER)
        self.assertEqual(len(rows) - 1, 13)
        for rid, rel, sha, size, at in rows[1:]:
            self.assertEqual((rid, sha, int(size)), ("T9001", S.sha256_file(e.path(rel)), os.path.getsize(e.path(rel))), rel)

    def test_doubts_follow_f_check_for_d_source(self):
        recs = [{"seq": 1, "word": "Haus"}, {"seq": 2, "word": "Hund"}, {"seq": 3, "word": "Katze"}]
        pc = {"doubts": [
            {"id": "d001", "word": "Haus", "path": "given.plural", "given": "Häuser", "suggest": None,
             "from": [{"by": "D", "reason": "P 有、F 沒有"}]},
            {"id": "d002", "word": "Hund", "path": "given.gender", "given": ["m"], "suggest": ["n"],
             "from": [{"by": "A", "reason": "A 的疑問", "suggest": ["n"]}, {"by": "D", "reason": "舊的 D"}]},
            {"id": "d003", "word": "Katze", "path": "given.plural", "given": "Katzen", "suggest": None,
             "from": [{"by": "B", "reason": "B 的疑問"}, {"by": "D", "reason": "P 的 D"}]}]}
        fc = {"doubts": [
            {"word": "Katze", "path": "given.plural", "given": "Katzen", "suggest": None, "from": [{"by": "D", "reason": "F 的 D"}]},
            {"word": "Katze", "path": "given.gender", "given": ["f"], "suggest": None, "from": [{"by": "D", "reason": "新的二"}]},
            {"word": "Haus", "path": "given.gender", "given": ["n"], "suggest": None, "from": [{"by": "D", "reason": "新的一"}]}]}
        c = {"doubt_views": [{"id": "d002", "view": "unsure", "reason": "再查"}, {"id": "d009", "view": "agree", "reason": "x"}]}
        got = [json.loads(x) for x in R.doubt_lines("W0001", recs, pc, fc, c)]
        self.assertEqual([d["id"] for d in got], ["W0001-d002", "W0001-d003", "W0001-d004", "W0001-d005"])   # d001 整筆丟掉
        self.assertEqual(got[0]["from"], [{"by": "A", "reason": "A 的疑問"}])                                # 舊的 D 丟掉
        self.assertEqual(got[0]["views"], [{"by": "C", "view": "unsure", "reason": "再查"}])
        self.assertEqual(got[1]["from"], [{"by": "B", "reason": "B 的疑問"}, {"by": "D", "reason": "F 的 D"}])   # D 以 F 為準
        self.assertEqual([(d["word"], d["path"]) for d in got[2:]], [("Haus", "given.gender"), ("Katze", "given.gender")])
        self.assertEqual(list(got[2]), ["id", "round", "word", "path", "given", "suggest", "from", "views", "status"])
        self.assertTrue(all(d["status"] == "open" and d["round"] == "W0001" for d in got))

    def test_pending_five_reasons_one_line_per_word(self):
        recs = [{"word": w} for w in "abcdefg"]
        a = [{"word": "a", "senses": []}, {"word": "b", "error": "待補：截斷"}, {"word": "c", "error": "待補：A 檢查未通過"},
             {"word": "d", "error": "A 自己說不會"}, {"word": "e", "senses": []}, {"word": "f", "senses": []},
             {"word": "g", "error": "A 自己說不會"}]
        ctx = {"a_cut": ["b"], "a_placeholders": {"c": "sigc"}, "keep_a": ["e"], "placeholder_f": ["f", "g"],
               "rescue_sig": {"e": "sige", "f": "sigf"}}
        got = [json.loads(x) for x in R.pending_lines("W0001", recs, a, ctx)]
        self.assertEqual([(d["word"], d["stage"], d["reason"], d["signature"]) for d in got],
                         [("b", "A", "truncated", None), ("c", "A", "a_content", "sigc"), ("d", "A", "a_error", None),
                          ("e", "F", "f_keep_a", "sige"), ("f", "F", "f_placeholder", "sigf"),
                          ("g", "F", "f_placeholder", None)])           # g：F 的原因蓋過 A 的，一個字只有一筆
        self.assertTrue(all(d["rerun"] is None and d["result"] is None and d["reason"] in R.PENDING_REASONS for d in got))
        self.assertEqual(list(got[0]), ["word", "round", "stage", "reason", "signature", "rerun", "result"])

    def test_emoji_additions(self):
        old = "🍎(Apfel)\n▶️(anfangen)\n"
        f = [{"word": "a", "emoji": "🍎"}, {"word": "b", "emoji": "▶"}, {"word": "c", "emoji": "🏠"},
             {"word": "d", "emoji": "🏠"}, {"word": "e", "emoji": None}, {"word": "f", "error": "待補"},
             {"word": "g", "emoji": "❤️"}]
        self.assertEqual(R.emoji_additions(old, f), ["🏠(c)", "❤️(g)"])   # 已有的不加（不看變體選擇符）；同輪共用只記第一個

    def test_field_rows(self):
        a = [{"word": "w1", "senses": [{"pos": "n.", "zh": ["一"], "plural": "x"}], "topics": ["t"], "emoji": None},
             {"word": "w2", "senses": [{"pos": "v.", "zh": ["二"], "forms": {"pres3": "a", "pret": "b"}}], "topics": ["t"], "emoji": "x"},
             {"word": "w3", "senses": [{"pos": "n.", "zh": ["三"]}], "topics": ["t"], "emoji": None},
             {"word": "w4", "error": "待補"}, {"word": "w5", "senses": [], "topics": [], "emoji": None}]
        f = [{"word": "w1", "senses": [{"pos": "n.", "zh": ["一", "壹"], "note": "新增"}], "topics": ["t"], "emoji": None},
             {"word": "w2", "senses": [{"pos": "v.", "zh": ["二"], "forms": {"pres3": "a", "pret": "c"}}], "topics": ["t"], "emoji": "x"},
             {"word": "w3", "senses": [{"pos": "adj.", "zh": ["參"]}], "topics": ["t"], "emoji": None},
             {"word": "w4", "error": "待補"}, {"word": "w5", "senses": [], "topics": [], "emoji": None}]
        rows = {r[1]: r[2:] for r in R.field_rows("W0001", a, f, {"w3"}, {"w5"})}
        self.assertEqual(rows["senses.zh"], [2, 1, "0.5000"])
        self.assertEqual(rows["senses.note"], [1, 1, "1.0000"])         # 新增
        self.assertEqual(rows["senses.plural"], [0, 1, ""])             # 刪除
        self.assertEqual(rows["senses.forms.pret"], [1, 1, "1.0000"])
        self.assertEqual(rows["senses.forms.pres3"], [1, 0, "0.0000"])
        self.assertEqual(rows["topics"], [2, 0, "0.0000"])
        self.assertEqual([rows[k][:2] for k in R.SPECIAL_FIELDS], [[1, 1], [1, 1], [1, 1]])
        names = [r[1] for r in R.field_rows("W0001", a, f, {"w3"}, {"w5"})]
        self.assertEqual(names[-3:], list(R.SPECIAL_FIELDS))
        self.assertEqual(names[:2], ["emoji", "topics"])

    def test_rounds_row_and_b_stats(self):
        rs = S.new_round_stats(E.T0)
        row = R.rounds_row("W0001", rs, E.T0, 0)
        self.assertEqual(len(row), len(R.ROUNDS_HEADER))
        self.assertEqual(len(R.ROUNDS_HEADER), 42)
        words = [f"w{i}" for i in range(30)]
        p = {"senses_replaced": 1, "rows": [
            {"word": "w0", "status": "applied", "severity": "high"}, {"word": "w1", "status": "conflict", "severity": "low"},
            {"word": "w26", "status": "noop", "severity": "medium"}, {"word": "w27", "status": "uncertain", "severity": "uncertain"},
            {"word": "w28", "status": "invalid", "severity": "low"}, {"word": "(整體)", "status": "invalid", "severity": None},
            {"word": "w29", "status": "given", "severity": "low"}]}
        b = R.b_stats(p, words)
        self.assertEqual([b[k] for k in ("b_high", "b_medium", "b_low", "b_uncertain", "b_invalid", "b_conflict", "b_band_issues")],
                         [1, 1, 2, 1, 2, 1, "2/3"])

    def test_append_helpers(self):
        e = E.Env(start=False)
        self.addCleanup(e.close)
        p = e.path("x/a.jsonl")
        self.assertEqual(R.append_lines(p, []), 0)
        self.assertFalse(os.path.exists(p))
        R.append_lines(p, ["一"])
        with open(p, "ab") as f:
            f.write("沒有換行".encode("utf-8"))
        R.append_lines(p, ["二"])
        self.assertEqual(E.read(p), "一\n沒有換行\n二\n")
        c = e.path("x/a.csv")
        R.append_csv(c, ["h1", "h2"], R.csv_lines([[1, "a,b"]]))
        R.append_csv(c, ["h1", "h2"], R.csv_lines([[2, 'q"q']]))
        self.assertEqual(E.read(c), 'h1,h2\n1,"a,b"\n2,"q""q"\n')

    def test_doubts_and_pending_only_written_when_round_finishes(self):
        e = E.Env()
        self.addCleanup(e.close)
        e.deliver("A", out=E.a_with_bad([17]))
        e.deliver("A", out=E.a_with_bad([17]))
        e.deliver("A", out=E.a_with_bad([17]))                          # 第 3 次：und 換佔位
        e.deliver("B")
        self.assertFalse(e.exists("word_log/de_pending.jsonl"))         # 一輪沒做完之前看不到這一輪的東西
        self.assertFalse(e.exists("word_log/de_doubts.jsonl"))
        e.human("redo", stage="A")                                      # 中途 redo 不會留下要清的舊紀錄
        e.deliver("A")
        e.deliver("B")
        e.deliver("C")
        self.assertFalse(e.exists("word_log/de_pending.jsonl"))
        self.assertEqual(len(e.text("word_log/de_doubts.jsonl").splitlines()), 2)

    def test_check_report_md(self):
        md = R.check_report_md("W0001", "A", 2, 2, [{"src": "A 檢查", "rule": "S2b", "word": "Haus", "path": "", "msg": "缺鍵"}],
                               [{"src": "回報檔", "rule": "RW1", "word": "(整體)", "path": "", "msg": "缺 MODEL"}], ["說明"])
        self.assertEqual(md, "# 檢查報告 W0001-A（ATTEMPT 2，第 2 次嘗試）\n\n- 說明\n\n## 必修（ERROR）\n\n"
                             "- [A 檢查] S2b Haus ：缺鍵\n\n## 參考（WARN）\n\n- [回報檔] RW1 (整體) ：缺 MODEL\n")


# ---------- 不當掉（6） ----------

class NoCrash(Base):
    def cli(self, *args):
        r = subprocess.run([sys.executable, "-I", STEWARD, *args], capture_output=True, text=True, encoding="utf-8")
        self.assertNotIn("Traceback", r.stdout + r.stderr, args)
        return r.returncode, r.stdout + r.stderr

    def tmp(self, name, data=None):
        p = os.path.join(self.e.root, name)
        if data is not None:
            with open(p, "w", encoding="utf-8") as f:
                f.write(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False))
        return p

    def test_cli_full_stage_through_subprocess(self):
        e = self.e
        out, rep = e.good("A")
        e.put({"word/T9001A.json": out, "word_log/T9001A_done.md": rep})
        pr = self.tmp("pr.json", {"number": 5, "head_repo": "o/r", "base_repo": "o/r", "head_sha": "c" * 40,
                                  "files": ["word/T9001A.json", "word_log/T9001A_done.md"]})
        now = e.tick()
        code, text = self.cli("process-pr", "--repo", e.repo, "--now", now, "--pr-json", pr, "--pr-dir", e.pr,
                              "--work", e.work, "--result", self.tmp("res.json"), "--actions", self.tmp("act.json"))
        self.assertEqual(code, 0, text)
        self.assertIn("verdict=pass", text)
        self.assertEqual(E.jread(self.tmp("res.json"))["verdict"], "pass")
        act = E.jread(self.tmp("act.json"))
        self.assertEqual((act["pr"], act["close_pr"], act["wake"]["actor"]), (5, True, "codex"))
        self.assertIn("PR #5", act["commit_message"])
        self.check(stage="B", status="waiting")
        code, text = self.cli("human-action", "--repo", e.repo, "--now", e.tick(), "--action", "redo", "--stage", "A",
                              "--note", "測試", "--actions", self.tmp("act.json"))
        self.assertEqual(code, 0, text)
        self.check(stage="A", attempt=2)
        self.assertEqual(self.cli("record-issue", "--repo", e.repo, "--now", e.tick(), "--number", "12")[0], 0)
        self.check(open_issue=12)
        d = os.path.join(e.root, "new")
        os.makedirs(d)
        self.assertEqual(self.cli("init", "--repo", d, "--now", e.now, "--round", "W0001", "--last-round", "W0003")[0], 0)
        self.assertEqual(S.load_state(d)["status"], "stopped")
        self.assertEqual(self.cli("init", "--repo", d, "--now", e.now, "--round", "W0001", "--last-round", "W0003")[0], 2)

    def test_cli_bad_inputs_exit_2_without_traceback(self):
        e = self.e
        act, res, pr = self.tmp("act.json"), self.tmp("res.json"), self.tmp("pr.json", {"files": "x"})
        now = e.tick()
        before = e.snapshot()

        def proc(now_=now, pr_=pr):
            return ("process-pr", "--repo", e.repo, "--now", now_, "--pr-json", pr_, "--pr-dir", e.pr, "--work", e.work,
                    "--result", res, "--actions", act)
        cases = [
            proc(), proc(pr_=self.tmp("沒有.json")), proc(now_="昨天"), proc(now_="2026-11-23T10:00:00"),
            proc(pr_=self.tmp("壞.json", "{")), proc(pr_=self.tmp("pr2.json", {"number": 5, "files": []})),   # 沒有 head_sha
            proc()[:-2],                                                 # 少了 --actions
            ("human-action", "--repo", e.repo, "--now", now, "--action", "skip", "--actions", act),
            ("human-action", "--repo", e.repo, "--now", now, "--action", "redo", "--actions", act),
            ("human-action", "--repo", e.repo, "--now", now, "--action", "continue", "--last-round", "X1", "--actions", act),
            ("record-issue", "--repo", e.repo, "--now", now, "--number", "abc"),
            ("validate-pr", "--repo", e.repo, "--now", now), ("apply-result", "--repo", e.repo, "--now", now),
            ("process-pr",), ("沒有這個命令",), ()]
        for args in cases:
            code, text = self.cli(*args)
            self.assertEqual(code, 2, (args[:1], text))
        self.assertEqual(e.snapshot(), before)
        self.assertFalse(os.path.exists(act))

    def test_broken_state_json(self):
        e = self.e
        good = e.state()
        act = self.tmp("act.json")
        for bad in ("", "{", "[]", json.dumps({k: v for k, v in good.items() if k != "tries"}),
                    json.dumps(dict(good, stage="D")), json.dumps(dict(good, attempt=0)),
                    json.dumps(dict(good, status="done")), json.dumps(dict(good, pause_level=3)),
                    json.dumps(dict(good, round="1"))):
            with open(e.path("state.json"), "w", encoding="utf-8") as f:
                f.write(bad)
            for args in (("human-action", "--repo", e.repo, "--now", e.now, "--action", "continue", "--actions", act),
                         ("record-issue", "--repo", e.repo, "--now", e.now, "--number", "3")):
                self.assertEqual(self.cli(*args)[0], 2, bad[:40])
            self.assertEqual(e.text("state.json"), bad)                 # 讀不懂就不動它
            with self.assertRaises(S.Fatal):
                S.on_timeout(e.repo, e.now)

    def test_apply_failing_halfway_leaves_state_alone(self):
        e = self.e
        res = e.deliver("A", apply=False)
        self.assertEqual(res["verdict"], "pass")
        os.makedirs(e.path("word/T9001A.json"))                         # 讓寫檔寫到一半失敗（目的地被一個資料夾佔住）
        state_before = e.text("state.json")
        outside = {p: S.sha256_file(os.path.join(b, n)) for d in (e.pr, e.work) for b, _, ns in os.walk(d)
                   for n in ns for p in [os.path.join(b, n)]}
        S.jsave(self.tmp("pr.json"), e.pr_json)
        code, text = self.cli("process-pr", "--repo", e.repo, "--now", e.now, "--pr-json", self.tmp("pr.json"),
                              "--pr-dir", e.pr, "--work", e.work, "--result", self.tmp("res.json"),
                              "--actions", self.tmp("act.json"))
        self.assertEqual(code, 2, text)
        self.assertEqual(e.text("state.json"), state_before)            # state.json 沒有被動到
        S.load_state(e.repo)
        self.assertFalse(os.path.exists(self.tmp("act.json")))          # 沒有 actions：外面不會提交
        self.assertEqual(outside, {p: S.sha256_file(p) for p in outside})   # 工作目錄以外沒有變化
        os.rmdir(e.path("word/T9001A.json"))
        e.apply(res)                                                    # 排除後同一份結果可以再套用
        self.check(stage="B")

    def test_garbage_deliveries_never_crash(self):
        rnd = random.Random(20261123)
        e = self.e
        for n in range(60):
            st = e.state()
            if st["status"] in ("stopped", "done") or st["stage"] == "done":
                e.set_state(status="waiting", stage="A", round="T9001", pause_level=0, held_pr=None)
                e.human("redo", stage="A")
                st = e.state()
            stage = st["stage"]
            out, rep = e.good(stage)
            pick = rnd.randrange(8)
            if pick == 0:
                out = out[:rnd.randrange(len(out))]
            elif pick == 1:
                out = bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 400)))
            elif pick == 2:
                rep = rep[:rnd.randrange(len(rep))]
            elif pick == 3:
                rep = bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 200)))
            elif pick == 4:
                out = "[" * 3000
            elif pick == 5:
                rep = rep.replace("---", "```json\n{" * 3, 1)
            elif pick == 6:
                out = out.replace('"', "'", rnd.randrange(1, 9))
            res = e.deliver(stage, out=out, rep=rep)
            self.assertIn(res["verdict"], VERDICTS, (n, pick))
            self.assertNotEqual((res["verdict"], pick in (1, 3, 4)), ("pass", True), (n, pick))
            S.load_state(e.repo)

    def test_internal_error_is_reported_not_raised(self):
        S.run_tool = lambda script, argv: (_ for _ in ()).throw(RuntimeError("假的 bug"))
        e = self.e
        out, rep = e.good("A")
        e.put({"word/T9001A.json": out, "word_log/T9001A_done.md": rep})
        pr = self.tmp("pr.json", {"number": 5, "head_repo": "o/r", "base_repo": "o/r", "head_sha": "d" * 40,
                                  "files": ["word/T9001A.json", "word_log/T9001A_done.md"]})
        old = sys.stderr
        try:
            with open(os.devnull, "w", encoding="utf-8") as sys.stderr:
                code = S.main(["process-pr", "--repo", e.repo, "--now", e.tick(), "--pr-json", pr, "--pr-dir", e.pr,
                               "--work", e.work, "--result", self.tmp("res.json"), "--actions", self.tmp("act.json")])
        finally:
            sys.stderr = old
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(self.tmp("res.json")))


# ---------- --identity-only（3） ----------

class IdentityOnly(Base):
    def run_report(self, text, *extra, attempt=1):
        e = self.e
        p = os.path.join(e.root, "rep.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        j = os.path.join(e.root, "rep.json")
        if os.path.exists(j):
            os.remove(j)
        code, err = S.run_tool("de_validate.py", ["report", p, e.path("word/T9001.json"), "--stage", "A", "--attempt", str(attempt),
                                                  *extra] + S.Tools(e.repo, e.work, "T9001").data + ["--json", j])
        return code, (E.jread(j) if os.path.exists(j) else None), err

    def test_identity_ok_without_norm_a_and_without_content_check(self):
        text = E.report("T9001", "A", 1, block="{壞掉").replace("GATE-A: PASS\n", "")     # 內容是錯的
        code, rep, _ = self.run_report(text, "--identity-only")
        self.assertEqual((code, rep["ok"], rep["fail_class"], rep.get("identity_only"), rep["errors"]), (0, True, None, True, []))
        self.assertEqual(rep["fields"]["ATTEMPT"], "1")

    def test_identity_failures(self):
        code, rep, _ = self.run_report(E.report("T9001", "A", 1, agent="codex"), "--identity-only")
        self.assertEqual((code, rep["ok"], rep["fail_class"]), (1, False, "noncompliant"))
        code, rep, _ = self.run_report(E.report("T9001", "A", 1), "--identity-only", attempt=2)
        self.assertEqual((code, rep["ok"], rep["fail_class"], rep["fields"]["ATTEMPT"]), (1, False, "stale", "1"))
        code, rep, _ = self.run_report(E.report("T9002", "A", 1), "--identity-only")
        self.assertEqual((code, rep["fail_class"]), (1, "stale"))

    def test_without_the_flag_nothing_changed(self):
        code, rep, err = self.run_report(E.report("T9001", "A", 1))
        self.assertEqual((code, rep), (2, None))                        # --stage A 沒有 --a 仍是用法錯誤
        self.assertIn("--a", err)
        self.e.put({"a.json": E.a_text(E.a_lines())})
        code, rep, _ = self.run_report(E.report("T9001", "A", 1), "--a", os.path.join(self.e.pr, "a.json"))
        self.assertEqual((code, rep["ok"], rep.get("identity_only")), (0, True, None))
        self.assertEqual(len(rep["unsure"]), 1)
        code, rep, _ = self.run_report(E.report("T9001", "A", 1, block="{壞掉"), "--a", os.path.join(self.e.pr, "a.json"))
        self.assertEqual((code, rep["fail_class"]), (1, "content"))


# ---------- 隨機事件（5-3） ----------

PLANS = {
    "A": [{}, {}, {}, {"identity": "old"}, {"identity": "new"}, {"identity": "noncompliant"}, {"identity": "content"},
          {"check_A": "fail"}, {"check_A": "fail_b"}, {"check_A": "fail2"}, {"check_A": "fail_file"}, {"norm": "cut1"},
          {"norm": "cut2"}, {"check_A": "fail", "norm": "refused"}, {"report_A": "content"}, {"report_A": "content_b"},
          {"check_A": "code2"}, {"norm": "nojson"}, {"final_A": "fail"}, {"report_A": "garbage"}],
    "B": [{}, {}, {}, {"report_B": "old"}, {"report_B": "new"}, {"report_B": "noncompliant"}, {"report_B": "content"},
          {"b": "file"}, {"b": "file_b"}, {"b": "upstream"}, {"p": "file"}, {"pcheck": "p_mismatch"}, {"b": "code2"},
          {"pcheck": "nojson"}],
    "C": [{}, {}, {}, {"report_C": "old"}, {"report_C": "new"}, {"report_C": "content"}, {"c": "stale"},
          {"c": "structure"}, {"c": "structure_b"}, {"c": "f_only"}, {"c": "f_only", "rescue1": "f_only"},
          {"c": "f_only", "rescue1": "f_only", "rescue2": "f_only"}, {"c": "f_only", "rescue1": "refused"},
          {"c": "f_only_many"}, {"c": "f_only_anon"}, {"c": "upstream"}, {"c": "weird"}, {"check_F": "fail"},
          {"c": "code2"}, {"c": "lie"}],
}


class RandomEvents(unittest.TestCase):
    """固定亂數種子跑 500 次，每次隨機餵一串事件；每一步都檢查 5-3 列的條件。用假的檢查結果（不真的跑檢查程式）。"""
    RUNS, STEPS = 500, 40

    def setUp(self):
        recorded()
        self._real = S.run_tool
        self._limits = (S.DAILY_DISPATCH_LIMIT, S.ROUND_GAP_MINUTES)
        S.DAILY_DISPATCH_LIMIT = 15                                   # 調小才碰得到每日上限
        self.addCleanup(self.restore)

    def restore(self):
        S.run_tool = self._real
        S.DAILY_DISPATCH_LIMIT, S.ROUND_GAP_MINUTES = self._limits

    def new_env(self, rnd):
        e = E.Env(("T9001",), last_round="T9003", start=False)
        text = E.read(E.fixture("T9001", "T9001.json"))
        for rid in ("T9002", "T9003")[:rnd.choice((1, 2, 2))]:           # 有時候最後一輪的輪次檔不存在
            with open(e.path(f"word/{rid}.json"), "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace('"round":"T9001"', f'"round":"{rid}"', 1))   # 字照舊，只換輪次編號
        return e

    def deliver(self, e, rnd, st, plan=None, stage=None):
        stage = stage or st["stage"]
        stage = stage if stage in "ABC" else "A"
        rid = st["round"] if rnd.random() < 0.93 else rnd.choice(("T9001", "T9002", "T9003"))
        if rnd.random() < 0.07:
            stage = rnd.choice("ABC")
        o, r = S.paths(rid, stage)
        files = {o: _REC["C_text"], r: "（假的回報檔）\n"}
        if rnd.random() < 0.06:
            files[rnd.choice((o, r))] = None
        if rnd.random() < 0.03:
            files["scripts/x.py"] = "x"
        S.run_tool = Fake(e, plan if plan is not None else rnd.choice(PLANS[stage]))
        e.tick(rnd.choice((1, 5, 30)))
        res = e.validate(files, head_repo="o/r" if rnd.random() < 0.97 else "x/fork")
        return res, e.apply()

    def step(self, e, rnd, st):
        """回傳 (事件名稱, actions)。"""
        ev = rnd.choices(("deliver", "timeout", "resume", "continue", "redo", "pause4h", "clock"),
                         (60, 10, 8, 6, 5, 3, 8))[0]
        if ev == "deliver":
            return ev, self.deliver(e, rnd, st)[1]
        if ev == "timeout":
            if st["status"] == "waiting" and st["deadline_at"]:
                e.now = S.add_hours(st["deadline_at"], 0.5)
            return ev, S.on_timeout(e.repo, e.tick(1))
        if ev == "resume":
            if st["status"] == "paused" and st["paused_until"]:
                e.now = st["paused_until"]
            return ev, S.on_resume_due(e.repo, e.tick(1))
        if ev == "clock":
            return ev, S.on_resume_due(e.repo, e.tick(rnd.choice((10, 120, 900))))
        if ev == "pause4h":
            return ev, S.pause_for(e.repo, e.tick(1), "round_4h")
        try:
            if ev == "continue":
                return ev, e.human("continue", **({"last_round": "T9003"} if rnd.random() < 0.1 else {}))
            return ev, e.human("redo", stage=rnd.choice("ABC"))
        except S.Fatal:
            return ev + "（拒絕）", None

    def check_step(self, e, ev, act, before, seen, tag):
        st = S.load_state(e.repo)                                       # 讀得回來、欄位齊全、值合法（load_state 會驗）
        self.assertEqual(sorted(st), sorted(S.STATE_KEYS + S.OPTIONAL_STATE_KEYS), tag)
        self.assertNotIn("batch", S.R.load_json(os.path.join(e.repo, "state.json")), tag)   # 單字管線不寫 batch
        self.assertIn(st["pause_level"], (0, 1, 2), tag)
        self.assertIn(st["status"], ("waiting", "paused", "stopped", "done"), tag)
        if act is not None:
            self.assertEqual(sorted(act), sorted(S.new_actions()), tag)   # 每個事件都有 actions
        human = ev in ("continue", "redo")
        key = (st["round"], st["stage"])
        self.assertGreaterEqual(st["attempt"], seen.get(key, 0), tag)    # attempt 不變小（換階段、換輪除外；redo 也不行）
        seen[key] = st["attempt"]
        if before["status"] in ("stopped", "done") and not human:        # 停止或完成之後，除了人工動作沒有派工
            self.assertEqual((st["status"], st["daily_dispatch"], st["round_stats"]["dispatches"]),
                             (before["status"], before["daily_dispatch"], before["round_stats"]["dispatches"]), tag)
            self.assertIsNone((act or {}).get("wake"), tag)
        if st["status"] != "waiting":
            self.assertIsNone((act or {}).get("wake"), tag)
        if st["status"] == "paused":
            self.assertIsNotNone(st["paused_until"], tag)
        if st["status"] == "stopped":
            self.assertEqual(st["pause_level"], 2, tag)
        return st

    def test_random_event_sequences(self):
        for seed in range(self.RUNS):
            rnd = random.Random(seed)
            e = self.new_env(rnd)
            seen, extra_round, extra_day, day = {}, 0, 0, None
            before = S.load_state(e.repo)
            try:
                for n in range(self.STEPS):
                    ev, act = self.step(e, rnd, before)
                    tag = f"seed {seed} step {n} {ev}"
                    st = self.check_step(e, ev, act, before, seen, tag)
                    # 派工次數的上限：一輪 12 加上恢復與 continue 的次數；每日上限加上 continue 的次數
                    if st["round"] != before["round"] or ev == "redo":
                        extra_round = 0
                    if st["daily_date"] != day:
                        day, extra_day = st["daily_date"], 0
                    grew = st["round_stats"]["dispatches"] > before["round_stats"]["dispatches"] or \
                        st["daily_dispatch"] > before["daily_dispatch"]
                    if ev == "continue" and grew:
                        extra_round += 1
                        extra_day += 1
                    elif ev in ("resume", "clock") and grew:
                        extra_round += 1
                    self.assertLessEqual(st["round_stats"]["dispatches"], S.ROUND_DISPATCH_LIMIT + extra_round, tag)
                    self.assertLessEqual(st["daily_dispatch"], S.DAILY_DISPATCH_LIMIT + extra_day, tag)
                    before = st
            finally:
                e.close()

    def test_no_endless_redispatch(self):
        """只餵交付與逾時（沒有人工動作、沒有到期恢復）：同一個階段在有限步之內一定離開 waiting，或往下一個階段走。"""
        bound = S.ROUND_DISPATCH_LIMIT + 2
        for seed in range(200):
            rnd = random.Random(1000 + seed)
            e = self.new_env(rnd)
            try:
                e.human("continue")
                for s in "ABC"[:rnd.randrange(3)]:                      # 先走到隨機的階段
                    S.run_tool = Fake(e, {})
                    e.deliver(s, out=_REC["C_text"], rep="x")
                st = S.load_state(e.repo)
                self.assertEqual(st["status"], "waiting", seed)
                steps, where = 0, None
                while st["status"] == "waiting":
                    if (st["round"], st["stage"]) != where:
                        steps, where = 0, (st["round"], st["stage"])
                    steps += 1
                    self.assertLessEqual(steps, bound, f"seed {seed}：{where} 一直重派")
                    if rnd.random() < 0.3:
                        e.now = S.add_hours(st["deadline_at"], 0.5)
                        S.on_timeout(e.repo, e.now)
                    else:
                        plan = rnd.choice([p for p in PLANS[st["stage"]] if p])
                        self.deliver(e, random.Random(0), st, plan=plan, stage=st["stage"])
                    st = S.load_state(e.repo)
                self.assertIn(st["status"], ("paused", "stopped", "done"), seed)
            finally:
                e.close()


if __name__ == "__main__":
    unittest.main()
