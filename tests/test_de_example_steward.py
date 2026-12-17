#!/usr/bin/env python3
"""例句管線第 3 步（第 3a 段）：總管的換批（switch-batch）、照輪次種類分流、E 的 A 收件、試跑批的 A 失敗、晚到的交付，
以及單字管線（W／T）的回歸。規格：D0206＋D0208 第三節 R01～R03、R08＋D0211、D0213、D0215。

執行（在 repo 根目錄）：python3 -I -m unittest discover -s tests -p test_de_example_steward.py -v
- 架子在 tests/example_env.py：暫存的 git repo（真的成品與索引）、switch-batch 切出試跑三輪，A 的正確交付是合成的佔位句。
- 檢查程式一律真的用命令列跑（de_example_report.py、de_check_example.py、de_example_chunk.py）。
"""
import json
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import example_env as X   # noqa: E402

S, W, D = X.S, X.W, X.W.D
ROUNDS = ["E9001", "E9002", "E9003"]


class Base(unittest.TestCase):
    switch = True
    start = True

    def setUp(self):
        self.e = X.Env(switch=self.switch, start=self.start)
        self.addCleanup(self.e.close)

    def st(self):
        return self.e.state()

    def check(self, **want):
        st = self.st()
        for k, v in want.items():
            self.assertEqual(st[k], v, f"{k}：{ {x: st[x] for x in ('round', 'stage', 'status', 'attempt', 'tries', 'pause_reason')} }")

    def bad_a(self, mutate):
        """正確的 A 改壞一處。"""
        entries = X.synth_a(self.e.round_json())
        mutate(entries)
        return X.a_text(entries)


class SwitchBatch(Base):
    start = False

    def test_switch_writes_round_files_and_state(self):
        e, st = self.e, self.st()
        self.assertEqual((st["round"], st["last_round"], st["stage"], st["status"]), ("E9001", "E9003", "A", "stopped"))
        b = st["batch"]
        self.assertEqual(b["batch_id"], "trial1")
        self.assertEqual(b["rounds"], ROUNDS)
        self.assertEqual(b["mode"], "trial")
        self.assertEqual(b["source_commit"], e.head)
        self.assertEqual(b["prev"]["round"], "W0056")
        self.assertEqual((b["past_batches"], b["log"]), ([], {}))
        self.assertEqual(b["results"], {})
        self.assertEqual(b["manifest"], "word/manifest_trial1.json")
        self.assertEqual(b["manifest_sha256"], S.sha256_file(e.path("word/manifest_trial1.json")))
        for r in ROUNDS:
            rnd = e.round_json(r)
            self.assertEqual((rnd["round"], rnd["batch_id"], rnd["source"]["commit"]), (r, "trial1", e.head))
        self.assertIn("| 換批 | trial1（trial）：E9001～E9003", e.jobs())
        self.assertIsNone(e.act["wake"])                                 # 換批不派工：continue 才開跑
        # 換完照 continue 開跑：A、waiting、叫 Claude
        e.human("continue")
        self.check(round="E9001", stage="A", status="waiting", attempt=1)
        self.assertEqual(e.act["wake"]["actor"], "claude")
        self.assertIn("[wake-claude-A] E9001", e.act["wake"]["issue"]["title"])

    def test_cli_round_check_passes_on_written_files(self):
        e = self.e
        for r in ROUNDS:
            code, err = S.run_tool("de_check_example.py",
                                   ["round", e.path(f"word/{r}.json"), *S._example_round_args(e.repo, self.st(), r)])
            self.assertEqual(code, 0, err)

    def test_refusals_change_nothing(self):
        e = self.e
        before = e.snapshot()
        with self.assertRaises(S.Fatal):                                 # 已經在這一批（不是 done）
            e.switch()
        e.set_state(stage="done", status="done", round="E9003")
        before = e.snapshot()
        with self.assertRaises(S.Fatal):                                 # 這一批做完：正式批的切法還沒做
            e.switch(batch="formal1")
        self.assertEqual(e.snapshot(), before)


