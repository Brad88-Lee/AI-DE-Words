#!/usr/bin/env python3
"""A4 第 ② 段的單元測試：de_issue、de_apply、de_validate、de_pcheck。規格：D0028（含「D0029 的處理」、D0030 的補定）。

執行（在 de-words/a4/ 底下）：python3 -I -m unittest discover -s tests -v
- 基準檔：tests/fixtures/word/T9001.json（輪次檔）、T9001A.json（正規化 A）、T9001B.json（20 筆 issue，涵蓋每種狀態）、
  T9001C.json（決定檔）、T9001{A,B,C}_done.md（回報檔）；預期輸出 T9001P.json、T9001F.json、T9001P_check.json（逐位元比對）。
- 測試名稱裡的 R01～R15 對應 D0029，D0030 對應複審的三個反例。
- 預期輸出要重產時（例如規則檔改了）：跑 tests/regen_segment2.py，逐筆看過 diff 再提交。
"""
import copy
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
import de_check_word as D   # noqa: E402
import de_issue as I        # noqa: E402
import de_apply as AP       # noqa: E402
import de_validate as V     # noqa: E402
import de_pcheck as PC      # noqa: E402

FIX = os.path.join(HERE, "fixtures")
ROUND = os.path.join(FIX, "word", "T9001.json")
RULES = os.path.join(SCRIPTS, "de_check_rules.json")
PARADIGM = os.environ.get("DE_PARADIGM", os.path.join(HERE, "..", "de_paradigm.json"))
DATA = ["--paradigm", PARADIGM, "--index", os.path.join(FIX, "de_word_index.json"),
        "--rounds-dir", os.path.join(FIX, "word"), "--used-emoji", os.path.join(FIX, "de_used_emoji.txt")]
ENV = I.Env(ROUND, RULES, PARADIGM, os.path.join(FIX, "de_word_index.json"), os.path.join(FIX, "word"),
            os.path.join(FIX, "de_used_emoji.txt"))


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


def read(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


def rbytes(name):
    with open(os.path.join(FIX, name), "rb") as f:
        return f.read()


A = load("T9001A.json")
B = load("T9001B.json")
C = load("T9001C.json")
REPORT_A = read("T9001A_done.md")


def a_by(entries=None):
    return {e["word"]: e for e in (entries or A)}


def issue(word, path, typ, fix, sev="medium", **kw):
    d = {"word": word, "path": path, "type": typ, "severity": sev, "fix": fix, "reason": "測試"}
    d.update(kw)
    return d


def b_file(issues, **kw):
    b = {"batch": "T9001", "checked": 18, "reviewed": list(ENV.words), "gate": {"pass": True}, "issues": issues}
    b.update(kw)
    return b


def classify(row, entries=None):
    return I.classify_row(ENV, a_by(entries), 0, row)


def bytes_of(entries):
    return I.render_entries(entries).encode("utf-8")


def b_bytes(b):
    """基準 B 用檔案本身的位元組（P_CHECK_ID 和命令列算的一樣）；其他用 json.dumps。"""
    return rbytes("T9001B.json") if b is B else json.dumps(b, ensure_ascii=False).encode("utf-8")


def pcheck(a=None, b=None, report=None):
    a = a or A
    b = b or B
    report = REPORT_A if report is None else report
    return PC.build(ENV, a, bytes_of(a), b, b_bytes(b), report, report.encode("utf-8"), 1)


def run_c(c=None, a=None, b=None, report=None, pc_file=None, keep_a=(), placeholder_f=(), fix_id=True):
    """跑 validate_c。fix_id＝True 時，把決定檔與 P_check 檔的 p_check_id 換成這組輸入重算的值。"""
    a = a or A
    b = b or B
    report = REPORT_A if report is None else report
    c = copy.deepcopy(C if c is None else c)
    _, _, pc = pcheck(a, b, report)
    if fix_id and isinstance(c, dict):
        c["p_check_id"] = pc["p_check_id"]
    pc_file = pc_file if pc_file is not None else {"p_check_id": pc["p_check_id"]}
    return V.validate_c(ENV, a, bytes_of(a), b, b_bytes(b), c, report,
                        report.encode("utf-8"), 1, pc_file, keep_a, placeholder_f)


def dec(c, word, path, typ, action):
    for d in c["decisions"]:
        if (d["word"], d["path"], d["type"]) == (word, path, typ):
            d["action"] = action
            return c
    raise KeyError((word, path, typ))


def rules(res, key="errors"):
    return {e["rule"] for e in res[key]}


def cli(script, *args):
    r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, script), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r


class Case(unittest.TestCase):
    def status(self, row, want, entries=None, reason=None):
        r = classify(row, entries)
        self.assertEqual(r["status"], want, r)
        if reason:
            self.assertIn(reason, r["reason"])
        return r


# ---------- 2-1 path ----------

class TestPath(Case):
    def test_parse_legal(self):
        for p, want in (("topics", ("top", "topics")), ("emoji", ("top", "emoji")), ("senses", ("senses",)),
                        ("senses[0].zh", ("sense", 0, "zh")), ("senses[12].note", ("sense", 12, "note")),
                        ("senses[1].forms.pret", ("form", 1, "pret")), ("given.plural", ("given", "plural")),
                        ("given.forms.perf", ("given_form", "perf"))):
            with self.subTest(p=p):
                self.assertEqual(I.S.parse_path(p), want)

    def test_parse_illegal(self):
        for p in ("senses[0].zh[1]", "topics[0]", "senses[01].zh", "senses[ 0].zh", " topics", "senses[0]",
                  "word", "senses.zh", "senses[0].forms.pres", "senses[-1].zh", 5, None, "given", "senses[0].Zh"):
            with self.subTest(p=p):
                self.assertIsNone(I.S.parse_path(p))

    def test_locate_rejects(self):
        cases = (
            (issue("Haus", "senses[0].zh[0]", "zh_wrong", "屋"), "不合語法"),
            (issue("anfangen", "senses[0].forms", "forms_wrong", {"pres3": "x", "pret": "y", "perf": "hat z"}), "一格一格"),
            (issue("Haus", "senses[1].zh", "zh_wrong", ["屋"]), "不存在"),
            (issue("mit", "senses[0].gender", "gender_wrong", ["m"]), "不是 prep. 允許的鍵"),
            (issue("Haus", "senses[0].forms.pret", "forms_wrong", "x"), "沒有 forms"),           # R04
            (issue("Stadtplan", "given.fem", "given_doubt", "x"), "given 沒有 fem"),
            (issue("Haus", "word", "format_bad", "Häuser"), "不合語法"),
        )
        for row, why in cases:
            with self.subTest(path=row["path"]):
                r = classify(row)
                self.assertEqual(r["status"], "invalid", r)
                self.assertIn(why, r["reason"])

    def test_forms_not_object_R04(self):
        a = copy.deepcopy(A)
        a_by(a)["anfangen"]["senses"][0]["forms"] = "fängt an"
        self.status(issue("anfangen", "senses[0].forms.pret", "forms_wrong", "fing an"), "invalid", a, "不是物件")

    def test_placeholder_word(self):
        a = copy.deepcopy(A)
        a[0] = I.placeholder("Haus", I.PLACEHOLDER_CUT)
        self.status(issue("Haus", "topics", "topics_bad", ["日常生活"]), "invalid", a, "{word,error}")
        self.status(issue("Haus", "given.plural", "given_doubt", "Hauser"), "given", a)


# ---------- 2-2、2-3、R03 單筆分類 ----------

