#!/usr/bin/env python3
"""scripts/de_example_finalize.py 的測試：覆蓋檔的格式與逐筆核對、統一 lemmas、讀檔時的核對、改之後的檢查、
寫出與重產核對。前兩類直接測函式；後面用 repo 裡真的輪次與定稿（複製到暫存資料夾再改壞）。
執行：python3 -I -m unittest discover -s tests"""
import contextlib
import copy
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
import de_check_example as C       # noqa: E402
import de_example_finalize as FZ   # noqa: E402
import de_example_src as S         # noqa: E402

OVERRIDES = os.path.join(ROOT, "fix", "de_example_overrides.json")
# 核准的整批修改（FZ.change_digest）。這個值不從覆蓋檔算：有意改覆蓋檔時，核對過新的清單才一起換這裡與 docs/de_pipeline.md。
CHANGES = "2ce18a13eb9e7e38bde7ec39fbd6ebbc5b0d35a73ad6b45fd18a3a4938ffa81c"
EXPECT = ["--expect-rounds", "58", "--expect-senses", "6265", "--expect-changes", CHANGES, "--expect-sentences", "25060"]


def ex(de, form, lemmas=(), zh="測試。", m=1, ln="短"):
    return {"de": de, "zh": zh, "m": m, "form": list(form), "len": ln,
            "lemmas": [{"w": w, "f": list(f)} for w, f in lemmas]}


def item(old, new, **more):
    return {"round": "E0001", "word": "Haus", "sense": 0, "example": 0, "old_sha256": S.sha256(S.canon(old)),
            "new": new, "basis": "測試", "date": "2026-12-20", **more}


OLD = ex("Das Haus ist groß.", ["Haus"], [("sein", ["ist"]), ("groß", ["groß"])], zh="房子很大。")
NEW = ex("Das Haus ist klein.", ["Haus"], [("sein", ["ist"]), ("klein", ["klein"])], zh="房子很小。")


class Overrides(unittest.TestCase):
    def finals(self):
        return {"E0001": [{"word": "Haus", "senses": [{"i": 0, "examples": [copy.deepcopy(OLD)]}]}]}

    def check(self, *items, **top):
        return FZ.check_overrides({"schema_version": 1, "items": list(items), **top})

    def test_apply(self):
        f = self.finals()
        log = FZ.apply_items(f, self.check(item(OLD, NEW)))
        self.assertEqual(f["E0001"][0]["senses"][0]["examples"], [NEW])
        self.assertEqual(log[0][1], ["de", "zh", "lemmas"])

    def test_apply_does_not_alias_override(self):
        f, items = self.finals(), self.check(item(OLD, copy.deepcopy(NEW)))
        FZ.apply_items(f, items)
        f["E0001"][0]["senses"][0]["examples"][0]["lemmas"].clear()
        self.assertEqual(items[0]["new"], NEW)

    def test_mismatch(self):
        other = dict(OLD, zh="房子很大！")                                      # 只差中譯也要擋
        for it in (item(other, NEW), item(OLD, NEW, round="E0002"), item(OLD, NEW, word="haus"),
                   item(OLD, NEW, sense=1), item(OLD, NEW, example=1), item(OLD, OLD)):
            with self.subTest(it=it), self.assertRaises(FZ.Mismatch):
                f = self.finals()
                FZ.apply_items(f, self.check(it))

    def test_bad_shape(self):
        bad = [item(OLD, NEW, sense=True), item(OLD, NEW, sense=-1), item(OLD, NEW, example="0"), item(OLD, NEW, basis=" "),
               item(OLD, NEW, date="2026-02-30"), item(OLD, NEW, date="20261220"), item(OLD, NEW, old_sha256="A" * 64),
               item(OLD, NEW, note="x"), item(OLD, {k: v for k, v in NEW.items() if k != "len"}),
               item(OLD, dict(NEW, m=True)), item(OLD, dict(NEW, zh=" 房子。")), "x"]
        short = item(OLD, NEW)
        del short["basis"]
        for it in bad + [short]:
            with self.subTest(it=it), self.assertRaises(FZ.Fatal):
                self.check(it)

    def test_duplicate_target_and_top_level(self):
        with self.assertRaises(FZ.Fatal):
            self.check(item(OLD, NEW), item(OLD, NEW))
        for d in ([], {"items": []}, {"schema_version": True, "items": []}, {"schema_version": 2, "items": []},
                  {"schema_version": 1, "items": {}}, {"schema_version": 1, "items": [], "x": 1}):
            with self.subTest(d=d), self.assertRaises(FZ.Fatal):
                FZ.check_overrides(d)


