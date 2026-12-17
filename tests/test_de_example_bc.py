#!/usr/bin/env python3
"""例句管線第 3b 步：E 的 B、C 收件（de_example_issue.py 與總管）、試跑一輪做完記 ok、結批、統計。
規格：D0206 第五、六節＋D0208 第三節 R07、R08、R12＋D0218 第二節第 1 題。

執行（在 repo 根目錄）：python3 -I -m unittest discover -s tests -p test_de_example_bc.py -v
- 架子同 test_de_example_steward（tests/example_env.py）：A 的正確交付是合成的佔位句；B、C 的正確交付由 Env.good 產生。
- 檢查程式一律真的用命令列跑（de_example_report.py、de_example_issue.py、de_check_example.py）。
"""
import copy
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import example_env as X   # noqa: E402

S, W = X.S, X.W
ROUNDS = ["E9001", "E9002", "E9003"]


def new_de(x, tag):
    """同一句換一個寫法（字數不變、正規化後和別句不同）：把開頭的 NrN 換成 NrN<tag>。"""
    y = copy.deepcopy(x)
    head, rest = y["de"].split(" ", 1)
    y["de"] = f"{head}{tag} {rest}"
    return y


class Base(unittest.TestCase):
    def setUp(self):
        self.e = X.Env()
        self.addCleanup(self.e.close)

    def st(self):
        return self.e.state()

    def check(self, **want):
        st = self.st()
        for k, v in want.items():
            self.assertEqual(st[k], v, f"{k}：{ {x: st[x] for x in ('round', 'stage', 'status', 'attempt', 'tries', 'pause_reason')} }")

    def to_b(self):
        self.assertEqual(self.e.deliver("A")["verdict"], "pass")

    def to_c(self, issues=None):
        """A 通過之後交 B；issues 可以是函式（看 main 上的 A 再產生）。"""
        self.to_b()
        if callable(issues):
            issues = issues()
        out, rep = self.e.good("B", issues=issues)
        res = self.e.deliver("B", out=out, rep=rep)
        self.assertEqual(res["verdict"], "pass", res["errors"][:3])
        return res

    def sent(self, w=0, k=0, j=0):
        a = self.e.a_main()
        return a[w]["word"], a[w]["senses"][k]["examples"][j]


class HappyPath(Base):
    def test_three_rounds_ok_and_batch_end(self):
        e = self.e
        for rid in ROUNDS:
            self.check(round=rid, stage="A", status="waiting")
            for res in e.run_round_ok():
                self.assertEqual(res["verdict"], "pass", (rid, res["reasons"], res["errors"][:2]))
        st = self.st()
        self.assertEqual((st["stage"], st["status"], st["last_ok_round"]), ("done", "done", "E9003"))
        b = st["batch"]
        for rid in ROUNDS:
            r = b["results"][rid]
            self.assertEqual((r["outcome"], r["deliveries"]), ("ok", {"A": 1, "B": 1, "C": 1}))
            self.assertEqual(r["f_sha256"], S.sha256_file(e.path(f"word/{rid}F.json")))
            for f in (f"word/{rid}P.json", f"word_log/{rid}P_check.json", f"word_log/{rid}P_check.md",
                      f"word/{rid}C.json", f"word_log/{rid}F_check.md", f"word_log/{rid}C_done.md"):
                self.assertTrue(e.exists(f), f)
        self.assertEqual(b["results"]["E9001"]["sentences"], 424)
        rows = e.text(S.EXAMPLE_ROUNDS_CSV).splitlines()
        self.assertEqual([r.split(",")[0] for r in rows[1:]], ROUNDS)
        self.assertIn("[批次結束] trial1", e.act["open_issue"]["title"])
        self.assertTrue(e.act["close_wake_issues"])
        # 單字管線的資源沒有動（R02）
        self.assertFalse(e.exists("word_log/de_doubts.jsonl"))
        self.assertFalse(e.exists("metrics/de_rounds.csv"))
        self.assertEqual(e.text("de_used_emoji.txt"), W.read(os.path.join(X.ROOT, "de_used_emoji.txt")))
        with self.assertRaises(S.Fatal):
            e.human("continue")

    def test_f_equals_a_without_changes_and_pcheck_first_line(self):
        e = self.e
        self.to_c()
        pc = W.jread(e.path("word_log/E9001P_check.json"))
        self.assertTrue(e.text("word_log/E9001P_check.md").startswith(f"P_CHECK_ID: {pc['p_check_id']}\n"))
        self.assertEqual(e.text("word/E9001P.json"), e.text("word/E9001A.json"))
        self.assertEqual(e.deliver("C")["verdict"], "pass")
        self.assertEqual(e.text("word/E9001F.json"), e.text("word/E9001A.json"))

    def test_next_round_checks_against_accepted_f(self):
        e = self.e
        e.run_round_ok()
        self.check(round="E9002", stage="A", status="waiting")
        # E9002 的 A 抄了 E9001 的 F 的一句 → E6c（跨輪重複）
        f1 = W.jread(e.path("word/E9001F.json"))
        a = X.synth_a(e.round_json())
        a[0]["senses"][0]["examples"][1] = copy.deepcopy(f1[0]["senses"][0]["examples"][1])
        res = e.deliver("A", out=X.a_text(a))
        self.assertEqual(res["verdict"], "fail")
        self.assertIn("E6c", {x["rule"] for x in res["errors"]})


