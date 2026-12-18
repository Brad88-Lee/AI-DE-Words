#!/usr/bin/env python3
"""例句管線第 4 步：三份例句 prompt（prompts/de_prompt_{A,B,C}_example.md）的範例要能通過檢查程式，而且前後一致。

執行（在 repo 根目錄）：python3 -I -m unittest discover -s tests -p "test_de_prompts_example.py" -v

prompt 裡的範例前面有一行 `<!-- example: 名稱 -->`，緊接著一個程式碼圍欄（同 test_de_prompts.py）。測試用範例的假輪次 E9901
（fernsehen、Sache 兩個字；輪次檔的外層欄位借用 switch-batch 切出來的 E9001）從頭跑一遍，每一步都用命令列：
  A 的範例輸出 → D 檢查 PASS、沒有 WARN；A 的回報檔範例通過。
  B 的範例輸入（A 故意寫錯兩處）→ D 檢查 PASS → B 檔（填入算出來的 a_sha256）通過 → P：兩筆都 applied、沒有要回應的 WARN。
  C 的範例決定檔（填入算出來的 p_check_id）→ 通過；F 的 D 檢查 PASS，而且 F 等於 A 的範例輸出。B、C 的回報檔範例通過。
另外驗 CLAUDE.md、AGENTS.md 有照輪次前綴 E 分流到這三份 prompt。只驗格式與前後一致；AI 讀了會不會照做，要等試跑。
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import example_env as X   # noqa: E402
import de_example_src as SRC   # noqa: E402

ROOT, SCRIPTS = X.ROOT, X.SCRIPTS
PROMPTS = os.path.join(ROOT, "prompts")
RID, BATCH = "E9901", "trial9"
EXAMPLE = re.compile(r"<!-- example: ([a-z_0-9]+) -->\n(`{3,})[a-z]*\n(.*?)\n\2\n", re.S)
NAMES = ("de_prompt_A_example.md", "de_prompt_B_example.md", "de_prompt_C_example.md")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


EX = {}
for _n in NAMES:
    EX.update({m.group(1): m.group(3) + "\n" for m in EXAMPLE.finditer(read(os.path.join(PROMPTS, _n)))})


class Chain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = X.Env(start=False)                                     # 只借 E9001 的外層欄位（格式合法的輪次檔）
        cls.d = cls.env.root
        cls.word = os.path.join(cls.d, "chain", "word")
        os.makedirs(cls.word)
        os.makedirs(os.path.join(cls.d, "chain", "word_log"))
        head = cls.env.round_json("E9001")
        words = json.loads(EX["e_round_words"])
        rnd = dict(head, round=RID, batch_id=BATCH, count=len(words), words=words)
        cls.round = cls.put(f"word/{RID}.json", json.dumps(rnd, ensure_ascii=False))

    @classmethod
    def tearDownClass(cls):
        cls.env.close()

    @classmethod
    def put(cls, rel, text):
        p = os.path.join(cls.d, "chain", rel)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        return p

    def run_tool(self, script, args, code=0, out=None):
        out = out or os.path.join(self.d, f"out_{script}_{args[0]}_{len(os.listdir(self.d))}.json")
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, script)] + args + ["--json", out],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, code, f"{script} {args[0]}：{r.stdout[-1200:]}{r.stderr[-800:]}")
        with open(out, encoding="utf-8") as f:
            return json.load(f)

    def check(self, path, stage):
        rep = self.run_tool("de_check_example.py", ["check", path, self.round, "--stage", stage, "--attempt", "1",
                                                    "--accepted-dir", self.word])
        self.assertEqual((rep["gate"], rep["errors"]), ("PASS", []))
        return rep

    def report(self, name, stage):
        p = self.put(f"word_log/{RID}{stage}_done.md", EX[name])
        rep = self.run_tool("de_example_report.py", ["report", p, self.round, "--stage", stage, "--attempt", "1",
                                                     f"--batch={BATCH}"])
        self.assertTrue(rep["ok"], rep["errors"])
        return p

    def test_example_words_are_adopted(self):
        """範例的字是試跑已經採用的字：正式批不會再生，A 照抄範例句也不會變成交付（D0232；原本是避開試跑批）。
        範例的 fp 是成品算出來的真指紋。"""
        trial = {w["word"] for r in ("E9001", "E9002", "E9003") for w in self.env.round_json(r)["words"]}
        words = json.loads(EX["e_round_words"])
        self.assertLessEqual({w["word"] for w in words}, trial)
        fin = {e["word"]: e for e in json.loads(read(os.path.join(ROOT, "final", "de_final.json")))}
        for w in words:
            for s in w["senses"]:
                src = fin[w["word"]]["senses"][s["i"]]
                self.assertEqual({k: v for k, v in s.items() if k not in ("i", "n", "fp")}, src)
                self.assertEqual(s["fp"], SRC.fingerprint(w["word"], w["level"], src))

    def test_chain(self):
        # A 的範例輸出：PASS、沒有 WARN
        a_good = self.put("a_good.json", EX["e_a_output"])
        self.assertEqual(self.check(a_good, "A")["warns"], [])
        rep_a = self.report("e_a_report", "A")
        # B：A 故意寫錯兩處（仍通過 D 檢查）
        a = self.put(f"word/{RID}A.json", EX["e_b_input_a"])
        self.check(a, "A")
        with open(a, "rb") as f:
            a_sha = hashlib.sha256(f.read()).hexdigest()
        b_text = EX["e_b_output"]
        self.assertIn("（sha256sum word/E9901A.json 算出的 64 碼）", b_text)
        b = self.put(f"word/{RID}B.json", b_text.replace("（sha256sum word/E9901A.json 算出的 64 碼）", a_sha))
        res = self.run_tool("de_example_issue.py", ["b", a, b, self.round])
        self.assertTrue(res["ok"], res["errors"])
        self.report("e_b_report", "B")
        p = os.path.join(self.word, f"{RID}P.json")
        pc_path = os.path.join(self.d, "chain", "word_log", f"{RID}P_check.json")
        pc = self.run_tool("de_example_issue.py", ["p", a, b, self.round, "--report-a", rep_a, "--a-attempt", "1",
                                                   "--accepted-dir", self.word, "--out-p", p], out=pc_path)
        self.assertEqual([r["status"] for r in pc["issues"]], ["applied", "applied"])
        self.assertEqual((pc["errors"], [w for w in pc["warns"] if w["respond"]]), ([], []))
        # C：填入 p_check_id → 通過；F 等於 A 的範例輸出
        c_text = EX["e_c_output"]
        self.assertIn("（照抄 P_check.md 第一行）", c_text)
        c = self.put(f"word/{RID}C.json", c_text.replace("（照抄 P_check.md 第一行）", pc["p_check_id"]))
        f_path = os.path.join(self.d, "chain", "F.json")
        res = self.run_tool("de_example_issue.py", ["c", a, b, c, self.round, "--report-a", rep_a, "--a-attempt", "1",
                                                    "--p", p, "--p-check", pc_path, "--accepted-dir", self.word,
                                                    "--out-f", f_path])
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(json.loads(read(f_path)), json.loads(EX["e_a_output"]))
        self.check(f_path, "F")
        self.report("e_c_report", "C")


def self_check_block(name):
    """prompt 第一節第 5 點「交付前自檢」的命令區塊（縮排的 ``` 圍欄）。"""
    text = read(os.path.join(PROMPTS, name))
    sec = text[text.index("**交付前自檢**"):]
    body = sec.split("   ```\n", 2)[1]
    return "\n".join(ln[3:] if ln.startswith("   ") else ln for ln in body.splitlines())


