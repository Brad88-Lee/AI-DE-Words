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
        arr[1] = new_de(arr[1], "arr")                                   # 整陣列要改兩句以上（D0221 BC09）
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
        ex = [{"word": a[0]["word"], "path": "senses[0].examples[0]", "value": x, "reason": "測試"}]
        out, rep = e.good("C", extra=ex)                                 # F 新出現要回應的 E7w 沒有回應：C 失敗（D0221 BC03）
        res = e.deliver("C", out=out, rep=rep, apply=False)
        self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "structure"))
        self.assertIn("E7w", res["errors"][0]["msg"])
        new = {"rule": "E7w", "word": a[0]["word"], "path": "senses[0].examples[0]", "view": "accept", "reason": "測試保留"}
        for bad in (dict(new, view="fix"), dict(new, path="senses[0].examples[1]")):
            out, rep = e.good("C", extra=ex, views=[bad])
            res = e.deliver("C", out=out, rep=rep, apply=False)
            self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "structure"), bad)
        out, rep = e.good("C", extra=ex, views=[new])
        res = e.deliver("C", out=out, rep=rep)
        self.assertEqual(res["verdict"], "pass", res["errors"][:2])
        md = e.text("word_log/E9001F_check.md")
        self.assertIn("F 新出現 E7w", md)
        log = self.st()["batch"]["log"]["E9001"]["C"]
        self.assertEqual((log[-1]["f_introduced"], log[-1]["f_respond_new"]), (1, 1))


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
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))   # 收件紀錄的 sha256 先擋（D0221 BC02）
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


