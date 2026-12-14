#!/usr/bin/env python3
"""scripts/de_finalize.py 的測試：輪次與定稿的清冊、覆蓋檔的格式與逐筆核對、鎖定值更正、
改之前與改之後的檢查怎麼比、檢查結果的身分、成品的核對與寫出。
前面各類用暫存資料夾裡的假輪次；最後一類核對 repo 裡已提交的 final/ 是不是現在的輸入產生的。
執行：python3 -I -m unittest discover -s tests"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import de_finalize as FZ   # noqa: E402

try:
    import emoji   # noqa: F401,E402
    HAVE_EMOJI = True
except ImportError:
    HAVE_EMOJI = False

D = "2026-12-14"
ZH = ["測試"]


def noun(word, plural, gender="m", zh=None, **more):
    return {"word": word, "senses": [{"pos": "n.", "zh": zh or ZH, "gender": [gender], "plural": plural, **more}],
            "topics": ["抽象概念與其他"], "emoji": None, "image_query": None}


@unittest.skipUnless(HAVE_EMOJI, "沒裝 emoji 套件（檢查程式要用）")
class Base(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo, True)
        os.mkdir(os.path.join(self.repo, "word"))
        shutil.copy(os.path.join(ROOT, "de_paradigm.json"), self.repo)
        open(os.path.join(self.repo, "de_used_emoji.txt"), "w").close()
        self.rows = {}
        self.put("W0001", [("Stadtrand", {"gender": ["m"], "sg_only": True}, noun("Stadtrand", None)),
                           ("Tisch", {"gender": ["m"], "plural": "Tische"}, noun("Tisch", "Tische"))])
        self.put("W0002", [("Stuhl", {}, noun("Stuhl", "Stühle"))])
        self.out = os.path.join(self.repo, "out")

    def put(self, rid, rows, index=True):
        self.rows[rid] = rows
        start = sum(len(v) for k, v in self.rows.items() if k < rid) + 1
        rnd = {"round": rid, "seq_from": start, "seq_to": start + len(rows) - 1, "count": len(rows),
               "words": [{"seq": n, "word": w, "level": "A1", "given": g} for n, (w, g, _) in enumerate(rows, start)]}
        self.write(rid + ".json", rnd)
        self.write(rid + "F.json", [e for _, _, e in rows])
        if index:
            words = {w: "A1" for v in self.rows.values() for w, _, _ in v}
            with open(os.path.join(self.repo, "de_word_index.json"), "w", encoding="utf-8") as f:
                json.dump({"count": len(words), "words": words}, f, ensure_ascii=False)

    def write(self, name, obj):
        with open(os.path.join(self.repo, "word", name), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)

    def read(self, name):
        with open(os.path.join(self.repo, "word", name), encoding="utf-8") as f:
            return json.load(f)

    def run_fz(self, items=(), given=(), extra=(), raw=None, text=None):
        p = os.path.join(self.repo, "ov.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(text if text is not None else json.dumps(
                raw if raw is not None else {"schema_version": 1, "items": list(items), "given": list(given)},
                ensure_ascii=False))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = FZ.main(["--repo", self.repo, "--overrides", p, "--out", self.out, *extra])
        return code, err.getvalue()

    def final(self):
        with open(os.path.join(self.out, "de_final.json"), encoding="utf-8") as f:
            return json.load(f)

    def report(self):
        with open(os.path.join(self.out, "de_final_report.md"), encoding="utf-8") as f:
            return f.read()

    @staticmethod
    def set_item(word="Tisch", old="Tische", new="Tischen", path="plural", rid="W0001", sense=1, zh=None):
        return {"round": rid, "word": word, "sense": sense, "sense_zh": zh or ZH, "op": "set", "path": path,
                "old": old, "new": new, "basis": "測試", "date": D}

    @staticmethod
    def given_item(new, old, word="Tisch", rid="W0001"):
        return {"round": rid, "word": word, "old": old, "new": new, "basis": "測試", "date": D}

    def tisch(self, new="Tischen"):
        """一組合法的修改：Tisch 的複數與鎖定值一起改。"""
        return [self.set_item(new=new)], [self.given_item({"gender": ["m"], "plural": new},
                                                          {"gender": ["m"], "plural": "Tische"})]


class TestInventory(Base):
    """輪次檔、定稿、索引檔、成品要對得起來；沒有覆蓋項目時也照驗。"""

    def test_clean_run_no_overrides(self):
        code, err = self.run_fz(extra=["--expect-rounds", "2", "--expect-words", "3"])
        self.assertEqual(code, 0, err)
        self.assertEqual([(e["round"], e["word"]) for e in self.final()],
                         [("W0001", "Stadtrand"), ("W0001", "Tisch"), ("W0002", "Stuhl")])
        self.assertIn("原有的 ERROR 合計 0 個", self.report())

    def test_missing_middle_round(self):
        for sfx in ("", "F"):
            os.rename(os.path.join(self.repo, "word", f"W0002{sfx}.json"), os.path.join(self.repo, "word", f"W0003{sfx}.json"))
        code, err = self.run_fz()
        self.assertEqual(code, 2)
        self.assertIn("連續", err)

    def test_missing_last_round(self):
        for sfx in ("", "F"):
            os.unlink(os.path.join(self.repo, "word", f"W0002{sfx}.json"))
        code, err = self.run_fz()
        self.assertEqual(code, 2)
        self.assertIn("de_word_index.json", err)

    def test_expect_counts(self):
        self.assertEqual(self.run_fz(extra=["--expect-rounds", "3"])[0], 2)
        self.assertEqual(self.run_fz(extra=["--expect-words", "4"])[0], 2)

    def test_orphan_final_and_missing_final(self):
        self.write("W0003F.json", [noun("Sessel", "Sessel")])
        code, err = self.run_fz()
        self.assertEqual(code, 2)
        self.assertIn("一對一", err)
        os.unlink(os.path.join(self.repo, "word", "W0003F.json"))
        os.unlink(os.path.join(self.repo, "word", "W0002F.json"))
        self.assertEqual(self.run_fz()[0], 2)
        self.assertFalse(os.path.exists(self.out))

    def test_final_entry_with_round_key(self):
        self.write("W0002F.json", [{"round": "W0009", **noun("Stuhl", "Stühle")}])
        code, err = self.run_fz()
        self.assertEqual(code, 2)
        self.assertIn("round", err)

    def test_seq_and_count(self):
        rnd = self.read("W0002.json")
        self.write("W0002.json", {**rnd, "words": [{**rnd["words"][0], "seq": 5}]})
        self.assertEqual(self.run_fz()[0], 2)
        self.write("W0002.json", {**rnd, "count": 2})
        self.assertEqual(self.run_fz()[0], 2)
        self.write("W0002.json", {**rnd, "words": [{**rnd["words"][0], "seq": True}]})
        self.assertEqual(self.run_fz()[0], 2)

    def test_duplicate_word_and_wrong_final_words(self):
        self.put("W0002", [("Tisch", {}, noun("Tisch", "Tische"))], index=False)
        self.assertEqual(self.run_fz()[0], 2)
        self.put("W0002", [("Stuhl", {}, noun("Stuhl", "Stühle"))])
        self.write("W0002F.json", [noun("Sessel", "Sessel")])
        self.assertEqual(self.run_fz()[0], 2)

    def test_index_mismatch(self):
        with open(os.path.join(self.repo, "de_word_index.json"), "w", encoding="utf-8") as f:
            json.dump({"count": 2, "words": {"Stadtrand": "A1", "Tisch": "A1"}}, f)
        self.assertEqual(self.run_fz()[0], 2)


class TestApply(Base):
    def test_set_keeps_sources_untouched(self):
        items, given = self.tisch()
        code, err = self.run_fz(items, given)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.final()[1]["senses"][0]["plural"], "Tischen")
        self.assertEqual(self.read("W0001F.json")[1]["senses"][0]["plural"], "Tische")
        self.assertEqual(self.read("W0001.json")["words"][1]["given"], {"gender": ["m"], "plural": "Tische"})
        self.assertIn("沒有不能接受的 ERROR", self.report())

    def test_old_mismatch_writes_nothing(self):
        code, err = self.run_fz([self.set_item(old="Tisch")])
        self.assertEqual(code, 1)
        self.assertIn("現值", err)
        self.assertFalse(os.path.exists(self.out))

    def test_types_are_strict(self):
        self.put("W0002", [("Stuhl", {"plural_only": True}, noun("Stuhl", None, plural_only=True))])
        it = {"round": "W0002", "word": "Stuhl", "sense": 1, "sense_zh": ZH, "op": "remove", "path": "plural_only",
              "old": 1, "basis": "測試", "date": D}
        self.assertEqual(self.run_fz([it])[0], 1)                                   # true 和 1 不算相同
        g = self.given_item({}, {"plural_only": 1}, "Stuhl", "W0002")
        self.assertEqual(self.run_fz(given=[g])[0], 1)                              # given 裡層也一樣
        self.assertEqual(self.run_fz(raw={"schema_version": True, "items": []})[0], 2)
        self.assertEqual(self.run_fz(raw={"schema_version": 1.0, "items": []})[0], 2)

    def test_locators(self):
        self.assertEqual(self.run_fz([self.set_item(rid="W0002")])[0], 1)           # 輪次不對
        self.assertEqual(self.run_fz([self.set_item(sense=2)])[0], 1)               # 沒有這個義項
        self.assertEqual(self.run_fz([self.set_item(zh=["別的"])])[0], 1)            # 義項的 zh 不對

    def test_two_senses_same_old_value_need_right_zh(self):
        e = noun("Stuhl", None)
        e["senses"].append({"pos": "n.", "zh": ["另一個"], "gender": ["m"], "plural": None})
        self.put("W0002", [("Stuhl", {}, e)])
        wrong = self.set_item("Stuhl", None, "Stühle", rid="W0002", sense=2)        # 序號寫錯，zh 還是第一個義項的
        self.assertEqual(self.run_fz([wrong])[0], 1)
        right = self.set_item("Stuhl", None, "Stühle", rid="W0002", sense=2, zh=["另一個"])
        self.assertEqual(self.run_fz([right])[0], 0)

    def test_same_value_and_paths(self):
        self.assertEqual(self.run_fz([self.set_item(new="Tische")])[0], 1)          # 新值和現值相同
        self.assertEqual(self.run_fz([self.set_item(path="forms.perf", old=None)])[0], 1)   # 名詞沒有 forms
        self.assertEqual(self.run_fz([self.set_item(path="nope", old=None)])[0], 1)         # 不認得的欄位
        self.assertEqual(self.run_fz([self.set_item(path="note", old=None, new="x")])[0], 1)  # 鍵不存在，不能用 set 新增

    def test_remove(self):
        self.put("W0002", [("Stuhl", {}, noun("Stuhl", "Stühle", note="附註"))])
        it = {"round": "W0002", "word": "Stuhl", "sense": 1, "sense_zh": ZH, "op": "remove", "path": "note",
              "old": "附註", "basis": "測試", "date": D}
        code, err = self.run_fz([it])
        self.assertEqual(code, 0, err)
        self.assertNotIn("note", self.final()[2]["senses"][0])

    def test_add_sense_then_later_item_uses_new_order(self):
        add = {"round": "W0002", "word": "Stuhl", "op": "add_sense", "at": 1, "count": 1,
               "sense": {"pos": "n.", "zh": ["新的意思"], "gender": ["m"], "plural": None}, "basis": "測試", "date": D}
        code, err = self.run_fz([add, self.set_item("Stuhl", "Stühle", "Stuhle", rid="W0002", sense=2)])
        self.assertEqual(code, 0, err)
        self.assertEqual([s["plural"] for s in self.final()[2]["senses"]], [None, "Stuhle"])
        self.assertEqual(self.run_fz([{**add, "count": 2}])[0], 1)
        self.assertEqual(self.run_fz([{**add, "at": 3}])[0], 1)

    def test_forms_path(self):
        verb = {"word": "kaufen", "senses": [{"pos": "v.", "zh": ["買"], "forms": {"pres3": "kauft", "pret": "kaufte",
                                                                                 "perf": "hat gekauft gekauft"}}],
                "topics": ["抽象概念與其他"], "emoji": None, "image_query": None}
        self.put("W0002", [("kaufen", {}, verb)])
        it = self.set_item("kaufen", "hat gekauft gekauft", "hat gekauft", "forms.perf", "W0002", zh=["買"])
        code, err = self.run_fz([it])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.final()[2]["senses"][0]["forms"]["perf"], "hat gekauft")

    def test_given_old_mismatch(self):
        self.assertEqual(self.run_fz(given=[self.given_item({"gender": ["m"]}, {"gender": ["f"]})])[0], 1)


class TestFormat(Base):
    def test_bad_files(self):
        ok = self.set_item()
        for raw in ({"schema_version": 2, "items": []}, {"schema_version": 1, "items": {}, "given": []},
                    {"schema_version": 1, "extra": 1}, {"schema_version": 1, "items": [{**ok, "op": "replace"}]},
                    {"schema_version": 1, "items": [{k: v for k, v in ok.items() if k != "basis"}]},
                    {"schema_version": 1, "items": [{k: v for k, v in ok.items() if k != "sense_zh"}]},
                    {"schema_version": 1, "items": [{**ok, "date": "12/14"}]},
                    {"schema_version": 1, "items": [{**ok, "sense": True}]},
                    {"schema_version": 1, "given": [self.given_item({"gender": ["m"]}, {})] * 2}):
            with self.subTest(raw=raw):
                self.assertEqual(self.run_fz(raw=raw)[0], 2)

    def test_non_standard_json(self):
        self.assertEqual(self.run_fz(text='{"schema_version": 1, "items": [], "x": NaN}')[0], 2)
        self.assertEqual(self.run_fz(text='{"schema_version": 1, "schema_version": 1}')[0], 2)


class TestCheck(Base):
    """改之前、改之後的檢查怎麼比。"""

    def test_lock_violation_blocks(self):
        code, err = self.run_fz([self.set_item()])                                  # 沒給鎖定值的更正
        self.assertEqual(code, 1)
        self.assertIn("ERROR", err)
        self.assertFalse(os.path.exists(self.out))

    def test_existing_error_in_same_round_does_not_block(self):
        self.put("W0001", [("Stadtrand", {"gender": ["f"]}, noun("Stadtrand", None)),       # 原本就有鎖定違規
                           ("Tisch", {"gender": ["m"], "plural": "Tische"}, noun("Tisch", "Tische"))])
        code, err = self.run_fz(*self.tisch())
        self.assertEqual(code, 0, err)
        self.assertIn("原有的 ERROR 合計 1 個", self.report())

    def test_new_sense_cannot_hide_behind_old_error(self):
        """原本第 1 個義項有錯；先在它前面插一個有同樣錯誤的新義項，再把原本那個修好：路徑與訊息一模一樣，也要擋。"""
        self.put("W0002", [("Stuhl", {}, noun("Stuhl", "Stühle", zh=[" 壞"]))])
        self.assertEqual(self.run_fz()[0], 0)                                       # 原有的錯不擋
        self.assertIn("原有的 ERROR 合計 1 個", self.report())
        shutil.rmtree(self.out)
        add = {"round": "W0002", "word": "Stuhl", "op": "add_sense", "at": 1, "count": 1,
               "sense": {"pos": "n.", "zh": [" 壞"], "gender": ["m"], "plural": None}, "basis": "測試", "date": D}
        fix = {"round": "W0002", "word": "Stuhl", "sense": 2, "sense_zh": [" 壞"], "op": "set", "path": "zh",
               "old": [" 壞"], "new": ["好"], "basis": "測試", "date": D}
        code, err = self.run_fz([add, fix])
        self.assertEqual(code, 1)
        self.assertIn("senses[n1]", err)
        self.assertFalse(os.path.exists(self.out))

    def test_error_on_touched_field_blocks_even_if_it_was_there(self):
        self.put("W0002", [("Stuhl", {}, noun("Stuhl", "Stühle", zh=[" 壞"]))])
        still_bad = {"round": "W0002", "word": "Stuhl", "sense": 1, "sense_zh": [" 壞"], "op": "set", "path": "zh",
                     "old": [" 壞"], "new": [" 壞", "好"], "basis": "測試", "date": D}
        self.assertEqual(self.run_fz([still_bad])[0], 1)

    def test_compare_counts_and_sources(self):
        e = ("S2c", "X", "senses[0].zh[0]", "字串頭尾有空白")
        bad, warns, base = FZ.compare(([e], []), ([e, e], []), {}, set())
        self.assertEqual((len(bad), base), (1, 1))                                  # 同一筆診斷變成兩筆
        bad, _, _ = FZ.compare(([e], []), ([e], []), {}, set())
        self.assertEqual(bad, [])
        bad, _, _ = FZ.compare(([e], []), ([e], []), {"X": ["n1", "o0"]}, set())    # 位置一樣，但現在第 0 個是新義項
        self.assertEqual(len(bad), 1)
        moved = ("S2c", "X", "senses[1].zh[0]", "字串頭尾有空白")
        bad, _, _ = FZ.compare(([e], []), ([moved], []), {"X": ["n1", "o0"]}, set())   # 原本的義項只是往後移
        self.assertEqual(bad, [])
        bad, _, _ = FZ.compare(([e], []), ([e], []), {}, {("X", "o0", "zh")})       # 被改的欄位上的錯
        self.assertEqual(len(bad), 1)
        w = ("W1", "X", "senses[0]", "x")
        self.assertEqual(FZ.compare(([], []), ([], [w]), {}, set())[1], [("W1", "X", "senses[o0]", "x")])

    def test_cross_round_dependency_is_checked(self):
        """改 Haus 的性別，別輪的複合字 Gartenhaus（末成分 Haus）要被檢查到，新的 WARN 寫進報告。"""
        comp = noun("Gartenhaus", "Gartenhäuser", "n", parts=["Garten", "Haus"], parts_form=["Garten", "haus"])
        self.put("W0001", [("Haus", {"gender": ["n"], "plural": "Häuser"}, noun("Haus", "Häuser", "n")),
                           ("Garten", {}, noun("Garten", "Gärten"))])
        self.put("W0002", [("Gartenhaus", {}, comp)])
        it = {"round": "W0001", "word": "Haus", "sense": 1, "sense_zh": ZH, "op": "set", "path": "gender",
              "old": ["n"], "new": ["m"], "basis": "測試", "date": D}
        g = self.given_item({"gender": ["m"], "plural": "Häuser"}, {"gender": ["n"], "plural": "Häuser"}, "Haus")
        code, err = self.run_fz([it], [g])
        self.assertEqual(code, 0, err)
        self.assertIn("W0002 W3a Gartenhaus", self.report())


class TestCheckerHandshake(Base):
    """檢查程式回的結果要真的是這一輪、這個階段、這些詞條的。"""

    def fake(self, body):
        p = os.path.join(self.repo, "fake_check.py")
        with open(p, "w", encoding="utf-8") as f:
            f.write("import json, sys\nargs = sys.argv\nres = args[args.index('--json') + 1]\n"
                    "rid = json.load(open(args[3], encoding='utf-8'))['round']\n"
                    "n = len(json.load(open(args[2], encoding='utf-8')))\n"
                    "d = {'tool': 'de_check_word', 'round': rid, 'stage': 'F', 'expected': n, 'got': n, 'gate': 'PASS',\n"
                    "     'truncated': False, 'counts': {'ERROR': 0, 'WARN': 0}, 'errors': [], 'warns': [], 'skipped': []}\n"
                    "code = 0\n" + body + "\njson.dump(d, open(res, 'w'))\nsys.exit(code)\n")
        return p

    def build(self, body):
        ov = json.dumps({"schema_version": 1, "items": [], "given": []}).encode()
        return FZ.build(self.repo, ov, check_script=self.fake(body))

    def test_good_fake_passes(self):
        self.build("")

    def test_mismatches_are_rejected(self):
        for body in ("d['round'] = 'W0009'", "d['stage'] = 'A'", "d['gate'] = 'FAIL'; code = 1", "d['got'] = n - 1",
                     "d['truncated'] = True", "d['counts']['ERROR'] = 2", "code = 1", "d['tool'] = 'x'",
                     "d['skipped'] = ['W3（沒有 --rounds-dir）']", "del d['errors']", "d = []",
                     "d['errors'] = [{'rule': 'L'}]; d['counts']['ERROR'] = 1; d['gate'] = 'FAIL'; code = 1", "code = 2"):
            with self.subTest(body=body), self.assertRaises(FZ.Fatal):
                self.build(body)


class TestPublishAndVerify(Base):
    def test_verify_detects_stale_output(self):
        items, given = self.tisch()
        self.assertEqual(self.run_fz(items, given)[0], 0)
        self.assertEqual(self.run_fz(items, given, extra=["--verify"])[0], 0)
        self.assertEqual(self.run_fz(extra=["--verify"])[0], 1)                     # 只改覆蓋檔
        self.put("W0002", [("Stuhl", {}, noun("Stuhl", "Stühle", note="改過"))])
        self.assertEqual(self.run_fz(items, given, extra=["--verify"])[0], 1)       # 只改定稿
        self.assertEqual(self.run_fz(items, given)[0], 0)
        with open(os.path.join(self.repo, "de_used_emoji.txt"), "w", encoding="utf-8") as f:
            f.write("🙂(別的字)\n")
        code, err = self.run_fz(items, given, extra=["--verify"])                   # 只改檢查用的資料檔：成品一樣、報告不同
        self.assertEqual(code, 1)
        self.assertIn("de_final_report.md", err)
        self.assertNotIn("de_final.json 和", err)

    def test_verify_missing_output(self):
        self.assertEqual(self.run_fz(extra=["--verify"])[0], 1)
        self.assertFalse(os.path.exists(self.out))

    def test_failed_write_keeps_old_pair(self):
        self.assertEqual(self.run_fz()[0], 0)
        old = (self.final(), self.report())
        real, calls = tempfile.mkstemp, []

        def flaky(*a, **k):
            calls.append(1)
            if len(calls) == 2:
                raise OSError("磁碟滿了")
            return real(*a, **k)
        items, given = self.tisch()
        with mock.patch.object(FZ.tempfile, "mkstemp", flaky):
            self.assertEqual(self.run_fz(items, given)[0], 2)
        self.assertEqual((self.final(), self.report()), old)
        self.assertEqual(sorted(os.listdir(self.out)), sorted(FZ.OUT_FILES))        # 沒有留下暫存檔


@unittest.skipUnless(HAVE_EMOJI, "沒裝 emoji 套件（檢查程式要用）")
class TestCommittedFinal(unittest.TestCase):
    """repo 裡的 final/ 要是現在的定稿、覆蓋檔、檢查程式產生的。這一項失敗＝輸入改了，要重產 final/：
    python3 -I scripts/de_finalize.py --repo . --overrides fix/de_overrides.json --out final --expect-rounds 56 --expect-words 5566"""

    def test_final_is_current(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = FZ.main(["--repo", ROOT, "--overrides", os.path.join(ROOT, "fix", "de_overrides.json"),
                            "--out", os.path.join(ROOT, "final"), "--expect-rounds", "56", "--expect-words", "5566",
                            "--verify"])
        self.assertEqual(code, 0, err.getvalue())


if __name__ == "__main__":
    unittest.main()