class SwitchRefusals(Base):
    switch = False

    def test_bad_inputs_and_preconditions(self):
        e = self.e
        before = e.snapshot()
        tree = X.git(e.repo, "rev-parse", "HEAD^{tree}")
        for kw in ({"batch": "批次"}, {"commit": "abc"}, {"commit": tree}, {"commit": "0" * 40}):
            with self.assertRaises(S.Fatal, msg=kw):
                e.switch(**kw)
        self.assertEqual(e.snapshot(), before)
        e.set_state(status="stopped", stage="A")
        with self.assertRaises(S.Fatal):                                 # 不是 done
            e.switch()
        e.set_state(status="done", stage="done")
        os.remove(e.path(S.EXAMPLE_PROMPTS[1]))
        with self.assertRaises(S.Fatal):                                 # 例句的 prompt 不齊（第 4 步之前不能開跑）
            e.switch()
        with open(e.path(S.EXAMPLE_PROMPTS[1]), "w", encoding="utf-8") as f:
            f.write("x\n")
        with open(e.path("word/E9002.json"), "w", encoding="utf-8") as f:
            f.write("{}\n")
        with self.assertRaises(S.Fatal):                                 # 不覆蓋已經存在的檔
            e.switch()
        os.remove(e.path("word/E9002.json"))
        with open(e.path("metrics/de_b1_progress.json"), "w", encoding="utf-8") as f:
            json.dump({"phase": "running"}, f)
        with self.assertRaises(S.Fatal):                                 # B1 進行中
            e.switch()
        os.remove(e.path("metrics/de_b1_progress.json"))
        e.switch()
        self.assertEqual(self.st()["round"], "E9001")

    def test_word_state_has_no_batch_key(self):
        self.assertNotIn("batch", S.R.load_json(self.e.path("state.json")))
        self.assertIsNone(S.load_state(self.e.repo)["batch"])


class StateShape(Base):
    def test_e_round_needs_batch(self):
        e = self.e
        good = self.st()
        st = dict(good, batch=None)
        S.jsave(e.path("state.json"), st)
        with self.assertRaises(S.Fatal):
            S.load_state(e.repo)
        st = json.loads(json.dumps(good))
        st["batch"]["rounds"] = ["E9002", "E9003"]
        S.jsave(e.path("state.json"), st)
        with self.assertRaises(S.Fatal):
            S.load_state(e.repo)

    def test_continue_last_round_is_fixed_to_batch_end(self):
        # D0218 S03：終點固定是批次的最後一輪，不能縮短也不能延長
        for r in ("E9004", "E9002", "E9001"):
            with self.assertRaises(S.Fatal, msg=r):
                self.e.human("continue", last_round=r)
        self.e.human("continue", last_round="E9003")
        self.check(last_round="E9003")