class D0221(Base):
    """D0221 的反例（BC01～BC11）：上游被改過一律停批、不扣次數；B、C 的處理結果照實際的檢查驗。"""

    def resign(self, stage, rel):
        """模擬「連收件紀錄一起改」：把 round_ctx 裡記的 sha256 換成檔案現在的值（只為了測第二道防線）。"""
        ctx = self.st()["round_ctx"]
        ctx[stage]["files"][rel] = S.sha256_file(self.e.path(rel))
        self.e.set_state(round_ctx=ctx)

    def halted(self, res, why="inconsistent", applied=True):
        self.assertEqual((res["verdict"], res["halt"]), ("halt", why), res["reasons"][:1])
        if applied:
            self.check(status="stopped", attempt=1, tries=1)

    # BC01：P_check 的回應清單、P、B 被改 → 停批，連「缺 C、缺回報」也不扣次數
    def test_bc01_pcheck_and_p_tampered(self):
        e = self.e
        a = X.synth_a(e.round_json())
        a[0]["senses"][0]["examples"][0]["de"] = a[0]["senses"][0]["examples"][0]["de"].replace(" ", "\u00a0", 1)
        self.assertEqual(e.deliver("A", out=X.a_text(a))["verdict"], "pass")
        self.assertEqual(e.deliver("B")["verdict"], "pass")
        rel = "word_log/E9001P_check.json"
        orig = W.read(e.path(rel))
        pc = json.loads(orig)
        pc["warns"] = [w for w in pc["warns"] if not w["respond"]]          # 刪掉必答的 E5n、保留原 ID
        S.jsave(e.path(rel), pc)
        for kw in ({}, {"out": None}, {"rep": None}):
            self.halted(e.deliver("C", apply=False, **kw), applied=False)
        self.resign("B", rel)                                              # 收件紀錄也改：重算比對（pverify）擋
        res = e.deliver("C", apply=False)
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "p_mismatch"), res["reasons"][:1])
        with open(e.path(rel), "w", encoding="utf-8", newline="") as f:
            f.write(orig)
        self.resign("B", rel)
        with open(e.path("word/E9001P.json"), "w", encoding="utf-8") as f:
            f.write("[]")
        self.resign("B", "word/E9001P.json")
        res = e.deliver("C", out=None)
        self.halted(res, "p_mismatch")

    # BC02：A 收件之後被改、B 審的不是這一版 A、a_attempt 和 A 回報檔不同
    def test_bc02_a_changed_after_acceptance(self):
        e = self.e
        self.to_b()
        b_out, b_rep = e.good("B")                                         # B 照收件時的 A 產生
        a = e.a_main()
        a[0]["senses"][0]["examples"][0]["zh"] = "收下之後才改過。"
        with open(e.path("word/E9001A.json"), "w", encoding="utf-8") as f:
            f.write(X.a_text(a))
        self.halted(e.deliver("B", out=b_out, rep=b_rep))

    def test_bc02_b_reviewed_other_a_and_attempt_mismatch(self):
        e = self.e
        self.to_b()
        obj = e.b_obj("E9001", [])
        obj["a_sha256"] = "0" * 64
        res = e.deliver("B", out=json.dumps(obj), apply=False)
        self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "file"))
        self.assertIn("a_sha256", {x["path"] for x in res["errors"]})
        ctx = self.st()["round_ctx"]
        ctx["A"]["a_attempt"] = 999
        e.set_state(round_ctx=ctx)
        res = e.deliver("B")
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "tool_error"))
        self.assertIn("ATTEMPT", res["reasons"][0])

    def test_bc02_a_changed_before_c(self):
        e = self.e
        self.to_c()
        a = e.a_main()
        a[0]["senses"][0]["examples"][0]["m"] = 999
        with open(e.path("word/E9001A.json"), "w", encoding="utf-8") as f:
            f.write(X.a_text(a))
        self.halted(e.deliver("C"))

    # BC03：fix 要真的消掉問題；accept 要問題還在
    def test_bc03_views_follow_f_check(self):
        e = self.e
        a = X.synth_a(e.round_json())
        x = a[0]["senses"][0]["examples"][0]
        x["de"] = x["de"].replace(" ", "\u00a0", 1)
        self.assertEqual(e.deliver("A", out=X.a_text(a))["verdict"], "pass")
        self.assertEqual(e.deliver("B")["verdict"], "pass")
        wid = next(w["id"] for w in W.jread(e.path("word_log/E9001P_check.json"))["warns"] if w["respond"])
        w0 = a[0]["word"]
        zh_only = dict(copy.deepcopy(x), zh="只改中文。")
        fixed = dict(copy.deepcopy(x), de=x["de"].replace("\u00a0", " "))
        for view, value in (("fix", zh_only), ("accept", fixed)):
            out, rep = e.good("C", views=[{"id": wid, "view": view, "reason": "測試"}],
                              extra=[{"word": w0, "path": "senses[0].examples[0]", "value": value, "reason": "測試"}])
            res = e.deliver("C", out=out, rep=rep, apply=False)
            self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "structure"), view)
            self.assertIn(f"{wid}#{view}", {x["path"] for x in res["errors"]})
        out, rep = e.good("C", views=[{"id": wid, "view": "accept", "reason": "保留"}],          # 句子改了中文、問題還在：accept 可以
                          extra=[{"word": w0, "path": "senses[0].examples[0]", "value": zh_only, "reason": "測試"}])
        self.assertEqual(e.deliver("C", out=out, rep=rep)["verdict"], "pass")

    def test_bc03_skip_brings_back_a_warning(self):
        """P 套了 B 的修正、消掉 A 的 E5n；C skip 那一筆 → F 又有 E5n（F 有、P 沒有）→ 要回應。"""
        e = self.e
        a = X.synth_a(e.round_json())
        x = a[0]["senses"][0]["examples"][0]
        x["de"] = x["de"].replace(" ", "\u00a0", 1)
        self.assertEqual(e.deliver("A", out=X.a_text(a))["verdict"], "pass")
        fixed = dict(copy.deepcopy(x), de=x["de"].replace("\u00a0", " "))
        iss = [{"word": a[0]["word"], "path": "senses[0].examples[0]", "type": "other", "severity": "low", "fix": fixed,
                "reason": "不換行空白"}]
        out, rep = e.good("B", issues=iss)
        self.assertEqual(e.deliver("B", out=out, rep=rep)["verdict"], "pass")
        pc = W.jread(e.path("word_log/E9001P_check.json"))
        self.assertFalse([w for w in pc["warns"] if w["respond"]])
        out, rep = e.good("C")                                             # 全部 skip
        res = e.deliver("C", out=out, rep=rep, apply=False)
        self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "structure"))
        self.assertIn("E5n", res["errors"][0]["msg"])
        view = {"rule": "E5n", "word": a[0]["word"], "path": "senses[0].examples[0]", "view": "accept", "reason": "保留原句"}
        out, rep = e.good("C", views=[view])
        self.assertEqual(e.deliver("C", out=out, rep=rep)["verdict"], "pass")

    # BC04：ok 的結果一定有 f_sha256
    def test_bc04_ok_result_needs_f_sha(self):
        e = self.e
        e.run_round_ok()
        b = self.st()["batch"]
        del b["results"]["E9001"]["f_sha256"]
        e.set_state(batch=b)
        with self.assertRaises(S.Fatal):
            S.load_state(e.repo)

    # BC05：錯型的 id 是 C 的結構錯，不是工具錯
    def test_bc05_bad_view_id_types(self):
        e = self.e
        a = X.synth_a(e.round_json())
        a[0]["senses"][0]["examples"][0]["de"] = a[0]["senses"][0]["examples"][0]["de"].replace(" ", "\u00a0", 1)
        self.assertEqual(e.deliver("A", out=X.a_text(a))["verdict"], "pass")
        self.assertEqual(e.deliver("B")["verdict"], "pass")
        for vid in ([], {}, None, 3):
            out, rep = e.good("C", views=[{"id": vid, "view": "accept", "reason": "x"}])
            res = e.deliver("C", out=out, rep=rep, apply=False)
            self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "structure"), vid)

    # BC06：暫停中換輪、還沒派工的下一輪不收；恢復與逾時重派先做上游核對
    def test_bc06_undispatched_round_and_resume_check(self):
        e = self.e
        self.to_b()
        self.assertEqual(e.deliver("B", out=None)["verdict"], "fail")
        S.pause_for(e.repo, e.now, "round_4h")
        self.assertEqual(e.deliver("B", out=None)["verdict"], "fail")     # 同簽章：到上限，暫停中換輪
        st = self.st()
        self.assertEqual((st["round"], st["stage"], st["status"], st["round_ctx"]["max_attempt"]), ("E9002", "A", "paused", {}))
        before = e.snapshot()
        res = e.deliver("A")                                               # 沒派過工的 E9002-A
        self.assertEqual(res["verdict"], "drop")
        self.assertIn("還沒派工", res["reasons"][0])
        self.assertEqual(self.st()["stage"], "A")
        self.assertNotIn("E9002A", "".join(before))
        mp = e.path(self.st()["batch"]["manifest"])
        with open(mp, "ab") as f:
            f.write(b" ")
        act = S.on_resume_due(e.repo, self.st()["paused_until"])
        self.assertIsNone(act["wake"])
        self.check(status="stopped", pause_reason="inconsistent")

    def test_bc06_timeout_checks_upstream(self):
        e = self.e
        self.to_b()
        os.remove(e.path("word/E9001A.json"))
        act = S.on_timeout(e.repo, S.add_hours(self.st()["deadline_at"], 1))
        self.assertIsNone(act["wake"])
        self.check(status="stopped", pause_reason="inconsistent")

    # BC07：上游還沒修好就 continue，留著的 PR 不丟
    def test_bc07_continue_keeps_held_pr(self):
        e = self.e
        self.to_c()
        mp = e.path(self.st()["batch"]["manifest"])
        with open(mp, "rb") as f:
            raw = f.read()
        with open(mp, "ab") as f:
            f.write(b" ")
        res = e.deliver("C")
        self.assertEqual(res["verdict"], "halt")
        held = self.st()["held_pr"]
        self.assertEqual(held, res["pr"])
        e.human("continue")
        self.assertEqual((self.st()["status"], self.st()["held_pr"]), ("stopped", held))
        with open(mp, "wb") as f:
            f.write(raw)
        act = e.human("continue")
        self.assertEqual((self.st()["status"], act["revalidate_pr"]), ("waiting", held))

    # BC08：不同的錯不會提早用完 B 的機會；同一個錯第二次才到上限
    def test_bc08_different_errors_have_different_signatures(self):
        e = self.e
        self.to_b()
        obj = e.b_obj("E9001", [])
        res = e.deliver("B", out=json.dumps(dict(obj, checked=1)))
        self.assertIsNone(res["limit"])
        res = e.deliver("B", out=json.dumps(dict(obj, reviewed=obj["reviewed"][:-1])))
        self.assertIsNone(res["limit"], res["signature"])
        self.check(round="E9001", stage="B", status="waiting", tries=3)
        res = e.deliver("B", out=json.dumps(dict(obj, reviewed=obj["reviewed"][:-1])))
        self.assertEqual(res["limit"], "b_fail_limit")

    # BC09：整陣列只改一句 → invalid；句數分「提案涵蓋」「P 實改」
    def test_bc09_array_single_change_invalid(self):
        e = self.e
        self.to_b()
        a = e.a_main()
        arr = copy.deepcopy(a[0]["senses"][0]["examples"])
        arr[1] = dict(arr[1], zh="只改第二句。")
        arr2 = copy.deepcopy(arr)
        arr2[2] = dict(arr2[2], zh="也改第三句。")
        iss = [{"word": a[0]["word"], "path": "senses[0].examples", "type": "zh_wrong", "severity": "medium", "fix": arr,
                "reason": "x"},
               {"word": a[1]["word"], "path": "senses[0].examples", "type": "content", "severity": "medium",
                "fix": [dict(x, zh=f"新{j}。") for j, x in enumerate(a[1]["senses"][0]["examples"])], "reason": "y"}]
        out, rep = e.good("B", issues=iss)
        res = e.deliver("B", out=out, rep=rep)
        self.assertEqual(res["verdict"], "pass")
        pc = W.jread(e.path("word_log/E9001P_check.json"))
        self.assertEqual([r["status"] for r in pc["issues"]], ["invalid", "applied"])
        n1 = len(a[1]["senses"][0]["examples"])
        self.assertEqual((pc["sentences_proposed"], pc["sentences_changed_p"]), (n1, n1))
        self.assertEqual(res["stats"]["b"]["sentences_changed_p"], n1)

    # BC10：reviewed 的座標要是整數
    def test_bc10_reviewed_types(self):
        e = self.e
        self.to_b()
        for mut in (lambda r: r[0].__setitem__(1, False), lambda r: r[0].__setitem__(2, 0.0),
                    lambda r: r[1].__setitem__(2, True)):
            obj = e.b_obj("E9001", [])
            mut(obj["reviewed"])
            res = e.deliver("B", out=json.dumps(obj), apply=False)
            self.assertEqual((res["verdict"], res["fail_class"]), ("fail", "file"))
            self.assertEqual(res["errors"][0]["path"], "reviewed(型別)")