class TestClassify(Case):
    def test_valid_and_new_optional_key(self):
        self.status(issue("Haus", "senses[0].note", "note_bad", "常用"), "valid")
        self.status(issue("Haus", "senses[0].zh", "zh_missing", ["房子", "家", "住宅"]), "valid")

    def test_noop_same_and_delete_absent(self):
        self.status(issue("anfangen", "senses[0].gov", "gov_wrong", "mit + Dat"), "noop")
        self.status(issue("Haus", "senses[0].note", "note_bad", None), "noop")
        self.status(issue("Haus", "senses[0].weak", "noun_extra_wrong", False), "noop")

    def test_type_sensitive_equality_R03(self):
        self.assertFalse(I.same(True, 1))
        self.assertFalse(I.same(1, 1.0))
        self.assertTrue(I.same({"a": [1, True]}, {"a": [1, True]}))
        a = copy.deepcopy(A)
        a_by(a)["Eltern"]["senses"][0]["plural_only"] = True
        self.status(issue("Eltern", "senses[0].plural_only", "noun_extra_wrong", 1), "invalid", a, "S5b")

    def test_null_meanings(self):
        r = self.status(issue("Haus", "senses[0].plural", "plural_wrong", None), "valid")
        self.assertTrue(r["breaks_lock"])                                   # given 有 plural
        self.status(issue("Stadtplan", "senses[0].plural", "plural_wrong", None), "valid")
        self.status(issue("gern", "senses[0].comp", "comp_wrong", None), "valid")   # adv. 的 comp 是選填：刪除
        self.status(issue("zu Hause", "emoji", "emoji_bad", None), "valid")
        self.status(issue("Haus", "image_query", "image_query_bad", None), "valid")
        for row in (issue("Haus", "senses[0].zh", "zh_wrong", None), issue("Haus", "topics", "topics_bad", None),
                    issue("Haus", "senses[0].gender", "gender_wrong", None), issue("mit", "senses[0].case", "case_wrong", None),
                    issue("können", "senses[0].forms.pret", "forms_wrong", None),
                    issue("Haus", "senses", "sense_structure", None)):
            with self.subTest(path=row["path"]):
                self.status(row, "invalid")

    def test_defective_null_ok(self):
        self.status(issue("möchten", "senses[0].forms.pret", "forms_wrong", None), "noop")
        self.status(issue("möchten", "senses[0].forms.perf", "forms_wrong", "hat gemocht"), "invalid", reason="S15")

    def test_bool_false_deletes(self):
        r = self.status(issue("Eltern", "senses[0].plural_only", "noun_extra_wrong", False), "valid")
        self.assertTrue(r["breaks_lock"])                                   # S6a 是連動，不在單筆判；L 標 breaks_lock

    def test_link_rules_not_single_S13(self):
        r = self.status(issue("anfangen", "senses[0].forms.pres3", "forms_wrong", "fängt"), "valid")
        self.assertTrue(r["breaks_lock"])

    def test_own_cell_rules(self):
        for row, rule in ((issue("anfangen", "senses[0].sep", "sep_wrong", "auf"), "S9b"),
                          (issue("Haus", "senses[0].plural", "plural_wrong", "häuser"), "S14a"),
                          (issue("Haus", "senses[0].zh", "zh_wrong", ["房子", "国家"]), "S11"),
                          (issue("Haus", "senses[0].zh", "zh_wrong", ["房子", "家；屋"]), "S3c"),
                          (issue("Haus", "senses[0].zh", "zh_wrong", ["房子", " 家"]), "S2c"),
                          (issue("gut", "senses[0].sup", "comp_wrong", "besten"), "S8b"),
                          (issue("anfangen", "senses[0].gov", "gov_wrong", "mit Dat"), "S8c"),
                          (issue("Haus", "senses[0].weak", "noun_extra_wrong", "yes"), "S5b"),
                          (issue("Haus", "emoji", "emoji_bad", "🫠"), "S10b"),
                          (issue("Haus", "topics", "topics_bad", ["日常生活", "不存在"]), "S10a"),
                          (issue("können", "senses[0].forms.pret", "forms_wrong", "kann te"), "S15")):
            with self.subTest(rule=rule):
                self.status(row, "invalid", reason=rule)

    def test_F_level_used_R03(self):
        self.status(issue("können", "senses[0].note", "note_bad", "字" * 61), "invalid", reason="F1")
        self.status(issue("Haus", "topics", "topics_bad", ["日常生活", "飲食", "學校與學習", "家庭與人際"]), "invalid",
                    reason="F2")

    def test_existing_error_on_target_still_invalid_R03(self):
        a = copy.deepcopy(A)
        a_by(a)["Haus"]["senses"][0]["note"] = "字" * 61
        self.status(issue("Haus", "senses[0].note", "note_bad", "字" * 62), "invalid", a, "F1")
        self.status(issue("Haus", "senses[0].zh", "zh_missing", ["房子", "家", "住宅"]), "valid", a)   # 沒動到 note

    def test_senses_replace(self):
        good = [{"pos": "n.", "zh": ["房子"], "gender": ["n"], "plural": "Häuser"}, {"pos": "n.", "zh": ["家"], "gender": ["n"], "plural": None}]
        self.status(issue("Haus", "senses", "sense_structure", good), "valid")
        bad = [{"pos": "n.", "zh": ["房子"], "gender": ["n"], "plural": "Häuser", "plural_only": True}]
        self.status(issue("Haus", "senses", "sense_structure", bad), "invalid", reason="S6a")   # 整個取代：連動也算
        self.status(issue("Haus", "senses", "pos_wrong", [{"pos": "x.", "zh": ["房子"]}]), "invalid", reason="S3b")
        self.status(issue("Haus", "senses", "sense_structure", []), "invalid", reason="S3a")
        r = self.status(issue("Haus", "senses", "sense_structure", [{"pos": "n.", "zh": ["房子"], "gender": ["n"], "plural": "Hause"}]), "valid")
        self.assertTrue(r["breaks_lock"])

    def test_binding_2_4(self):
        self.status(issue("Haus", "given.plural", "plural_wrong", "x"), "invalid", reason="2-4")
        self.status(issue("Haus", "senses[0].plural", "given_doubt", "x"), "invalid", reason="2-4")
        self.status(issue("Haus", "senses", "zh_wrong", [{"pos": "n."}]), "invalid", reason="2-4")
        self.status(issue("möchten", "senses[0].pos", "pos_wrong", "part."), "invalid", reason="2-4")
        self.status(issue("Haus", "senses[0].zh", "pos_missing", ["房子"]), "invalid", reason="2-4")

    def test_row_structure(self):
        for row, why in (("x", "不是物件"), ({"path": "topics", "type": "topics_bad", "severity": "low", "fix": []}, "字串"),
                         ({"word": "Haus", "path": 3, "type": "topics_bad", "severity": "low", "fix": []}, "字串"),
                         (issue("Haus", "topics", "typo", []), "26 種"), (issue("Haus", "topics", "topics_bad", [], sev="severe"), "severity"),
                         ({"word": "Haus", "path": "topics", "type": "topics_bad", "severity": "low"}, "缺 fix"),
                         (issue("Hund", "topics", "topics_bad", ["動物"]), "不在這一輪"),
                         (issue("Haus", "senses[0].note", "note_bad", "\ud800"), "無法編碼")):
            with self.subTest(why=why):
                r = classify(row)
                self.assertEqual(r["status"], "invalid", r)
                self.assertIn(why, r["reason"])

    def test_deep_fix_R15(self):
        deep = cur = []
        for _ in range(5000):
            cur.append([])
            cur = cur[0]
        self.status(issue("Haus", "topics", "topics_bad", deep), "invalid")

    def test_uncertain_and_given(self):
        r = self.status(issue("gern", "senses[0].comp", "comp_wrong", None, sev="uncertain"), "uncertain")
        self.assertFalse(r["uncertain_fix"])
        r = self.status(issue("gern", "senses[0].comp", "comp_wrong", "mehr", sev="uncertain"), "uncertain")
        self.assertTrue(r["uncertain_fix"])
        self.status(issue("Haus", "given.plural", "given_doubt", "Hauser", sev="low"), "given")
        self.status(issue("anfangen", "given.forms.pret", "given_doubt", "fing an"), "given")
        self.status(issue("Haus", "given.forms.pret", "given_doubt", "x"), "invalid", reason="given.forms 沒有")


# ---------- 4-1～4-3 B 檔 ----------

