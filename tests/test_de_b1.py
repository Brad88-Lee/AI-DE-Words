#!/usr/bin/env python3
"""第 ④ 段（B1 測試流程程式）的單元測試。規格：D0067 第 3 版（第 10 節）。

按塊分類（每一塊做完就先跑自己的那一類）：
  TestSteward   ① 總管的三個改動（stages、skip、晚到的測試交付）
  TestPlan      ② 計畫檔與切輪次檔
  TestScore     ③ 計分與名次
  TestReport    ③ 報告與讀回（真的 git）
  TestNext      ④ start、advance
本檔用真的樣本檔與答案檔的部分只在有答案檔時跑（答案檔不進公開 repo）。
"""
import copy
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seg3a_env as E                    # noqa: E402
import de_b1_plan as P                   # noqa: E402
import de_b1_report as RP                # noqa: E402
import de_b1_next as N                   # noqa: E402
import b1_env as X                       # noqa: E402

S, R, D = E.S, E.R, E.D
A4 = os.path.join(HERE, "..")
PLAN = os.path.join(A4, "b1", "de_b1_plan.json")
SAMPLE = os.path.join(A4, "b1", "de_sample_100.json")
ANSWERS = os.environ.get("DE_ANSWERS", "")                          # 答案檔不進 repo：沒設環境變數就跳過用到它的測試
HAVE_ANSWERS = os.path.exists(ANSWERS)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def add_stages(env, rid, value="A"):
    """把輪次檔的檔頭加上 stages（只動第一行，字的那幾行不變）。"""
    p = env.path(f"word/{rid}.json")
    with open(p, encoding="utf-8") as f:
        text = f.read()
    head, rest = text.split('"words":[', 1)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(head + f'"stages":{json.dumps(value)},"words":[' + rest)


def clone_round(env, src, dst):
    """把 src 輪次檔複製成另一個字母開頭的輪次（round 欄位跟著改）。"""
    with open(env.path(f"word/{src}.json"), encoding="utf-8") as f:
        text = f.read()
    with open(env.path(f"word/{dst}.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace(f'"round":"{src}"', f'"round":"{dst}"', 1))


class TestSteward(unittest.TestCase):
    """① 總管的三個改動（D0067 第 3 節）。"""

    def setUp(self):
        self.envs = []

    def tearDown(self):
        for e in self.envs:
            e.close()

    def env(self, **kw):
        e = E.Env(**kw)
        self.envs.append(e)
        return e

    # --- 3-1 stages ---
    def two_rounds(self):
        env = self.env(rounds=("T9001", "T9002"), last_round="T9002")
        add_stages(env, "T9001")
        add_stages(env, "T9002")
        return env

    def test_stages_a_pass_goes_to_next_round(self):
        env = self.two_rounds()
        res = env.deliver("A")
        self.assertEqual(res["verdict"], "pass")
        st = env.state()
        self.assertEqual((st["round"], st["stage"], st["status"]), ("T9002", "A", "waiting"))
        self.assertIsNone(st["last_ok_round"])                      # 意思維持「F 定稿的最後一輪」
        self.assertEqual(env.act["wake"]["actor"], "claude")
        self.assertTrue(env.act["close_pr"] and env.act["delete_branch"])
        # A 通過的共用記帳照舊
        for rel in ("word/T9001A.json", "word_log/T9001A_raw.json", "word_log/T9001A_done.md", "word_log/T9001A_check.md"):
            self.assertTrue(env.exists(rel), rel)
        files = env.text("metrics/de_files.csv")
        self.assertIn("word/T9001A.json", files)
        self.assertIn("pass", env.text("metrics/de_prs.csv"))
        # 只跑 A 的收尾：de_rounds.csv 一列、B 與 C 的欄位空白；不寫的檔沒有出現
        rows = [ln.split(",") for ln in env.text("metrics/de_rounds.csv").strip().split("\n")]
        head, row = rows[0], dict(zip(rows[0], rows[1]))
        self.assertEqual(len(rows), 2)
        self.assertEqual(row["round"], "T9001")
        self.assertEqual(row["dispatch_A"], "1")
        self.assertEqual(row["attempts_A"], "1")
        self.assertEqual(row["model_A"], E.MODEL["A"])
        for h in head:
            if h.endswith(("_B", "_C")) or h.startswith(("b_", "c_")):
                self.assertEqual(row[h], "", h)
        for rel in ("de_doubts.jsonl", "de_pending.jsonl"):
            self.assertFalse(env.exists(f"word_log/{rel}"), rel)
        self.assertFalse(env.exists("metrics/de_fields.csv"))
        self.assertEqual(env.text("de_used_emoji.txt"), E.read(os.path.join(E.FIX, "de_used_emoji.txt")))
        self.assertIn("T9001 只跑 A，完成", env.jobs())

    def test_stages_a_last_round_goes_done(self):
        env = self.env(rounds=("T9001",))
        add_stages(env, "T9001")
        self.assertEqual(env.deliver("A")["verdict"], "pass")
        st = env.state()
        self.assertEqual((st["round"], st["stage"], st["status"]), ("T9001", "done", "done"))
        self.assertIsNone(st["last_ok_round"])
        self.assertIn("全部完成", env.jobs())
        self.assertIsNone(env.act["wake"])

    def test_stages_replay_same_pr_is_class1(self):
        env = self.env(rounds=("T9001", "T9002"), last_round="T9002")
        add_stages(env, "T9001")
        add_stages(env, "T9002")
        res = env.deliver("A")
        self.assertEqual(res["verdict"], "pass")
        before = env.snapshot()
        res2 = S._validate_pr(env.repo, env.pr_json, env.pr, env.work, env.now)
        self.assertEqual(res2["verdict"], "drop")
        env.apply(res2)
        after = env.snapshot()
        before.pop("jobs.md"), after.pop("jobs.md")                  # 只補關 PR：jobs.md 多一行「過期交付」，其他都不動
        self.assertEqual(before, after)

    def test_stages_redo_a_follows_existing_rules(self):                                    # S16
        env = self.env(rounds=("T9001", "T9002"), last_round="T9002")
        add_stages(env, "T9001")
        add_stages(env, "T9002")
        res = env.deliver("A", out=E.a_with_bad([17]))
        self.assertEqual(res["verdict"], "fail")
        env.human("redo", stage="A")
        self.assertEqual((env.state()["round"], env.state()["stage"], env.state()["status"]), ("T9001", "A", "waiting"))
        res = env.deliver("A")
        self.assertEqual(res["verdict"], "pass")
        self.assertEqual((env.state()["round"], env.state()["stage"]), ("T9002", "A"))      # 只跑 A：通過後直接換輪
        self.assertEqual(env.state()["last_ok_round"], None)
        res = env.deliver("A")
        self.assertEqual((res["verdict"], env.state()["status"]), ("pass", "done"))
        rows = [r.split(",")[0] for r in env.text("metrics/de_rounds.csv").splitlines()[1:]]
        self.assertEqual(rows, ["T9001", "T9002"])                                          # 每輪只有一列

    def test_stages_wrong_value_or_wrong_letter(self):
        env = self.env(rounds=("T9001",))
        for bad in ("B", "AB", "", None, True):
            add_stages(env, "T9001", bad)
            why = S.round_problem(env.repo, "T9001")
            self.assertIsNotNone(why, bad)
            self.assertIn("stages", why)
            with open(env.path("word/T9001.json"), encoding="utf-8") as f:
                text = f.read()
            with open(env.path("word/T9001.json"), "w", encoding="utf-8") as f:       # 還原
                f.write(re.sub(r'"stages":[^,]*,', "", text, count=1))
        clone_round(env, "T9001", "E9001")                                # E 是例句管線：單字的輪次檔沒有 kind:example（D0218 S01）
        self.assertIn("kind", S.round_problem(env.repo, "E9001"))
        for letter in "W":
            clone_round(env, "T9001", f"{letter}9001")
            self.assertIsNone(S.round_problem(env.repo, f"{letter}9001"))
            add_stages(env, f"{letter}9001")
            why = S.round_problem(env.repo, f"{letter}9001")
            self.assertIsNotNone(why)
            self.assertIn("T 開頭", why)

    def test_stages_bad_round_file_stops_before_dispatch_and_halts_validation(self):
        env = self.env(rounds=("T9001", "T9002"), last_round="T9002")
        add_stages(env, "T9001")
        add_stages(env, "T9002", "B")                              # 下一輪的檔不能用
        self.assertEqual(env.deliver("A")["verdict"], "pass")
        st = env.state()
        self.assertEqual((st["round"], st["status"], st["pause_reason"]), ("T9002", "stopped", "no_round_file"))
        env2 = self.env(rounds=("T9001",))
        add_stages(env2, "T9001", "B")
        env2.set_state()
        res = env2.deliver("A", apply=False)
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "tool_error"))

    def test_without_stages_nothing_changes(self):
        env = self.env(rounds=("T9001",))
        self.assertEqual(env.deliver("A")["verdict"], "pass")
        self.assertEqual(env.state()["stage"], "B")
        self.assertFalse(S.a_only(env.repo, "T9001"))

    # --- 3-2 skip ---
    def stopped_env(self, held=None):
        env = self.env(rounds=("T9001", "T9002"), last_round="T9002")
        env.set_state(status="stopped", pause_level=2, pause_reason="timeout_limit", held_pr=held,
                      open_issue=7, last_ok_round="T9000", last_failure_report="x", last_error_signature="s",
                      last_fail_class="content", stage_started_at=env.now, deadline_at=env.now)
        return env

    def test_skip_moves_to_last_round_done(self):
        env = self.stopped_env()
        before = env.state()
        act = S.human_action(env.repo, env.tick(1), "skip", note="[b1]")
        st = env.state()
        self.assertEqual((st["round"], st["stage"], st["status"]), ("T9002", "done", "done"))
        for k in ("stage_started_at", "deadline_at", "pause_reason", "paused_until", "held_pr", "last_failure_report",
                  "last_error_signature", "last_fail_class"):
            self.assertIsNone(st[k], k)
        self.assertEqual(st["last_ok_round"], "T9000")
        self.assertEqual(st["round_stats"], before["round_stats"])
        self.assertEqual(act["close_issue"], 7)
        self.assertIsNone(st["open_issue"])
        self.assertTrue(act["close_wake_issues"])
        self.assertTrue(act["commit_message"])
        line = [ln for ln in env.jobs().split("\n") if "跳過" in ln][0]
        self.assertIn("| 測試 | 跳過 |", line)
        self.assertIn("T9001", line)
        self.assertIn("timeout_limit", line)
        self.assertFalse(env.exists("metrics/de_prs.csv"))

    def test_skip_closes_held_pr(self):
        env = self.stopped_env(held=123)
        act = S.human_action(env.repo, env.tick(1), "skip")
        self.assertEqual((act["pr"], act["close_pr"]), (123, True))
        self.assertTrue(act["comment"])
        self.assertIsNone(env.state()["held_pr"])

    def test_skip_refused_unless_stopped_test_round(self):
        env = self.env(rounds=("T9001",))
        snap = env.snapshot()
        for status in ("waiting", "paused", "done"):
            env.set_state(status=status, stage="done" if status == "done" else "A")
            with self.assertRaises(S.Fatal):
                S.human_action(env.repo, env.tick(1), "skip")
        env.set_state(status="stopped", stage="A")
        clone_round(env, "T9001", "W9001")
        env.set_state(round="W9001", last_round="W9001")
        snap = env.snapshot()
        with self.assertRaises(S.Fatal):
            S.human_action(env.repo, env.tick(1), "skip")
        self.assertEqual(env.snapshot(), snap)                       # 什麼都沒改

    def test_skip_then_continue_runs_next_batch(self):
        env = self.stopped_env()
        env.set_state(last_round="T9001")                              # 這一批只有 T9001；下一批是 T9002
        S.human_action(env.repo, env.tick(1), "skip")
        self.assertEqual((env.state()["round"], env.state()["status"]), ("T9001", "done"))
        act = S.human_action(env.repo, env.tick(1), "continue", last_round="T9002", note="[b1]", b1=True)
        st = env.state()
        self.assertEqual((st["round"], st["stage"], st["status"]), ("T9002", "A", "waiting"))
        self.assertEqual(act["wake"]["actor"], "claude")
        self.assertIn("continue（原狀態 done）[b1]", env.jobs())

    def test_skip_cli_choice(self):
        env = self.stopped_env()
        rc = S.main(["human-action", "--repo", env.repo, "--now", env.tick(1), "--action", "skip",
                     "--actions", os.path.join(env.root, "a.json")])
        self.assertEqual(rc, 0)
        self.assertEqual(env.state()["status"], "done")

    # --- 3-3 晚到的測試交付 ---
    def w_env(self, letter="W"):
        env = self.env(rounds=("T9001",))
        clone_round(env, "T9001", f"{letter}0001")
        env.set_state(round=f"{letter}0001", last_round=f"{letter}0001")
        return env

    def t_files(self, env, stage="A", rid="T9001"):
        out, rep = env.good(stage, rid)
        o, r = S.paths(rid, stage)
        return {o: out, r: rep}

    def test_late_t_delivery_is_class1_while_formal_round_waits(self):
        # E 開頭現在是例句管線（要有批次，晚到的 T 交付在 test_de_example_steward 的 Identity 驗），這裡只驗 W
        for letter in "W":
            env = self.w_env(letter)
            before_state = env.state()
            res = env.validate(self.t_files(env), listed=None)
            self.assertEqual(res["verdict"], "drop", letter)
            env.apply()
            st = env.state()
            self.assertEqual(st["noncount_streak"], before_state["noncount_streak"])
            self.assertEqual(st, {**before_state, "updated_at": st["updated_at"]})
            self.assertTrue(env.act["close_pr"])
            self.assertIsNone(env.act["wake"])
            self.assertIn("drop", env.text("metrics/de_prs.csv"))

    def test_late_t_delivery_while_done_or_stopped_is_class1(self):
        env = self.env(rounds=("T9001",))
        env.set_state(status="stopped", pause_level=2, stage="A")
        self.assertEqual(env.validate(self.t_files(env))["verdict"], "drop")
        env2 = self.env(rounds=("T9001",))
        env2.set_state(status="done", stage="done")
        self.assertEqual(env2.validate(self.t_files(env2, "A"))["verdict"], "drop")

    def test_late_t_mixed_pr_follows_existing_rules(self):
        env = self.w_env("W")
        files = self.t_files(env)
        w_out, w_rep = "[]", "ROUND: W0001\nSTAGE: A\n"
        wo, wr = S.paths("W0001", "A")
        mixed = dict(files)
        mixed.update({wo: w_out, wr: w_rep})                       # T 的交付加目前 W 的交付
        res = env.validate(mixed)
        self.assertNotEqual(res["verdict"], "drop")
        self.assertEqual(res["verdict"], "noncount")
        plus = dict(files)
        plus["docs/readme.md"] = "x"                               # T 的交付加別的路徑
        res = env.validate(plus)
        self.assertEqual(res["verdict"], "noncount")
        plus2 = dict(files)
        plus2["word/W0002A.json"] = "[]"                           # T 的交付加別的輪次的檔
        res = env.validate(plus2)
        self.assertEqual(res["verdict"], "noncount")

    def test_t_delivery_special_case_not_for_t_rounds(self):
        env = self.env(rounds=("T9001", "T9002"), last_round="T9002")
        self.assertEqual(env.deliver("A")["verdict"], "pass")           # 目前輪次是 T：照現有規則
        stale = self.t_files(env, "A", "T9001")
        res = env.validate(stale)
        self.assertEqual(res["verdict"], "drop")                         # 現有規則：過去的輪次是第 1 類