class StageA(Base):
    def test_pass_goes_to_b_and_keeps_raw_bytes(self):
        e = self.e
        out, _ = e.good("A")
        res = e.deliver("A")
        self.assertEqual(res["verdict"], "pass", res["reasons"])
        self.assertEqual(e.text("word/E9001A.json"), out)                # 不正規化：main 上的 A 就是交付的原檔
        self.assertTrue(e.exists("word_log/E9001A_check.md"))
        self.assertTrue(e.exists("word_log/E9001A_done.md"))
        self.assertFalse(e.exists("word_log/E9001A_raw.json"))
        self.check(stage="B", status="waiting")
        self.assertEqual(e.act["wake"], {"actor": "codex", "issue": None})
        st = self.st()
        ctx = st["round_ctx"]["A"]
        self.assertEqual({k: ctx[k] for k in ("a_attempt", "a_tries")}, {"a_attempt": 1, "a_tries": 1})
        self.assertEqual(sorted(ctx["files"]), ["word/E9001A.json", "word_log/E9001A_check.md", "word_log/E9001A_done.md"])
        self.assertEqual(ctx["files"]["word/E9001A.json"], S.sha256_file(e.path("word/E9001A.json")))   # D0221 BC02
        self.assertEqual(st["round_stats"]["words"], 100)
        names = [c["name"] for c in res["commands"]]
        self.assertEqual(names, ["a_identity", "a_check", "a_report"])
        for c in res["commands"]:
            self.assertIn(c["script"], ("de_example_report.py", "de_check_example.py"))
        # 單字管線的資源沒有動（R02）
        self.assertFalse(e.exists("word_log/de_doubts.jsonl"))
        self.assertEqual(e.text("de_used_emoji.txt"), X.W.read(os.path.join(X.ROOT, "de_used_emoji.txt")))

    def test_content_fail_then_retry(self):
        e = self.e

        def broken(entries):
            entries[0]["senses"][0]["examples"][0]["form"] = ["Nichtimsatz"]
        res = e.deliver("A", out=self.bad_a(broken))
        self.assertEqual(res["verdict"], "fail")
        self.assertTrue({x["rule"] for x in res["errors"]} & {"E9a", "E9c"}, res["errors"][:3])
        self.check(stage="A", status="waiting", attempt=2, tries=2)
        self.assertTrue(e.exists("attempts/E9001A-try1/check_report.md"))
        self.assertIn("不收前段", e.text("attempts/E9001A-try1/check_report.md"))
        self.assertEqual(e.deliver("A")["verdict"], "pass")

    def test_error_entry_and_truncation_are_failures(self):
        e = self.e

        def err(entries):
            entries[3] = {"word": entries[3]["word"], "error": "寫不出來"}
        self.assertEqual(e.deliver("A", out=self.bad_a(err))["verdict"], "fail")
        good, _ = e.good("A")
        cut = good[: len(good) // 2]
        res = e.deliver("A", out=cut)
        self.assertEqual(res["verdict"], "fail")
        self.check(attempt=3, tries=3)

    def test_fenced_output_is_failure(self):
        good, _ = self.e.good("A")
        res = self.e.deliver("A", out="```json\n" + good + "```\n")
        self.assertEqual(res["verdict"], "fail")
        self.assertIn("E1g", {x["rule"] for x in res["errors"]})

    def test_trial_limit_records_and_moves_on(self):
        e = self.e

        def broken(entries):
            entries[0]["senses"][0]["examples"][0]["len"] = "長"
        for _ in range(3):
            res = e.deliver("A", out=self.bad_a(broken))
            self.assertEqual(res["verdict"], "fail")
        st = self.st()
        self.assertEqual((st["round"], st["stage"], st["status"], st["attempt"]), ("E9002", "A", "waiting", 1))
        r = st["batch"]["results"]["E9001"]
        self.assertEqual((r["outcome"], r["stage"], r["reason"], r["last_attempt"], r["tries"], r["deliveries"]),
                         ("failed", "A", "a_file_error", 3, 3, {"A": 3, "B": 0, "C": 0}))
        log = st["batch"]["log"]["E9001"]["A"]
        self.assertEqual([x["verdict"] for x in log], ["fail"] * 3)
        self.assertEqual([x["checked_sentences"] for x in log], [424] * 3)
        self.assertEqual(st["pause_level"], 0)
        self.assertIn("E9001 試跑失敗", e.jobs())
        self.assertIn("[wake-claude-A] E9002", e.act["wake"]["issue"]["title"])

    def test_trial_last_round_limit_is_done(self):
        e = self.e
        b = self.st()["batch"]
        b["results"] = {r: {"outcome": "failed"} for r in ("E9001", "E9002")}
        e.set_state(round="E9003", batch=b)
        for _ in range(3):
            self.assertEqual(e.deliver("A", out=None)["verdict"], "fail")   # 缺輸出檔
        st = self.st()
        self.assertEqual((st["stage"], st["status"]), ("done", "done"))
        self.assertEqual(st["batch"]["results"]["E9003"]["reason"], "a_file_error")
        with self.assertRaises(S.Fatal):                                 # 批次做完：continue 不能往下（要換批）
            e.human("continue")

    def test_report_problems(self):
        e = self.e
        out, _ = e.good("A")
        rep = X.report("E9001", "A", 1, "trial1", gate="FAIL")
        self.assertEqual(e.deliver("A", out=out, rep=rep)["verdict"], "fail")
        rep = X.report("E9001", "A", 2, "trial1", output="word/x.json")
        res = e.deliver("A", out=out, rep=rep)
        self.assertEqual(res["verdict"], "fail")
        self.assertIn("S12a", {x["rule"] for x in res["errors"]})


class Identity(Base):
    def test_other_batch_and_old_attempt_are_dropped(self):
        e = self.e
        out, _ = e.good("A")
        b = self.st()["batch"]
        b["past_batches"] = ["trial0"]                                   # 已知的舊批（D0218 S07）
        e.set_state(batch=b)
        res = e.deliver("A", out=out, rep=X.report("E9001", "A", 1, "trial0"))
        self.assertEqual(res["verdict"], "drop")
        self.assertIn("已經結束的批次", res["reasons"][0])
        res = e.deliver("A", out=out, rep=X.report("E9001", "A", 1, "trial0", agent="codex"))   # 舊批先於 AGENT 錯
        self.assertEqual(res["verdict"], "drop")
        res = e.deliver("A", out=out, rep=X.report("E9001", "A", 1, "tria1"))        # 不認得的批次名（打錯字）：要更正
        self.assertEqual(res["verdict"], "noncount")
        e.deliver("A", out="[]\n")                                     # 失敗一次：attempt 2
        res = e.deliver("A", out=out, rep=X.report("E9001", "A", 1, "trial1"))
        self.assertEqual(res["verdict"], "drop")
        res = e.deliver("A", out=out, rep=X.report("E9001", "A", 2, "trial1", agent="codex"))
        self.assertEqual(res["verdict"], "noncount")
        res = e.deliver("A", out=out, rep=X.report("E9001", "A", 9, "trial1"))
        self.assertEqual(res["verdict"], "noncount")

    def test_late_word_or_other_batch_files_are_dropped(self):
        e = self.e
        for files in ({"word/W0003A.json": "[]", "word_log/W0003A_done.md": "x"},
                      {"word/T9001C.json": "{}"},
                      {"word/E0001A.json": "[]", "word_log/E0001A_done.md": "x"}):
            res = e.validate(files)
            self.assertEqual(res["verdict"], "drop", files)
            e.apply()
        self.check(round="E9001", stage="A", status="waiting", noncount_streak=0)
        res = e.validate({"word/E9002A.json": "[]", "word_log/E9002A_done.md": "x"})   # 同一批、還沒到的輪：不合規
        self.assertEqual(res["verdict"], "noncount")


class Halts(Base):
    def test_manifest_tampered_halts_and_keeps_pr(self):
        e = self.e
        with open(e.path("word/manifest_trial1.json"), "ab") as f:
            f.write(b" ")
        res = e.deliver("A")
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))
        st = self.st()
        self.assertEqual((st["status"], st["held_pr"], st["attempt"]), ("stopped", res["pr"], 1))   # 不算 A 的次數
        self.assertFalse(e.act["close_pr"])

    def test_round_file_tampered_halts(self):
        # 輪次檔被改過（和清冊記的 sha256 不同）：de_check_example 結束碼 2 → 停批、不算 A 的次數（D0215 N04）
        e = self.e
        with open(e.path("word/E9001.json"), "ab") as f:
            f.write(b" ")
        res = e.deliver("A")
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))   # 上游核對（round 回 1）
        self.assertEqual(self.st()["attempt"], 1)

    def test_b_without_a_on_main_halts(self):
        # 第 3b 步之後 B、C 照常收件（tests/test_de_example_bc.py）；上游的 A 不在 main 上 → 停止、不扣次數
        e = self.e
        self.assertEqual(e.deliver("A")["verdict"], "pass")
        os.remove(e.path("word/E9001A.json"))
        res = e.deliver("B", out="{}", rep=X.report("E9001", "B", 1, "trial1"))
        self.assertEqual(res["verdict"], "halt")
        self.assertEqual(self.st()["attempt"], 1)

    def test_rules_version_changed_halts(self):
        e = self.e
        rules = os.path.join(X.SCRIPTS, "de_check_rules_example.json")
        data = json.loads(X.W.read(rules))
        data["version"] += 1
        tmp_rules = os.path.join(e.root, "rules.json")
        with open(tmp_rules, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        real = S.run_tool

        def tool(script, argv):
            if script == "de_check_example.py":
                argv = list(argv) + ["--rules", tmp_rules]
            return real(script, argv)
        S.run_tool = tool
        self.addCleanup(lambda: setattr(S, "run_tool", real))
        res = e.deliver("A")
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "tool_error"))