class TestCheckB(Case):
    def errs(self, b):
        return rules({"errors": I.check_b(ENV, A, b)["file_errors"]})

    def test_baseline_fixture(self):
        r = I.check_b(ENV, A, B)
        self.assertEqual(r["file_errors"], [])
        got = [x["status"] for x in r["rows"]]
        self.assertEqual(got, ["valid", "valid", "noop", "valid", "valid", "noop", "uncertain", "invalid", "valid", "valid",
                               "valid", "given", "invalid", "invalid", "invalid", "invalid", "uncertain", "valid", "invalid",
                               "invalid"])
        self.assertEqual(rules({"errors": r["warns"]}), {"BW1", "BW2", "BW4"})

    def test_file_level(self):
        self.assertEqual(self.errs([]), {"B2"})
        for k in ("batch", "checked", "reviewed", "gate", "issues"):
            b = b_file([])
            del b[k]
            with self.subTest(k=k):
                self.assertIn("B2", self.errs(b))
        self.assertEqual(self.errs(b_file([], batch="T9002")), {"B3"})
        for g in (None, [], {"pass": "false"}, {"pass": 0}, {}):
            with self.subTest(gate=g):
                self.assertEqual(self.errs(b_file([], gate=g)), {"B4"})       # R05
        r = I.check_b(ENV, A, b_file([], gate={"pass": False}))
        self.assertEqual(rules({"errors": r["file_errors"]}), {"B5"})
        self.assertTrue(r["self_fail"])
        for c in (True, 17, "18", 18.0):
            with self.subTest(checked=c):
                self.assertEqual(self.errs(b_file([], checked=c)), {"B6"})   # R05：布林不算整數
        self.assertEqual(self.errs(b_file([], reviewed=list(reversed(ENV.words)))), {"B7"})
        self.assertEqual(self.errs(b_file([], reviewed=ENV.words[:-1] + [1])), {"B7"})
        self.assertEqual(self.errs(b_file({})), {"B8"})

    def test_duplicate_key(self):
        row = issue("Haus", "topics", "topics_bad", ["日常生活"])
        self.assertEqual(self.errs(b_file([row, dict(row, severity="low")])), {"B9"})
        self.assertEqual(self.errs(b_file([row, dict(row, type="format_bad")])), set())
        nokey = {"path": "topics", "type": "topics_bad", "severity": "low", "fix": []}
        self.assertEqual(self.errs(b_file([nokey, nokey])), set())          # 組不出識別鍵：不比對重複

    def test_senses_and_sub_R06(self):
        rep = [{"pos": "n.", "zh": ["房子"], "gender": ["n"], "plural": "Häuser"}]
        whole = issue("Haus", "senses", "sense_structure", rep)
        self.assertEqual(self.errs(b_file([whole, issue("Haus", "senses[0].note", "note_bad", "x")])), {"B10"})
        self.assertEqual(self.errs(b_file([whole, issue("Haus", "senses[0].note", "note_bad", "x", sev="uncertain")])), set())
        self.assertEqual(self.errs(b_file([whole, issue("Haus", "senses[0].pos", "pos_wrong", "v.")])), set())   # invalid 不參加
        self.assertEqual(self.errs(b_file([whole, issue("Haus", "topics", "topics_bad", ["飲食"])])), set())

    def test_warns(self):
        r = I.check_b(ENV, A, b_file([]))
        self.assertEqual(rules({"errors": r["warns"]}), {"BW3"})
        r = I.check_b(ENV, A, b_file([issue("Haus", "senses[0].plural", "plural_wrong", None)]))
        self.assertEqual(rules({"errors": r["warns"]}), {"BW2"})

    def test_bad_issue_rows_dont_crash(self):
        rows = [None, 1, [], {"word": None}, {"word": "Haus", "path": "topics", "type": "topics_bad", "severity": None, "fix": 1},
                issue("Haus", "senses[0].zh", "zh_wrong", {"a": 1}), issue("Haus", "senses[0].zh", "zh_wrong", [1, 2])]
        r = I.check_b(ENV, A, b_file(rows))
        self.assertTrue(all(x["status"] == "invalid" for x in r["rows"]), r["rows"])


# ---------- 3-2 P ----------

class TestP(Case):
    def test_golden(self):
        p, res = I.build_p(ENV, A, B)
        self.assertEqual(bytes_of(p), rbytes("T9001P.json"))
        self.assertEqual(bytes_of(I.build_p(ENV, A, B)[0]), bytes_of(p))               # 重跑逐位元相同

    def test_conflict_choice(self):
        rows = [issue("Haus", "topics", "topics_bad", ["飲食"], sev="low"),
                issue("Haus", "topics", "format_bad", ["家庭與人際"], sev="high"),
                issue("Haus", "topics", "zh_wrong", ["學校與學習"], sev="high")]
        p, res = I.build_p(ENV, A, b_file(rows))
        self.assertEqual(a_by(p)["Haus"]["topics"], ["家庭與人際"])
        self.assertEqual([r["status"] for r in res["rows"]], ["conflict", "applied", "conflict"])

    def test_refuse_on_file_error(self):
        p, res = I.build_p(ENV, A, b_file([], batch="X"))
        self.assertIsNone(p)

    def test_key_order(self):
        e = {"image_query": None, "emoji": None, "topics": ["日常生活"], "word": "x", "zz": 1,
             "senses": [{"note": "n", "plural": "Ys", "gender": ["m"], "zh": ["甲"], "pos": "n.", "odd": 1},
                        {"forms": {"perf": "hat y", "pres3": "y", "pret": "z"}, "zh": ["乙"], "pos": "v."}]}
        out = json.loads(I.render_entries([e]))[0]
        self.assertEqual(list(out), ["word", "senses", "topics", "emoji", "image_query", "zz"])
        self.assertEqual(list(out["senses"][0]), ["pos", "zh", "gender", "plural", "note", "odd"])
        self.assertEqual(list(out["senses"][1]["forms"]), ["pres3", "pret", "perf"])
        self.assertEqual(I.render_entries([e]).count("\n"), 3)


# ---------- 3-1 norm（R01） ----------

class TestNorm(Case):
    def tmp(self, text):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        f.write(text)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def lines(self, entries):
        return [json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in entries]

    def test_baseline(self):
        out, rep = AP.norm(ENV, os.path.join(FIX, "T9001A.json"), 1, [])
        self.assertTrue(rep["ok"])
        self.assertEqual(bytes_of(out), rbytes("T9001A.json"))

    def test_truncated_attempt3(self):
        path = self.tmp("[\n" + ",\n".join(self.lines(A[:5])) + ",\n")
        out, rep = AP.norm(ENV, path, 3, [])
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["pending"], ENV.words[5:])
        self.assertEqual(a_by(out)["und"], I.placeholder("und", I.PLACEHOLDER_CUT))
        self.assertGreater(rep["a_check"]["missing_ratio"], 0.7)
        out, rep = AP.norm(ENV, path, 1, [])
        self.assertFalse(rep["ok"])

    def test_trailing_text_refused_R01(self):
        path = self.tmp("[\n" + ",\n".join(self.lines(A[:5])) + ",\n] 其餘省略\n")
        out, rep = AP.norm(ENV, path, 3, [])
        self.assertIsNone(out)
        self.assertEqual(rep["fail_class"], "refused")

    def test_content_error_needs_placeholder_R01(self):
        a = copy.deepcopy(A)
        a_by(a)["Haus"]["senses"][0]["plural"] = ""
        path = self.tmp(I.render_entries(a))
        out, rep = AP.norm(ENV, path, 3, [])
        self.assertIsNone(out)
        out, rep = AP.norm(ENV, path, 3, ["Haus"])
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(out[0], I.placeholder("Haus", I.PLACEHOLDER_A))
        self.assertEqual(rep["recheck"]["gate"], "PASS")

    def test_file_level_refused_even_with_placeholder(self):
        a = copy.deepcopy(A)
        a[0]["word"] = "haus"
        out, rep = AP.norm(ENV, self.tmp(I.render_entries(a)), 3, ["Haus"])
        self.assertIsNone(out)
        self.assertIn("檔案層級", " ".join(rep["reasons"]))

    def test_unknown_placeholder(self):
        with self.assertRaises(I.Fatal):
            AP.norm(ENV, os.path.join(FIX, "T9001A.json"), 1, ["Hund"])

    def test_closable_tail(self):
        path = self.tmp("[\n" + ",\n".join(self.lines(A)) + "\n")
        out, rep = AP.norm(ENV, path, 3, [])
        self.assertTrue(rep["ok"])
        self.assertEqual(bytes_of(out), rbytes("T9001A.json"))       # 從已解析的詞條重寫（D0027 第 3 條）


# ---------- 5-3 P_check ----------