class TestPlan(unittest.TestCase):
    """② 計畫檔與切輪次檔（D0067 第 2 節）。"""

    def plan(self):
        return load(PLAN)

    def test_real_plan_is_valid(self):
        self.assertEqual(P.check_plan(self.plan()), [])
        self.assertEqual(P.check_files(self.plan(), SAMPLE, ANSWERS if HAVE_ANSWERS else None), [])

    def bad(self, mutate, needle):
        plan = self.plan()
        mutate(plan)
        errs = P.check_plan(plan)
        self.assertTrue(any(needle in e for e in errs), (needle, errs))
        return errs

    def test_each_rule_is_checked(self):
        v = lambda p: p["variants"]                                          # noqa: E731
        cases = [
            (lambda p: p.update(plan="x"), "plan 要是"),
            (lambda p: p.update(version=2), "version"),
            (lambda p: p.update(version=True), "version"),
            (lambda p: p.update(extra=1), "不認得的鍵"),
            (lambda p: p.pop("scoring"), "缺 scoring"),
            (lambda p: p["sample"].update(sha256="ABC"), "sample.sha256"),
            (lambda p: p["sample"].update(count=0), "sample.count"),
            (lambda p: p.update(answers_sha256="zz"), "answers_sha256"),
            (lambda p: v(p)[1].update(id="V1"), "id 重複"),
            (lambda p: v(p)[1].update(id="X2"), "V 加數字"),
            (lambda p: v(p)[0]["rounds"][0].update(seq=[2, 100]), "要從 1 接下去"),
            (lambda p: v(p)[2]["rounds"][1].update(seq=[52, 100]), "要從 51 接下去"),
            (lambda p: v(p)[2]["rounds"][1].update(seq=[50, 100]), "要從 51 接下去"),
            (lambda p: v(p)[0]["rounds"][0].update(seq=[1, 101]), "seq 要是"),
            (lambda p: v(p)[0]["rounds"][0].update(seq=[5, 1]), "seq 要是"),
            (lambda p: v(p)[0]["rounds"][0].update(seq=[1.0, 100]), "seq 要是"),
            (lambda p: v(p)[0]["rounds"].clear(), "rounds 要是非空"),
            (lambda p: v(p)[4]["rounds"][0].update(parts=[50, 40]), "加起來要等於"),
            (lambda p: v(p)[4]["rounds"][0].update(parts=[100]), "2 個以上"),
            (lambda p: v(p)[4]["rounds"][0].update(parts=[50, 0, 50]), "2 個以上"),
            (lambda p: v(p)[4]["rounds"][0].pop("rest_minutes"), "同有同無"),
            (lambda p: v(p)[0]["rounds"][0].update(rest_minutes=3), "同有同無"),
            (lambda p: v(p)[4]["rounds"][0].update(rest_minutes=-1), "rest_minutes 要是"),
            (lambda p: v(p)[4]["rounds"][0].update(rest_minutes=True), "rest_minutes 要是"),
            (lambda p: v(p)[4]["rounds"][0].update(rest_minutes=1.5), "rest_minutes 要是"),
            (lambda p: v(p)[0].update(skip="yes"), "skip 要是布林"),
            (lambda p: [x.update(skip=True) for x in v(p)], "至少要有一個沒標跳過"),
            (lambda p: p["step1"].update(passes=0), "step1.passes"),
            (lambda p: p["step2"].update(finalists_max=1), "finalists_max 不能小於"),
            (lambda p: p["step2"].update(passes=True), "step2.passes"),
            (lambda p: p.update(rerun_void=2), "rerun_void"),
            (lambda p: p["scoring"].update(error_words_max_ratio=1.5), "error_words_max_ratio"),
            (lambda p: p["scoring"]["tries"].pop("3"), "缺 3"),
            (lambda p: p["scoring"]["answers"].update(max=-1), "scoring.answers.max"),
            (lambda p: p["scoring"]["rough"].update(per_event="1"), "scoring.rough.per_event"),
            (lambda p: p["tie"].update(threshold=float("nan")), "tie.threshold"),
            (lambda p: p["usage"].update(read_bytes_fixed=1.5), "usage.read_bytes_fixed"),
        ]
        for mutate, needle in cases:
            self.bad(mutate, needle)

    def test_all_problems_listed_at_once(self):
        plan = self.plan()
        plan["version"] = 3
        plan["rerun_void"] = 5
        plan["variants"][0]["rounds"][0]["seq"] = [2, 100]
        self.assertGreaterEqual(len(P.check_plan(plan)), 3)

    def test_a_skipped_variant_is_allowed_but_not_all(self):
        plan = self.plan()
        plan["variants"][6]["skip"] = True
        plan["variants"][7]["skip"] = True
        self.assertEqual(P.check_plan(plan), [])
        self.assertEqual(P.active_variants(plan), ["V1", "V2", "V3", "V4", "V5", "V6"])

    def test_check_files_detects_sha_and_count(self):
        plan = self.plan()
        with tempfile.TemporaryDirectory() as d:
            lines = read(SAMPLE).split("\n")
            alt = os.path.join(d, "s.json")
            write(alt, "\n".join(lines[:-3] + [lines[-3].rstrip(",")] + lines[-2:]).replace(
                '"count":100', '"count":99', 1))
            errs = P.check_files(plan, alt)
            self.assertTrue(any("sha256 不符" in e for e in errs), errs)
            wr = os.path.join(d, "a.json")
            write(wr, "{}")
            self.assertTrue(any("答案檔的 sha256 不符" in e for e in P.check_files(plan, None, wr)))
            plan["sample"]["count"] = 99
            self.assertTrue(any("有 100 個字" in e for e in P.check_files(plan, SAMPLE)))

    def test_cli_exit_codes(self):
        script = os.path.join(A4, "scripts", "de_b1_plan.py")

        def run(*args):
            return subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True, encoding="utf-8")
        r = run("check", PLAN, "--sample", SAMPLE)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "計畫檔合格"))
        with tempfile.TemporaryDirectory() as d:
            plan = self.plan()
            plan["version"] = 9
            plan["variants"][0]["id"] = "bad"
            p = os.path.join(d, "p.json")
            write(p, json.dumps(plan))
            r = run("check", p)
            self.assertEqual(r.returncode, 1)
            self.assertIn("version", r.stdout)
            self.assertIn("V 加數字", r.stdout)                      # 全部列出
            self.assertEqual(run("check", os.path.join(d, "none.json")).returncode, 2)
            write(p, "{not json")
            self.assertEqual(run("check", p).returncode, 2)
            write(p, '{"a":1,"a":2}')
            self.assertEqual(run("check", p).returncode, 2)         # 重複的鍵（嚴格解析）
        self.assertEqual(run().returncode, 2)

    def test_round_text_full_range_equals_sample_file(self):
        parsed = P.read_sample(SAMPLE)
        text = P.round_text(parsed, {"round": "T0001", "seq": [1, 100]})
        self.assertEqual(text, read(SAMPLE))
        self.assertEqual(len(parsed["words"]), 100)

    def test_round_text_header_and_words(self):
        parsed = P.read_sample(SAMPLE)
        text = P.round_text(parsed, {"round": "T0007", "seq": [26, 50], "stages": "A", "parts": [10, 15],
                                     "rest_minutes": 3})
        lines = text.split("\n")
        self.assertEqual(lines[0], '{"round":"T0007","seq_from":26,"seq_to":50,"count":25,"stages":"A",'
                                   '"parts":[10,15],"rest_minutes":3,"words":[')
        self.assertEqual(lines[-2:], ["]}", ""])
        data = json.loads(text)
        self.assertEqual([w["seq"] for w in data["words"]], list(range(26, 51)))
        self.assertEqual(data["words"], parsed["words"][25:50])
        self.assertTrue(lines[1] == parsed["lines"][25] + ",")        # 詞條照抄樣本檔的那一行
        self.assertEqual(lines[-3], parsed["lines"][49])               # 最後一個詞條沒有逗號
        no = P.round_text(parsed, {"round": "T0008", "seq": [1, 3]})
        self.assertEqual(list(json.loads(no).keys()), ["round", "seq_from", "seq_to", "count", "words"])
        for bad in ([0, 3], [3, 101], [5, 4]):
            with self.assertRaises(P.Fatal):
                P.round_text(parsed, {"round": "T0009", "seq": bad})

    def test_round_text_has_no_variant_codes_and_is_deterministic(self):
        parsed = P.read_sample(SAMPLE)
        plan = self.plan()
        batches, specs = P.make_batches(plan, 1, P.active_variants(plan), 1, 1)
        for spec in specs:
            text = P.round_text(parsed, spec)
            self.assertIsNone(re.search(r"\bV[0-9]\b", text))
            self.assertEqual(text, P.round_text(parsed, copy.deepcopy(spec)))
            self.assertEqual(text.encode("utf-8"), P.round_text(P.read_sample(SAMPLE), spec).encode("utf-8"))

    def test_parse_sample_rejects_other_formats(self):
        for text in ('{"words":[{"seq":1,"word":"a"}]}', "[]", "{", ""):
            with self.assertRaises(P.Fatal):
                P.parse_sample(text)
        good = read(SAMPLE)
        with self.assertRaises(P.Fatal):                                # seq 不連續
            P.parse_sample(good.replace('"seq":2,', '"seq":9,', 1))
        with self.assertRaises(P.Fatal):                                # 行尾少逗號
            P.parse_sample(good.replace('"hints":{"pos":["n."],"zh_hints":["（公車、電車等）停靠站"]}},', '"hints":{"pos":["n."],"zh_hints":["（公車、電車等）停靠站"]}}', 1))

    def test_make_batches_two_passes_in_opposite_order(self):
        plan = self.plan()
        batches, specs = P.make_batches(plan, 1, P.active_variants(plan), 1, 1)
        self.assertEqual(len(batches), 16)
        self.assertEqual(len(specs), 24)
        self.assertEqual([b["id"] for b in batches], [f"b{i:02d}" for i in range(1, 17)])
        order = [(b["pass"], b["variant"]) for b in batches]
        self.assertEqual(order[:8], [(1, f"V{i}") for i in range(1, 9)])
        self.assertEqual(order[8:], [(2, f"V{i}") for i in range(8, 0, -1)])
        self.assertEqual(batches[0]["rounds"], ["T0001"])
        self.assertEqual(batches[2]["rounds"], ["T0003", "T0004"])               # V3：2 輪
        self.assertEqual(batches[3]["rounds"], ["T0005", "T0006", "T0007", "T0008"])   # V4：4 輪
        self.assertEqual(batches[7]["rounds"], ["T0012"])
        self.assertEqual(batches[8]["rounds"], ["T0013"])                          # 第 2 遍從 V8 開始
        self.assertEqual(batches[-1]["rounds"], ["T0024"])
        flat = [r for b in batches for r in b["rounds"]]
        self.assertEqual(flat, [f"T{i:04d}" for i in range(1, 25)])
        self.assertTrue(all(s.get("stages") == "A" for s in specs))
        self.assertEqual({b["status"] for b in batches}, {"pending"})
        v8 = [s for s in specs if s["round"] == "T0013"][0]
        self.assertEqual((v8["parts"], v8["rest_minutes"]), ([50, 50], 3))

    def test_make_batches_skipped_variant_takes_no_numbers(self):
        plan = self.plan()
        plan["variants"][6]["skip"] = True
        plan["variants"][7]["skip"] = True
        batches, specs = P.make_batches(plan, 1, P.active_variants(plan), 1, 1)
        self.assertEqual(len(specs), 20)
        self.assertEqual([b["variant"] for b in batches][:6], [f"V{i}" for i in range(1, 7)])
        self.assertEqual(batches[6]["variant"], "V6")
        self.assertNotIn("V7", [b["variant"] for b in batches])

    def test_make_batches_step2_follows_ranking_and_has_no_stages(self):
        plan = self.plan()
        batches, specs = P.make_batches(plan, 2, ["V6", "V3"], 25, 17)
        self.assertEqual([(b["id"], b["pass"], b["variant"], b["rounds"]) for b in batches],
                         [("b17", 1, "V6", ["T0025"]), ("b18", 1, "V3", ["T0026", "T0027"]),
                          ("b19", 2, "V3", ["T0028", "T0029"]), ("b20", 2, "V6", ["T0030"])])
        self.assertTrue(all("stages" not in s for s in specs))
        self.assertTrue(all(b["step"] == 2 for b in batches))

    def test_make_batches_rerun_batch(self):
        plan = self.plan()
        batches, specs = P.make_batches(plan, 1, ["V3"], 25, 17, passes=1, rerun_of="b03", pass_no=2)
        self.assertEqual(len(batches), 1)
        b = batches[0]
        self.assertEqual((b["id"], b["pass"], b["variant"], b["rerun_of"], b["rounds"]),
                         ("b17", 2, "V3", "b03", ["T0025", "T0026"]))
        self.assertEqual([s["seq"] for s in specs], [[1, 50], [51, 100]])

    def test_write_round_files_refuses_to_overwrite_different_content(self):
        parsed = P.read_sample(SAMPLE)
        with tempfile.TemporaryDirectory() as d:
            spec = {"round": "T0001", "seq": [1, 10], "stages": "A"}
            P.write_round_files(d, [spec], parsed)
            P.write_round_files(d, [spec], parsed)                     # 相同：不動
            with self.assertRaises(P.Fatal):
                P.write_round_files(d, [dict(spec, seq=[1, 11])], parsed)
            self.assertEqual(json.loads(read(os.path.join(d, "word", "T0001.json")))["count"], 10)

    def test_variant_helpers(self):
        plan = self.plan()
        vm = P.variant_map(plan)
        self.assertEqual([P.variant_words(vm[k]) for k in ("V1", "V2", "V3", "V4", "V8")], [100, 75, 100, 100, 100])
        self.assertEqual(P.pass_order(["a", "b", "c"], 1), ["a", "b", "c"])
        self.assertEqual(P.pass_order(["a", "b", "c"], 2), ["c", "b", "a"])