class D0218(Base):
    """D0218 S01～S09 的回歸測試（審查重現的情境）。"""

    def fail_round(self, n=3):
        for _ in range(n):
            self.assertEqual(self.e.deliver("A", out=None)["verdict"], "fail")

    def tamper_kind(self, rid="E9001", kind="word"):
        p = self.e.path(f"word/{rid}.json")
        d = json.loads(X.W.read(p))
        d["kind"] = kind
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)

    # --- S01 上游錯誤不能因為交付缺檔變成 A 失敗 ---
    def test_s01_bad_round_file_is_not_dispatched(self):
        e = X.Env(start=False)
        self.addCleanup(e.close)
        p = e.path("word/E9001.json")
        d = json.loads(X.W.read(p))
        d["kind"] = "word"
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        e.human("continue")
        st = e.state()
        self.assertEqual((st["status"], st["pause_reason"]), ("stopped", "no_round_file"))
        self.assertIsNone(e.act["wake"])

    def test_s01_bad_round_and_missing_report_halts(self):
        e = self.e
        self.tamper_kind()
        res = e.deliver("A", rep=None)
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "tool_error"))
        self.check(status="stopped", attempt=1, tries=1)
        self.assertEqual(self.st()["batch"]["results"], {})

    def test_s01_round_file_bytes_changed_and_missing_output_halts(self):
        e = self.e
        with open(e.path("word/E9001.json"), "ab") as f:
            f.write(b"\n")
        res = e.deliver("A", out=None)
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))
        self.check(attempt=1)

    def test_s01_bad_accepted_f_and_missing_output_halts(self):
        e = self.e
        # 這一批不應該有的 F（目前這一輪、後面的輪次）：批次的檔案核對（inconsistent）；別批壞掉的 F：檢查程式讀不了（tool_error）
        for name, why in (("E9001F", "inconsistent"), ("E9002F", "inconsistent"), ("E0005F", "tool_error")):
            with open(e.path(f"word/{name}.json"), "w", encoding="utf-8") as f:
                f.write("[]")
            for kw in ({}, {"out": None}, {"rep": None}):
                res = e.deliver("A", apply=False, **kw)
                self.assertEqual((res["verdict"], res["halt"]), ("halt", why), (name, kw))
            os.remove(e.path(f"word/{name}.json"))
        self.check(attempt=1)

    def test_s01_word_round_with_example_kind_is_refused(self):
        with open(self.e.path("word/W0057.json"), "w", encoding="utf-8") as f:
            json.dump({"round": "W0057", "kind": "example", "words": [{"word": "x"}]}, f)
        self.assertIn("kind", S.round_problem(self.e.repo, "W0057"))

    # --- S02 第一批只從 W/done 換 ---
    def test_s02_switch_from_t_done_is_refused(self):
        e = X.Env(switch=False)
        self.addCleanup(e.close)
        e.set_state(round="T9001", last_round="T9001")
        before = e.snapshot()
        with self.assertRaises(S.Fatal):
            e.switch()
        self.assertEqual(e.snapshot(), before)
        self.assertFalse(e.exists("word/E9001.json"))

    # --- S03 試跑批不能提早結束、寫不出讀不回的狀態 ---
    def test_s03_state_shape(self):
        e, good = self.e, self.st()
        for mut in (lambda st: st.update(last_round="E9001"),
                    lambda st: st["batch"]["results"].update(E9002={"outcome": "failed"}),
                    lambda st: st["batch"]["rounds"].append("E9002"),
                    lambda st: st["batch"].update(manifest="word/other.json"),
                    lambda st: st["batch"]["results"].update(E9001={"outcome": "maybe"})):
            st = json.loads(json.dumps(good))
            mut(st)
            S.jsave(e.path("state.json"), st)
            with self.assertRaises(S.Fatal):
                S.load_state(e.repo)
        S.jsave(e.path("state.json"), good)
        S.load_state(e.repo)

    def test_s03_init_and_redo_before_first_dispatch(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(S.Fatal):
                S.init_state(d, X.T0, "E9001", "E9003")
            self.assertFalse(os.path.exists(os.path.join(d, "state.json")))
        e = X.Env(start=False)
        self.addCleanup(e.close)
        with self.assertRaises(S.Fatal):
            e.human("redo", stage="A")
        e.human("continue")
        e.human("redo", stage="A")
        self.assertEqual(e.state()["attempt"], 2)

    def test_s03_state_cannot_skip_or_shorten_manifest(self):
        """D0221 BC04：state 的輪次要和清冊逐輪相同；單方面跳號或縮批（終點一起改）都停下、不扣次數。"""
        for rounds in (["E9001", "E9003"], ["E9001"]):
            e = X.Env()
            self.addCleanup(e.close)
            b = e.state()["batch"]
            b["rounds"] = rounds
            e.set_state(batch=b, last_round=rounds[-1])
            res = e.deliver("A")
            self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"), rounds)
            self.assertIn("清冊", res["reasons"][0])
            st = e.state()
            self.assertEqual((st["status"], st["attempt"], st["batch"]["results"]), ("stopped", 1, {}))

    # --- S04 句數取最外層；每次 A 都有紀錄；截斷與重試分開記 ---
    def test_s04_pass_records_sentences(self):
        e = self.e
        res = e.deliver("A")
        self.assertEqual(res["stats"]["sentences"], 424)
        rec = self.st()["batch"]["log"]["E9001"]["A"][-1]
        self.assertEqual((rec["verdict"], rec["checked_sentences"], rec["truncated"]), ("pass", 424, False))
        self.assertGreater(rec["output_bytes"], 0)

    def test_s04_truncated_after_redo(self):
        e = self.e
        e.human("redo", stage="A")                                       # attempt 2
        good, _ = e.good("A")
        for _ in range(3):
            res = e.deliver("A", out=good.rstrip()[:-1])                  # 只缺結尾的 ]
            self.assertEqual(res["verdict"], "fail")
        r = self.st()["batch"]["results"]["E9001"]
        self.assertEqual((r["last_attempt"], r["tries"], r["deliveries"], r["truncated_any"]), (4, 3, {"A": 3, "B": 0, "C": 0}, True))
        log = self.st()["batch"]["log"]["E9001"]["A"]
        self.assertTrue(all(x["diagnosis"]["cut_tail"] for x in log))
        self.assertEqual([x["attempt"] for x in log], [2, 3, 4])

    # --- S05 工具回 1 時只認明確的 FAIL＋有效 ERROR ---
    def test_s05_tool_contract(self):
        e = self.e
        real = S.run_tool
        cases = [(1, {"gate": "REPORT", "errors": [{"rule": "E1"}], "warns": [], "counts": {"ERROR": 1}}),
                 (1, {"gate": "FAIL", "errors": [], "warns": [], "counts": {"ERROR": 0}}),
                 (0, {"gate": "PASS", "errors": [{"rule": "E1"}], "warns": [], "counts": {"ERROR": 1}}),
                 (1, {"gate": "FAIL", "errors": ["E1"], "warns": [], "counts": {"ERROR": 1}}),
                 (1, {"gate": "FAIL", "errors": [{"rule": "E1"}], "warns": [], "counts": {"ERROR": 2}}),
                 (1, {"gate": "FAIL", "errors": [{"rule": "E1"}], "warns": []}),
                 (1, None)]
        for code, body in cases:
            def fake(script, argv, code=code, body=body):
                if script == "de_check_example.py" and argv[0] == "check":
                    if body is not None:
                        rep = dict(body, tool="de_check_example", round="E9001", stage="A", attempt=1)
                        with open(argv[argv.index("--json") + 1], "w", encoding="utf-8") as f:
                            json.dump(rep, f)
                    return code, ""
                return real(script, argv)
            S.run_tool = fake
            try:
                res = e.deliver("A", apply=False)
            finally:
                S.run_tool = real
            self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"), (code, body))

        def wrong_round(script, argv):
            code, err = real(script, argv)
            if script == "de_check_example.py" and argv[0] == "check":
                jp = argv[argv.index("--json") + 1]
                rep = json.loads(X.W.read(jp))
                rep["round"] = "E9002"
                with open(jp, "w", encoding="utf-8") as f:
                    json.dump(rep, f)
            return code, err
        S.run_tool = wrong_round
        try:
            res = e.deliver("A", apply=False)
        finally:
            S.run_tool = real
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))
        self.check(attempt=1)

    # --- S06 暫停中到上限：記結果、換輪，但到期才派 ---
    def test_s06_limit_while_paused_waits(self):
        e = self.e
        self.fail_round()                                                # E9001 → E9002
        self.fail_round(2)
        e.tick()
        S.pause_for(e.repo, e.now, "round_4h")
        until = self.st()["paused_until"]
        S.record_issue(e.repo, e.now, 101)
        e.deliver("A", out=None)
        st = self.st()
        self.assertEqual((st["round"], st["stage"], st["status"], st["paused_until"], st["pause_reason"]),
                         ("E9003", "A", "paused", until, "round_4h"))
        self.assertIsNone(e.act["wake"])
        self.assertIn("暫停中", e.jobs())
        self.assertEqual(st["batch"]["results"]["E9002"]["reason"], "a_file_error")
        e.now = S.add_hours(until, 0.1)
        act = S.on_resume_due(e.repo, e.now)
        self.assertEqual(self.st()["status"], "waiting")
        self.assertIn("[wake-claude-A] E9003", act["wake"]["issue"]["title"])

    def test_s06_batch_end_closes_notices_and_asks_human(self):
        e = self.e
        for _ in range(2):
            self.fail_round()
        S.record_issue(e.repo, e.now, 101)
        self.fail_round()
        st = self.st()
        self.assertEqual((st["stage"], st["status"]), ("done", "done"))
        self.assertTrue(e.act["close_wake_issues"])
        self.assertEqual(e.act["close_issue"], 101)
        self.assertIn("[批次結束] trial1", e.act["open_issue"]["title"])
        self.assertEqual(set(st["batch"]["results"]), set(ROUNDS))
        report = e.text(st["batch"]["results"]["E9003"]["report"])
        self.assertIn("批次結束", report)
        self.assertNotIn("短暫停", report)
        self.assertIn("批次的最後一輪", e.jobs())

    # --- S07 全部過期的混合交付只關 ---
    def test_s07_mixed_stale_is_dropped(self):
        e = self.e
        self.fail_round()                                                # 現在 E9002-A
        for files in ({"word/E9001A.json": "[]"}, {"word/E9001A.json": "[]", "word/W0001A.json": "[]"},
                      {"word/E9001C.json": "[]", "word_log/T9001A_done.md": "x"}):
            res = e.validate(files)
            self.assertEqual(res["verdict"], "drop", files)
            e.apply()
        self.check(noncount_streak=0)
        self.assertIsNone(e.act["wake"])
        for files in ({"word/E9001A.json": "[]", "word/E9002A.json": "[]"},       # 夾了這一次的檔
                      {"word/E9001A.json": "[]", "word/E9003A.json": "[]"},       # 夾了還沒到的輪
                      {"word/E9001A.json": "[]", "docs/x.md": "x"}):              # 夾了白名單外的路徑
            self.assertEqual(e.validate(files)["verdict"], "noncount", files)

    def test_s07_duplicate_identity_is_noncount(self):
        e = self.e
        out, _ = e.good("A")
        b = self.st()["batch"]
        b["past_batches"] = ["trial0"]
        e.set_state(batch=b)
        rep = X.report("E9001", "A", 1, "trial0").replace("BATCH: trial0\n", "BATCH: trial0\nBATCH: trial1\n")
        self.assertEqual(e.deliver("A", out=out, rep=rep)["verdict"], "noncount")

    # --- S08 AGENT 完整比對；分隔線必有 ---
    def test_s08_agent_exact_and_separator(self):
        e = self.e
        out, rep = e.good("A")
        self.assertEqual(e.deliver("A", out=out, rep=rep.replace("AGENT: claude", "AGENT: claudexyz"))["verdict"],
                         "noncount")
        res = e.deliver("A", out=out, rep=rep.split("---")[0])
        self.assertEqual(res["verdict"], "fail")
        self.assertTrue(any("分隔線" in x["msg"] for x in res["errors"]))
        self.assertEqual(e.deliver("A", out=out, rep=X.report("E9001", "A", 2, "trial1").replace("完成。\n", ""))["verdict"],
                         "pass")