class TestPcheck(Case):
    def test_golden(self):
        _, _, pc = pcheck()
        want = load("T9001P_check.json")
        self.assertEqual({k: v for k, v in pc.items() if k != "p_check_id"},
                         {k: v for k, v in want.items() if k != "p_check_id"})
        self.assertEqual([e["id"] for e in pc["errors"]], ["e001", "e002"])
        self.assertEqual([(w["id"], w["rule"], w["respond"]) for w in pc["warns"]], [("w001", "W4b", True), ("w002", "W6b", True)])

    def test_stable(self):
        self.assertEqual(pcheck()[2], pcheck()[2])

    def test_f1_gets_e_R13(self):
        a = copy.deepcopy(A)
        a_by(a)["Haus"]["senses"][0]["note"] = "字" * 61
        _, _, pc = pcheck(a, b_file([]))
        self.assertEqual([(e["id"], e["rule"]) for e in pc["errors"]], [("e001", "F1")])
        self.assertNotIn("F1", {w["rule"] for w in pc["warns"]})

    def test_from_given_not_e_R13(self):
        rnd = copy.deepcopy(ENV.rnd)
        for r in rnd["words"]:
            if r["word"] == "Haus":
                r["given"]["plural"] = "häuser"
        a = copy.deepcopy(A)
        a_by(a)["Haus"]["senses"][0]["plural"] = "häuser"
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "word"))
            path = os.path.join(d, "word", "T9001.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(rnd, f, ensure_ascii=False)
            env = I.Env(path, RULES, PARADIGM, os.path.join(FIX, "de_word_index.json"), os.path.join(d, "word"),
                        os.path.join(FIX, "de_used_emoji.txt"))
            rep = REPORT_A.replace('"given":"Pläne"', '"given":"Pläne"')
            _, _, pc = PC.build(env, a, bytes_of(a), b_file([]), b"{}", rep, rep.encode(), 1)
        self.assertEqual(pc["errors"], [])
        self.assertIn("S14a", {w["rule"] for w in pc["warns"]})
        d = [x for x in pc["doubts"] if x["word"] == "Haus"][0]
        self.assertEqual((d["path"], d["respond"], [f["by"] for f in d["from"]]), ("given.plural", False, ["D"]))

    def test_merge_doubts_R12(self):
        rows = [issue("Plan", "given.plural", "given_doubt", "Plane"), issue("Lehrer", "given.fem", "given_doubt", None),
                issue("Lehrer", "given.nope", "given_doubt", "x")]
        _, _, pc = pcheck(b=b_file(rows))
        by = {(d["word"], d["path"]): d for d in pc["doubts"]}
        pl = by[("Plan", "given.plural")]
        self.assertEqual([f["by"] for f in pl["from"]], ["A", "B"])
        self.assertEqual(pl["suggest"], "Plane")                       # A 的 suggest 是 null，取第一個非 null
        fem = by[("Lehrer", "given.fem")]
        self.assertTrue(fem["from"][0]["suggest_given"])
        self.assertIsNone(fem["from"][0]["suggest"])
        self.assertNotIn(("Lehrer", "given.nope"), by)                  # invalid 的 given_doubt 不併入

    def test_p_mismatch_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "P.json")
            with open(p, "w", encoding="utf-8") as f:
                f.write(read("T9001A.json"))
            r = cli("de_pcheck.py", os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "T9001B.json"),
                    os.path.join(FIX, "T9001A_done.md"), ROUND, "--a-attempt", "1", "--p", p, *DATA,
                    "--json", os.path.join(d, "m.json"))
            self.assertEqual(r.returncode, 1, r.stderr)
            with open(os.path.join(d, "m.json"), encoding="utf-8") as f:
                out = json.load(f)
            self.assertEqual((out["fail_class"], rules(out)), ("p_mismatch", {"U2"}))
            r = cli("de_pcheck.py", os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "T9001B.json"),
                    os.path.join(FIX, "T9001A_done.md"), ROUND, "--a-attempt", "1", "--p", os.path.join(FIX, "T9001P.json"),
                    *DATA, "--json", os.path.join(d, "pc.json"), "--out", os.path.join(d, "pc.md"))
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(d, "pc.md"), encoding="utf-8") as f:
                self.assertTrue(f.readline().startswith("P_CHECK_ID: "))

    def test_same_as_check_cli(self):
        """de_pcheck 在程式內呼叫 check_file 的結果，和直接跑 de_check_word check --stage P 一致。"""
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "de_check_word.py"), "check",
                                os.path.join(FIX, "T9001P.json"), ROUND, "--stage", "P", *DATA, "--json",
                                os.path.join(d, "o.json")], capture_output=True)
            self.assertEqual(r.returncode, 0)
            with open(os.path.join(d, "o.json"), encoding="utf-8") as f:
                o = json.load(f)
        inproc = ENV.check(load("T9001P.json"), "P")
        self.assertEqual((o["errors"], o["warns"], o["doubts"]), (inproc["errors"], inproc["warns"], inproc["doubts"]))


# ---------- 4-4～4-6 決定檔 ----------

class TestC(Case):
    def test_golden(self):
        f, rep = run_c()
        self.assertTrue(rep["ok"], rep["errors"])
        self.assertEqual(bytes_of(f), rbytes("T9001F.json"))

    def test_stale_R08(self):
        c = copy.deepcopy(C)
        c["p_check_id"] = "0" * 16
        f, rep = run_c(c, fix_id=False)
        self.assertEqual((rep["fail_class"], rules(rep)), ("stale", {"C3"}))
        c = copy.deepcopy(C)
        del c["p_check_id"]
        self.assertEqual(run_c(c, fix_id=False)[1]["fail_class"], "stale")
        self.assertEqual(run_c(pc_file={"p_check_id": "x"})[1]["fail_class"], "stale")

    def test_stale_when_b_changed_D0030(self):
        """C 照抄舊的 id、舊 P_check 也還在，但 B 同一筆 issue 的 fix 換了：重算值不同，判 stale。"""
        _, _, pc_old = pcheck()
        b2 = copy.deepcopy(B)
        b2["issues"][0]["fix"] = ["房子", "家", "住所"]
        c = copy.deepcopy(C)
        c["p_check_id"] = pc_old["p_check_id"]
        f, rep = run_c(c, b=b2, pc_file={"p_check_id": pc_old["p_check_id"]}, fix_id=False)
        self.assertEqual(rep["fail_class"], "stale")
        self.assertIsNone(f)

    def test_top_level(self):
        f, rep = run_c([])
        self.assertEqual((rep["fail_class"], rules(rep)), ("structure", {"C1"}))
        c = copy.deepcopy(C)
        del c["extra"]
        self.assertEqual(rules(run_c(c)[1]), {"C2"})
        c = copy.deepcopy(C)
        c["more"] = []
        self.assertEqual(rules(run_c(c)[1]), {"C2"})
        c = copy.deepcopy(C)
        c["warn_views"] = {}
        self.assertEqual(rules(run_c(c)[1]), {"C2"})

    def test_decisions(self):
        c = copy.deepcopy(C)
        c["decisions"][0]["action"] = "maybe"
        self.assertIn("C4", rules(run_c(c)[1]))
        c = copy.deepcopy(C)
        c["decisions"][0]["reason"] = " "
        self.assertIn("C4", rules(run_c(c)[1]))
        c = copy.deepcopy(C)
        c["decisions"].append(dict(c["decisions"][0], type="format_bad"))
        self.assertIn("C5", rules(run_c(c)[1]))
        c = copy.deepcopy(C)
        c["decisions"].append(copy.deepcopy(c["decisions"][0]))
        self.assertIn("C6", rules(run_c(c)[1]))
        c = copy.deepcopy(C)
        c["decisions"].pop(0)
        self.assertEqual(rules(run_c(c)[1]), {"C7"})
        for word, path, typ in (("mit", "senses[0].case", "case_wrong"), ("gern", "senses[0].comp", "comp_wrong")):
            with self.subTest(word=word):
                self.assertIn("C8", rules(run_c(dec(copy.deepcopy(C), word, path, typ, "apply"))[1]))
        c = dec(copy.deepcopy(C), "gut", "senses[0].sup", "comp_wrong", "apply")
        self.assertIn("C9", rules(run_c(c)[1]))

    def test_given_decision_warn(self):
        c = copy.deepcopy(C)
        c["decisions"].append({"word": "Stadtplan", "path": "given.gender", "type": "given_doubt", "action": "apply", "reason": "x"})
        f, rep = run_c(c)
        self.assertTrue(rep["ok"], rep["errors"])
        self.assertEqual(rules(rep, "warns"), {"CW1"})

    def test_conflict_loser_apply_ok(self):
        f, rep = run_c()
        self.assertEqual(a_by(f)["gut"]["senses"][0]["sup"], "am besten")    # 基準決定檔就是改選低嚴重度那筆

    def test_extra(self):
        def with_extra(*xs):
            c = copy.deepcopy(C)
            c["extra"] = list(xs)
            return run_c(c)[1]
        x = {"word": "Plan", "path": "senses[0].zh", "value": ["規劃", "平面圖"], "reason": "r"}
        self.assertIn("C10", rules(with_extra(dict(x, value=None))))
        self.assertIn("C10", rules(with_extra(dict(x, path="given.plural"))))
        self.assertIn("C10", rules(with_extra({"word": "Plan", "path": "senses[0].zh", "reason": "r"})))
        self.assertIn("C10", rules(with_extra(dict(x, reason=""))))
        self.assertIn("C11", rules(with_extra(dict(x, word="Haus", path="senses[0].note", value="x"))))
        self.assertIn("C11", rules(with_extra(x, dict(x, value=["規劃"]))))
        whole = {"word": "Plan", "path": "senses", "value": [{"pos": "n.", "zh": ["規劃"], "gender": ["m"], "plural": "Pläne"}], "reason": "r"}
        self.assertIn("C11", rules(with_extra(whole, x)))
        rep = with_extra(dict(x, value=["計畫", "平面圖"]))
        self.assertTrue(rep["ok"])
        self.assertEqual(rules(rep, "warns"), {"CW2"})
        rep = with_extra(whole)
        self.assertTrue(rep["ok"], rep["errors"])

    def test_extra_on_placeholder(self):
        a = copy.deepcopy(A)
        a[-1] = I.placeholder("und", I.PLACEHOLDER_CUT)
        c = copy.deepcopy(C)
        c["extra"] = [{"word": "und", "path": "topics", "value": ["抽象概念與其他"], "reason": "r"}]
        self.assertIn("C10", rules(run_c(c, a=a)[1]))

    def test_sense_index_guard_3_3(self):
        c = dec(copy.deepcopy(C), "mein", "senses", "sense_structure", "skip")
        c["warn_views"] = [v for v in c["warn_views"] if v["id"] != "w002"] + [{"id": "w002", "view": "fix", "reason": "不拆"}]
        c["extra"].append({"word": "mein", "path": "senses[0].zh", "value": ["我的", "我們的"], "reason": "r"})
        self.assertIn("C12", rules(run_c(c)[1]))
        c["extra"][-1] = {"word": "mein", "path": "senses", "value": [{"pos": "det.", "zh": ["我的"]}], "reason": "r"}
        f, rep = run_c(c)
        self.assertTrue(rep["ok"], rep["errors"])

    def test_warn_views(self):
        c = copy.deepcopy(C)
        c["warn_views"] = c["warn_views"][:1]
        self.assertEqual(rules(run_c(c)[1]), {"C13"})
        c = copy.deepcopy(C)
        c["warn_views"].append(copy.deepcopy(c["warn_views"][0]))
        self.assertIn("C13", rules(run_c(c)[1]))
        c = copy.deepcopy(C)
        c["warn_views"].append({"id": "w999", "view": "accept", "reason": "r"})
        self.assertIn("C13", rules(run_c(c)[1]))
        c = copy.deepcopy(C)
        c["warn_views"][1]["view"] = "ok"
        self.assertIn("C13", rules(run_c(c)[1]))
        c = copy.deepcopy(C)
        c["warn_views"][1] = {"id": "w002", "view": "fix", "reason": "說修了其實沒有"}
        self.assertEqual(rules(run_c(c)[1]), {"C14"})

    def test_warn_fix_by_skip_R09(self):
        """W4b 報在 comp，修法是改選 B 另一筆、讓 sup 回來：P 與 F 的 senses[0] 不同 → 算 fix（基準決定檔）。"""
        f, rep = run_c()
        self.assertTrue(rep["ok"])

    def test_same_content_other_issue_not_fix_D0030(self):
        arr = [{"pos": "adj.", "zh": ["好的"], "comp": "besser", "sup": None}]
        rows = [issue("gut", "senses", "sense_structure", arr, sev="high"), issue("gut", "senses", "pos_wrong", arr, sev="low")]
        b = b_file(rows)
        _, _, pc = pcheck(b=b)
        wid = [w["id"] for w in pc["warns"] if w["rule"] == "W4b"][0]
        c = {"p_check_id": "", "decisions": [
            {"word": "gut", "path": "senses", "type": "sense_structure", "action": "skip", "reason": "r"},
            {"word": "gut", "path": "senses", "type": "pos_wrong", "action": "apply", "reason": "r"}],
            "extra": [], "doubt_views": [{"id": "d001", "view": "agree", "reason": "r"}],
            "warn_views": [{"id": w["id"], "view": "fix" if w["id"] == wid else "accept", "reason": "r"}
                           for w in pc["warns"] if w["respond"]]}
        f, rep = run_c(c, b=b)
        self.assertIn("C14", rules(rep))

    def test_doubt_views(self):
        c = copy.deepcopy(C)
        c["doubt_views"] = c["doubt_views"][:1]
        self.assertEqual(rules(run_c(c)[1]), {"C15"})
        c = copy.deepcopy(C)
        c["doubt_views"][0]["view"] = "yes"
        self.assertIn("C15", rules(run_c(c)[1]))
        c = copy.deepcopy(C)
        c["doubt_views"].append({"id": "d404", "view": "agree", "reason": "r"})
        self.assertIn("C15", rules(run_c(c)[1]))

    def test_f_only_and_rescue_R10(self):
        c = dec(copy.deepcopy(C), "beeilen", "senses[0].refl_optional", "refl_wrong", "apply")
        f, rep = run_c(c)
        self.assertIsNone(f)
        self.assertEqual((rep["fail_class"], rules(rep)), ("f_only", {"C16"}))
        self.assertEqual(rep["f_check"]["error_words"], ["beeilen"])
        f, rep = run_c(c, keep_a=["beeilen"])
        self.assertTrue(rep["ok"], rep["errors"])
        self.assertEqual(a_by(f)["beeilen"], a_by()["beeilen"])

    def test_placeholder_f_R10(self):
        a = copy.deepcopy(A)
        a_by(a)["können"]["senses"][0]["note"] = "字" * 61
        f, rep = run_c(a=a)
        self.assertEqual(rep["fail_class"], "f_only")
        f, rep = run_c(a=a, keep_a=["können"])
        self.assertEqual(rep["fail_class"], "f_only")
        f, rep = run_c(a=a, placeholder_f=["können"])
        self.assertTrue(rep["ok"], rep["errors"])
        self.assertEqual(a_by(f)["können"], I.placeholder("können", I.PLACEHOLDER_F))

    def test_rescue_doesnt_hide_structure_R10_R14(self):
        c = copy.deepcopy(C)
        c["warn_views"] = []
        f, rep = run_c(c, keep_a=["gut", "mein"])
        self.assertEqual(rep["fail_class"], "structure")

    def test_structure_and_f_error_together_R14(self):
        c = dec(copy.deepcopy(C), "beeilen", "senses[0].refl_optional", "refl_wrong", "apply")
        c["warn_views"] = []
        f, rep = run_c(c)
        self.assertEqual(rep["fail_class"], "structure")