class D0224(Base):
    """D0224 第三節：R01 收件紀錄缺鍵、R02 第 2 類之後重新喚醒前沒驗上游。"""

    def test_r01_missing_key_in_files(self):
        e = self.e
        self.to_b()
        ctx = self.st()["round_ctx"]
        del ctx["A"]["files"]["word/E9001A.json"]
        e.set_state(round_ctx=ctx)
        a = e.a_main()
        a[0]["senses"][0]["examples"][0]["zh"] = "文字遭改。"
        with open(e.path("word/E9001A.json"), "w", encoding="utf-8") as f:
            f.write(X.a_text(a))
        res = e.deliver("B")
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))
        self.assertIn("收件紀錄", res["reasons"][0])
        self.check(status="stopped", attempt=1, tries=1)

    def test_r01_bad_sha_format(self):
        e = self.e
        self.to_b()
        ctx = self.st()["round_ctx"]
        ctx["A"]["files"]["word/E9001A.json"] = "x"
        e.set_state(round_ctx=ctx)
        res = e.deliver("B", apply=False)
        self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))

    def test_r02_noncount_rewake_checks_upstream(self):
        e = self.e
        self.to_c()
        p = e.path("word_log/E9001P_check.md")
        with open(p, "a", encoding="utf-8") as f:
            f.write("changed")
        res = e.deliver("C", extra_files=["notes.txt"])
        self.assertEqual(res["verdict"], "noncount")
        self.assertIsNone(e.act["wake"])
        self.check(status="stopped", pause_reason="inconsistent", tries=1)