class S09(unittest.TestCase):
    """D0218 S09：句首大寫的助動詞也不能頂替多字動詞片語的動詞。"""

    def test_capitalised_aux(self):
        data = {x["word"]: x["senses"][0] for x in json.loads(X.W.read(os.path.join(X.ROOT, "final", "de_final.json")))}
        rules = lambda r: {f[0] if isinstance(f, (list, tuple)) else f.get("rule") for f in r["findings"]}
        for de, form in (("Er ist Chef geworden.", ["ist", "Chef"]), ("Ist er Chef geworden?", ["Ist", "Chef"])):
            self.assertIn("E9c", rules(X.X.analyze(de, "Chef werden", data["Chef werden"], form)), de)
        if "krank sein" in data:
            self.assertNotIn("E9c", rules(X.X.analyze("Ist er krank?", "krank sein", data["krank sein"], ["Ist", "krank"])))


class WordRegression(unittest.TestCase):
    """E 的輪次檔放進 word/ 之前與之後：單字管線的 given 索引、P_CHECK_ID 用到的輪次檔清單逐位元相同（D0208 R02）。"""

    @staticmethod
    def p_check_id(word):
        """W0001 的 P_CHECK_ID（單字管線用目前 word/ 裡的輪次檔算）。"""
        import de_issue as I
        env = I.Env(os.path.join(word, "W0001.json"), os.path.join(X.SCRIPTS, "de_check_rules.json"),
                    os.path.join(X.ROOT, "de_paradigm.json"), os.path.join(X.ROOT, "de_word_index.json"), word,
                    os.path.join(X.ROOT, "de_used_emoji.txt"))
        parts = [S.read_bytes(os.path.join(X.ROOT, p)) for p in
                 ("word/W0001A.json", "word/W0001B.json", "word_log/W0001A_done.md")]
        return I.p_check_id(env, *parts)

    def test_given_index_and_digest_parts(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            word = os.path.join(d, "word")
            os.makedirs(word)
            for f in os.listdir(os.path.join(X.ROOT, "word")):
                if D.ROUND_FILE.match(f):
                    shutil.copy(os.path.join(X.ROOT, "word", f), word)
            before = D.load_given_index(word)
            names_before = sorted(f for f in os.listdir(word) if D.ROUND_FILE.match(f))
            pid_before = self.p_check_id(word)
            self.assertRegex(pid_before, r"^[0-9a-f]{16}$")
            code, err = S.run_tool("de_example_chunk.py", ["trial", "--repo", X.ROOT, "--out-dir", os.path.join(d, "e")])
            self.assertEqual(code, 0, err)
            for f in os.listdir(os.path.join(d, "e")):
                shutil.copy(os.path.join(d, "e", f), word)
            with open(os.path.join(word, "E9999.json"), "w", encoding="utf-8") as f:
                f.write("壞掉的檔")                                    # 壞的 E 檔也不擋單字的讀取
            self.assertEqual(D.load_given_index(word), before)
            self.assertEqual(sorted(f for f in os.listdir(word) if D.ROUND_FILE.match(f)), names_before)
            self.assertEqual(self.p_check_id(word), pid_before)          # 實際的指紋也相同（D0218 第二節第 5 題）
            self.assertTrue(all(f[0] in "WT" for f in names_before))
            self.assertGreater(len(before), 5000)


if __name__ == "__main__":
    unittest.main()