class FakeEnv:
    """算分用的最小環境（不讀 git、不讀檔）。"""

    def __init__(self, plan=None, jobs=None, prs=None):
        self.plan = plan or load(PLAN)
        self.full_cells = 199
        self.words = ["w%d" % i for i in range(100)]
        self.vmap = P.variant_map(self.plan)
        self.jobs = jobs or []
        self.prs = prs or {}


def mkb(i="b01", v="V1", step=1, pass_no=1, **kw):
    b = {"id": i, "step": step, "pass": pass_no, "variant": v, "rounds": ["T0001"], "rerun_of": None, "status": "done",
         "stop": None, "snapshot": None, "words": 100, "cells": 199, "lost": 0, "placeholders": 0, "first_errors": [0],
         "tries": [1], "rough": 0, "time_sec": 100.0, "usage_eq": 1000.0}
    b.update(kw)
    return b


def scores(*bs, plan=None):
    env = FakeEnv(plan)
    out = RP.score_batches(env, [dict(b) for b in bs])
    return out


class TestScore(unittest.TestCase):
    """③ 算分、名次、補跑、人工動作（D0067 第 5～6、9 節）。"""

    def test_perfect_batch_is_90(self):
        z = scores(mkb())["b01"]
        self.assertAlmostEqual(z["total"], 90.0)
        self.assertEqual((z["answers"], z["first_errors"], z["tries"], z["placeholders"], z["time"], z["rough"]),
                         (50, 10, 10, 10, 5, 5))

    def test_each_deduction_and_floor(self):
        one = lambda **kw: scores(mkb(**kw))["b01"]                                 # noqa: E731
        self.assertEqual(one(lost=3)["answers"], 47)
        self.assertEqual(one(lost=80)["answers"], 0)
        self.assertEqual(one(first_errors=[2])["first_errors"], 8)
        self.assertEqual(one(first_errors=[30])["first_errors"], 0)
        self.assertEqual([one(tries=[n])["tries"] for n in (1, 2, 3, 7)], [10, 8, 5, 5])
        self.assertEqual(one(tries=[1, 3])["tries"], 7.5)                          # 各輪平均
        self.assertEqual(one(placeholders=4)["placeholders"], 6)
        self.assertEqual(one(rough=3)["rough"], 2)
        self.assertEqual(one(rough=9)["rough"], 0)

    def test_first_delivery_without_content_is_zero_and_never_beats_two_errors(self):          # S07
        none = scores(mkb(first_errors=[None]))["b01"]["first_errors"]
        two = scores(mkb(first_errors=[2]))["b01"]["first_errors"]
        self.assertEqual(none, 0)
        self.assertGreater(two, none)
        self.assertEqual(scores(mkb(first_errors=[0, None]))["b01"]["first_errors"], 0)     # 任何一輪沒有就是 0
        self.assertEqual(scores(mkb(first_errors=[1, 2]))["b01"]["first_errors"], 7)        # 各輪相加

    def test_coverage_insufficient_boundary(self):                                              # S08
        ok = scores(mkb(placeholders=10))["b01"]
        self.assertFalse(ok["insufficient"])
        self.assertGreater(ok["total"], 0)
        self.assertEqual(ok["placeholders"], 0)
        bad = scores(mkb(placeholders=11))["b01"]
        self.assertTrue(bad["insufficient"])
        self.assertEqual(bad["total"], 0)
        allerr = scores(mkb(placeholders=100, lost=199))["b01"]
        self.assertEqual(allerr["total"], 0)

    def test_more_placeholders_always_lower_even_without_answers(self):                         # N04
        totals = [scores(mkb(placeholders=n, lost=0))["b01"]["total"] for n in (5, 6, 10)]
        self.assertGreater(totals[0], totals[1])
        self.assertGreater(totals[1], totals[2])
        self.assertGreater(totals[2], 0)

    def test_invalid_time_is_zero_and_no_eligible_means_all_zero(self):                         # S09
        z = scores(mkb("b01", time_sec=0.0), mkb("b02", time_sec=50.0))
        self.assertEqual(z["b01"]["time"], 0)
        self.assertEqual(z["b02"]["time"], 5)                                                  # 唯一有效的就是最快的
        for t in (None, -3.0, 0):
            self.assertEqual(scores(mkb(time_sec=t))["b01"]["time"], 0)
        allbad = scores(mkb("b01", time_sec=None), mkb("b02", time_sec=0))
        self.assertEqual([allbad[k]["time"] for k in allbad], [0, 0])

    def test_time_is_relative_to_fastest(self):
        z = scores(mkb("b01", time_sec=100.0), mkb("b02", time_sec=200.0), mkb("b03", time_sec=400.0))
        self.assertEqual([round(z[k]["time"], 4) for k in ("b01", "b02", "b03")], [5, 2.5, 1.25])

    def test_fast_but_insufficient_batch_does_not_change_others(self):                          # N05
        base = scores(mkb("b01", time_sec=100.0), mkb("b02", time_sec=200.0))
        withbad = scores(mkb("b01", time_sec=100.0), mkb("b02", time_sec=200.0), mkb("b03", time_sec=1.0, placeholders=50))
        for k in ("b01", "b02"):
            self.assertEqual(base[k]["time"], withbad[k]["time"])
            self.assertEqual(base[k]["total"], withbad[k]["total"])
        self.assertFalse(withbad["b03"]["eligible"])

    def test_not_done_batches_score_zero_and_are_not_the_baseline(self):
        z = scores(mkb("b01", time_sec=100.0), mkb("b02", status="zero", time_sec=1.0), mkb("b03", status="void"))
        self.assertEqual((z["b02"]["total"], z["b03"]["total"]), (0, 0))
        self.assertEqual(z["b01"]["time"], 5)

    def test_v2_conversion_only_scales_the_right_things(self):
        b = mkb(v="V2", words=75, cells=149, lost=2, first_errors=[1], placeholders=3, tries=[2], rough=2, time_sec=75.0)
        z = scores(b)["b01"]
        self.assertAlmostEqual(z["answers"], 50 - 2 * 199 / 149)
        self.assertAlmostEqual(z["first_errors"], 10 - 1 * 100 / 75)
        self.assertAlmostEqual(z["placeholders"], 10 - 3 * 100 / 75)
        self.assertEqual(z["tries"], 8)                                                        # 不換算
        self.assertEqual(z["rough"], 3)                                                        # 不換算
        both = scores(b, mkb("b02", time_sec=100.0))                                           # V2 的 75 秒＝等效 100 秒
        self.assertAlmostEqual(both["b01"]["time"], 5)
        self.assertAlmostEqual(both["b02"]["time"], 5)

    def test_v2_coverage_limit_uses_its_own_word_count(self):
        self.assertFalse(scores(mkb(v="V2", words=75, cells=149, placeholders=7))["b01"]["insufficient"])
        self.assertTrue(scores(mkb(v="V2", words=75, cells=149, placeholders=8))["b01"]["insufficient"])

    def test_usage_equivalent_scales_only_variable_part(self):                                  # S19
        u = {"read_bytes_fixed": 20000, "out_bytes_per_word": 400}
        real, eq = RP.usage_pair(u, 2, 7000, 75, 75, 100)
        self.assertEqual(real, 2 * (20000 + 7000 + 75 * 400))
        self.assertAlmostEqual(eq, 2 * (20000 + (7000 + 75 * 400) * 100 / 75))
        real2, eq2 = RP.usage_pair(u, 1, 11000, 100, 100, 100)
        self.assertEqual(real2, eq2)

    # --- 名次 ---
    def ent(self, i, score, stab=0.0, usage=1.0, corr=0.0, elim=False):
        return {"id": i, "score": score, "stab": stab, "usage": usage, "corr": corr, "eliminated": elim}

    def test_rank_example_90_86_85(self):                                                      # S13
        e = [self.ent("V1", 90, stab=10), self.ent("V2", 86, stab=18), self.ent("V3", 85, stab=20)]
        order, names, groups = RP.rank(e, 4, 3)
        self.assertEqual(groups, [["V2", "V1"], ["V3"]])                                       # 組內依完整與穩定重排
        self.assertEqual(order, ["V2", "V1", "V3"])
        self.assertEqual(names, ["V2", "V1", "V3"])                                            # 85 與較低的 86 差 1，進

    def test_rank_third_exactly_on_threshold_and_beyond(self):
        e = [self.ent("V1", 90), self.ent("V2", 88), self.ent("V3", 84)]
        self.assertEqual(RP.rank(e, 4, 3)[1], ["V1", "V2", "V3"])                              # 差 4（含等號）進
        e = [self.ent("V1", 90), self.ent("V2", 88), self.ent("V3", 83.9)]
        self.assertEqual(RP.rank(e, 4, 3)[1], ["V1", "V2"])
        self.assertEqual(RP.rank(e + [self.ent("V4", 80)], 4, 3)[1], ["V1", "V2"])

    def test_rank_grouping_is_by_base_not_chain(self):
        e = [self.ent("V1", 90), self.ent("V2", 87), self.ent("V3", 84), self.ent("V4", 81)]
        self.assertEqual(RP.rank(e, 4, 3)[2], [["V1", "V2"], ["V3", "V4"]])                    # 84 和基準 90 差 6，另成一組

    def test_rank_tiebreaks_in_order(self):
        e = [self.ent("V1", 90, stab=15, usage=5, corr=40), self.ent("V2", 90, stab=15, usage=3, corr=10),
             self.ent("V3", 90, stab=15, usage=3, corr=20), self.ent("V4", 90, stab=15, usage=3, corr=20)]
        self.assertEqual(RP.rank(e, 4, 3)[0], ["V3", "V4", "V2", "V1"])
        e = [self.ent("V1", 90, stab=15), self.ent("V2", 90, stab=16)]
        self.assertEqual(RP.rank(e, 4, 3)[0], ["V2", "V1"])
        self.assertEqual(RP.rank([self.ent("V2", 90), self.ent("V1", 90)], 4, 3)[0], ["V1", "V2"])    # 同分照代號

    def test_rank_small_and_capped(self):
        self.assertEqual(RP.rank([self.ent("V1", 80)], 4, 3)[1:], (["V1"], [["V1"]]))
        self.assertEqual(RP.rank([], 4, 3), ([], [], []))
        self.assertEqual(RP.rank([self.ent("V1", 0, elim=True), self.ent("V2", 50)], 4, 3)[1], ["V2"])
        e = [self.ent(f"V{i}", 90) for i in range(1, 6)]
        self.assertEqual(RP.rank(e, 4, 3)[1], ["V1", "V2", "V3"])                              # 上限
        self.assertEqual(RP.rank(e, 4, 2)[1], ["V1", "V2"])

    # --- 位置、補跑、淘汰 ---
    def vs(self, batches, ids=("V1",), step=1):
        env = FakeEnv()
        bs = [dict(b) for b in batches]
        sc = RP.score_batches(env, bs)
        return RP.variant_scores(env.plan, list(ids), step, bs, sc)[0], sc

    def test_two_positions_average_and_spread(self):
        v, _ = self.vs([mkb("b01", pass_no=1, lost=0, time_sec=100.0), mkb("b02", pass_no=2, lost=10, time_sec=100.0)])
        self.assertAlmostEqual(v["score"], 85.0)
        self.assertAlmostEqual(v["spread"], 10.0)
        self.assertFalse(v["incomplete"])

    def test_zero_position_counts_as_zero_and_all_zero_is_eliminated(self):                     # S06
        v, _ = self.vs([mkb("b01", pass_no=1), mkb("b02", pass_no=2, status="zero")])
        self.assertAlmostEqual(v["score"], 45.0)
        self.assertFalse(v["eliminated"])
        v, _ = self.vs([mkb("b01", pass_no=1, status="zero"), mkb("b02", pass_no=2, status="zero")])
        self.assertTrue(v["eliminated"])
        self.assertEqual(v["score"], 0)

    def test_void_is_replaced_by_rerun_and_rerun_void_is_zero(self):
        orig = mkb("b01", pass_no=1, status="void")
        rer = mkb("b03", pass_no=1, rerun_of="b01")
        v, _ = self.vs([orig, rer, mkb("b02", pass_no=2)])
        self.assertAlmostEqual(v["score"], 90.0)
        self.assertEqual(v["positions"][0]["orig"], "b01")
        v, _ = self.vs([orig, mkb("b03", pass_no=1, rerun_of="b01", status="void"), mkb("b02", pass_no=2)])
        self.assertAlmostEqual(v["score"], 45.0)                                                # 補跑又 void：那個位置 0 分
        v, _ = self.vs([orig, mkb("b02", pass_no=2)])
        self.assertTrue(v["incomplete"])                                                        # 還沒補跑
        v, _ = self.vs([mkb("b01", pass_no=1)])
        self.assertTrue(v["incomplete"])                                                        # 第 2 個位置還沒有

    def test_usage_mean_uses_only_eligible_done_batches(self):
        v, _ = self.vs([mkb("b01", pass_no=1, usage_eq=100.0), mkb("b02", pass_no=2, usage_eq=300.0, placeholders=50)])
        self.assertEqual(v["usage"], 100.0)
        v, _ = self.vs([mkb("b01", pass_no=1, status="zero"), mkb("b02", pass_no=2, status="zero")])
        self.assertEqual(v["usage"], float("inf"))

    # --- 第幾次通過、第 1 次交付、補跑帶入 ---
    def test_delivery_stats(self):
        self.assertEqual(RP.delivery_stats("T1", ["pass"], ["0/1"]), (1, 0))
        self.assertEqual(RP.delivery_stats("T1", ["fail", "pass"], ["3/0", "0/0"]), (2, 3))
        self.assertEqual(RP.delivery_stats("T1", ["noncount", "pass"], ["0/0"]), (2, None))     # 第 1 次不合規：沒有可檢查的內容
        self.assertEqual(RP.delivery_stats("T1", ["fail", "pass"], ["-/-", "0/0"]), (2, None))  # 缺檔
        self.assertEqual(RP.delivery_stats("T1", ["fail", "fail", "pass"], ["1/0", "0/0"]), (3, None))   # 筆數對不上（用了 redo）
        self.assertEqual(RP.delivery_stats("T1", [], []), (0, None))

    def test_rerun_carries_failures_of_unfinished_rounds_only(self):                            # N03
        env = FakeEnv(prs={"T0001": ["pass"], "T0002": ["fail", "noncount"]})
        orig = {"id": "b03", "rounds": ["T0001", "T0002", "T0003"], "stop": {"round": "T0002", "stage": "A", "reason": "round_4h"},
                "snapshot": {"a_tries": ["4/0"]}}
        self.assertEqual(RP._carry(env, orig, 0), (0, None))                                    # 已通過：只看補跑的
        self.assertEqual(RP._carry(env, orig, 1), (2, (4,)))                                    # fail＋noncount 都帶入；第 1 次看原批
        self.assertEqual(RP._carry(env, orig, 2), (0, None))                                    # 原批沒跑到：只看補跑的
        self.assertEqual(RP._carry(env, orig, 5), (0, None))

    def test_B04_insufficient_batch_has_all_parts_zero(self):                                  # D0075 B04
        out = scores(mkb("b01", placeholders=12, time_sec=60.0), mkb("b02", v="V2", time_sec=880.0))
        z = out["b01"]
        self.assertTrue(z["insufficient"])
        self.assertEqual({k: z[k] for k in RP.PARTS}, dict.fromkeys(RP.PARTS, 0.0))
        self.assertEqual(z["total"], 0.0)
        self.assertAlmostEqual(out["b02"]["time"], 5.0)

    def test_B05_rerun_carries_a_of_round_stopped_in_b(self):                                   # D0075 B05
        env = FakeEnv(prs={"T0002": ["fail", "pass"]})
        orig = {"id": "b02", "rounds": ["T0002"], "stop": {"round": "T0002", "stage": "B", "reason": "round_4h"},
                "snapshot": {"a_tries": ["1/0", "0/0"]}}
        self.assertEqual(RP._carry(env, orig, 0), (2, (1,)))                                    # A 通過、停在 B：整輪沒完成，A 的兩筆都帶入

    def test_carry_makes_the_score_no_higher(self):
        clean = scores(mkb(tries=[1], first_errors=[0]))["b01"]
        carried = scores(mkb(tries=[3], first_errors=[4]))["b01"]
        self.assertLess(carried["total"], clean["total"])

    def test_human_actions_exclude_own_calls(self):
        jobs = [dict(round="T0001", stage="A", src="人工", event="人工動作", text="continue（原狀態 done）[b1]"),
                dict(round="T0001", stage="A", src="人工", event="人工動作", text="continue（原狀態 stopped）人工備註 [b1] 後面"),
                dict(round="T0001", stage="A", src="人工", event="人工動作", text="continue（原狀態 stopped）"),
                dict(round="T0001", stage="A", src="人工", event="人工動作", text="redo --stage A"),
                dict(round="T0001", stage="A", src="測試", event="跳過", text="原輪次 T0001"),
                dict(round="T0001", stage="A", src="總管", event="驗證失敗", text="x"),
                dict(round="T0099", stage="A", src="人工", event="人工動作", text="redo")]
        self.assertEqual(RP.human_count(FakeEnv(jobs=jobs), {"T0001"}), 3)

    def test_jobs_parser(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "jobs.md")
            write(p, "# 工作紀錄\n[2026-11-27 10:00:00] T0001 | A | 人工 | 人工動作 | continue（原狀態 done）[b1]\n"
                     "[2026-11-27 10:01:00] T0001 | A | 總管 | 驗證失敗 | PR #3：2 個必修項目 | 簽章 x\n"
                     "[2026-11-27 10:02:00] T0001 | 整輪 | 總管 | 只跑 A，完成\n")
            rows = RP.Env._jobs(p)
        self.assertEqual([(r["round"], r["src"], r["event"]) for r in rows],
                         [("T0001", "人工", "人工動作"), ("T0001", "總管", "驗證失敗"), ("T0001", "總管", "只跑 A，完成")])
        self.assertEqual(rows[1]["text"], "PR #3：2 個必修項目 | 簽章 x")