class BFile(Base):
    def deliver_b(self, mutate):
        self.to_b()
        obj = self.e.b_obj("E9001", [])
        mutate(obj)
        _, rep = self.e.good("B")
        return self.e.deliver("B", out=json.dumps(obj, ensure_ascii=False), rep=rep)

    def test_file_errors(self):
        w, x = None, None
        cases = {
            "reviewed 少一句": lambda o: o["reviewed"].pop(5),
            "reviewed 順序": lambda o: o["reviewed"].reverse(),
            "checked": lambda o: o.update(checked=1),
            "多一個鍵": lambda o: o.update(extra=1),
            "round": lambda o: o.update(round="E9002"),
            "gate false": lambda o: o.update(gate={"pass": False, "reason": "沒做完"}),
        }
        for name, mut in cases.items():
            with self.subTest(name):
                e = X.Env()
                self.addCleanup(e.close)
                self.e = e
                res = self.deliver_b(mut)
                self.assertEqual(res["verdict"], "fail", name)
                self.assertEqual(res["fail_class"], "file")

    def test_issue_structure_errors(self):
        e = self.e
        self.to_b()
        w, x = self.sent()
        good = {"word": w, "path": "senses[0].examples[1]", "type": "de_unnatural", "severity": "medium",
                "fix": new_de(x, "b"), "reason": "測試"}
        bad = [dict(good, path="senses[0].examples[1].de"), dict(good, path="senses[9].examples[0]"),
               dict(good, type="len_wrong"), dict(good, severity="uncertain"), dict(good, fix=None),
               dict(good, reason=""), dict(good, word="nichtda"), dict(good, sub="meaning"), dict(good, note="x")]
        for k, iss in enumerate(bad):
            out, rep = e.good("B", issues=[iss])
            res = e.deliver("B", out=out, rep=rep, apply=False)
            self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "file"), (k, iss["path"], res["errors"][:1]))
        out, rep = e.good("B", issues=[good, dict(good)])                # word＋path＋type 重複
        self.assertEqual(e.deliver("B", out=out, rep=rep, apply=False)["fail_class"], "file")
        out, rep = e.good("B", issues=[dict(good, type="zh_wrong", sub="term")])
        self.assertEqual(e.deliver("B", out=out, rep=rep, apply=False)["verdict"], "pass")

    def test_b_limit_in_trial_moves_on(self):
        e = self.e
        self.to_b()
        for _ in range(2):                                               # 和上一次同簽章就到上限（同單字管線 3-4）
            self.assertEqual(e.deliver("B", out=None)["verdict"], "fail")
        st = self.st()
        r = st["batch"]["results"]["E9001"]
        self.assertEqual((r["outcome"], r["stage"], r["reason"]), ("failed", "B", "b_fail_limit"))
        self.check(round="E9002", stage="A", status="waiting")
        self.assertFalse(e.exists("word/E9001F.json"))
        self.assertIn("E9001,trial1,failed,B,b_fail_limit", e.text(S.EXAMPLE_ROUNDS_CSV))