# ---------- 5-1、5-2 回報檔 ----------

class TestReport(Case):
    def rep(self, text, stage="A", attempt=1, a=A):
        return V.validate_report(text, stage, ENV, attempt, a)

    def test_fixtures(self):
        for st in "ABC":
            with self.subTest(st=st):
                r = self.rep(read(f"T9001{st}_done.md"), st)
                self.assertTrue(r["ok"], r["errors"])
        r = self.rep(REPORT_A)
        self.assertEqual((len(r["doubts"]), len(r["unsure"]), len(r["hints_dropped"])), (1, 1, 1))
        self.assertEqual(r["doubts"][0]["path"], "given.plural")
        self.assertEqual(rules(r, "info"), {"I3"})

    def test_identity_first_R14(self):
        r = self.rep(REPORT_A.replace("AGENT: claude", "AGENT: codex"))
        self.assertEqual((r["fail_class"], rules(r)), ("noncompliant", {"R1"}))
        r = self.rep(REPORT_A.replace("AGENT: claude", "AGENT: Claude Code (opus)"))
        self.assertTrue(r["ok"])
        for old, new in (("ROUND: T9001", "ROUND: T9002"), ("STAGE: A", "STAGE: C"), ("ATTEMPT: 1", "ATTEMPT: 2"),
                         ("ATTEMPT: 1", "ATTEMPT: one")):
            with self.subTest(new=new):
                r = self.rep(REPORT_A.replace(old, new))
                self.assertEqual((r["fail_class"], rules(r)), ("stale", {"R2"}))
        r = self.rep(REPORT_A.replace("ATTEMPT: 1", "ATTEMPT: 2").replace("GATE-A: PASS", "GATE-A: FAIL"))
        self.assertEqual((r["fail_class"], r["self_fail"]), ("stale", False))
        r = self.rep(REPORT_A.replace("round: T9001", "x").replace("ROUND: T9001", "round：t9001"))
        self.assertTrue(r["ok"], r["errors"])                           # KEY 大小寫、全形冒號

    def test_header_content_R11(self):
        r = self.rep(REPORT_A.replace("GATE-A: PASS", "GATE-A: FAIL\ngate-a：PASS"))
        self.assertIn("S12a", rules(r))
        self.assertEqual(r["fail_class"], "content")
        for g in ("PASSING", "PASS（全部通過）", "pass", ""):
            with self.subTest(g=g):
                r = self.rep(REPORT_A.replace("GATE-A: PASS", f"GATE-A: {g}"))
                self.assertEqual(rules(r), {"S12a"})
        r = self.rep(REPORT_A.replace("GATE-A: PASS", "GATE-A:  PASS  "))
        self.assertTrue(r["ok"])
        r = self.rep(REPORT_A.replace("GATE-A: PASS", "GATE-A: FAIL"))
        self.assertEqual((rules(r), r["self_fail"]), ({"S12f"}, True))
        r = self.rep(REPORT_A.replace("OUTPUT: word/T9001A.json", "OUTPUT: T9001A.json"))
        self.assertEqual(rules(r), {"S12a"})
        r = self.rep(REPORT_A.replace("MODEL: claude-sonnet-5-5\n", ""))
        self.assertTrue(r["ok"])
        self.assertEqual(rules(r, "warns"), {"RW1"})

    def test_block_R11(self):
        """R11 收緊（D0039）：只收「自由文字＋最後一個 ```json 圍欄」或「整段就是一個 JSON 物件」。"""
        head, body = REPORT_A.split("---\n", 1)
        block = '{"doubts":[],"unsure":[],"hints_dropped":[]}'
        for tail in (block, "\n" + block + "\n\n", "說明 {說明}、[1]、{時間: 10:00}\n```json\n" + block + "\n```\n",
                     "```json\n" + block + "\n```", "說明\n  ``` json \n" + block + "\n  ```  \n"):
            with self.subTest(ok=tail[:30]):
                r = self.rep(head + "---\n" + tail)
                self.assertTrue(r["ok"], r["errors"])
        for tail, why in (("", "缺"), ("沒有區塊\n", "圍欄放在最後"), ("說明文字\n" + block, "圍欄放在最後"),
                          (block + "\n後記", "JSON"),
                          (f"```json\n{block}\n```\n```json\n{block}\n```\n", "圍欄格式"),
                          (f"```json\n{block}\n```\n後記\n", "圍欄格式"), (f"```\n{block}\n```\n", "圍欄格式"),
                          (block + "\n" + block, "JSON"),
                          ('{"doubts":[],"doubts":[],"unsure":[],"hints_dropped":[]}', "JSON"),
                          ('{"doubts":[],"unsure":[NaN],"hints_dropped":[]}', "JSON"),
                          ('{"doubts":[],"unsure":[]}', "hints_dropped"), ('{"doubts":{},"unsure":[],"hints_dropped":[]}', "doubts"),
                          ("```json\n[1]\n```", "物件"), ("{" * 3000 + "}" * 3000, "")):
            with self.subTest(tail=tail[:30]):
                r = self.rep(head + "---\n" + tail)
                self.assertEqual(rules(r), {"S12b"})
                self.assertIn(why, r["errors"][0]["msg"])
        self.assertEqual(rules(self.rep(head)), {"S12b"})              # 沒有分隔線

    def test_items_R12(self):
        head = REPORT_A.split("---\n", 1)[0] + "---\n"

        def items(**kw):
            d = {"doubts": [], "unsure": [], "hints_dropped": []}
            d.update(kw)
            return self.rep(head + json.dumps(d, ensure_ascii=False))
        bad_doubts = [{"word": "Hund", "path": "plural", "given": "Hunde", "reason": "r"},
                      {"word": "Plan", "path": "fem", "given": None, "reason": "r"},
                      {"word": "Plan", "path": "plural", "given": "Plane", "reason": "r"},
                      {"word": "Plan", "path": "plural", "given": "Pläne", "reason": ""}, "x"]
        r = items(doubts=bad_doubts)
        self.assertTrue(r["ok"])
        self.assertEqual((len(r["doubts"]), len(r["warns"])), (0, 5))
        r = items(doubts=[{"word": "anfangen", "path": "given.forms.pret", "given": "fing an", "suggest": "fing an", "reason": "r"}])
        self.assertEqual(r["doubts"][0]["path"], "given.forms.pret")
        r = items(unsure=[{"word": "Haus", "path": "senses[0].zh", "reason": "要核對詞義"}])
        self.assertEqual(len(r["unsure"]), 1)                           # 不套 given 的檢查（D0029 的例子）
        r = items(unsure=[{"word": "Haus", "path": "senses[1].zh", "reason": "r"}, {"word": "Haus", "path": "given.plural", "reason": "r"}])
        self.assertEqual((len(r["unsure"]), rules(r, "warns")), (0, {"S12w"}))
        r = items(hints_dropped=[{"word": "Plan", "hint": "zh_hints:1", "reason": "r"}, {"word": "Plan", "hint": "zh:0", "reason": "r"}])
        self.assertEqual(len(r["hints_dropped"]), 0)
        r = items(extra=[])
        self.assertEqual(rules(r, "warns"), {"S12w"})

    def test_bc_no_block_needed(self):
        r = self.rep(read("T9001B_done.md").split("---")[0], "B")
        self.assertTrue(r["ok"], r["errors"])