class Unify(unittest.TestCase):
    def run_one(self, de, form, lemmas, word="Haus", **sense):
        sense = {"pos": "n.", "zh": ["測試"], **sense}
        x = ex(de, form, lemmas)
        out, removed, added = FZ.unify_lemmas(x, word, sense, {sense["pos"]})
        again = FZ.unify_lemmas(dict(x, lemmas=out), word, sense, {sense["pos"]})
        self.assertEqual(again, (out, [], []))                                  # 再跑一次不會再變
        return [it["w"] for it in out], removed, added

    def test_drop(self):
        self.assertEqual(self.run_one("Nur das Haus ist auch alt.", ["Haus"],
                                      [("nur", ["Nur"]), ("sein", ["ist"]), ("auch", ["auch"]), ("alt", ["alt"])]),
                         (["sein", "alt"], ["nur", "auch"], []))

    def test_add_in_order(self):
        self.assertEqual(self.run_one("Noch ist das Haus sehr alt.", ["Haus"], [("sein", ["ist"]), ("alt", ["alt"])]),
                         (["noch", "sein", "sehr", "alt"], [], ["noch", "sehr"]))

    def test_keeps_listed_and_inflected(self):
        self.assertEqual(self.run_one("Das ganze Haus hat viele Zimmer und ist noch neu.", ["Haus"], [("noch", ["noch"])]),
                         (["noch"], [], []))

    def test_target_position_is_not_added(self):
        adv = {"pos": "adv."}
        self.assertEqual(self.run_one("Das Haus ist schon fertig.", ["schon"], [("Haus", ["Haus"])], word="schon", **adv),
                         (["Haus"], [], []))
        self.assertEqual(self.run_one("Bitte sag das noch einmal.", ["noch", "einmal"], [("sagen", ["sag"])],
                                      word="noch einmal", **adv), (["sagen"], [], []))

    def test_part_of_other_lemma_is_not_added(self):
        self.assertEqual(self.run_one("Das Haus ist viel zu klein.", ["Haus"], [("viel zu", ["viel", "zu"])]),
                         (["viel zu"], [], []))

    def test_weder_noch(self):
        self.assertEqual(self.run_one("Das Haus hat weder Dach noch Keller.", ["Haus"], [("Dach", ["Dach"])]),
                         (["Dach"], [], []))
        self.assertEqual(self.run_one("Das Haus ist noch leer.", ["Haus"], [])[2], ["noch"])

    def test_hyphen_word_is_one_word(self):
        self.assertEqual(self.run_one("Das Haus hat einen Viel-Zweck-Raum.", ["Haus"], []), ([], [], []))

    def test_weder_noch_by_position(self):
        self.assertEqual(self.run_one("Noch hat das Haus weder Strom noch Wasser.", ["Haus"],
                                      [("haben", ["hat"]), ("Strom", ["Strom"]), ("Wasser", ["Wasser"])]),
                         (["noch", "haben", "Strom", "Wasser"], [], ["noch"]))
        two = "Das Haus hat weder Strom noch Wasser, aber noch ein Dach."             # 分不清楚：不補，報告列出來
        self.assertEqual(self.run_one(two, ["Haus"], [("Strom", ["Strom"])]), (["Strom"], [], []))
        n = {"pos": "n.", "zh": ["測試"]}
        self.assertTrue(FZ.unclear_noch(ex(two, ["Haus"]), "Haus", n, {"n."}))
        self.assertFalse(FZ.unclear_noch(ex("Das Haus hat weder Strom noch Wasser.", ["Haus"]), "Haus", n, {"n."}))
        self.assertFalse(FZ.unclear_noch(ex(two, ["Haus"], [("noch", ["noch"]), ("noch", ["noch"])]), "Haus", n, {"n."}))

    def test_drop_ignores_case_on_both_sides(self):
        self.assertEqual(self.run_one("Das Haus ist auch alt.", ["Haus"], [("Auch", ["auch"]), ("alt", ["alt"])]),
                         (["alt"], ["auch"], []))

    def test_repeated_drop(self):
        self.assertEqual(self.run_one("Nur hier ist nur ein Haus.", ["Haus"], [("nur", ["Nur"]), ("nur", ["nur"])]),
                         ([], ["nur", "nur"], []))

    def test_target_must_not_move(self):
        """拿掉 auch 之後，目標字會從第二個 fahre 跳到第一個：要停下，不能安靜地換位置。"""
        with open(os.path.join(ROOT, "word", "E0038.json"), encoding="utf-8") as f:
            sense = next(w for w in json.load(f)["words"] if w["word"] == "losfahren")["senses"][0]
        x = ex("Ich fahre auch, aber ich fahre erst um acht los.", ["fahre", "los"],
               [("fahren", ["fahre"]), ("auch", ["auch"]), ("erst", ["erst"])])
        with self.assertRaises(FZ.Mismatch) as cm:
            FZ.unify_lemmas(x, "losfahren", sense, {sense["pos"]})
        self.assertIn("位置變了", str(cm.exception))

    def test_drop_must_be_in_sentence(self):
        with self.assertRaises(FZ.Mismatch):
            self.run_one("Das Haus ist alt.", ["Haus"], [("auch", ["auch"]), ("alt", ["alt"])])

    def test_unlocatable(self):
        with self.assertRaises(FZ.Mismatch):
            self.run_one("Das Haus ist alt.", ["Haus"], [("neu", ["neu"])])