class PAndC(Base):
    def issues(self):
        a = self.e.a_main()
        w0, w1 = a[0]["word"], a[1]["word"]
        x01 = a[0]["senses"][0]["examples"][1]
        arr = copy.deepcopy(a[1]["senses"][0]["examples"])
        arr[2] = new_de(arr[2], "arr")
        return [
            {"word": w0, "path": "senses[0].examples[1]", "type": "de_unnatural", "severity": "high", "fix": new_de(x01, "hi"),
             "reason": "測試 0"},
            {"word": w0, "path": "senses[0].examples[1]", "type": "zh_wrong", "severity": "low", "fix": new_de(x01, "lo"),
             "reason": "測試 1"},                                                  # 同一句、較輕：conflict
            {"word": w0, "path": "senses[0].examples[2]", "type": "other", "severity": "uncertain", "fix": None,
             "reason": "測試 2"},                                                  # uncertain
            {"word": w0, "path": "senses[0].examples[3]", "type": "content", "severity": "medium",
             "fix": copy.deepcopy(a[0]["senses"][0]["examples"][3]), "reason": "測試 3"},   # 和 A 相同：noop
            {"word": w0, "path": "senses[0].examples[0]", "type": "form_wrong", "severity": "medium",
             "fix": {"de": "x"}, "reason": "測試 4"},                              # 格式不對：invalid
            {"word": w1, "path": "senses[0].examples", "type": "m_wrong", "severity": "high", "fix": arr,
             "reason": "測試 5"},                                                  # 整陣列
            {"word": w1, "path": "senses[0].examples[0]", "type": "de_grammar", "severity": "medium",
             "fix": new_de(a[1]["senses"][0]["examples"][0], "s"), "reason": "測試 6"},     # 同義項的單句：conflict
        ]

    def test_p_statuses_and_c_apply_extra(self):
        e = self.e
        self.to_c(self.issues)
        pc = W.jread(e.path("word_log/E9001P_check.json"))
        self.assertEqual([r["status"] for r in pc["issues"]],
                         ["applied", "conflict", "uncertain", "noop", "invalid", "applied", "conflict"])
        a, p = e.a_main(), W.jread(e.path("word/E9001P.json"))
        self.assertTrue(p[0]["senses"][0]["examples"][1]["de"].split()[0].endswith("hi"))
        self.assertTrue(p[1]["senses"][0]["examples"][2]["de"].split()[0].endswith("arr"))
        self.assertEqual(p[1]["senses"][0]["examples"][0], a[1]["senses"][0]["examples"][0])
        # C：選較輕的那一筆（issues[1]）、整陣列 skip 改用單句、另加一筆 extra
        rows = pc["issues"]
        act = {1: "apply", 6: "apply"}
        decisions = [{"word": r["word"], "path": r["path"], "type": r["type"], "action": act.get(r["n"], "skip"),
                      "reason": "測試"} for r in rows]
        x05 = a[0]["senses"][0]["examples"][0]
        extra = [{"word": a[2]["word"], "path": "senses[0].examples[3]",
                  "value": new_de(a[2]["senses"][0]["examples"][3], "ex"), "reason": "C 自己改"}]
        out, rep = e.good("C", decisions=decisions, extra=extra)
        res = e.deliver("C", out=out, rep=rep)
        self.assertEqual(res["verdict"], "pass", res["errors"][:3])
        f = W.jread(e.path("word/E9001F.json"))
        self.assertTrue(f[0]["senses"][0]["examples"][1]["de"].split()[0].endswith("lo"))
        self.assertEqual(f[1]["senses"][0]["examples"][2], a[1]["senses"][0]["examples"][2])   # 整陣列沒套
        self.assertTrue(f[1]["senses"][0]["examples"][0]["de"].split()[0].endswith("s"))
        self.assertTrue(f[2]["senses"][0]["examples"][3]["de"].split()[0].endswith("ex"))
        self.assertEqual(f[0]["senses"][0]["examples"][0], x05)
        log = self.st()["batch"]["log"]["E9001"]
        self.assertEqual((log["C"][-1]["apply"], log["C"][-1]["extra"]), (2, 1))
        self.assertEqual(log["B"][-1]["issues"], 7)

    def test_c_structure_errors(self):
        e = self.e
        self.to_c(self.issues)
        pc = W.jread(e.path("word_log/E9001P_check.json"))
        rows = pc["issues"]
        a = e.a_main()

        def dec(act):
            return [{"word": r["word"], "path": r["path"], "type": r["type"], "action": act.get(r["n"], "skip"),
                     "reason": "測試"} for r in rows]
        w0 = a[0]["word"]
        cases = {
            "invalid 不能 apply": dict(decisions=dec({4: "apply"})),
            "noop 不能 apply": dict(decisions=dec({3: "apply"})),
            "同一句兩筆 apply": dict(decisions=dec({0: "apply", 1: "apply"})),
            "整陣列與單句": dict(decisions=dec({5: "apply", 6: "apply"})),
            "少一筆決定": dict(decisions=dec({})[1:]),
            "extra 和 apply 重疊": dict(decisions=dec({0: "apply"}),
                                       extra=[{"word": w0, "path": "senses[0].examples", "reason": "x",
                                               "value": copy.deepcopy(a[0]["senses"][0]["examples"])}]),
            "extra 句數不對": dict(extra=[{"word": w0, "path": "senses[0].examples", "reason": "x",
                                         "value": copy.deepcopy(a[0]["senses"][0]["examples"][:2])}]),
            "extra 格式": dict(extra=[{"word": w0, "path": "senses[0].examples[0]", "reason": "x", "value": {"de": "x"}}]),
        }
        for name, kw in cases.items():
            out, rep = e.good("C", **kw)
            res = e.deliver("C", out=out, rep=rep, apply=False)
            self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "structure"), (name, res["errors"][:1]))
        c = json.loads(e.good("C")[0])
        for name, mut in {"doubt_views 非空": lambda o: o.update(doubt_views=[{"id": "d001"}]),
                          "多一個鍵": lambda o: o.update(x=1)}.items():
            o = copy.deepcopy(c)
            mut(o)
            res = e.deliver("C", out=json.dumps(o, ensure_ascii=False), apply=False)
            self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "structure"), name)
        o = dict(c, p_check_id="0" * 16)
        res = e.deliver("C", out=json.dumps(o), apply=False)
        self.assertEqual(res["verdict"], "noncount")                     # 舊的 P_check：重新喚醒、不計次數

    def test_warn_views(self):
        e = self.e
        a = X.synth_a(e.round_json())
        x = a[0]["senses"][0]["examples"][0]
        x["de"] = x["de"].replace(" ", "\u00a0", 1)                      # E5n（要回應）；A 照樣通過
        self.assertEqual(e.deliver("A", out=X.a_text(a))["verdict"], "pass")
        out, rep = e.good("B")
        self.assertEqual(e.deliver("B", out=out, rep=rep)["verdict"], "pass")
        pc = W.jread(e.path("word_log/E9001P_check.json"))
        resp = [w for w in pc["warns"] if w["respond"]]
        self.assertEqual([w["rule"] for w in resp], ["E5n"])
        wid = resp[0]["id"]
        for views in ([], [{"id": wid, "view": "fix", "reason": "已改"}],                # 沒回；回 fix 但 F 沒變
                      [{"id": wid, "view": "accept", "reason": "x"}, {"id": wid, "view": "accept", "reason": "x"}],
                      [{"id": "w999", "view": "accept", "reason": "x"}]):
            out, rep = e.good("C", views=views)
            res = e.deliver("C", out=out, rep=rep, apply=False)
            self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "structure"), views)
        fixed = copy.deepcopy(e.a_main()[0]["senses"][0]["examples"][0])
        fixed["de"] = fixed["de"].replace("\u00a0", " ")
        out, rep = e.good("C", views=[{"id": wid, "view": "fix", "reason": "改成一般空格"}],
                          extra=[{"word": a[0]["word"], "path": "senses[0].examples[0]", "value": fixed, "reason": "E5n"}])
        res = e.deliver("C", out=out, rep=rep)
        self.assertEqual(res["verdict"], "pass", res["errors"][:2])

    def test_f_error_is_c_failure_and_limit_moves_on(self):
        e = self.e
        self.to_c()
        a = e.a_main()
        dup = copy.deepcopy(a[0]["senses"][0]["examples"][1])                # 和同輪另一句重複：E6b
        extra = [{"word": a[0]["word"], "path": "senses[0].examples[2]", "value": dict(dup, len=a[0]["senses"][0]["examples"][2]["len"]),
                  "reason": "測試"}]
        for k in range(2):                                               # 同簽章第二次就到上限
            out, rep = e.good("C", extra=extra)
            res = e.deliver("C", out=out, rep=rep)
            self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "f_check"), k)
            self.assertIn("E6b", {x["rule"] for x in res["errors"]})
        st = self.st()
        r = st["batch"]["results"]["E9001"]
        self.assertEqual((r["outcome"], r["stage"], r["reason"]), ("failed", "C", "c_structure_limit"))
        self.check(round="E9002", stage="A", status="waiting")
        self.assertFalse(e.exists("word/E9001F.json"))
        S.load_state(e.repo)

    def test_c_introduced_warns_are_listed(self):
        e = self.e
        self.to_c()
        a = e.a_main()
        x = copy.deepcopy(a[0]["senses"][0]["examples"][0])
        x["zh"] = x["zh"][:-1] + "."                                        # E7c（中文旁半形標點）是 ERROR；改用 E7w：結尾不是 。？！
        x["zh"] = x["zh"][:-1] + "啊"
        out, rep = e.good("C", extra=[{"word": a[0]["word"], "path": "senses[0].examples[0]", "value": x, "reason": "測試"}])
        res = e.deliver("C", out=out, rep=rep)
        self.assertEqual(res["verdict"], "pass", res["errors"][:2])
        md = e.text("word_log/E9001F_check.md")
        self.assertIn("C 新增 E7w", md)
        self.assertEqual(self.st()["batch"]["log"]["E9001"]["C"][-1]["f_introduced"], 1)