class SelfCheck(unittest.TestCase):
    """三份 prompt 的自檢命令照原文用 bash 跑（D0224 P04、P06）：在暫存 repo 放好交付，代入 state.json 的值。
    C 的 c 失敗時，F 的檢查不能跑（不會驗到舊的 F）。"""

    def setUp(self):
        self.e = X.Env()
        self.addCleanup(self.e.close)

    def run_block(self, stage, out, rep):
        e = self.e
        st = e.state()
        b = st["batch"]
        for rel, text in zip(X.S.paths(st["round"], stage), (out, rep)):
            with open(e.path(rel), "w", encoding="utf-8") as f:
                f.write(text)
        d = os.path.join(e.root, f"sc{len(os.listdir(e.root))}")
        os.makedirs(d)
        cmd = self_check_block(f"de_prompt_{stage}_example.md")
        vals = {"輪次": st["round"], "批次": b["batch_id"], "清冊": b["manifest"], "來源提交": b["source_commit"],
                "tries": st["tries"], "attempt": st["attempt"],
                "A 的 attempt": (st["round_ctx"].get("A") or {}).get("a_attempt")}
        for k, v in vals.items():
            cmd = cmd.replace(f"<{k}>", str(v))
        self.assertIn('d="$(mktemp -d)"', cmd)
        self.assertNotIn("pip", cmd)
        self.assertNotIn("/tmp/", cmd)
        cmd = cmd.replace('d="$(mktemp -d)"', f'd="{d}"').replace("scripts/", SCRIPTS + "/")
        r = subprocess.run(["bash", "-c", cmd], cwd=e.repo, capture_output=True, text=True)
        for rel in X.S.paths(st["round"], stage):
            os.remove(e.path(rel))
        return r, d

    def test_blocks(self):
        e = self.e
        r, _ = self.run_block("A", *e.good("A"))
        self.assertEqual(r.returncode, 0, r.stdout[-600:] + r.stderr[-600:])
        self.assertEqual(e.deliver("A")["verdict"], "pass")
        r, d = self.run_block("B", *e.good("B"))
        self.assertEqual(r.returncode, 0, r.stdout[-600:] + r.stderr[-600:])
        self.assertTrue(os.path.isfile(os.path.join(d, "pcheck.json")))
        self.assertEqual(e.deliver("B")["verdict"], "pass")
        r, d = self.run_block("C", *e.good("C"))
        self.assertEqual(r.returncode, 0, r.stdout[-600:] + r.stderr[-600:])
        self.assertTrue(os.path.isfile(os.path.join(d, "f_check.json")))
        # c 失敗（F 新出現要回應的 E5n 沒有回應）→ 不產生 F、不跑 F 的檢查
        a = e.a_main()
        x = dict(a[0]["senses"][0]["examples"][0])
        x["de"] = x["de"].replace(" ", "\u00a0", 1)
        out, rep = e.good("C", extra=[{"word": a[0]["word"], "path": "senses[0].examples[0]", "value": x, "reason": "測試"}])
        r, d = self.run_block("C", out, rep)
        c = json.loads(read(os.path.join(d, "c.json")))
        self.assertFalse(c["ok"])
        self.assertEqual(c["errors"][0]["path"], "senses[0].examples[0]#E5n#缺")
        self.assertFalse(os.path.exists(os.path.join(d, "F.json")))
        self.assertFalse(os.path.exists(os.path.join(d, "f_check.json")))