# ---------- R15、4-7 命令列 ----------

class TestCLI(Case):
    def files(self, d, **contents):
        out = {}
        for k, v in contents.items():
            p = os.path.join(d, k)
            with open(p, "wb") as f:
                f.write(v if isinstance(v, bytes) else v.encode("utf-8"))
            out[k] = p
        return out

    def assertClean(self, r, codes):
        self.assertIn(r.returncode, codes, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr + r.stdout)

    def test_b_garbage(self):
        deep = "[" * 10000 + "]" * 10000
        with tempfile.TemporaryDirectory() as d:
            for name, data in (("empty", ""), ("badutf8", b"\xff\xfe{"), ("deep", deep), ("dupkey", '{"a":1,"a":2}'),
                               ("nan", '{"issues":[NaN]}'), ("surrogate", '{"batch":"\\ud800"}'),
                               ("nulls", json.dumps(b_file([None, None]))),
                               ("types", json.dumps(b_file([{"word": "Haus", "path": 1, "type": [], "severity": {}, "fix": {}}])))):
                with self.subTest(name=name):
                    f = self.files(d, **{name: data})
                    j = os.path.join(d, name + ".out.json")
                    r = cli("de_validate.py", "b", os.path.join(FIX, "T9001A.json"), f[name], ROUND, *DATA, "--json", j)
                    self.assertClean(r, (0, 1))
                    with open(j, encoding="utf-8") as fh:
                        out = D.loads(fh.read())                         # 報告讀得回來
                    if name in ("empty", "badutf8", "deep", "dupkey", "nan", "surrogate"):
                        self.assertEqual(rules(out), {"B1"})
                    r = cli("de_apply.py", "p", os.path.join(FIX, "T9001A.json"), f[name], ROUND, *DATA,
                            "--out-p", os.path.join(d, "P.json"))
                    self.assertClean(r, (0, 1))

    def test_c_garbage(self):
        with tempfile.TemporaryDirectory() as d:
            pcj = os.path.join(d, "pc.json")
            r = cli("de_pcheck.py", os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "T9001B.json"),
                    os.path.join(FIX, "T9001A_done.md"), ROUND, "--a-attempt", "1", "--p", os.path.join(FIX, "T9001P.json"),
                    *DATA, "--json", pcj)
            self.assertClean(r, (0,))
            with open(pcj, encoding="utf-8") as fh:
                pid = json.load(fh)["p_check_id"]
            good = dict(copy.deepcopy(C), p_check_id=pid)
            weird = copy.deepcopy(good)
            weird["warn_views"][0]["reason"] = "\ud800"
            for name, data in (("ok", json.dumps(good, ensure_ascii=False)), ("empty", ""), ("deep", "[" * 10000 + "]" * 10000),
                               ("surrogate", json.dumps(weird)), ("list", "[]"), ("badutf8", b"\xff")):
                with self.subTest(name=name):
                    f = self.files(d, **{name: data})
                    j = os.path.join(d, name + ".out.json")
                    fpath = os.path.join(d, name + ".F.json")
                    r = cli("de_validate.py", "c", os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "T9001B.json"), f[name],
                            ROUND, "--report-a", os.path.join(FIX, "T9001A_done.md"), "--a-attempt", "1", "--p-check", pcj,
                            "--out-f", fpath, *DATA, "--json", j)
                    self.assertClean(r, (0, 1) if name != "ok" else (0,))
                    with open(j, encoding="utf-8") as fh:
                        D.loads(fh.read())
                    self.assertEqual(os.path.exists(fpath), name == "ok")    # 失敗時不寫 F（R07）
                    if name == "ok":
                        with open(fpath, "rb") as fh:
                            self.assertEqual(fh.read(), rbytes("T9001F.json"))

    def test_usage_errors(self):
        r = cli("de_validate.py", "b", os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "T9001B.json"), ROUND)
        self.assertClean(r, (2,))
        self.assertIn("R02", r.stderr)
        with tempfile.TemporaryDirectory() as d:
            j = os.path.join(d, "r.json")
            r = cli("de_apply.py", "p", os.path.join(FIX, "T9001B.json"), os.path.join(FIX, "T9001B.json"), ROUND, *DATA,
                    "--out-p", os.path.join(d, "P.json"), "--json", j)
            self.assertClean(r, (1,))                                    # 不是正規化 A：上游不合格，照樣有報告
            with open(j, encoding="utf-8") as fh:
                out = json.load(fh)
            self.assertEqual((out["fail_class"], rules(out)), ("upstream", {"U1"}))
            self.assertFalse(os.path.exists(os.path.join(d, "P.json")))
        r = cli("de_apply.py", "bogus")
        self.assertClean(r, (2,))
        r = cli("de_validate.py", "b", os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "T9001B.json"), ROUND, *DATA,
                "--json", "/nonexistent-dir/x.json")
        self.assertClean(r, (2,))
        self.assertIn("報告寫不出來", r.stderr)

    def test_exit_codes(self):
        r = cli("de_validate.py", "b", os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "T9001B.json"), ROUND, *DATA)
        self.assertClean(r, (0,))
        for st in "ABC":
            r = cli("de_validate.py", "report", os.path.join(FIX, f"T9001{st}_done.md"), ROUND, "--stage", st,
                    "--attempt", "1", "--a", os.path.join(FIX, "T9001A.json"), *DATA)
            self.assertClean(r, (0,))
        r = cli("de_validate.py", "report", os.path.join(FIX, "T9001A_done.md"), ROUND, "--stage", "A", "--attempt", "2",
                "--a", os.path.join(FIX, "T9001A.json"), *DATA)
        self.assertClean(r, (1,))
        r = cli("de_validate.py", "report", os.path.join(FIX, "T9001A_done.md"), ROUND, "--stage", "A", "--attempt", "1", *DATA)
        self.assertClean(r, (2,))                                        # D0032 N02：A 一定要給 --a
        with tempfile.TemporaryDirectory() as d:
            r = cli("de_apply.py", "norm", os.path.join(FIX, "T9001A.json"), ROUND, "--attempt", "1", "--out-a",
                    os.path.join(d, "A.json"), *DATA)
            self.assertClean(r, (0,))
            with open(os.path.join(d, "A.json"), "rb") as f:
                self.assertEqual(f.read(), rbytes("T9001A.json"))