class TestNextUnits(unittest.TestCase):
    """④ 指揮程式的小函式。"""

    def test_parse_finalists(self):
        plan = load(PLAN)
        plan["variants"][6]["skip"] = True
        self.assertEqual(N.parse_finalists("V3,V6", plan), ["V3", "V6"])
        self.assertEqual(N.parse_finalists("none", plan), [])
        for bad in ("V3,V3", "V9", "V7", "", "V1,,V2", "V1,V2,V3,V4", "none,V1", "V1 V2"):
            with self.assertRaises(N.Fatal, msg=bad):
                N.parse_finalists(bad, plan)
        self.assertEqual(N.parse_finalists("V3, V6", plan), ["V3", "V6"])

    def test_public_progress_keeps_only_whitelisted_fields(self):
        prog = {k: None for k in N.TOP_KEYS}
        prog.update(batches=[{**{k: None for k in N.BATCH_KEYS}, "secret": 1, "score": 88.5,
                              "stop": {"round": "T1", "stage": "A", "reason": "x", "lost": 3},
                              "snapshot": {"dispatch": {}, "lost": 3, "sec": {}, "a_tries": []}}], score=1, answers="x")
        pub = N.public_progress(prog)
        self.assertEqual(list(pub), list(N.TOP_KEYS))
        self.assertEqual(list(pub["batches"][0]), list(N.BATCH_KEYS))
        self.assertEqual(list(pub["batches"][0]["stop"]), list(N.STOP_KEYS))
        self.assertEqual(set(pub["batches"][0]["snapshot"]), {"dispatch", "sec", "a_tries"})

    def test_classify_stop_reasons(self):
        for r in ("a_file_error", "a_report_error", "a_placeholder_over", "a_norm_refused", "b_fail_limit",
                  "c_structure_limit", "c_rescue_failed", "c_rescue_over", "noncount_limit", "round_dispatch_limit"):
            self.assertEqual(N.classify(r), "zero", r)
        for r in ("timeout_limit", "round_4h", "tool_error", "upstream", "p_mismatch", "inconsistent", "no_round_file", "???", None):
            self.assertEqual(N.classify(r), "void", r)

    def test_finish_actions_keeps_stewards_notice_and_closes_old_one(self):
        with tempfile.TemporaryDirectory() as d:
            S.jsave(os.path.join(d, "state.json"), E.S.new_state("T0001", "T0001", E.T0))
            st = E.S.load_state(d)
            st["open_issue"] = 7
            S.jsave(os.path.join(d, "state.json"), st)
            note = N.notice("[B1] x", "內文", ["needs-human"])
            act, dropped = N.finish_actions(None, d, "訊息", note)
            self.assertFalse(dropped)
            self.assertEqual((act["close_issue"], act["open_issue"]["title"], act["commit_message"]), (7, "[B1] x", "訊息"))
            self.assertEqual(set(act), set(S.new_actions()))                       # 完整的格式
            mine = S.new_actions()
            mine.update(open_issue={"title": "總管的", "body": "b", "labels": []}, close_issue=3, commit_message="總管：x")
            act, dropped = N.finish_actions(mine, d, "訊息", note)
            self.assertTrue(dropped)
            self.assertEqual((act["open_issue"]["title"], act["close_issue"], act["commit_message"]), ("總管的", 3, "總管：x"))
            act, _ = N.finish_actions(None, d, "只提交", None)
            self.assertEqual((act["open_issue"], act["close_issue"], act["commit_message"]), (None, None, "只提交"))


