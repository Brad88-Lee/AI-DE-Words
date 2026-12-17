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
        self.assertEqual(b["prev"]["round"], "T9001")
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

    def test_continue_last_round_stays_in_batch(self):
        with self.assertRaises(S.Fatal):
            self.e.human("continue", last_round="E9004")
        self.e.human("continue", last_round="E9002")
        self.check(last_round="E9002")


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
        self.assertEqual(st["round_ctx"]["A"], {"a_attempt": 1, "a_tries": 1})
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
        self.assertEqual((r["outcome"], r["stage"], r["reason"], r["attempts"]), ("failed", "A", "a_file_error", 3))
        self.assertEqual(st["pause_level"], 0)
        self.assertIn("E9001 試跑失敗", e.jobs())
        self.assertIn("[wake-claude-A] E9002", e.act["wake"]["issue"]["title"])

    def test_trial_last_round_limit_is_done(self):
        e = self.e
        e.set_state(round="E9003", last_round="E9003")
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
        res = e.deliver("A", out=out, rep=X.report("E9001", "A", 1, "trial0"))
        self.assertEqual(res["verdict"], "drop")
        self.assertIn("別批", res["reasons"][0])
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
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "tool_error"))
        self.assertEqual(self.st()["attempt"], 1)

    def test_b_and_c_not_yet(self):
        e = self.e
        self.assertEqual(e.deliver("A")["verdict"], "pass")
        res = e.deliver("B")
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "tool_error"))
        self.assertIn("第 3b 步", res["reasons"][0])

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


class WordRegression(unittest.TestCase):
    """E 的輪次檔放進 word/ 之前與之後：單字管線的 given 索引、P_CHECK_ID 用到的輪次檔清單逐位元相同（D0208 R02）。"""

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
            code, err = S.run_tool("de_example_chunk.py", ["trial", "--repo", X.ROOT, "--out-dir", os.path.join(d, "e")])
            self.assertEqual(code, 0, err)
            for f in os.listdir(os.path.join(d, "e")):
                shutil.copy(os.path.join(d, "e", f), word)
            with open(os.path.join(word, "E9999.json"), "w", encoding="utf-8") as f:
                f.write("壞掉的檔")                                    # 壞的 E 檔也不擋單字的讀取
            self.assertEqual(D.load_given_index(word), before)
            self.assertEqual(sorted(f for f in os.listdir(word) if D.ROUND_FILE.match(f)), names_before)
            self.assertTrue(all(f[0] in "WT" for f in names_before))
            self.assertGreater(len(before), 5000)


if __name__ == "__main__":
    unittest.main()
