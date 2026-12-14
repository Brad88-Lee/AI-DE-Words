#!/usr/bin/env python3
"""scripts/de_finalize.py 的測試：覆蓋檔的格式、逐筆核對現值、鎖定值更正、套用之後的檢查。
用暫存資料夾裡的假輪次，不讀真的定稿。執行：python3 -I -m unittest discover -s tests"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import de_finalize as FZ   # noqa: E402

try:
    import emoji   # noqa: F401,E402
    HAVE_EMOJI = True
except ImportError:
    HAVE_EMOJI = False

D = "2026-12-14"


def noun(word, plural, gender="m"):
    return {"word": word, "senses": [{"pos": "n.", "zh": ["測試"], "gender": [gender], "plural": plural}],
            "topics": ["抽象概念與其他"], "emoji": None, "image_query": None}


class Base(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo, True)
        os.mkdir(os.path.join(self.repo, "word"))
        for f in ("de_paradigm.json", "de_word_index.json"):
            shutil.copy(os.path.join(ROOT, f), self.repo)
        open(os.path.join(self.repo, "de_used_emoji.txt"), "w").close()
        self.put("W0001", [("Stadtrand", {"gender": ["m"], "sg_only": True}, noun("Stadtrand", None)),
                           ("Tisch", {"gender": ["m"], "plural": "Tische"}, noun("Tisch", "Tische"))])
        self.put("W0002", [("Stuhl", {}, noun("Stuhl", "Stühle"))])
        self.out = os.path.join(self.repo, "out")

    def put(self, rid, rows):
        rnd = {"round": rid, "seq_from": 1, "seq_to": len(rows), "count": len(rows),
               "words": [{"seq": n, "word": w, "level": "A1", "given": g} for n, (w, g, _) in enumerate(rows, 1)]}
        for name, obj in ((rid + ".json", rnd), (rid + "F.json", [e for _, _, e in rows])):
            with open(os.path.join(self.repo, "word", name), "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False)

    def run_fz(self, items=(), given=(), extra=(), raw=None):
        p = os.path.join(self.repo, "ov.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(raw if raw is not None else {"schema_version": 1, "items": list(items), "given": list(given)},
                      f, ensure_ascii=False)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = FZ.main(["--repo", self.repo, "--overrides", p, "--out", self.out, *extra])
        return code, err.getvalue()

    def final(self):
        with open(os.path.join(self.out, "de_final.json"), encoding="utf-8") as f:
            return json.load(f)

    @staticmethod
    def set_item(word="Stadtrand", old=None, new="Stadtränder", path="plural", rid="W0001", sense=1):
        return {"round": rid, "word": word, "sense": sense, "op": "set", "path": path, "old": old, "new": new,
                "basis": "測試", "date": D}

    @staticmethod
    def given_item(new, old=None, word="Stadtrand", rid="W0001"):
        return {"round": rid, "word": word, "old": old or {"gender": ["m"], "sg_only": True}, "new": new,
                "basis": "測試", "date": D}


class TestApply(Base):
    def test_set_and_merge_order(self):
        code, _ = self.run_fz([self.set_item()], extra=["--no-check"])
        self.assertEqual(code, 0)
        got = self.final()
        self.assertEqual([(e["round"], e["word"]) for e in got],
                         [("W0001", "Stadtrand"), ("W0001", "Tisch"), ("W0002", "Stuhl")])
        self.assertEqual(got[0]["senses"][0]["plural"], "Stadtränder")
        with open(os.path.join(self.repo, "word", "W0001F.json"), encoding="utf-8") as f:
            self.assertIsNone(json.load(f)[0]["senses"][0]["plural"])          # 定稿不動

    def test_old_mismatch_writes_nothing(self):
        code, err = self.run_fz([self.set_item(old="Stadtrande")], extra=["--no-check"])
        self.assertEqual(code, 1)
        self.assertIn("現值", err)
        self.assertFalse(os.path.exists(self.out))

    def test_old_type_matters(self):
        self.put("W0002", [("Stuhl", {}, {**noun("Stuhl", "Stühle"), "senses": [{"pos": "n.", "zh": ["x"], "gender": ["m"],
                                                                                 "plural": "Stühle", "plural_only": True}]})])
        code, _ = self.run_fz([self.set_item("Stuhl", 1, False, "plural_only", "W0002")], extra=["--no-check"])
        self.assertEqual(code, 1)                                              # True 和 1 不算相同

    def test_wrong_round_or_sense(self):
        self.assertEqual(self.run_fz([self.set_item(rid="W0002")], extra=["--no-check"])[0], 1)
        self.assertEqual(self.run_fz([self.set_item(sense=2)], extra=["--no-check"])[0], 1)

    def test_same_value_rejected(self):
        self.assertEqual(self.run_fz([self.set_item("Tisch", "Tische", "Tische")], extra=["--no-check"])[0], 1)

    def test_remove(self):
        it = {"round": "W0001", "word": "Tisch", "sense": 1, "op": "remove", "path": "plural", "old": "Tische",
              "basis": "測試", "date": D}
        self.assertEqual(self.run_fz([it], extra=["--no-check"])[0], 0)
        self.assertNotIn("plural", self.final()[1]["senses"][0])
        it["path"] = "nope"
        self.assertEqual(self.run_fz([it], extra=["--no-check"])[0], 1)

    def test_add_sense_and_later_item_sees_new_order(self):
        add = {"round": "W0001", "word": "Tisch", "op": "add_sense", "at": 1, "count": 1,
               "sense": {"pos": "n.", "zh": ["新"], "gender": ["m"], "plural": None}, "basis": "測試", "date": D}
        code, _ = self.run_fz([add, self.set_item("Tisch", "Tische", "Tischen", sense=2)], extra=["--no-check"])
        self.assertEqual(code, 0)
        self.assertEqual([s["plural"] for s in self.final()[1]["senses"]], [None, "Tischen"])
        add["count"] = 2
        self.assertEqual(self.run_fz([add], extra=["--no-check"])[0], 1)

    def test_forms_path(self):
        verb = {"word": "gehen", "senses": [{"pos": "v.", "zh": ["去"], "forms": {"pres3": "geht", "pret": "ging",
                                                                                 "perf": "ist gegangen gegangen"}}],
                "topics": ["抽象概念與其他"], "emoji": None, "image_query": None}
        self.put("W0002", [("gehen", {}, verb)])
        it = self.set_item("gehen", "ist gegangen gegangen", "ist gegangen", "forms.perf", "W0002")
        self.assertEqual(self.run_fz([it], extra=["--no-check"])[0], 0)
        self.assertEqual(self.final()[2]["senses"][0]["forms"]["perf"], "ist gegangen")


class TestFormat(Base):
    def test_bad_files(self):
        for raw in ({"schema_version": 2, "items": []}, {"schema_version": 1, "items": {}, "given": []},
                    {"schema_version": 1, "extra": 1},
                    {"schema_version": 1, "items": [{**self.set_item(), "op": "replace"}]},
                    {"schema_version": 1, "items": [{k: v for k, v in self.set_item().items() if k != "basis"}]},
                    {"schema_version": 1, "items": [{**self.set_item(), "date": "12/14"}]},
                    {"schema_version": 1, "items": [{**self.set_item(), "path": "senses[0].plural"}]},
                    {"schema_version": 1, "given": [self.given_item({"gender": ["m"]})] * 2}):
            with self.subTest(raw=raw):
                self.assertEqual(self.run_fz(raw=raw, extra=["--no-check"])[0], 2)

    def test_duplicate_word_across_rounds(self):
        self.put("W0002", [("Tisch", {}, noun("Tisch", "Tische"))])
        code, err = self.run_fz(extra=["--no-check"])
        self.assertEqual(code, 2)
        self.assertIn("兩輪", err)

    def test_final_not_matching_round(self):
        with open(os.path.join(self.repo, "word", "W0002F.json"), "w", encoding="utf-8") as f:
            json.dump([noun("Sessel", "Sessel")], f)
        self.assertEqual(self.run_fz(extra=["--no-check"])[0], 2)

    def test_given_old_mismatch(self):
        g = self.given_item({"gender": ["m"]}, old={"gender": ["m"]})
        self.assertEqual(self.run_fz(given=[g], extra=["--no-check"])[0], 1)


@unittest.skipUnless(HAVE_EMOJI, "沒裝 emoji 套件")
class TestCheck(Base):
    def test_lock_violation_blocks(self):
        code, err = self.run_fz([self.set_item()])
        self.assertEqual(code, 1)
        self.assertIn("ERROR", err)
        self.assertFalse(os.path.exists(self.out))

    def test_given_correction_passes_and_round_file_untouched(self):
        g = self.given_item({"gender": ["m"], "plural": "Stadtränder"})
        code, err = self.run_fz([self.set_item()], [g])
        self.assertEqual(code, 0, err)
        with open(os.path.join(self.repo, "word", "W0001.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["words"][0]["given"], {"gender": ["m"], "sg_only": True})
        with open(os.path.join(self.out, "de_final_report.md"), encoding="utf-8") as f:
            self.assertIn("沒有新增的 ERROR", f.read())

    def test_existing_errors_do_not_block(self):
        self.put("W0002", [("Stuhl", {"gender": ["f"]}, noun("Stuhl", "Stühle"))])     # 原本就有鎖定違規
        g = self.given_item({"gender": ["m"], "plural": "Stadtränder"})
        self.assertEqual(self.run_fz([self.set_item()], [g])[0], 0)


if __name__ == "__main__":
    unittest.main()