def sha_text(path):
    return P.sha256_file(path)


def answer_values(answers):
    out = set()

    def walk(x):
        if isinstance(x, str):
            out.add(x)
        elif isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            for y in x.values():
                walk(y)
    walk(answers)
    return {v for v in out if len(v) >= 3}


def leaks(text, values):
    return sorted(v for v in values if re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", text))


@unittest.skipUnless(HAVE_ANSWERS, "沒有答案檔（答案檔不進公開 repo）")
class TestNext(unittest.TestCase):
    """④ 指揮程式整個流程（真的 git、假的 gh、合成的交付；D0067 第 4、8、9 節）。"""

    def mk(self, n=12, **kw):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        pp, sp, ap = X.mini_files(d, n, **kw)
        env = X.B1Env(pp, sp, ap)
        self.addCleanup(env.close)
        return env

    def wrongable(self, env, rid, k=1):
        """輪次裡可以改錯一格的字（有鎖定答案的名詞或動詞）。"""
        ws = [w["word"] for w in env.round_words(rid)]
        ok = [w for w in ws if w in env.answers and "gender" in env.answers[w]]
        return ok[:k]

    def commits(self, env):
        return env.g(env.remote, "log", "--reverse", "--format=%H", "main").split("\n")

    def progress_at(self, env, c):
        r = subprocess.run(["git", "-C", env.remote, "show", f"{c}:metrics/de_b1_progress.json"], capture_output=True)
        return json.loads(r.stdout) if r.returncode == 0 else None

    def titles(self, env):
        return [i["title"] for i in env.fake.issues()]

    # --- start ---
    def test_start_creates_state_progress_and_round_files(self):
        env = self.mk(variants=("V1", "V3"), passes=1)
        ev = env.start_test()
        self.assertEqual(ev["rc"], {"cmd": 0, "finish": 0})
        self.assertEqual(ev["b1"]["steward"], "continue")
        st = env.state()
        self.assertEqual((st["round"], st["last_round"], st["status"], st["stage"]), ("T0001", "T0001", "waiting", "A"))
        pr = env.progress()
        self.assertEqual(list(pr), list(N.TOP_KEYS))
        self.assertEqual([(b["id"], b["variant"], b["rounds"], b["status"]) for b in pr["batches"]],
                         [("b01", "V1", ["T0001"], "running"), ("b02", "V3", ["T0002", "T0003"], "pending")])
        self.assertEqual((pr["phase"], pr["current"], pr["finalists"], pr["halted"]), ("step1", "b01", None, False))
        for i in (1, 2, 3):
            head = json.loads(env.remote_show(f"word/T000{i}.json"))
            self.assertEqual(head["stages"], "A")
        self.assertEqual(env.remote_show("de_used_emoji.txt"), "")
        self.assertIn("b01", env.remote_show("metrics/de_b1_progress.md"))
        self.assertTrue(any("開始測試" in m for m in env.remote_log()))
        self.assertEqual(env.dirty(), "")

    def test_start_refuses_and_changes_nothing(self):
        env = self.mk(variants=("V1", "V3"), passes=1)
        good = {}
        for name, files in (("state.json 已經存在", {"state.json": "{}"}),
                            ("W 開頭的輪次檔", {"word/W0001.json": "{}"}),
                            ("T 開頭的輸出", {"word/T0001A.json": "[]"}),
                            ("emoji 清單不是空的", {"de_used_emoji.txt": "🏠(Haus)\n"}),
                            ("缺索引檔", {"de_word_index.json": None}),
                            ("缺 paradigm", {"de_paradigm.json": None}),
                            ("進度檔已經存在", {"metrics/de_b1_progress.json": "{}"})):
            keep = {k: (env.remote_show(k) if v is None else None) for k, v in files.items()}
            env.tweak(files)
            ev = env.start_test(finish=False)
            self.assertEqual(ev["rc"]["cmd"], 2, name)
            self.assertIn("不能開始", ev["err"], name)
            self.assertEqual(env.dirty(), "", name)
            self.assertFalse(os.path.exists(os.path.join(env.repo, "word", "T0001.json")) and name != "T 開頭的輸出", name)
            env.tweak({k: (keep[k] if files[k] is None else None) for k in files}, "還原")
        ev = env.start_test(finish=False)                     # 還原之後可以開始
        self.assertEqual(ev["rc"]["cmd"], 0, ev["err"])

    def test_start_refuses_bad_inputs(self):
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.fresh()
        base = ["start", "--repo", env.repo, "--now", env.now, "--actions", env.new("a.json"), "--report", env.new("r.json")]
        alt = os.path.join(env.data, "alt_answers.json")
        write(alt, read(env.answers_path) + "\n")
        rc, _, err = env.run("de_b1_next.py", *base, *env.plan_args, "--answers", alt)
        self.assertEqual(rc, 2, err)
        self.assertIn("答案檔", err)
        bad_plan = os.path.join(env.data, "bad_plan.json")
        write(bad_plan, json.dumps(dict(env.plan, version=9)))
        rc, _, err = env.run("de_b1_next.py", *base, "--plan", bad_plan, "--sample", env.sample_path)
        self.assertEqual(rc, 2, err)
        os.makedirs(os.path.join(env.repo, ".steward_tx"))
        rc, _, err = env.run("de_b1_next.py", *base, *env.plan_args)
        self.assertEqual(rc, 2, err)
        self.assertIn("steward_tx", err)
        shutil.rmtree(os.path.join(env.repo, ".steward_tx"))
        self.assertEqual(env.dirty(), "")

    # --- 一整個流程 ---
    def test_full_flow_publishes_only_progress_until_finished(self):                      # S02 ②、S04、S12、N12
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        env.wrong["T0001"] = self.wrongable(env, "T0001")
        env.wrong["T0002"] = self.wrongable(env, "T0002")
        pr = X.drive(env)
        self.assertEqual(pr["phase"], "finished")
        self.assertEqual(env.state()["status"], "done")                                   # state.json 留著
        self.assertEqual(pr["finalists"], ["V1", "V3"])
        titles = self.titles(env)
        self.assertEqual([x for x in titles if x.startswith("[B1]")], ["[B1] 第一步完成", "[B1] 全部完成"])
        self.assertEqual(len(env.fake.issues(state="open", prefix="[B1]")), 1)             # 同時只有一張
        # 輸出從 main 移走，輪次檔留著
        tree = env.g(env.remote, "ls-tree", "-r", "--name-only", "main").split("\n")
        self.assertEqual(sorted(x for x in tree if x.startswith("word/")), [f"word/T{i:04d}.json" for i in range(1, 7)])
        self.assertFalse([x for x in tree if x.startswith(("word_log/T", "attempts/T"))])
        self.assertEqual(env.remote_show("de_used_emoji.txt"), "")
        # 收批的 commit 讀得回輸出
        for b in pr["batches"]:
            self.assertTrue(b["collected"])
            self.assertEqual(env.g(env.remote, "cat-file", "-t", f"{b['commit']}:word/{b['rounds'][0]}{'A' if b['step'] == 1 else 'F'}.json"), "blob")
        # 每一次提交，公開的進度檔都只有白名單的欄位；跑完之前沒有報告
        seen = 0
        for c in self.commits(env):
            p = self.progress_at(env, c)
            if p is None:
                continue
            seen += 1
            self.assertEqual(list(p), list(N.TOP_KEYS))
            for b in p["batches"]:
                self.assertEqual(list(b), list(N.BATCH_KEYS))
            if p["phase"] != "finished":
                files = env.g(env.remote, "ls-tree", "-r", "--name-only", c).split("\n")
                self.assertNotIn("metrics/de_b1_report.md", files)
        self.assertGreater(seen, 6)
        # 報告：沒有答案的值；有第一步的名次與每一批的錯格數
        rep_md, rep_js = env.remote_show("metrics/de_b1_report.md"), env.remote_show("metrics/de_b1_report.json")
        self.assertEqual(leaks(rep_md + rep_js, answer_values(env.answers)), [])
        rep = json.loads(rep_js)
        b1 = next(b for b in rep["step1"]["batches"] if b["id"] == "b01")
        self.assertEqual(b1["lost"], len(env.wrong["T0001"]) * 1)
        self.assertLess(b1["score"]["total"], 90)
        # 再叫一次沒事、不重複通知
        before = env.remote_head()
        ev = env.adv()
        self.assertFalse(ev["b1"]["did"])
        self.assertEqual(env.remote_head(), before)

    def test_same_commit_same_args_does_not_repeat_external_actions(self):                 # S02 ①
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        env.ai_round()
        one = env.adv(finish=False)                                                        # 收批＋派下一批（還沒推送）
        two = env.adv(finish=False)                                                        # 同一個已提交的狀態、同樣的參數
        self.assertEqual((one["b1"]["event"], two["b1"]["event"]), ("collected", "collected"))
        self.assertEqual(one["actions"], two["actions"])
        self.assertEqual(env.remote_log()[0].count("B1"), 0)
        env.adv()                                                                          # 這次推送
        again = env.adv()
        self.assertFalse(again["b1"]["did"])                                               # 推送之後再叫，不重複派工
        self.assertEqual(env.state()["round"], "T0002")

    def test_two_runs_one_cell_apart_publish_identical_progress(self):                      # S04、N10
        runs = []
        for wrong in (False, True):
            env = self.mk(variants=("V1", "V3"), passes=1)
            env.start_test()
            if wrong:
                env.wrong["T0001"] = self.wrongable(env, "T0001")
            X.drive(env)
            seq = []
            for c in self.commits(env):
                p = self.progress_at(env, c)
                if p and p["phase"] != "finished":
                    for b in p["batches"]:
                        b["commit"] = bool(b["commit"])
                    seq.append(p)
            runs.append(seq)
        self.assertGreater(len(runs[0]), 5)
        self.assertEqual(runs[0], runs[1])

    def test_rank_wait_then_finalists_by_hand(self):                                        # S01、S14
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        ev = env.adv(answers=False, extra=["--finalists", "V1"])                           # 第一步還沒收完
        self.assertEqual(ev["rc"]["cmd"], 2)
        self.assertIn("還有批沒收完", ev["err"])
        pr = X.drive(env, answers=False, stop_when=lambda p: p["phase"] == "rank_wait")
        self.assertEqual(pr["phase"], "rank_wait")
        self.assertIn("[B1] 第一步完成，等排名", self.titles(env))
        head = env.remote_head()
        self.assertFalse(env.adv(answers=False)["b1"]["did"])                               # 沒有新的輸入：沒事
        for bad in ("V1,V1", "V9", "", "V1,V2,V3,V4"):
            ev = env.adv(answers=False, extra=["--finalists", bad])
            self.assertEqual(ev["rc"]["cmd"], 2, bad)
        self.assertEqual(env.remote_head(), head)
        ev = env.adv(answers=False, extra=["--finalists", "V3,V1"])
        self.assertEqual((ev["rc"], ev["b1"]["event"]), ({"cmd": 0, "finish": 0}, "step1_done"))
        pr = env.progress()
        self.assertEqual((pr["phase"], pr["finalists"]), ("step2", ["V3", "V1"]))
        self.assertEqual([(b["variant"], b["rounds"]) for b in pr["batches"] if b["step"] == 2],
                         [("V3", ["T0004", "T0005"]), ("V1", ["T0006"])])
        self.assertNotIn("stages", json.loads(env.remote_show("word/T0004.json")))
        head = env.remote_head()
        self.assertFalse(env.adv(answers=False, extra=["--finalists", "V1"])["b1"]["did"])   # 已經決定：忽略
        self.assertEqual(env.remote_head(), head)
        pr = X.drive(env, answers=False)
        self.assertEqual(pr["phase"], "finished")
        self.assertIn("沒有答案檔", env.remote_show("metrics/de_b1_report.md"))

    def test_rank_wait_then_answers_arrive(self):                                           # S02 ②
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        X.drive(env, answers=False, stop_when=lambda p: p["phase"] == "rank_wait")
        ev = env.adv(answers=True)                                                          # 這次帶答案
        self.assertEqual(ev["b1"]["event"], "step1_done")
        pr = env.progress()
        self.assertEqual((pr["phase"], sorted(pr["finalists"])), ("step2", ["V1", "V3"]))
        self.assertEqual(len(pr["batches"]), 4)
        self.assertFalse(env.adv(answers=True)["b1"]["did"])

    def test_finalists_none_finishes_without_second_step(self):                             # N09
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        X.drive(env, answers=False, stop_when=lambda p: p["phase"] == "rank_wait")
        n = len([x for x in env.g(env.remote, "ls-tree", "--name-only", "main", "word/").split("\n") if x])
        ev = env.adv(answers=False, extra=["--finalists", "none"])
        self.assertEqual(ev["b1"]["event"], "finished")
        pr = env.progress()
        self.assertEqual((pr["phase"], pr["finalists"], pr["current"]), ("finished", [], None))
        self.assertEqual(len([x for x in env.g(env.remote, "ls-tree", "--name-only", "main", "word/").split("\n") if x]), n)
        self.assertEqual(env.state()["status"], "done")
        self.assertIn("[B1] 全部完成", self.titles(env))

    # --- 停下來 ---
    def test_tampered_output_halts_then_resume_continues(self):                             # S01、S12
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        env.ai_round()
        orig = env.remote_raw("word/T0001A.json")
        env.tweak({"word/T0001A.json": orig + " "})
        ev = env.adv()
        self.assertEqual((ev["rc"], ev["b1"]["event"]), ({"cmd": 0, "finish": 0}, "halted"))
        pr = env.progress()
        self.assertTrue(pr["halted"])
        self.assertIn("sha256", pr["halt_reason"])
        self.assertFalse(pr["batches"][0]["collected"])
        self.assertTrue(env.remote_show("word/T0001A.json"))                                # 沒有移檔
        self.assertEqual(env.fake.issues(prefix="[B1] 測試停下來")[0]["labels"], ["needs-human"])
        head = env.remote_head()
        self.assertFalse(env.adv()["b1"]["did"])                                            # 沒給 --resume：沒事
        self.assertEqual(env.remote_head(), head)
        env.tweak({"word/T0001A.json": orig})
        ev = env.adv(extra=["--resume"])
        self.assertTrue(ev["b1"]["did"])
        pr = env.progress()
        self.assertEqual((pr["halted"], pr["void_streak"], pr["batches"][0]["collected"]), (False, 0, True))

    def test_halt_flag_clearing_is_committed_even_with_nothing_else_to_do(self):            # N12
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        pr = env.progress()
        pr["halted"], pr["halt_reason"] = True, "測試用"
        env.tweak({"metrics/de_b1_progress.json": json.dumps(pr, ensure_ascii=False, indent=1) + "\n"})
        ev = env.adv(extra=["--resume"])                                                    # 這一批還在等 AI，沒有別的事
        self.assertEqual((ev["rc"]["cmd"], ev["b1"]["did"]), (0, True))
        self.assertFalse(env.progress()["halted"])
        self.assertTrue(env.remote_log()[0])

    def test_skips_reruns_and_two_voids_halt(self):                                         # S06
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        env.force_stop("noncount_limit")                                                    # b01：交付造成的 → zero
        ev = env.adv()
        self.assertEqual((ev["b1"]["event"], ev["b1"]["steward"]), ("skipped", "skip"))
        self.assertEqual(env.state()["status"], "done")
        self.assertIn("[B1] 做法被跳過 b01", self.titles(env))
        pr = env.progress()
        self.assertEqual((pr["batches"][0]["status"], pr["batches"][0]["stop"]["reason"]), ("zero", "noncount_limit"))
        self.assertTrue(pr["batches"][0]["snapshot"])
        env.adv()                                                                           # 收批、派 b02
        self.assertTrue(env.progress()["batches"][0]["collected"])
        env.ai_round()                                                                      # b02 的第 1 輪
        env.force_stop("timeout_limit")                                                     # b02 的第 2 輪沒交 → void
        ev = env.adv()
        self.assertEqual(env.progress()["batches"][1]["status"], "void")
        env.adv()                                                                           # 收批；補跑 b04
        pr = env.progress()
        b03 = pr["batches"][-1]
        self.assertEqual((b03["id"], b03["variant"], b03["rerun_of"], b03["status"], b03["rounds"]),
                         ("b03", "V3", "b02", "running", ["T0004", "T0005"]))
        self.assertEqual(pr["void_streak"], 1)
        env.ai_round()
        env.ai_round()
        env.adv()
        pr = env.progress()
        self.assertEqual((pr["batches"][2]["status"], pr["void_streak"], pr["phase"], pr["finalists"]), ("done", 0, "step2", ["V3"]))
        self.assertEqual((pr["batches"][3]["id"], pr["batches"][3]["status"]), ("b04", "running"))
        # 第二步：V3 兩次都 void → 不再補第 3 批，連續 2 批 void 停下來
        env.force_stop("round_4h")
        env.adv()
        env.adv()                                                                           # 收批、補跑
        self.assertEqual(env.progress()["batches"][-1]["rerun_of"], "b04")
        env.force_stop("tool_error")
        env.adv()
        ev = env.adv()                                                                      # 收批：連續 2 批 void
        pr = env.progress()
        self.assertEqual((ev["b1"]["event"], pr["halted"]), ("halted", True))
        self.assertIn("連續 2 批", pr["halt_reason"])
        n = len(pr["batches"])
        ev = env.adv(extra=["--resume"])
        pr = env.progress()
        self.assertEqual((pr["phase"], len(pr["batches"])), ("finished", n))                # 沒有第 3 批
        rep = json.loads(env.remote_show("metrics/de_b1_report.json"))
        v3 = rep["step2"]["variants"][0]
        self.assertEqual((v3["id"], v3["score"], v3["eliminated"]), ("V3", 0, True))
        self.assertEqual(next(v for v in rep["step1"]["variants"] if v["id"] == "V3")["positions"][0]["orig"], "b02")
        self.assertEqual(next(v for v in rep["step1"]["variants"] if v["id"] == "V1")["eliminated"], True)

    def test_rerun_keeps_the_first_failure_of_the_original_batch(self):                     # N03
        def run(first_bad):
            env = self.mk(variants=("V1",), passes=1)
            env.start_test()
            words = env.round_words("T0001")
            if first_bad:
                ents = json.loads(env.good_out("A", "T0001"))
                del ents[0]["topics"]
                env.open_pr("A", out=X.a_text(ents))
                env.event_pr(env.pr_no)
                self.assertEqual(env.state()["tries"], 2)
            env.force_stop("round_4h")
            env.adv()                                                                       # 被跳過（void）
            env.adv()                                                                       # 收批、補跑
            env.ai_round()
            env.adv()
            pr = X.drive(env)
            rep = json.loads(env.remote_show("metrics/de_b1_report.json"))
            return rep["step1"]["batches"], len(words)
        clean, _ = run(False)
        carried, _ = run(True)
        c, k = clean[-1], carried[-1]
        self.assertEqual(c["tries"], [1])
        self.assertEqual(k["tries"], [2])                                                   # 原批的 1 次 fail ＋ 補跑的 pass
        self.assertEqual(k["first_errors"], [1])                                            # 第 1 次交付看原批
        self.assertLess(k["score"]["total"], c["score"]["total"])

    # --- 通知（S10、N07） ---
    def test_notice_not_sent_when_push_fails_and_sent_once_after_rerun(self):
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        X.drive(env, answers=False, stop_when=lambda p: p["phase"] == "step1" and p["batches"][-1]["collected"] is False and
                p["batches"][-2]["collected"])
        while env.state()["status"] == "waiting":
            env.ai_round()
        env.wrap_git(**{str(k): "fail" for k in range(1, 12)})
        ev = env.adv(answers=False)
        self.assertEqual(ev["rc"]["finish"], 2)
        self.assertEqual(env.fake.issues(prefix="[B1]"), [])
        env.unwrap_git()
        env.fake.clear_calls()
        ev = env.adv(answers=False)                                                         # 進度沒變，再做同一件事
        self.assertEqual(ev["rc"]["finish"], 0)
        self.assertEqual([i["title"] for i in env.fake.issues(prefix="[B1]")], ["[B1] 第一步完成，等排名"])
        self.assertFalse(env.adv(answers=False)["b1"]["did"])
        self.assertEqual(len(env.fake.issues(prefix="[B1]")), 1)

    def test_notice_created_but_reported_failed_is_exit_1(self):
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        X.drive(env, answers=False, stop_when=lambda p: p["batches"][-1]["status"] == "running" and p["batches"][-2]["collected"])
        while env.state()["status"] == "waiting":
            env.ai_round()
        env.fake.fail(r"POST repos/o/r/issues$", times=9, mode="after")
        ev = env.adv(answers=False)
        self.assertEqual(ev["rc"]["finish"], 1)                                             # 已推送，但開通知的回報失敗
        self.assertEqual(env.progress()["phase"], "rank_wait")
        self.assertGreaterEqual(len(env.fake.issues(prefix="[B1]")), 1)                      # 建立成功但回報失敗：可能多一張

    # --- 晚到的測試交付 ---
    def test_late_test_delivery_after_finish_is_closed_without_effect(self):                # S03
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        X.drive(env)
        env.fresh()
        before = env.remote_show("state.json")
        n = env.open_pr("A", out=env.good_out("A", "T0001"), rid="T0001", attempt=1)
        ev = env.event_pr(n)
        self.assertEqual(ev["result"]["verdict"], "drop")
        self.assertEqual(env.remote_show("state.json"), before)
        self.assertEqual(env.pr(n)["state"], "closed")

    # --- 報告命令列、登記、讀回 ---
    def test_report_cli_reproduces_published_report_and_detects_tampering(self):            # S12、N01、「輸出移走之後算出的分數相同」
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        env.wrong["T0001"] = self.wrongable(env, "T0001", 2)
        X.drive(env)
        clone = env.clone_remote()
        out = os.path.join(env.root, "private")
        args = ["report", "--repo", clone, *env.plan_args, "--answers", env.answers_path, "--out-dir", out, "--detail"]
        rc, stdout, err = env.run("de_b1_report.py", *args)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(read(os.path.join(out, "de_b1_report.json")))["step1"],
                         json.loads(env.remote_show("metrics/de_b1_report.json"))["step1"])
        self.assertEqual(read(os.path.join(out, "de_b1_names.txt")).strip(), ",".join(env.progress()["finalists"]))
        detail = read(os.path.join(out, "de_b1_detail.md"))
        for w in env.wrong["T0001"]:
            self.assertIn(w, detail)
        self.assertIn("含標準答案", detail)
        # 同一個路徑登記兩次：取最後一筆（N01）
        csvp = os.path.join(clone, "metrics", "de_files.csv")
        rows = read(csvp).split("\n")
        first = next(r for r in rows if "word/T0001A.json" in r)
        cols = first.split(",")
        old = ",".join(cols[:2] + ["0" * 64] + cols[3:])
        write(csvp, "\n".join([rows[0], old] + rows[1:]))
        rc, _, err = env.run("de_b1_report.py", *args)
        self.assertEqual(rc, 0, err)
        # 最後一筆不符：資料被動過，不出名次（結束碼 1）
        write(csvp, "\n".join(rows + [old]))
        rc, _, err = env.run("de_b1_report.py", *args)
        self.assertEqual(rc, 1)
        self.assertIn("sha256", err)
        write(csvp, "\n".join(rows))
        # 沒有 progress 檔、答案檔不對：用法錯誤
        rc, _, err = env.run("de_b1_report.py", "report", "--repo", clone, *env.plan_args, "--answers", env.sample_path,
                             "--out-dir", out)
        self.assertEqual(rc, 2)

    def test_segments_by_sample_seq_add_up_to_a_single_100_word_round(self):                # S11
        env = self.mk(n=100, variants=("V1", "V3"), passes=1)
        env.start_test()
        words = [w["word"] for w in env.round_words("T0001")]
        wrong = [w for w in words if w in env.answers and "gender" in env.answers[w]][::9]
        env.wrong.update({"T0001": wrong, "T0002": [w for w in wrong if words.index(w) < 50],
                          "T0003": [w for w in wrong if words.index(w) >= 50]})
        X.drive(env)
        rep = json.loads(env.remote_show("metrics/de_b1_report.json"))
        bs = {b["variant"]: b for b in rep["step1"]["batches"]}
        self.assertEqual(bs["V1"]["lost"], len(wrong))
        self.assertEqual(bs["V3"]["lost"], len(wrong))
        self.assertEqual(bs["V1"]["cells"], bs["V3"]["cells"])
        self.assertEqual(bs["V1"]["band_lost"], bs["V3"]["band_lost"])
        self.assertEqual(bs["V1"]["first75"], bs["V3"]["first75"])

    def test_placeholders_truncation_flag_and_coverage(self):                               # S08（流程版）
        env = self.mk(variants=("V1", "V3"), passes=1)
        env.start_test()
        env.holes["T0001"] = [w["word"] for w in env.round_words("T0001")][:1]               # 12 字裡 1 個佔位（8%）
        X.drive(env)
        rep = json.loads(env.remote_show("metrics/de_b1_report.json"))
        b1 = next(b for b in rep["step1"]["batches"] if b["id"] == "b01")
        self.assertEqual(b1["placeholders"], 1)
        self.assertFalse(b1["score"]["insufficient"])
        self.assertGreater(b1["score"]["total"], 0)
        self.assertGreaterEqual(b1["unscored"], 1)                                          # 沒交出內容的字，格子算沒評到

    # --- D0075 ---
    def _to_last_round_done(self, env):
        env.start_test()
        X.drive(env, stop_when=lambda pr: pr["phase"] == "step2")
        while env.state()["status"] != "done":
            env.ai_round()

    def test_B01_final_report_readback_failure_halts_then_resume(self):                     # D0075 B01
        env = self.mk(variants=("V1",), passes=1)
        self._to_last_round_done(env)
        csv = env.remote_raw("metrics/de_files.csv")
        bogus = csv + "T0001,word/T0001A.json," + "0" * 64 + ",1,2026-11-27T10:00:00+08:00\n"   # 第一步那一批的歸檔讀回會對不上
        env.tweak({"metrics/de_files.csv": bogus})
        ev = env.adv()
        self.assertEqual((ev["rc"], ev["b1"]["event"]), ({"cmd": 0, "finish": 0}, "halted"))
        pr = env.progress()
        self.assertEqual((pr["phase"], pr["halted"], pr["batches"][-1]["collected"]), ("step2", True, False))
        self.assertIn("sha256", pr["halt_reason"])
        self.assertTrue(env.remote_show("word/T0002F.json"))                                # 最後一批的輸出沒有移走
        tree = env.g(env.remote, "ls-tree", "-r", "--name-only", "main", "metrics/")
        self.assertNotIn("metrics/de_b1_report.json", tree)
        self.assertEqual(len(env.fake.issues(prefix="[B1] 測試停下來")), 1)
        env.tweak({"metrics/de_files.csv": csv})
        ev = env.adv(extra=["--resume"])
        self.assertEqual((ev["rc"]["cmd"], ev["b1"]["event"]), (0, "finished"))
        self.assertEqual(env.progress()["phase"], "finished")
        self.assertTrue(env.remote_show("metrics/de_b1_report.json"))

    def test_B02_human_last_round_refused_in_test_rounds(self):                             # D0075 B02
        env = self.mk(variants=("V1", "V2"), passes=1)
        env.start_test()
        self.assertTrue(env.remote_show("word/T0002.json"))                                 # 下一批的輪次檔已經在
        ev = env.human("continue", last_round="T0002")
        self.assertEqual(ev["rc"]["cmd"], 2)
        self.assertIn("切批由 de_b1_next.py advance 負責", ev["err"])
        self.assertEqual(env.state()["last_round"], "T0001")
        ev = env.human("continue")                                                          # 不帶 --last-round 照樣可以
        self.assertEqual(ev["rc"]["cmd"], 0)
        self.assertEqual(env.state()["last_round"], "T0001")

    def test_B02_state_beyond_batch_halts_with_notice(self):                                # D0075 B02（超出運作假設 10 的防線）
        env = self.mk(variants=("V1", "V2"), passes=1)
        env.start_test()
        st = env.state()
        st["last_round"] = "T0002"
        env.tweak({"state.json": json.dumps(st, ensure_ascii=False, indent=1) + "\n"})
        ev = env.adv()
        self.assertEqual((ev["rc"]["cmd"], ev["b1"]["event"]), (0, "halted"))
        self.assertIn("b01", env.progress()["halt_reason"])
        self.assertEqual(len(env.fake.issues(prefix="[B1] 測試停下來")), 1)

    def _private(self, env, plan=None, detail=False):
        clone = env.clone_remote()
        out = os.path.join(env.root, "private-" + str(len(os.listdir(env.root))))
        plan_args = list(env.plan_args)
        if plan:
            plan_args[plan_args.index("--plan") + 1] = plan
        args = ["report", "--repo", clone, *plan_args, "--answers", env.answers_path, "--out-dir", out] + (["--detail"] if detail else [])
        rc, _, err = env.run("de_b1_report.py", *args)
        return rc, err, out, args

    def test_B03_report_has_spec_fields(self):                                              # D0075 B03
        env = self.mk(variants=("V1",), passes=1)
        env.start_test()
        rid = env.state()["round"]
        bad = X.synth_entries(env.round_words(rid), env.answers)
        del bad[0]["topics"]
        env.ai_round(outs={"A": [X.a_text(bad), "good"]})                                   # 第一次交付檢查沒過，第二次過
        X.drive(env)
        rep = json.loads(env.remote_show("metrics/de_b1_report.json"))
        b1 = rep["step1"]["batches"][0]
        self.assertEqual(b1["tries"], [2])
        self.assertIsInstance(b1["first_delivery_lost"][0], int)                             # 第 1 次交付的原檔照輸出檔名讀回
        self.assertIn("全部欄位", b1["groups"])
        self.assertEqual(set(b1["quality"]), set(b1["band_lost"]))
        self.assertGreater(sum(q["i2"] for q in b1["quality"].values()), 0)                 # I2 在檢查結果的 info（D0077）
        b2 = rep["step2"]["batches"][0]
        self.assertEqual(b2["dispatch"], {"A": 1, "B": 1, "C": 1})
        self.assertEqual(set(b2["models"]), {"A", "B", "C"})
        self.assertEqual(set(b2["b"]), set(RP.B_KEYS))
        self.assertEqual(set(b2["c"]), set(RP.C_KEYS))
        self.assertIn("rate", b2["a_to_f"])
        self.assertGreater(sum(q["i2"] for q in b2["quality"].values()), 0)
        md = env.remote_show("metrics/de_b1_report.md")
        for x in ("#### 各位置的六項分數", "各組：", "各段：", "中文品質（正規化的 A", "B 的問題：", "A 到 F 的修改率", "實際用量（人填）", "派工 A/B/C"):
            self.assertIn(x, md)
        self.assertEqual(md.count("進第二步："), 1)                                         # 第二步的章節不再列
        self.assertNotIn("不一致", md)                                                       # A、B、C 不同的 AI 不算不一致
        self.assertEqual(sorted(rep["models"]), ["A", "B", "C"])

    def test_B03_truncation_flag_in_step2(self):                                            # D0075 B03（第二步的截斷看 A 的原檔）
        env = self.mk(variants=("V1",), passes=1)
        env.start_test()
        X.drive(env, stop_when=lambda pr: pr["phase"] == "step2")
        rid = env.state()["round"]
        cut = X.a_text(X.synth_entries(env.round_words(rid), env.answers)[:-1])
        env.ai_round(outs={"A": [cut, cut, cut]})
        X.drive(env)
        b2 = json.loads(env.remote_show("metrics/de_b1_report.json"))["step2"]["batches"][0]
        self.assertIn("截斷", b2["flags"])
        self.assertEqual(b2["placeholders"], 1)

    def test_D0077_finished_without_rankable_variant(self):                                 # D0077 新問題
        env = self.mk(variants=("V1",), passes=1)
        env.start_test()
        X.drive(env, stop_when=lambda pr: pr["phase"] == "step2")
        rid = env.state()["round"]
        ents = X.synth_entries(env.round_words(rid), env.answers)
        for e in ents[:2]:
            for k in list(e):
                if k != "word":
                    del e[k]
            e["error"] = "無法產生"
        env.ai_round(outs={"A": [X.a_text(ents)]})
        X.drive(env)
        rep = json.loads(env.remote_show("metrics/de_b1_report.json"))
        self.assertEqual((rep["phase"], rep["step2"]["complete"], rep["recommendation"]), ("finished", True, []))
        md = env.remote_show("metrics/de_b1_report.md")
        self.assertIn("測試已完成，沒有符合排名條件的做法", md)
        self.assertNotIn("尚未全部收完", md)

    def test_D0077_models_of_skipped_batch_are_kept(self):                                  # D0077 B03（MODEL）
        class Stub:
            plan = load(PLAN)
            vmap = P.variant_map(plan)
            rows = {"T0001": {"model_A": "other-model"}}
        b = {"id": "b03", "step": 2, "pass": 1, "variant": "V3", "rounds": ["T0001", "T0002"], "status": "void",
             "stop": {"round": "T0002", "stage": "A", "reason": "round_4h"}, "snapshot": None}
        m = RP.collect_batch(Stub(), b, {}, {})
        self.assertEqual(m["models"], {"A": ["other-model"], "B": [], "C": []})

    def test_B03_markdown_shows_actual_empty_finalists(self):                               # D0075 B03
        env = self.mk(variants=("V1", "V2"), passes=1)
        env.start_test()
        X.drive(env, answers=False)
        self.assertEqual(env.progress()["phase"], "rank_wait")
        ev = env.adv(extra=["--finalists", "none"])
        self.assertEqual(ev["b1"]["event"], "finished")
        md = env.remote_show("metrics/de_b1_report.md")
        self.assertIn("進第二步：無", md)
        self.assertIn("實際的名單以上一行為準", md)

    def test_B06_private_report_without_collected_batches(self):                            # D0075 B06
        env = self.mk(variants=("V1", "V2"), passes=1)
        env.start_test()
        rc, err, out, _ = self._private(env)
        self.assertEqual(rc, 0, err)
        rep = json.loads(read(os.path.join(out, "de_b1_report.json")))
        self.assertEqual((rep["step1"]["order"], rep["recommendation"]), ([], []))
        self.assertTrue(all(v["no_data"] for v in rep["step1"]["variants"]))
        self.assertEqual(read(os.path.join(out, "de_b1_names.txt")).strip(), "none")
        self.assertIn("還不能給建議", read(os.path.join(out, "de_b1_report.md")))

    def test_B07_private_report_refuses_other_plan(self):                                   # D0075 B07
        env = self.mk(variants=("V1",), passes=1)
        env.start_test()
        plan = load(env.plan_path)
        plan["scoring"]["time"]["max"] = 4
        other = os.path.join(env.root, "other_plan.json")
        write(other, json.dumps(plan, ensure_ascii=False))
        rc, err, _, _ = self._private(env, plan=other)
        self.assertEqual(rc, 2)
        self.assertIn("計畫檔的 sha256 和進度檔鎖定的不同", err)

    def test_B11_private_report_reads_each_file_once(self):                                 # D0075 B11
        env = self.mk(variants=("V1",), passes=1)
        env.start_test()
        X.drive(env)
        clone = env.clone_remote()
        out = os.path.join(env.root, "private-b11")
        seen = []
        real = RP.git_show

        def counting(repo, commit, rel):
            seen.append(rel)
            return real(repo, commit, rel)
        RP.git_show = counting
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = RP.main(["report", "--repo", clone, *env.plan_args, "--answers", env.answers_path, "--out-dir", out, "--detail"])
        finally:
            RP.git_show = real
        self.assertEqual(rc, 0)
        self.assertEqual(seen.count("word/T0001A.json"), 1)

    def test_B10_finalists_ignored_after_decided(self):                                     # D0075 B10
        env = self.mk(variants=("V1",), passes=1)
        env.start_test()
        X.drive(env, stop_when=lambda pr: pr["phase"] == "step2")
        ev = env.adv(extra=["--finalists", "no-such"])
        self.assertEqual(ev["rc"]["cmd"], 0)


