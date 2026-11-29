#!/usr/bin/env python3
"""A5 第 ② 段：三份 prompt 的範例要能通過檢查程式，而且前後一致。規格：AI-TALK D0087 第 6 點。

執行（在 repo 根目錄）：python3 -I -m unittest discover -s tests -p "test_de_prompts.py" -v

prompt 裡的範例前面有一行 `<!-- example: 名稱 -->`，緊接著一個程式碼圍欄。測試把它們取出來，
用範例的假輪次 W9901（Wörterbuch、anrufen 兩個字）從頭跑一遍：
  A 的範例輸出 → A 檢查 PASS、沒有 WARN；A 的回報檔範例通過。
  B 的範例輸入（A 故意寫錯三處）→ A 檢查 PASS → 正規化 → B 檔通過、每筆有效 → P → P_check 出現 C 範例寫的那筆 WARN。
  C 的範例決定檔（填入算出來的 p_check_id）→ 通過、F PASS，而且 F 等於 A 的範例輸出。
不需要答案檔。只驗格式與前後一致；AI 讀了會不會照做，要等 A6、B1。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(ROOT, "scripts")
PROMPTS = os.path.join(ROOT, "prompts")
sys.path.insert(0, SCRIPTS)
import de_steward as ST   # noqa: E402
import de_watchdog as WD  # noqa: E402

RID = "W9901"
ID_PLACEHOLDER = "（照抄 P_check.md 第一行）"
EXAMPLE = re.compile(r"<!-- example: ([a-z_0-9]+) -->\n(`{3,})[a-z]*\n(.*?)\n\2\n", re.S)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def examples(name):
    return {m.group(1): m.group(3) + "\n" for m in EXAMPLE.finditer(read(os.path.join(PROMPTS, name)))}


EX = {}
for _n in ("de_prompt_A_word.md", "de_prompt_B_word.md", "de_prompt_C_word.md"):
    EX.update(examples(_n))


class Chain(unittest.TestCase):
    """範例從輪次檔一路跑到 F。每一步都用命令列，和總管呼叫的方式相同。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.d = cls.tmp.name
        os.makedirs(os.path.join(d, "word"))
        cls.round = cls.put(f"word/{RID}.json", EX["round"])
        cls.used = cls.put("used_emoji.txt", "")
        cls.data = ["--paradigm", os.path.join(ROOT, "de_paradigm.json"),
                    "--index", os.path.join(ROOT, "de_word_index.json"),
                    "--rounds-dir", os.path.join(d, "word"), "--used-emoji", cls.used]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def put(cls, rel, text):
        p = os.path.join(cls.d, rel)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def run_json(self, script, args, ok=True):
        out = os.path.join(self.d, f"{script}_{len(os.listdir(self.d))}.json")
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, script)] + args + self.data + ["--json", out],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0 if ok else 1, f"{script} {args[0]}：{r.stdout[-800:]}{r.stderr[-800:]}")
        with open(out, encoding="utf-8") as f:
            return json.load(f)

    def check_a(self, path):
        return self.run_json("de_check_word.py", ["check", path, self.round, "--stage", "A", "--attempt", "1"])

    def norm(self, path, name):
        out = os.path.join(self.d, name)
        self.run_json("de_apply.py", ["norm", path, self.round, "--attempt", "1", "--out-a", out])
        return out

    def report(self, text, stage, a=None):
        p = self.put(f"{stage}_done.md", text)
        args = ["report", p, self.round, "--stage", stage, "--attempt", "1"] + (["--a", a] if a else [])
        res = self.run_json("de_validate.py", args)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["warns"], [], f"{stage} 的回報檔範例有 WARN")
        return p

    def test_1_a_example(self):
        a = self.put("good_A.json", EX["a_output"])
        res = self.check_a(a)
        self.assertEqual(res["gate"], "PASS", res["errors"])
        self.assertEqual(res["counts"]["WARN"], 0, res["warns"])
        self.report(EX["a_report"], "A", self.norm(a, "good_norm.json"))

    def test_2_b_and_c_examples(self):
        bad = self.put("bad_A.json", EX["b_input_a"])
        res = self.check_a(bad)
        self.assertEqual(res["gate"], "PASS", res["errors"])
        self.assertEqual([(w["rule"], w["word"]) for w in res["warns"]], [("W6a", "anrufen")])
        a = self.norm(bad, "bad_norm.json")
        rep_a = self.report(EX["a_report"], "A", a)
        b = self.put(f"word/{RID}B.json", EX["b_output"])
        res = self.run_json("de_validate.py", ["b", a, b, self.round])
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["counts"], {"valid": 3})
        self.assertEqual(res["warns"], [])
        self.report(EX["b_report"], "B")
        p = os.path.join(self.d, "P.json")
        self.run_json("de_apply.py", ["p", a, b, self.round, "--out-p", p])
        pc_md = os.path.join(self.d, "P_check.md")
        pc = self.run_json("de_pcheck.py", [a, b, rep_a, self.round, "--a-attempt", "1", "--p", p, "--out", pc_md])
        pc_json = os.path.join(self.d, "P_check.json")
        with open(pc_json, "w", encoding="utf-8") as f:
            json.dump(pc, f, ensure_ascii=False)
        md = read(pc_md)
        self.assertTrue(md.startswith(f"P_CHECK_ID: {pc['p_check_id']}\n"))
        self.assertIn(EX["c_pcheck_line"].strip(), md.splitlines(), "C 範例引用的 P_check 那一行和實際產生的不同")
        self.assertEqual((len(pc["errors"]), len(pc["warns"]), len(pc["doubts"])), (0, 1, 0))
        self.assertIn(ID_PLACEHOLDER, EX["c_output"])
        c = self.put(f"word/{RID}C.json", EX["c_output"].replace(ID_PLACEHOLDER, pc["p_check_id"]))
        f_out = os.path.join(self.d, "F.json")
        res = self.run_json("de_validate.py", ["c", a, b, c, self.round, "--report-a", rep_a, "--a-attempt", "1",
                                               "--p-check", pc_json, "--out-f", f_out])
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["warns"], [])
        self.assertEqual(res["f_check"]["gate"], "PASS")
        self.assertEqual(res["f_check"]["counts"]["WARN"], 0)
        self.assertEqual(json.loads(read(f_out)), json.loads(EX["a_output"]), "F 應該等於 A 的範例輸出")
        self.report(EX["c_report"], "C")

    def test_3_c_rule_for_unusable_b_issues(self):
        """C 3-1 的兩種例外（D0089 P02）：組不出識別鍵的不寫決定；given.* 被標 invalid 的要寫 skip。"""
        a = self.norm(self.put("bad_A3.json", EX["b_input_a"]), "bad_norm3.json")
        rep_a = self.report(EX["a_report"], "A", a)
        b_obj = json.loads(EX["b_output"])
        b_obj["issues"] += [
            {"word": "Wörterbuch", "path": None, "type": "parts_wrong", "severity": "low", "fix": None,
             "reason": "path 不是字串"},
            {"word": "Wörterbuch", "path": "given.note", "type": "given_doubt", "severity": "medium", "fix": "x",
             "reason": "輪次檔的 given 沒有 note"}]
        b = self.put(f"word/{RID}B3.json", json.dumps(b_obj, ensure_ascii=False))
        res = self.run_json("de_validate.py", ["b", a, b, self.round])
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["counts"], {"valid": 3, "invalid": 2})
        p = os.path.join(self.d, "P3.json")
        self.run_json("de_apply.py", ["p", a, b, self.round, "--out-p", p])
        pc_md = os.path.join(self.d, "P_check3.md")
        pc = self.run_json("de_pcheck.py", [a, b, rep_a, self.round, "--a-attempt", "1", "--p", p, "--out", pc_md])
        pc_json = os.path.join(self.d, "P_check3.json")
        with open(pc_json, "w", encoding="utf-8") as f:
            json.dump(pc, f, ensure_ascii=False)
        self.assertTrue(any(" invalid " in ln and "given.note" in ln for ln in read(pc_md).splitlines()),
                        "P_check 要把 given.note 標成 invalid（C 靠它判斷要不要寫決定）")
        c_obj = json.loads(EX["c_output"].replace(ID_PLACEHOLDER, pc["p_check_id"]))
        skip_note = {"word": "Wörterbuch", "path": "given.note", "type": "given_doubt", "action": "skip",
                     "reason": "P_check 標 invalid"}
        no_key = {"word": "Wörterbuch", "path": None, "type": "parts_wrong", "action": "skip", "reason": "對應不到"}

        def run_c(decisions, ok):
            c_obj["decisions"] = decisions
            c = self.put(f"word/{RID}C3.json", json.dumps(c_obj, ensure_ascii=False))
            return self.run_json("de_validate.py", ["c", a, b, c, self.round, "--report-a", rep_a, "--a-attempt", "1",
                                                    "--p-check", pc_json, "--out-f", os.path.join(self.d, "F3.json")],
                                 ok=ok)

        base = json.loads(EX["c_output"].replace(ID_PLACEHOLDER, "x"))["decisions"]
        res = run_c(base + [skip_note], True)                       # 照 prompt 寫：通過
        self.assertTrue(res["ok"], res["errors"])
        res = run_c(base, False)                                     # 漏了 given.note 的 skip：C7
        self.assertIn("C7", [e["rule"] for e in res["errors"]])
        res = run_c(base + [skip_note, no_key], False)               # 替組不出識別鍵的寫決定：C4
        self.assertIn("C4", [e["rule"] for e in res["errors"]])


