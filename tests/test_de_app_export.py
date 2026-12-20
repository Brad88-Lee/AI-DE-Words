#!/usr/bin/env python3
"""scripts/de_app_export.py 的測試：欄位轉換、各項檢查、寫出與 --verify。
前面各類用暫存資料夾裡的假成品與假例句；最後一類核對 repo 裡已提交的匯入檔是不是現在的成品產生的。
執行：python3 -I -m unittest discover -s tests"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import de_app_export as AX   # noqa: E402


def entry(word, rnd="W0001", **kw):
    e = {"round": rnd, "word": word, "senses": [{"pos": "adv.", "zh": ["測試"]}], "topics": ["日常生活"],
         "emoji": None, "image_query": None}
    e.update(kw)
    return e


def ex(de, m=1, form=("Haus",), zh="中文句子。", **kw):
    e = {"de": de, "zh": zh, "m": m, "form": list(form), "len": "短", "lemmas": [{"w": "gut", "f": ["gut"]}]}
    e.update(kw)
    return e


def examples_for(final):
    """照成品的義項配假例句：每個意思一句、每句不同。"""
    return [{"round": "E0001", "word": e["word"],
             "senses": [{"i": i, "examples": [ex(f"Haus {n} {i} {m}.", m) for m in range(1, len(s["zh"]) + 1)]}
                        for i, s in enumerate(e["senses"])]} for n, e in enumerate(final)]


class Base(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo, True)
        os.makedirs(os.path.join(self.repo, "final"))
        self.out = os.path.join(self.repo, "final")
        self.final = [entry("ab"),
                      entry("Abfahrt", senses=[{"pos": "n.", "zh": ["出發"], "gender": ["f"], "plural": "Abfahrten"}]),
                      entry("Eltern", "W0002", senses=[{"pos": "n.", "zh": ["父母"], "gender": [], "plural": None,
                                                         "plural_only": True}]),
                      entry("Müll", "W0002", senses=[{"pos": "n.", "zh": ["垃圾"], "gender": ["m"], "plural": None},
                                                       {"pos": "adv.", "zh": ["假的"]}])]
        self.levels = {"ab": "A1", "Abfahrt": "A1", "Eltern": "A2", "Müll": "B1"}
        self.put()

    def put(self, final=None, levels=None, report=True, raw_final=None, examples=None, ex_report=True):
        final = self.final if final is None else final
        levels = self.levels if levels is None else levels
        data = raw_final if raw_final is not None else (json.dumps(final, ensure_ascii=False, indent=1) + "\n").encode()
        with open(os.path.join(self.repo, "final", "de_final.json"), "wb") as f:
            f.write(data)
        with open(os.path.join(self.repo, "de_word_index.json"), "w", encoding="utf-8") as f:
            json.dump({"count": len(levels), "words": levels}, f, ensure_ascii=False)
        with open(os.path.join(self.repo, "final", "de_final_report.md"), "w", encoding="utf-8") as f:
            digest = hashlib.sha256(data).hexdigest() if report else "0" * 64
            f.write(f"# de_finalize 報告\n\n- 成品 de_final.json sha256 `{digest}`\n")
        self.examples = examples_for(final) if examples is None else examples
        data = (json.dumps(self.examples, ensure_ascii=False) + "\n").encode()
        with open(os.path.join(self.repo, "final", "de_examples.json"), "wb") as f:
            f.write(data)
        with open(os.path.join(self.repo, "final", "de_examples_report.md"), "w", encoding="utf-8") as f:
            digest = hashlib.sha256(data).hexdigest() if ex_report else "0" * 64
            f.write(f"# de_example_finalize 報告\n\n- 成品 de_examples.json sha256 `{digest}`\n")

    def run_main(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = AX.main(["--repo", self.repo, "--out", self.out, *extra])
        return code, out.getvalue(), err.getvalue()

    def read(self, name):
        with open(os.path.join(self.out, name), "rb") as f:
            return f.read()


class TestExport(Base):
    def test_fields_and_order(self):
        code, _, err = self.run_main("--expect-words", "4")
        self.assertEqual(code, 0, err)
        rows = json.loads(self.read("de_app_import.json"))
        self.assertEqual([r["word"] for r in rows], ["ab", "Abfahrt", "Eltern", "Müll"])       # 順序同成品
        self.assertEqual([r["level"] for r in rows], ["A1", "A1", "A2", "B1"])
        self.assertEqual([r["source_round"] for r in rows], ["W0001", "W0001", "W0002", "W0002"])
        for r, e in zip(rows, self.final):
            self.assertEqual(list(r), ["word", "level", "source_round", "senses", "topics", "emoji", "image_query"])
            self.assertEqual([{k: v for k, v in s.items() if k != "examples"} for s in r["senses"]], e["senses"])  # 照抄
            self.assertEqual((r["topics"], r["emoji"], r["image_query"]), (e["topics"], None, None))

    def test_one_entry_per_line(self):
        self.run_main()
        lines = self.read("de_app_import.json").decode("utf-8").split("\n")
        self.assertEqual((lines[0], lines[-2], lines[-1]), ("[", "]", ""))
        self.assertEqual(len(lines), 4 + 3)
        self.assertIn("Müll", lines[4])                                                          # 不轉成 \u 跳脫

    def test_report_numbers(self):
        self.run_main()
        rep = self.read("de_app_import_report.md").decode("utf-8")
        self.assertIn("詞條 4 個、義項 5 個；輪次 W0001～W0002（2 輪）", rep)
        self.assertIn(hashlib.sha256(self.read("de_app_import.json")).hexdigest(), rep)
        self.assertIn("級別：A1 2、A2 1、B1 1", rep)
        self.assertIn("各詞性的義項數：n. 3、adv. 2", rep)
        self.assertIn("名詞義項 3 個，其中 plural 是 null 的 2 個", rep)
        self.assertIn("例句 5 句；有例句的義項 5 個（1 句的 5 個）", rep)

    def test_inputs_untouched_and_no_temp_files(self):
        inputs = ("de_final.json", "de_final_report.md", "de_examples.json", "de_examples_report.md")
        before = [self.read(n) for n in inputs]
        self.run_main()
        self.assertEqual([self.read(n) for n in inputs], before)
        self.assertEqual(sorted(os.listdir(self.out)), sorted(AX.OUT_FILES + inputs))

    def test_examples_go_into_their_sense(self):
        self.final[3]["senses"][1]["zh"] = ["假的", "另一個"]
        self.put()
        code, _, err = self.run_main("--expect-sentences", "6")
        self.assertEqual(code, 0, err)
        for r, e in zip(json.loads(self.read("de_app_import.json")), self.examples):
            for s, src in zip(r["senses"], e["senses"]):
                self.assertEqual(list(s)[-1], "examples")
                self.assertEqual([list(x) for x in s["examples"]], [["de", "zh", "m", "form"]] * len(src["examples"]))
                self.assertEqual(s["examples"], [{k: x[k] for k in ("de", "zh", "m", "form")} for x in src["examples"]])


class TestChecks(Base):
    def fails(self, code, text, *extra):
        got, _, err = self.run_main(*extra)
        self.assertEqual(got, code, err)
        self.assertIn(text, err)
        self.assertFalse(os.path.exists(os.path.join(self.out, "de_app_import.json")))           # 失敗就不寫

    def test_word_only_in_final(self):
        self.put(levels={k: v for k, v in self.levels.items() if k != "Müll"})
        self.fails(1, "只在成品：Müll")

    def test_word_only_in_index(self):
        self.put(levels={**self.levels, "Zug": "A1"})
        self.fails(1, "只在索引檔：Zug")

    def test_case_differs(self):
        self.put(levels={("abfahrt" if k == "Abfahrt" else k): v for k, v in self.levels.items()})
        self.fails(1, "只在成品：Abfahrt")

    def test_expect_words(self):
        self.fails(1, "--expect-words 5", "--expect-words", "5")

    def test_final_report_mismatch(self):
        self.put(report=False)
        self.fails(1, "先重產成品")

    def test_duplicate_word(self):
        self.put(final=self.final + [entry("ab")])
        self.fails(2, "詞條重複：ab")

    def test_word_not_nfc(self):
        nfd = "Müll"
        self.put(final=self.final[:3] + [entry(nfd)], levels={**{k: v for k, v in self.levels.items() if k != "Müll"},
                                                                 nfd: "B1"})
        self.fails(2, "不是 NFC")

    def test_other_string_not_nfc(self):
        self.put(final=self.final[:3] + [entry("Müll", senses=[{"pos": "adv.", "zh": ["x"], "note": "ü"}])])
        self.fails(2, "不是 NFC")

    def test_word_whitespace(self):
        for bad in (" ab", "ab ", "an  sein", "an\tsein", "an sein"):
            with self.subTest(bad=bad):
                self.put(final=[entry(bad)], levels={bad: "A1"})
                self.fails(2, "空白")

    def test_extra_or_missing_key(self):
        for e in (entry("ab", extra=1), {k: v for k, v in entry("ab").items() if k != "emoji"}):
            with self.subTest(keys=list(e)):
                self.put(final=[e], levels={"ab": "A1"})
                self.fails(2, "第 1 筆的鍵")

    def test_bad_round(self):
        self.put(final=[entry("ab", "T0001")], levels={"ab": "A1"})
        self.fails(2, "round")

    def test_bad_level(self):
        self.put(levels={**self.levels, "ab": "B2"})
        self.fails(2, "不認得的級別")

    def test_index_count(self):
        with open(os.path.join(self.repo, "de_word_index.json"), "w", encoding="utf-8") as f:
            json.dump({"count": 3, "words": self.levels}, f, ensure_ascii=False)
        self.fails(2, "count")

    def test_final_not_json(self):
        self.put(raw_final=b"[{")
        self.fails(2, "不是合法的 JSON")

    def test_final_duplicate_key(self):
        self.put(raw_final=b'[{"round":"W0001","round":"W0001"}]')
        self.fails(2, "重複的鍵")


class TestExampleChecks(TestChecks):
    """例句成品的各項檢查（上面繼承來的那幾項在有例句時也再跑一次）。"""

    def bad(self, code, text, change, *extra):
        rows = examples_for(self.final)
        change(rows)
        self.put(examples=rows)
        self.fails(code, text, *extra)

    def one(self, code, text, **kw):
        """把第一句改成指定的內容（值是 None 的鍵拿掉）。"""
        def change(rows):
            x = rows[0]["senses"][0]["examples"][0]
            x.update(kw)
            for k in [k for k, v in kw.items() if v is None]:
                del x[k]
        self.bad(code, text, change)

    def test_missing_examples_file(self):
        os.unlink(os.path.join(self.repo, "final", "de_examples.json"))
        self.fails(2, "例句成品讀不到")                                                             # 不會默默產生沒有例句的檔

    def test_examples_report_mismatch(self):
        self.put(ex_report=False)
        self.fails(1, "先重產例句成品")

    def test_expect_sentences(self):
        self.fails(1, "--expect-sentences 4", "--expect-sentences", "4")

    def test_words(self):
        self.bad(1, "詞條或順序", lambda r: r.pop())
        self.bad(1, "詞條或順序", lambda r: r.reverse())

    def test_senses(self):
        self.bad(1, "ab 的義項", lambda r: r[0]["senses"].append({"i": 1, "examples": [ex("Haus x.")]}))
        self.bad(1, "ab 的義項", lambda r: r[0]["senses"][0].update(i=1))
        self.bad(2, "結構不對", lambda r: r[0]["senses"][0].update(extra=1))
        self.bad(2, "E 加四位數", lambda r: r[0].update(round="W0001"))

    def test_example_count(self):
        self.bad(2, "1～8 句", lambda r: r[0]["senses"][0].update(examples=[]))
        self.bad(2, "1～8 句", lambda r: r[0]["senses"][0].update(examples=[ex(f"Haus {n}.") for n in range(9)]))

    def test_meaning_without_example(self):
        self.final[0]["senses"][0]["zh"] = ["一", "二"]
        self.bad(1, "第 2 個意思沒有例句", lambda r: r[0]["senses"][0]["examples"].pop())

    def test_duplicate_in_word(self):
        def change(rows):
            rows[3]["senses"][1]["examples"][0]["de"] = rows[3]["senses"][0]["examples"][0]["de"]
        self.bad(1, "重複", change)

    def test_fields(self):
        self.one(2, "鍵不是", zh=None)
        self.one(2, "鍵不是", x=1)
        for v in ("", " Haus.", "Haus  da.", "Haus\u00a0da.", "Haus Mu\u0308ll."):
            with self.subTest(v=v):
                self.one(2, "的 de 是空的", de=v)
        self.one(2, "的 zh 是空的", zh="")
        for v in (0, 2, "1", True):
            with self.subTest(m=v):
                self.one(1, "的 m 是", m=v)
        for v in ([], "Haus", [""], [1]):
            with self.subTest(form=v):
                self.one(2, "的 form 不是", form=v)
        self.one(1, "在句子裡找不到", form=["haus"])


class TestLocateForm(unittest.TestCase):
    def check(self, de, form, want):
        got = AX.locate_form(de, form)
        self.assertEqual(got and [(a, de[a:b]) for a, b in got], want)

    def test_locate(self):
        self.check("Ab heute gilt der neue Fahrplan.", ["Ab"], [(0, "Ab")])
        self.check("Wir haben ab Montag Urlaub.", ["ab"], [(10, "ab")])                            # 不是 haben 裡的
        self.check("Ruf mich bitte heute Abend an!", ["Ruf", "an"], [(0, "Ruf"), (27, "an")])
        self.check("Blau ist meine Lieblingsfarbe.", ["Lieblings"], [(15, "Lieblings")])           # 詞綴退回子字串
        self.check("Er mißt es, aber er ißt.", ["ißt"], [(20, "ißt")])                             # 變音與 ß 算字母
        self.check("Ich gehe an.", ["an", "gehe"], None)                                           # 順序不對
        self.check("Ich gehe.", ["kommt"], None)


class TestVerify(Base):
    def test_verify_ok_then_stale(self):
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(self.run_main("--verify")[0], 0)
        self.final[0]["senses"][0]["zh"] = ["改過"]
        self.put()
        old = self.read("de_app_import.json"), self.read("de_app_import_report.md")
        code, _, err = self.run_main("--verify")
        self.assertEqual(code, 1)
        self.assertIn("要重產", err)
        self.assertEqual((self.read("de_app_import.json"), self.read("de_app_import_report.md")), old)   # 不寫檔

    def test_verify_level_changed(self):
        self.run_main()
        self.put(levels={**self.levels, "ab": "A2"})
        self.assertEqual(self.run_main("--verify")[0], 1)

    def test_verify_missing_output(self):
        code, _, err = self.run_main("--verify")
        self.assertEqual(code, 1)
        self.assertIn("讀不到", err)

    def test_rerun_is_identical(self):
        self.run_main()
        old = self.read("de_app_import.json"), self.read("de_app_import_report.md")
        self.run_main()
        self.assertEqual((self.read("de_app_import.json"), self.read("de_app_import_report.md")), old)


class TestCommittedExport(unittest.TestCase):
    """repo 裡的 final/de_app_import.json 要是現在的成品與索引檔產生的。這一項失敗＝輸入或程式改了，要重產：
    python3 -I scripts/de_app_export.py --repo . --out final --expect-words 5566 --expect-sentences 25060
    只改了 de_app_export.py 時，要先重產例句成品（它的報告記了這支程式的 sha256）。"""

    def test_export_is_current(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = AX.main(["--repo", ROOT, "--out", os.path.join(ROOT, "final"), "--expect-words", "5566",
                            "--expect-sentences", "25060", "--verify"])
        self.assertEqual(code, 0, err.getvalue())


if __name__ == "__main__":
    unittest.main()
