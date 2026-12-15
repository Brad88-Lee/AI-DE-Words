#!/usr/bin/env python3
"""scripts/de_app_export.py 的測試：欄位轉換、各項檢查、寫出與 --verify。
前面各類用暫存資料夾裡的假成品；最後一類核對 repo 裡已提交的匯入檔是不是現在的成品產生的。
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

    def put(self, final=None, levels=None, report=True, raw_final=None):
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
            self.assertEqual(r["senses"], e["senses"])                                           # 其他欄位照抄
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

    def test_inputs_untouched_and_no_temp_files(self):
        before = self.read("de_final.json"), self.read("de_final_report.md")
        self.run_main()
        self.assertEqual((self.read("de_final.json"), self.read("de_final_report.md")), before)
        self.assertEqual(sorted(os.listdir(self.out)),
                         sorted(AX.OUT_FILES + ("de_final.json", "de_final_report.md")))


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
    python3 -I scripts/de_app_export.py --repo . --out final --expect-words 5566"""

    def test_export_is_current(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = AX.main(["--repo", ROOT, "--out", os.path.join(ROOT, "final"), "--expect-words", "5566", "--verify"])
        self.assertEqual(code, 0, err.getvalue())


if __name__ == "__main__":
    unittest.main()