class FormRules(unittest.TestCase):
    """A 的 prompt 第 4-2 節寫的 form、lemmas 規則和檢查程式一致（D0224 P01、P02）。"""

    @classmethod
    def setUpClass(cls):
        cls.fin = {e["word"]: e for e in json.loads(read(os.path.join(ROOT, "final", "de_final.json")))}
        cls.a_text = read(os.path.join(PROMPTS, "de_prompt_A_example.md"))

    def rules(self, word, de, form, lemmas=()):
        return [f[0] for f in X.X.analyze(de, word, self.fin[word]["senses"][0], form, list(lemmas))["findings"]]

    def test_superlative_one_segment(self):
        self.assertIn('`["am schnellsten"]`', self.a_text)
        self.assertNotIn("可以兩個字（`[\"am\",", self.a_text)
        e = X.Env()
        self.addCleanup(e.close)
        a = X.synth_a(e.round_json())
        eng = next(w for w in a if w["word"] == "eng")["senses"][0]["examples"][0]
        eng.update(de="Hier ist die Straße am engsten.", lemmas=[{"w": "hier", "f": ["Hier"]}, {"w": "sein", "f": ["ist"]},
                                                                  {"w": "Straße", "f": ["Straße"]}])
        eng["form"] = ["am", "engsten"]
        res = e.deliver("A", out=X.a_text(a), apply=False)
        self.assertEqual((res["verdict"], {x["rule"] for x in res["errors"]}), ("fail", {"E9e"}))
        eng["form"] = ["am engsten"]
        self.assertEqual(e.deliver("A", out=X.a_text(a), apply=False)["verdict"], "pass")

    def test_boundaries(self):
        for text in ('`["trockne","Geschirr","ab"]`', "`um zu helfen`", 'Anna freut sich.` → `["sich"]`', "`Hauptbahnhof`"):
            self.assertIn(text, self.a_text)
        self.assertEqual(self.rules("Geschirr abtrocknen", "Ich trockne das Geschirr ab.", ["trockne", "Geschirr", "ab"]), [])
        self.assertEqual(self.rules("Geschirr abtrocknen", "Ich trockne das Geschirr ab.", ["trockne", "Geschirr"]), ["E9c"])
        self.assertEqual(self.rules("Haupt-", "Der Hauptbahnhof ist neu.", ["Haupt"]), [])
        self.assertEqual(self.rules("Haupt-", "Der Hauptbahnhof ist neu.", ["Haupt"],
                                    [{"w": "Hauptbahnhof", "f": ["Hauptbahnhof"]}]), ["E10c"])
        self.assertEqual(self.rules("-mal", "Wir kommen zweimal.", ["mal"]), [])
        self.assertEqual(self.rules("sich", "Anna freut sich.", ["sich"]), [])
        self.assertEqual(self.rules("um … zu", "Sie kommt, um zu helfen.", ["um", "zu"]), [])
        self.assertEqual(self.rules("um … zu", "Sie kommt, um aufzuräumen.", ["um", "zu"]), ["E9a"])
        self.assertEqual(X.X.count_words("Ab 12:30 kostet die E-Mail 3,50 € – okay?"), 7)
        self.assertEqual(X.X.normalize("E-Mail"), X.X.normalize("E Mail"))
        self.assertNotEqual(X.X.normalize("E-Mail"), X.X.normalize("Email"))