# ---------- D0032 的反例 ----------

class TestD0032(Case):
    def tmp(self, d, name, data):
        p = os.path.join(d, name)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return p

    def test_B01_placeholder_only_for_erroring_words(self):
        out, rep = AP.norm(ENV, os.path.join(FIX, "T9001A.json"), 3, ["Haus"])
        self.assertIsNone(out)
        self.assertIn("沒有具名的內容 ERROR", " ".join(rep["reasons"]))
        a = copy.deepcopy(A)
        a_by(a)["Haus"]["topics"] = []
        with tempfile.TemporaryDirectory() as d:
            path = self.tmp(d, "A.json", I.render_entries(a))
            self.assertIsNone(AP.norm(ENV, path, 3, ["Haus", "Plan"])[0])      # 錯字＋健康字
            self.assertIsNone(AP.norm(ENV, path, 2, ["Haus"])[0])               # 第 3 次以前不能換
            out, rep = AP.norm(ENV, path, 3, ["Haus"])
            self.assertTrue(rep["ok"], rep)
            self.assertEqual(a_by(out)["Plan"], a_by()["Plan"])

    def test_B02_p_rejects_bad_norm_a(self):
        a = copy.deepcopy(A)
        a_by(a)["Haus"]["topics"] = []
        with tempfile.TemporaryDirectory() as d:
            path = self.tmp(d, "A.json", I.render_entries(a))
            with self.assertRaises(I.Reject):
                I.load_norm_a(path, ENV)
            j = os.path.join(d, "p.json")
            r = cli("de_apply.py", "p", path, os.path.join(FIX, "T9001B.json"), ROUND, *DATA, "--out-p",
                    os.path.join(d, "P.json"), "--json", j)
            self.assertEqual(r.returncode, 1, r.stderr)
            with open(j, encoding="utf-8") as f:
                self.assertEqual(rules(json.load(f)), {"U1"})
            self.assertFalse(os.path.exists(os.path.join(d, "P.json")))

    def test_B03_rescue_cannot_bypass(self):
        c = copy.deepcopy(C)
        c["extra"].append({"word": "Haus", "path": "topics", "value": [], "reason": "測試"})
        self.assertEqual(run_c(c)[1]["fail_class"], "structure")
        f, rep = run_c(c, placeholder_f=["Haus"])
        self.assertEqual((f, rep["fail_class"]), (None, "structure"))
        self.assertIn("C10", rules(rep))
        f, rep = run_c(placeholder_f=["Haus"])                              # 本來就通過的決定檔
        self.assertEqual((f, rep["fail_class"], rules(rep)), (None, "rescue_refused", {"C17"}))
        f, rep = run_c(keep_a=["Haus"])
        self.assertEqual(rep["fail_class"], "rescue_refused")
        c = dec(copy.deepcopy(C), "beeilen", "senses[0].refl_optional", "refl_wrong", "apply")
        f, rep = run_c(c, keep_a=["beeilen", "Haus"])                       # Haus 在 F 沒出錯
        self.assertEqual((rep["fail_class"], rules(rep)), ("rescue_refused", {"C17"}))
        f, rep = run_c(c, keep_a=["beeilen"], placeholder_f=["beeilen"])   # 退回後已經沒錯，不能再換佔位
        self.assertEqual(rep["fail_class"], "rescue_refused")
        f, rep = run_c(c, placeholder_f=["beeilen"])                      # 退回 A 版就沒錯：不能直接刪掉（D0034 B03）
        self.assertEqual((rep["fail_class"], rules(rep)), ("rescue_refused", {"C17"}))

    def test_B04_report_types_and_lengths(self):
        r = V.validate_report(REPORT_A.replace('"word":"Plan"', '"word":[]', 1), "A", ENV, 1, A)
        self.assertTrue(r["ok"])
        self.assertIn("S12w", rules(r, "warns"))
        r = V.validate_report(REPORT_A.replace("ATTEMPT: 1", "ATTEMPT: " + "9" * 5000), "A", ENV, 1, A)
        self.assertEqual(r["fail_class"], "stale")
        r = V.validate_report(REPORT_A.replace("zh_hints:0", "zh_hints:" + "9" * 5000), "A", ENV, 1, A)
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["hints_dropped"]), 0)
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("w", REPORT_A.replace('"word":"Plan"', '"word":{}', 1)),
                               ("at", REPORT_A.replace("ATTEMPT: 1", "ATTEMPT: " + "9" * 5000)),
                               ("u8", b"\xff")):
                j = os.path.join(d, name + ".json")
                r = cli("de_validate.py", "report", self.tmp(d, name + ".md", text), ROUND, "--stage", "A", "--attempt", "1",
                        "--a", os.path.join(FIX, "T9001A.json"), *DATA, "--json", j)
                self.assertIn(r.returncode, (0, 1), r.stderr)
                with open(j, encoding="utf-8") as f:
                    out = json.load(f)
                self.assertIn("signature", out)                              # D0032 N03

    def test_B05_fenced_plus_unfenced(self):
        r = V.validate_report(REPORT_A + '\n{"doubts":[],"unsure":[],"hints_dropped":[]}\n', "A", ENV, 1, A)
        self.assertEqual(rules(r), {"S12b"})
        r = V.validate_report(REPORT_A.replace("18 字全部完成。", "18 字全部完成，{說明}、[注意]。"), "A", ENV, 1, A)
        self.assertTrue(r["ok"], r["errors"])                           # 圍欄前的自由文字不掃描

    def test_B06_bad_b_reports(self):
        with tempfile.TemporaryDirectory() as d:
            bad = self.tmp(d, "B.json", "{")
            j = os.path.join(d, "pc.json")
            r = cli("de_pcheck.py", os.path.join(FIX, "T9001A.json"), bad, os.path.join(FIX, "T9001A_done.md"), ROUND,
                    "--a-attempt", "1", "--p", os.path.join(FIX, "T9001P.json"), *DATA, "--json", j)
            self.assertEqual(r.returncode, 1, r.stderr)
            with open(j, encoding="utf-8") as f:
                self.assertEqual(rules(json.load(f)), {"B1"})
            j = os.path.join(d, "c.json")
            r = cli("de_validate.py", "c", os.path.join(FIX, "T9001A.json"), bad, os.path.join(FIX, "T9001C.json"), ROUND,
                    "--report-a", os.path.join(FIX, "T9001A_done.md"), "--a-attempt", "1",
                    "--p-check", os.path.join(FIX, "T9001P_check.json"), "--out-f", os.path.join(d, "F.json"), *DATA, "--json", j)
            self.assertEqual(r.returncode, 1, r.stderr)
            with open(j, encoding="utf-8") as f:
                out = json.load(f)
            self.assertEqual((out["fail_class"], rules(out)), ("upstream", {"B1"}))
            self.assertFalse(os.path.exists(os.path.join(d, "F.json")))
            b2 = self.tmp(d, "B2.json", json.dumps(b_file([], batch="X")))
            r = cli("de_pcheck.py", os.path.join(FIX, "T9001A.json"), b2, os.path.join(FIX, "T9001A_done.md"), ROUND,
                    "--a-attempt", "1", "--p", os.path.join(FIX, "T9001P.json"), *DATA, "--json", j)
            self.assertEqual(r.returncode, 1)
            pcj = self.tmp(d, "pcbad.json", "[")
            r = cli("de_validate.py", "c", os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "T9001B.json"),
                    os.path.join(FIX, "T9001C.json"), ROUND, "--report-a", os.path.join(FIX, "T9001A_done.md"), "--a-attempt", "1",
                    "--p-check", pcj, "--out-f", os.path.join(d, "F.json"), *DATA, "--json", j)
            self.assertEqual(r.returncode, 1)
            with open(j, encoding="utf-8") as f:
                self.assertEqual(rules(json.load(f)), {"U3"})

    def test_N01_cli_json_equals_golden(self):
        with tempfile.TemporaryDirectory() as d:
            j = os.path.join(d, "pc.json")
            r = cli("de_pcheck.py", os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "T9001B.json"),
                    os.path.join(FIX, "T9001A_done.md"), ROUND, "--a-attempt", "1", "--p", os.path.join(FIX, "T9001P.json"),
                    *DATA, "--json", j)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(j, "rb") as f:
                self.assertEqual(f.read(), rbytes("T9001P_check.json"))
        _, _, pc = pcheck()
        self.assertEqual(pc["p_report"], ENV.check(load("T9001P.json"), "P"))   # R13：P 階段的結果原樣附上