class TestD0075Plan(unittest.TestCase):
    def test_B08_sample_with_given_values_is_refused(self):                                  # D0075 B08
        text = read(SAMPLE)
        lines = text.split("\n")
        lines[1] = lines[1].replace('"given":{}', '"given":{"gender":["x"]}', 1)
        with self.assertRaises(P.Fatal) as cm:
            P.parse_sample("\n".join(lines))
        self.assertIn("given 要是空的物件", str(cm.exception))

    def test_B09_bad_variant_id_type_is_listed_not_crash(self):                               # D0075 B09
        plan = load(PLAN)
        plan["variants"][0]["id"] = []
        errs = P.check_plan(plan)
        self.assertTrue(any("做法的 id 要是 V 加數字" in e for e in errs), errs)


@unittest.skipUnless(HAVE_ANSWERS, "沒有答案檔（答案檔不進公開 repo）")
class TestRandomFailures(unittest.TestCase):
    """隨機失敗的縮小版（D0067 第 10 節）：完整的 100 次用 `python3 -I tests/run_random_b1.py`。
    次數由環境變數 B1_RANDOM_N 決定（預設 3）。"""

    def test_random_failures_small(self):
        import run_random_b1 as RR
        n = int(os.environ.get("B1_RANDOM_N", "3"))
        for i in range(n):
            _, problems, log, _ = RR.one(i)
            self.assertEqual(problems, [], json.dumps(log, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