class Upstream(Base):
    def test_pcheck_tampered_is_p_mismatch(self):
        e = self.e
        self.to_c()
        p = e.path("word_log/E9001P_check.json")
        pc = W.jread(p)
        pc["p_check_id"] = "f" * 16
        S.jsave(p, pc)
        out, rep = e.good("C")
        res = e.deliver("C", out=out, rep=rep)
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "p_mismatch"))
        self.check(status="stopped", attempt=1)

    def test_b_on_main_changed_is_halt(self):
        e = self.e
        self.to_c()
        with open(e.path("word/E9001B.json"), "a", encoding="utf-8") as f:
            f.write(" ")
        res = e.deliver("C")
        self.assertEqual(res["verdict"], "halt")
        self.check(attempt=1)

    def test_f_of_ok_round_changed_halts_next_round(self):
        e = self.e
        e.run_round_ok()
        with open(e.path("word/E9001F.json"), "a", encoding="utf-8") as f:
            f.write("\n")
        res = e.deliver("A", out=None)
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))
        self.assertIn("sha256", res["reasons"][0])
        self.check(attempt=1)

    def test_redo_b_from_c_moves_files_and_redispatches(self):
        e = self.e
        self.to_c()
        e.human("redo", stage="B")
        self.check(round="E9001", stage="B", status="waiting")
        self.assertFalse(e.exists("word/E9001P.json"))
        out, rep = e.good("B")
        self.assertEqual(e.deliver("B", out=out, rep=rep)["verdict"], "pass")
        self.assertEqual(e.deliver("C")["verdict"], "pass")


if __name__ == "__main__":
    unittest.main()