class TestD0034(Case):
    def test_B03_rescue_cannot_undo_claimed_fix(self):
        a = copy.deepcopy(A)
        del a_by(a)["anfangen"]["senses"][0]["gov"]
        b = b_file([])
        _, _, pc = pcheck(a, b)
        w9 = [w for w in pc["warns"] if w["rule"] == "W9b" and w["word"] == "anfangen"]
        self.assertEqual(len(w9), 1)
        c = {"p_check_id": "", "decisions": [], "doubt_views": [{"id": d["id"], "view": "agree", "reason": "r"}
                                                                for d in pc["doubts"] if d["respond"]],
             "extra": [{"word": "anfangen", "path": "senses[0].gov", "value": "mit + Dat", "reason": "補 gov"},
                       {"word": "anfangen", "path": "senses[0].forms.pret", "value": "fing mit", "reason": "r"}],
             "warn_views": [{"id": w["id"], "view": "fix" if w is w9[0] else "accept", "reason": "r"}
                            for w in pc["warns"] if w["respond"]]}
        f, rep = run_c(c, a=a, b=b)
        self.assertEqual(rep["fail_class"], "f_only")
        f, rep = run_c(c, a=a, b=b, keep_a=["anfangen"])
        self.assertIsNone(f)
        self.assertEqual((rep["fail_class"], rules(rep)), ("rescue_refused", {"C14"}))
        f, rep = run_c(c, a=a, b=b, placeholder_f=["anfangen"])           # 退回 A 版就沒錯
        self.assertEqual(rep["fail_class"], "rescue_refused")

    def test_B05_outer_block_strict(self):
        head = REPORT_A.split("---\n", 1)[0] + "---\n"
        inner = '{"doubts":[],"unsure":[],"hints_dropped":[]}'
        for outer in ('{"wrapper":%s,"bad":NaN}' % inner, '{"wrapper":%s,,}' % inner,
                      '{"wrapper":%s,"wrapper":1}' % inner, '{"wrapper":%s' % inner, '{ "a": "}", "b": %s, x}' % inner,
                      '{wrapper:%s,"bad":NaN}' % inner, '{wrapper %s}' % inner, '[ %s ]' % inner, '[%s' % inner,
                      '(見 {附註 %s})' % inner):                           # D0036：外層不像 JSON 也不能改收內層
            with self.subTest(outer=outer[:30]):
                r = V.validate_report(head + "說明\n" + outer + "\n後記\n", "A", ENV, 1, A)
                self.assertEqual(rules(r), {"S12b"})
        r = V.validate_report(head + "說明 {說明} 與 { 空白 }、[1]、[注意]\n```json\n" + inner + "\n```\n", "A", ENV, 1, A)
        self.assertTrue(r["ok"], r["errors"])
        r = V.validate_report(head + '{"doubts":[],"unsure":[],"hints_dropped":[],"note":"含 } 與 { 與 ``` 的字串"}', "A", ENV, 1, A)
        self.assertEqual(rules(r), {"S12b"})                            # 整段 JSON 不能含 ```（避免和圍欄混淆）
        r = V.validate_report(head + '{"doubts":[],"unsure":[],"hints_dropped":[],"note":"含 } 與 { 的字串"}', "A", ENV, 1, A)
        self.assertTrue(r["ok"], r["errors"])

    def test_B05_D0038(self):
        head = REPORT_A.split("---\n", 1)[0] + "---\n"
        inner = '{"doubts":[],"unsure":[],"hints_dropped":[]}'
        for tail in ("[}" + inner + "]\n", "[\n```json\n" + inner + "\n```\n]\n"):
            # 註：圍欄「前面」的自由文字不掃描，所以 "{\n```json…```" 是合法寫法（圍欄在最後、後面沒有字）
            with self.subTest(tail=tail[:20]):
                r = V.validate_report(head + tail, "A", ENV, 1, A)
                self.assertEqual(rules(r), {"S12b"})


# ---------- 6-3 隨機變造 ----------

class TestFuzz(Case):
    VALUES = [None, True, False, 0, 1, 1.5, "", " ", "x", "\ud800", [], [None], {}, {"a": 1}, ["日常生活"], "am besten",
              ["n"], [{"pos": "n."}], "senses", "senses[0].zh", "given.plural", "w001", "d001", "apply", "skip", "Haus"]

    def mutate(self, obj, rnd):
        o = copy.deepcopy(obj)
        for _ in range(rnd.randint(1, 3)):
            nodes = [o]
            stack = [o]
            while stack:
                x = stack.pop()
                kids = list(x.values()) if isinstance(x, dict) else (x if isinstance(x, list) else [])
                for k in kids:
                    if isinstance(k, (dict, list)):
                        nodes.append(k)
                        stack.append(k)
            n = rnd.choice(nodes)
            if isinstance(n, dict) and n:
                k = rnd.choice(list(n))
                if rnd.random() < 0.2:
                    del n[k]
                else:
                    n[k] = copy.deepcopy(rnd.choice(self.VALUES))
            elif isinstance(n, list) and n:
                i = rnd.randrange(len(n))
                r = rnd.random()
                if r < 0.2:
                    del n[i]
                elif r < 0.4:
                    n.append(copy.deepcopy(n[i]))
                else:
                    n[i] = copy.deepcopy(rnd.choice(self.VALUES))
        return o

    def test_fuzz_b(self):
        rnd = random.Random(20261122)
        for t in range(500):
            b = self.mutate(B, rnd)
            with self.subTest(t=t):
                p, res = I.build_p(ENV, A, b)
                if p is not None:
                    self.assertEqual([e["word"] for e in p], ENV.words)
                    I.render_entries(p)
                    for r in res["rows"]:
                        self.assertIn(r["status"], ("applied", "noop", "uncertain", "given", "invalid", "conflict"))

    def test_fuzz_c(self):
        rnd = random.Random(20261123)
        _, _, pc = pcheck()
        base = dict(copy.deepcopy(C), p_check_id=pc["p_check_id"])
        for t in range(500):
            c = self.mutate(base, rnd)
            if isinstance(c, dict) and "p_check_id" in c and rnd.random() < 0.9:
                c["p_check_id"] = pc["p_check_id"]
            with self.subTest(t=t):
                f, rep = run_c(c, fix_id=False)
                self.assertIn(rep["fail_class"], (None, "stale", "structure", "f_only"))
                I.dump(rep)
                if f is not None:
                    self.assertTrue(rep["ok"])
                    self.assertEqual([e["word"] for e in f], ENV.words)
                    self.assertEqual(ENV.check(f, "F")["gate"], "PASS")


class TestRegistry(Case):
    def test_rules_registered_and_tested(self):
        """第 ② 段的規則（impl 有值）都要登記，而且這個測試檔都要有例子。"""
        with open(__file__, encoding="utf-8") as f:
            src = f.read()
        for rid, r in D.Rules(RULES).rules.items():
            if r.get("impl"):
                with self.subTest(rid=rid):
                    self.assertIn(f'"{rid}"', src, f"{rid} 沒有測試")
        self.assertEqual(D.Rules(RULES).version, 2)

    def test_all_rule_ids_emitted_are_registered(self):
        reg = set(D.Rules(RULES).rules)
        import re
        for name in ("de_issue.py", "de_validate.py", "de_apply.py"):
            with open(os.path.join(SCRIPTS, name), encoding="utf-8") as f:
                ids = set(re.findall(r'"((?:B|C|BW|CW|R|RW|S12|U)[0-9]*[a-z]?)"', f.read()))
            ids -= {"B", "C", "R", "S12", "U"}
            with self.subTest(name=name):
                self.assertTrue(ids <= reg, ids - reg)


if __name__ == "__main__":
    unittest.main()