class Real(unittest.TestCase):
    """真的輪次與定稿，複製到暫存資料夾。"""

    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo, True)
        for d in ("word", "metrics", "final"):
            os.mkdir(os.path.join(self.repo, d))
        for d, ok in (("word", lambda n: n.startswith(("E", "manifest_")) and n.endswith((".json", "F.json"))
                       and (n.startswith("m") or len(n) in (10, 11) and n[5:] in (".json", "F.json"))),
                      ("metrics", lambda n: n.startswith("de_example_batch_")), ("final", lambda n: n == "de_final.json")):
            for n in os.listdir(os.path.join(ROOT, d)):
                if ok(n):
                    shutil.copy(os.path.join(ROOT, d, n), os.path.join(self.repo, d, n))
        for n in ("state.json", "de_word_index.json"):
            shutil.copy(os.path.join(ROOT, n), self.repo)
        self.rules = C.Rules(os.path.join(ROOT, "scripts", "de_check_rules_example.json"))
        self.out = os.path.join(self.repo, "out")

    def p(self, rel):
        return os.path.join(self.repo, rel)

    def edit(self, rel, fn):
        with open(self.p(rel), encoding="utf-8") as f:
            d = json.load(f)
        fn(d)
        with open(self.p(rel), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)

    def run_main(self, *more, overrides=OVERRIDES):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = FZ.main(["--repo", self.repo, "--overrides", overrides, "--out", self.out, *more])
        return rc, err.getvalue()

    def fails(self, text):
        with self.assertRaises((FZ.Mismatch, S.Mismatch)) as cm:
            FZ.load_all(self.repo, self.rules)
        self.assertIn(text, str(cm.exception))

    def test_changed_final_of_round(self):
        self.edit("word/E0001F.json", lambda d: d[0]["senses"][0]["examples"][0].update(zh="改過。"))
        self.fails("E0001 的定稿和總管收件時記的 sha256 不同")

    def test_unrecorded_final(self):
        self.edit("state.json", lambda d: d["batch"]["results"].pop("E0040"))
        self.fails("E0040 的定稿")

    def test_records_disagree(self):
        def fn(d):
            d["batch"]["results"]["E0001"] = {"outcome": "ok", "f_sha256": "0" * 64}
        self.edit("state.json", fn)
        self.fails("E0001 的定稿在兩份批次紀錄裡")

    def test_final_and_record_changed_together(self):
        """定稿和同一批的收件紀錄一起換掉：後面批次的清冊還記著原本的 sha256。"""
        self.edit("word/E0001F.json", lambda d: d[0]["senses"][0]["examples"][0].update(zh="改過。"))
        with open(self.p("word/E0001F.json"), "rb") as f:
            h = S.sha256(f.read())
        self.edit("metrics/de_example_batch_formal-A1.json", lambda d: d["batch"]["results"]["E0001"].update(f_sha256=h))
        self.fails("清冊的 prior 記的不同")

    def test_receipt_fields(self):
        for rel, fn, msg in (
                ("state.json", lambda d: d["batch"]["results"]["E0032"].update(outcome="failed"), "E0032 的收件結果不是 ok"),
                ("state.json", lambda d: d["batch"].update(manifest_sha256="0" * 64), "formal-B1 的清冊和換批時記的"),
                ("metrics/de_example_batch_trial1.json", lambda d: d["batch"]["results"].update(E9009={"outcome": "failed"}),
                 "清冊沒列的輪次")):
            with self.subTest(msg=msg):
                self.edit(rel, fn)
                self.fails(msg)
                src = os.path.join(ROOT, rel)
                shutil.copy(src, self.p(rel))

    def test_missing_receipt(self):
        os.remove(self.p("metrics/de_example_batch_trial1.json"))
        self.fails("批次 trial1 沒有收件紀錄")

    def test_receipts_ignore_unused_fields(self):
        """B1 封存、state.json 換成別的內容之後，收件紀錄的摘要不變，報告不用重產。"""
        before = FZ.load_receipts(self.repo)
        with open(self.p("state.json"), encoding="utf-8") as f:
            b = json.load(f)["batch"]
        with open(self.p("metrics/de_example_batch_formal-B1.json"), "w", encoding="utf-8") as f:
            json.dump({"schema_version": 1, "archived_at": "x", "batch": dict(b, log={})}, f)
        self.edit("state.json", lambda d: d.pop("batch"))
        self.assertEqual(S.canon(FZ.load_receipts(self.repo)), S.canon(before))

    def test_missing_and_extra_files(self):
        os.remove(self.p("word/E0055F.json"))
        self.fails("少 ['E0055']")
        shutil.copy(os.path.join(ROOT, "word", "E0055F.json"), self.p("word/E0055F.json"))
        shutil.copy(self.p("word/E0055.json"), self.p("word/E0056.json"))
        self.fails("多 ['E0056']")

    def test_missing_batch(self):
        os.remove(self.p("word/manifest_formal-A2.json"))
        self.fails("多 ['E0019'")
        for n in range(19, 32):
            os.remove(self.p(f"word/E{n:04d}.json"))
            os.remove(self.p(f"word/E{n:04d}F.json"))
        self.fails("清冊的 prior 記的不同")                                     # 後面批次的清冊還記著它

    def test_missing_last_batch(self):
        os.remove(self.p("word/manifest_formal-B1.json"))
        for n in range(32, 56):
            os.remove(self.p(f"word/E{n:04d}.json"))
            os.remove(self.p(f"word/E{n:04d}F.json"))
        self.fails("收件紀錄有清冊沒有的批次")
        self.edit("state.json", lambda d: d.pop("batch"))
        self.fails("詞條沒有例句")

    def test_changed_source(self):
        self.edit("final/de_final.json", lambda d: None)                        # 內容相同、位元組不同也不收
        self.fails("來源版本")

    def test_changed_round_file(self):
        self.edit("word/E0001.json", lambda d: None)
        self.fails("sha256")

    def test_bad_override_writes_nothing(self):
        with open(OVERRIDES, encoding="utf-8") as f:
            d = json.load(f)
        cases = []
        one = copy.deepcopy(d)
        one["items"][-1]["old_sha256"] = "0" * 64
        cases.append((one, 1, "原句和覆蓋檔記的不同"))
        two = copy.deepcopy(d)
        two["items"][0]["new"].update(de="Das ist ein neuer Satz.")             # 句子裡沒有目標字
        cases.append((two, 1, "定位不了"))
        four = copy.deepcopy(d)
        four["items"][0]["new"].update(len="短")                                # 這個義項變成沒有長句
        cases.append((four, 1, "檢查沒過"))
        three = copy.deepcopy(d)
        three["items"][0]["extra"] = 1
        cases.append((three, 2, "鍵要剛好是"))
        for n, (data, rc, msg) in enumerate(cases):
            path = self.p(f"ov{n}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            with self.subTest(n=n):
                got = self.run_main(overrides=path)
                self.assertEqual(got[0], rc, got[1])
                self.assertIn(msg, got[1])
                self.assertFalse(os.path.exists(self.out))

    def test_changes_are_locked(self):
        """少一筆、換位置、德文還原、只改中譯，句數都一樣，也沒有 ERROR：靠核准的摘要擋。"""
        with open(OVERRIDES, encoding="utf-8") as f:
            items = json.load(f)["items"]
        self.assertEqual(FZ.change_digest(items), CHANGES, "覆蓋檔的修改變了：核對過才換 CHANGES")
        self.assertEqual(FZ.change_digest(items[::-1]), CHANGES)
        k = next(n for n, it in enumerate(items) if it["basis"] == "換成另寫的句子")
        for what in ("drop", "move", "de", "zh"):
            bad = copy.deepcopy(items)
            if what == "drop":
                del bad[k]
            elif what == "move":
                bad[k]["example"] += 1
            else:
                bad[k]["new"][what] += "x"
            with self.subTest(what=what):
                self.assertNotEqual(FZ.change_digest(bad), CHANGES)
        path = self.p("ov.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"schema_version": 1, "items": [it for it in items if it["basis"] != "換成另寫的句子"]}, f, ensure_ascii=False)
        rc, err = self.run_main(*EXPECT, overrides=path)
        self.assertEqual((rc, os.path.exists(self.out)), (1, False), err)
        self.assertIn("和核准的不同", err)

    def test_unique_across_rounds(self):
        a = [{"word": "a", "senses": [{"i": 0, "examples": [ex("Das ist gut.", ["gut"])]}]}]
        b = [{"word": "b", "senses": [{"i": 0, "examples": [ex("das ist gut!", ["gut"])]}]}]
        FZ.check_unique(["E0001"], {"E0001": a})
        with self.assertRaises(FZ.Mismatch):
            FZ.check_unique(["E0001", "E0002"], {"E0001": a, "E0002": b})

    def test_expect_counts(self):
        rc, err = self.run_main(*EXPECT[:-1], "25061")
        self.assertEqual((rc, os.path.exists(self.out)), (1, False), err)
        self.assertIn("句數是 25060，預期 25061", err)

    def test_write_then_verify(self):
        self.assertEqual(self.run_main(*EXPECT), (0, ""))
        for n in FZ.OUT_FILES:                                                  # 和 repo 裡已提交的成品逐位元相同
            with open(os.path.join(self.out, n), "rb") as a, open(os.path.join(ROOT, "final", n), "rb") as b:
                self.assertEqual(a.read(), b.read(), f"final/{n} 要重產")
        with open(os.path.join(self.out, "de_examples.json"), "rb") as f:
            files = {n: None for n in FZ.OUT_FILES}
            files["de_examples.json"] = raw = f.read()
        with open(os.path.join(self.out, "de_examples_report.md"), "rb") as f:
            files["de_examples_report.md"] = f.read()
        FZ.verify(self.out, files)
        with open(os.path.join(self.out, "de_examples.json"), "ab") as f:
            f.write(b" ")
        with self.assertRaises(FZ.Mismatch):
            FZ.verify(self.out, files)
        self.product(json.loads(raw))

    def product(self, data):
        with open(OVERRIDES, encoding="utf-8") as f:
            items = json.load(f)["items"]
        with open(self.p("final/de_final.json"), encoding="utf-8") as f:
            final = json.load(f)
        self.assertEqual([e["word"] for e in data], [e["word"] for e in final])
        by = {e["word"]: e for e in data}
        for e, src in zip(data, final):
            self.assertEqual([s["i"] for s in e["senses"]], list(range(len(src["senses"]))))
            for s, q in zip(e["senses"], src["senses"]):
                self.assertEqual({x["m"] for x in s["examples"]}, set(range(1, len(q["zh"]) + 1)), e["word"])
                for x in s["examples"]:
                    self.assertEqual(tuple(x), C.EXAMPLE_KEYS)
                    self.assertFalse([it for it in x["lemmas"] if it["w"] in FZ.DROP and len(it["f"]) == 1])
        for it in items:                                                        # 每一筆都真的進了成品
            x = by[it["word"]]["senses"][it["sense"]]["examples"][it["example"]]
            self.assertEqual({k: x[k] for k in C.EXAMPLE_KEYS[:-1]}, {k: it["new"][k] for k in C.EXAMPLE_KEYS[:-1]})
            # lemmas 只差 DROP 拿掉的、ADD 補上的，其他照覆蓋檔、順序不變
            keep = [y for y in it["new"]["lemmas"] if y["w"] not in FZ.DROP]
            rest = iter(x["lemmas"])
            self.assertTrue(all(any(y == z for z in rest) for y in keep), it["word"])
            self.assertTrue(all(y in keep or y["w"] in FZ.ADD for y in x["lemmas"]), it["word"])
        for w, j, want in (("national", 2, {"w": "Deutsche", "f": ["Deutschen"]}),          # 德國人
                           ("Zeitungstext", 3, {"w": "Deutsch", "f": ["Deutsche"]}),        # ins Deutsche：德語
                           ("rumänisch", 1, {"w": "Deutsch", "f": ["Deutsche"]})):
            got = [y for y in by[w]["senses"][0]["examples"][j]["lemmas"] if y["w"].startswith("Deutsch")]
            self.assertEqual(got, [want])

    def test_failed_write_keeps_old_files(self):
        os.mkdir(self.out)
        for n in FZ.OUT_FILES:
            with open(os.path.join(self.out, n), "w") as f:
                f.write("舊")
        with mock.patch.object(FZ.os, "fsync", side_effect=OSError("滿了")), self.assertRaises(OSError):
            FZ.publish(self.out, {n: b"x" for n in FZ.OUT_FILES})
        self.assertEqual(sorted(os.listdir(self.out)), sorted(FZ.OUT_FILES))
        for n in FZ.OUT_FILES:
            with open(os.path.join(self.out, n)) as f:
                self.assertEqual(f.read(), "舊")

    def test_second_replace_fails(self):
        """換上第二個檔時失敗：訊息要講明，留下的一新一舊 --verify 查得出來。"""
        old, new = ({n: v for n in FZ.OUT_FILES} for v in (b"old", b"new"))
        FZ.publish(self.out, old)
        real, calls = os.replace, []

        def fake(a, b):
            calls.append(b)
            if len(calls) == 2:
                raise OSError("壞了")
            real(a, b)
        with mock.patch.object(FZ.os, "replace", side_effect=fake), self.assertRaises(FZ.Fatal) as cm:
            FZ.publish(self.out, new)
        self.assertIn("兩個檔都要重產", str(cm.exception))
        self.assertEqual(sorted(os.listdir(self.out)), sorted(FZ.OUT_FILES))
        for files in (old, new):
            with self.assertRaises(FZ.Mismatch):
                FZ.verify(self.out, files)

    def test_destination_is_not_a_file(self):
        os.makedirs(os.path.join(self.out, FZ.OUT_FILES[1]))
        with open(os.path.join(self.out, FZ.OUT_FILES[0]), "w") as f:
            f.write("old")
        with self.assertRaises(FZ.Fatal):
            FZ.publish(self.out, {n: b"new" for n in FZ.OUT_FILES})
        with open(os.path.join(self.out, FZ.OUT_FILES[0])) as f:
            self.assertEqual(f.read(), "old")


if __name__ == "__main__":
    unittest.main()