class Consistency(unittest.TestCase):
    """prompt 與設定檔寫的路徑、分支名，要和程式用的相同。"""

    def test_markers(self):
        self.assertEqual(sorted(EX), sorted(["round", "a_output", "a_report", "b_input_a", "b_output", "b_report",
                                             "c_pcheck_line", "c_output", "c_report"]))

    def test_paths(self):
        for stage, name in (("A", "de_prompt_A_word.md"), ("B", "de_prompt_B_word.md"), ("C", "de_prompt_C_word.md")):
            text = read(os.path.join(PROMPTS, name))
            for rel in ST.paths("<輪次>", stage) + (ST.round_file("<輪次>"),):
                self.assertIn(f"`{rel}`", text, f"{name} 沒寫 {rel}")
            self.assertIn(f"GATE-{stage}", text)
            self.assertIn(f"AGENT: {ST.ACTOR[stage]}\n", text)

    def test_branches(self):
        claude, agents = read(os.path.join(ROOT, "CLAUDE.md")), read(os.path.join(ROOT, "AGENTS.md"))
        for stage in ("A", "C"):
            self.assertIn(f"`{WD.branch_for({'stage': stage, 'round': '<輪次>'})}`", claude)
        self.assertIn(f"`{WD.branch_for({'stage': 'B', 'round': '<輪次>'})}`", agents)
        for text in (claude, agents):
            self.assertIn("last_failure_report", text)


if __name__ == "__main__":
    unittest.main()