class Routing(unittest.TestCase):
    """CLAUDE.md、AGENTS.md 照輪次前綴 E 分流到例句的 prompt（D0208 第四節第 4 步）；逐條斷言（D0224 第二節第 5 題）。"""

    def line(self, text, head):
        lines = [ln for ln in text.splitlines() if head in ln]
        self.assertEqual(len(lines), 1, head)
        return lines[0]

    def test_routing(self):
        claude, agents = read(os.path.join(ROOT, "CLAUDE.md")), read(os.path.join(ROOT, "AGENTS.md"))
        a = self.line(claude, "- `stage` 是 `A` →")
        c = self.line(claude, "- `stage` 是 `C` →")
        b = self.line(agents, "只有 `stage` 是 `B`、`status` 是 `waiting` 時才動作")
        for ln, st in ((a, "A"), (c, "C"), (b, "B")):
            self.assertIn(f"prompts/de_prompt_{st}_word.md", ln)
            self.assertIn(f"prompts/de_prompt_{st}_example.md", ln)
            self.assertIn("`E`", ln)
            for other in "ABC".replace(st, ""):
                self.assertNotIn(f"de_prompt_{other}_", ln)
            self.assertLess(ln.index("_word.md"), ln.index("`E`"))
            self.assertLess(ln.index("`E`"), ln.index("_example.md"))
        for text in (claude, agents):
            self.assertIn("重讀切換之後這一版的這份檔案", text)
            self.assertIn("`batch.kind` 是 `example`", text)
        for n in NAMES:
            self.assertTrue(os.path.isfile(os.path.join(PROMPTS, n)), n)
            self.assertNotIn("pip install", read(os.path.join(PROMPTS, n)))


if __name__ == "__main__":
    unittest.main()
