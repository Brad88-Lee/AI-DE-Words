#!/usr/bin/env python3
"""de_check_word.py 的單元測試。每條規則至少一個會過（基準檔）、一個不會過的例子。

執行（在 repo 根目錄）：python3 -I -m unittest discover -s tests -v
- 基準檔：tests/fixtures/word/T9001.json（輪次檔）＋ tests/fixtures/T9001A.json（全部通過的 A 輸出）。
- 樣本測試讀 b1/ 與 de_paradigm.json；可用環境變數 DE_SAMPLE_DIR、DE_PARADIGM 改位置；答案檔用環境變數 DE_ANSWERS 給（沒給就跳過）。
  答案檔不在時，對答案的樣本測試自動略過（答案檔不進公開 repo）。
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unicodedata
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
import de_check_word as D   # noqa: E402

FIX = os.path.join(HERE, "fixtures")
RULES = os.environ.get("DE_RULES", os.path.join(SCRIPTS, "de_check_rules.json"))
PARADIGM = os.environ.get("DE_PARADIGM", os.path.join(HERE, "..", "de_paradigm.json"))
SAMPLE_DIR = os.environ.get("DE_SAMPLE_DIR", os.path.join(HERE, "..", "b1"))
SAMPLE = os.path.join(SAMPLE_DIR, "de_sample_100.json")
ANSWERS = os.environ.get("DE_ANSWERS", "")                     # 答案檔不進 repo：沒設環境變數就跳過用到它的測試


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, text):
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


BASE_ROUND = load(os.path.join(FIX, "word", "T9001.json"))
BASE_A = load(os.path.join(FIX, "T9001A.json"))


def make_ctx(stage="A", attempt=1, rules=None, **kw):
    opts = dict(paradigm=D.load_paradigm(PARADIGM), index=D.load_index(os.path.join(FIX, "de_word_index.json")),
                given_index=D.load_given_index(os.path.join(FIX, "word")),
                used_emoji=D.load_used_emoji(os.path.join(FIX, "de_used_emoji.txt")))
    opts.update(kw)
    return D.Ctx(rules or D.Rules(RULES), stage, attempt, **opts)


def run(mut=None, rnd_mut=None, stage="A", attempt=1, entries=None, bad=(), meta=None, **kw):
    """複製基準檔 → 套用修改 → 檢查。mut(a)：a 是 {詞條: 輸出物件}；rnd_mut(r)：r 是 {詞條: 輪次檔的一筆}。"""
    rnd = copy.deepcopy(BASE_ROUND)
    out = copy.deepcopy(BASE_A) if entries is None else entries
    if mut:
        mut({e["word"]: e for e in out if isinstance(e, dict) and "word" in e})
    if rnd_mut:
        rnd_mut({r["word"]: r for r in rnd["words"]})
    return D.check_file(out, list(bad), rnd, make_ctx(stage, attempt, **kw), meta)


def run_file(path, stage="A", attempt=1, **kw):
    """經過 load_output 的完整路徑（讀檔 → 檢查）。"""
    entries, bad, meta = D.load_output(path)
    return run(entries=entries, bad=bad, meta=meta, stage=stage, attempt=attempt, **kw)


def hits(res, level="errors"):
    return {(f["rule"], f["word"]) for f in res[level]}


def rules_of(res, level="errors"):
    return {f["rule"] for f in res[level]}


class Base(unittest.TestCase):
    def assertRule(self, res, rule, word=None, level="errors"):
        got = hits(res, level)
        ok = any(r == rule and (word is None or w == word) for r, w in got)
        self.assertTrue(ok, f"應該有 {rule}（{word}）在 {level}，實際：{sorted(got)}")

    def assertNoRule(self, res, rule, level="errors"):
        self.assertNotIn(rule, rules_of(res, level), res[level])

    def only(self, res, rule, word=None, level="errors"):
        """這個修改只觸發指定的規則（同一等級裡沒有別的規則）。"""
        self.assertRule(res, rule, word, level)
        self.assertEqual(rules_of(res, level), {rule}, res[level])


class TestBaseline(Base):
    def test_baseline_clean(self):
        res = run()
        self.assertEqual(res["gate"], "PASS")
        self.assertEqual(res["counts"], {"ERROR": 0, "WARN": 0, "INFO": 0, "respond": 0})
        self.assertEqual(res["signature"], "none")
        self.assertEqual((res["expected"], res["got"]), (18, 18))
        self.assertEqual(res["stats"]["senses_avg"], 1.0)

    def test_every_rule_registered_and_tested(self):
        """規則檔裡每一條有程式的規則，這個測試檔都要有例子（靠名稱比對，防止漏寫）。"""
        with open(__file__, encoding="utf-8") as f:
            src = f.read()
        for rid, r in D.Rules(RULES).rules.items():
            if r.get("impl"):                      # 第 ② 段的規則，測試在 test_de_segment2.py
                continue
            self.assertIn(f'"{rid}"', src, f"{rid} 沒有測試")

    def test_stage_p_only_reports(self):
        res = run(lambda a: a["Haus"]["senses"][0].update(plural="häuser"), stage="P")
        self.assertEqual(res["gate"], "REPORT")
        self.assertRule(res, "L", "Haus")


class TestS1(Base):
    def test_missing_extra_dup_order(self):
        out = copy.deepcopy(BASE_A)
        del out[3]                                     # 少 gut
        self.only(run(entries=out), "S1b", "gut")
        out = copy.deepcopy(BASE_A)
        out[0]["word"] = "haus"                        # 大小寫被改
        res = run(entries=out)
        self.assertRule(res, "S1c", "haus")
        self.assertRule(res, "S1b", "Haus")
        self.assertIn("大小寫或編碼不同", [f for f in res["errors"] if f["rule"] == "S1c"][0]["msg"])
        out = copy.deepcopy(BASE_A)
        out[0]["word"] = unicodedata.normalize("NFD", "Häuser")
        self.assertRule(run(entries=out), "S1c")
        out = copy.deepcopy(BASE_A)
        out.insert(5, copy.deepcopy(out[0]))
        self.only(run(entries=out), "S1d", "Haus")
        out = copy.deepcopy(BASE_A)
        out[1], out[2] = out[2], out[1]
        self.only(run(entries=out), "S1e")
        out = copy.deepcopy(BASE_A)
        out[4] = "gern"
        res = run(entries=out)
        self.assertRule(res, "S1f")
        self.assertRule(res, "S1b", "gern")

    def test_truncation(self):
        out = copy.deepcopy(BASE_A)[:15]
        res = run(entries=out, attempt=1)
        self.assertTrue(res["truncated"])
        self.only(res, "S1b")
        self.assertEqual(res["gate"], "FAIL")
        res = run(entries=out, attempt=3)             # 第 3 次：收下前段
        self.assertEqual(res["gate"], "PASS")
        self.assertEqual({f["rule"] for f in res["info"]}, {"S1t"})
        self.assertEqual([p["word"] for p in res["pending"]], ["Lehrer", "Plan", "und"])
        self.assertAlmostEqual(res["missing_ratio"], 3 / 18, places=3)
        res = run(entries=out, attempt=3, stage="F")  # F 階段沒有這個例外
        self.assertEqual(res["gate"], "FAIL")
        out = copy.deepcopy(BASE_A)
        del out[5]                                     # 缺在中間不算截斷
        res = run(entries=out, attempt=3)
        self.assertFalse(res["truncated"])
        self.assertEqual(res["gate"], "FAIL")

    def test_load_output_fallback(self):
        raw = read(os.path.join(FIX, "T9001A.json"))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.json")
            lines = raw.split("\n")
            lines[2] = lines[2].replace('"senses":[', '"senses":[[[', 1)   # 第 2 個字壞掉
            write(p, "```json\n" + "\n".join(lines) + "\n```")
            entries, bad, meta = D.load_output(p)
            self.assertEqual(len(entries), 17)
            self.assertEqual(bad[0][0], "anfangen")
            self.assertEqual((meta["whole_ok"], meta["cut_tail"]), (False, False))
            res = run_file(p, attempt=3)
            self.assertEqual(hits(res), {("S1a", "anfangen"), ("S1a", "(整體)")})   # 壞掉的字不重複報漏字
            write(p, '[{"word":"Haus","emoji":null,"emoji":"🏠"}]')   # 重複的鍵
            entries, bad, meta = D.load_output(p)
            self.assertIn("重複的鍵", bad[0][2])
            cut = "\n".join(raw.split("\n")[:10]) + '\n{"word":"Stadtplan","senses":[{"pos":"n.","zh":["工'   # 寫到一半被截斷
            write(p, cut)
            self.assertTrue(D.load_output(p)[2]["cut_tail"])
            res = run_file(p, attempt=3)
            self.assertTrue(res["truncated"])
            self.assertEqual(res["gate"], "PASS")
            self.assertEqual(len(res["pending"]), 9)
            self.assertEqual(res["parse"], {"whole_ok": False, "cut_tail": True, "syntax_errors": 1})
            res = run_file(p, attempt=2)
            self.assertEqual(res["gate"], "FAIL")
            self.assertRule(res, "S1a", "(整體)")
            with open(p, "wb") as f:                     # 截斷剛好切在一個中文字的中間
                f.write(cut.encode("utf-8")[:-1])
            res = run_file(p, attempt=3)
            self.assertEqual((res["gate"], len(res["pending"])), ("PASS", 9))

    def test_only_a_valid_nonempty_front_counts_as_truncation(self):
        """審查 P1-1：空檔、壞編碼、純文字、少逗號、重複的鍵都不是截斷，第 3 次也要擋關。"""
        raw = read(os.path.join(FIX, "T9001A.json"))
        lines = raw.split("\n")
        cases = {
            "空檔": b"",
            "只有空白": b"  \n\n",
            "壞編碼": b"\xff\xfe\x00bad",
            "中間有壞位元組": raw.encode("utf-8")[:300] + b"\xff" + raw.encode("utf-8")[300:],
            "純文字": "這不是 JSON".encode("utf-8"),
            "空陣列": b"[]",
            "少一個逗號": raw.replace('},\n{"word":"anfangen"', '}\n{"word":"anfangen"', 1).encode("utf-8"),
            "尾行重複的鍵": ("\n".join(lines[:18]) + '\n{"word":"und","emoji":null,"emoji":null,"senses":[]}\n]').encode("utf-8"),
            "尾行重複的鍵且沒收尾": ("\n".join(lines[:18]) + '\n{"word":"und","emoji":null,"emoji":null,"senses":[]}').encode("utf-8"),
            "最後一行語法錯但有收尾": ("\n".join(lines[:18]) + '\n{"word":"und",,}\n]').encode("utf-8"),
            "中間少逗號又截斷": ("\n".join(lines[:5]).replace('},\n{"word":"anfangen"', '}\n{"word":"anfangen"', 1) + '\n{"word":"gern","sens').encode("utf-8"),
            "沒有開頭的中括號": ("\n".join(lines[1:6]) + '\n{"word":"mit","sens').encode("utf-8"),
        }
        with tempfile.TemporaryDirectory() as d:
            for name, data in cases.items():
                p = os.path.join(d, "x.json")
                with open(p, "wb") as f:
                    f.write(data)
                for attempt in (1, 3):
                    res = run_file(p, attempt=attempt)
                    self.assertEqual(res["gate"], "FAIL", (name, attempt))
                    self.assertEqual(res["pending"], [], (name, attempt))
                    self.assertFalse(res["truncated"], (name, attempt))
                    if name != "空陣列":
                        self.assertRule(res, "S1a")


class TestS2toS4(Base):
    def test_s2(self):
        self.only(run(lambda a: a["Haus"].update(level="A1")), "S2a", "Haus")
        self.only(run(lambda a: a["Haus"].pop("image_query")), "S2b", "Haus")
        self.only(run(lambda a: a["Haus"]["senses"][0]["zh"].__setitem__(0, "房子 ")), "S2c", "Haus")
        nfd = unicodedata.normalize("NFD", "Lehrerin")   # 沒有變音，NFD 相同 → 不該報
        self.assertEqual(run(lambda a: a["Lehrer"]["senses"][0].update(fem=nfd))["counts"]["ERROR"], 0)
        res = run(lambda a: a["mein"]["senses"][0].update(note=unicodedata.normalize("NFD", "也可當代名詞用（für）")))
        self.only(res, "S2c", "mein")

    def test_error_entry(self):
        def mut(a):
            a["und"].clear()
            a["und"].update(word="und", error="無法判斷")
        res = run(mut)
        self.assertEqual(res["gate"], "PASS")
        self.assertRule(res, "E1", "und", "info")
        self.assertEqual(res["stats"]["error_entries"], 1)

        def mut2(a):
            mut(a)
            a["und"]["topics"] = []
        self.only(run(mut2), "S2a", "und")

    def test_s3(self):
        self.only(run(lambda a: a["Haus"].update(senses=[])), "S3a", "Haus")
        self.assertRule(run(lambda a: a["und"].update(senses=a["und"]["senses"] * 5)), "S3a", "und")
        self.assertRule(run(lambda a: a["und"]["senses"][0].update(pos="konj.")), "S3b", "und")
        for bad in ([], ["一", "二", "三", "四", "五"], ["和", "和"], ["和；而且"], [""], "和"):
            self.assertRule(run(lambda a, bad=bad: a["und"]["senses"][0].update(zh=bad)), "S3c", "und")

    def test_s4(self):
        self.assertRule(run(lambda a: a["Haus"]["senses"][0].pop("plural")), "S4a", "Haus")
        self.only(run(lambda a: a["Haus"]["senses"][0].update(plurals="Häuser")), "S4b", "Haus")
        self.only(run(lambda a: a["und"]["senses"][0].update(gov="+ Akk")), "S4b", "und")
        self.only(run(lambda a: a["gut"]["senses"][0].update(irregular=True)), "S4b", "gut")
        self.assertRule(run(lambda a: a["mit"]["senses"][0].pop("case")), "S4a", "mit")


class TestS5toS9(Base):
    def test_s5(self):
        self.assertRule(run(lambda a: a["Haus"]["senses"][0].update(gender=["x"])), "S5a", "Haus")
        self.assertRule(run(lambda a: a["Haus"]["senses"][0].update(gender="n")), "S5a", "Haus")
        self.assertRule(run(lambda a: a["beeilen"]["senses"][0].update(refl="gen")), "S5a", "beeilen")
        self.only(run(lambda a: a["mit"]["senses"][0].update(case=[])), "S5a", "mit")
        self.only(run(lambda a: a["mit"]["senses"][0].update(case=["Dat", "Nom"])), "S5a", "mit")
        self.only(run(lambda a: a["Lehrer"]["senses"][0].update(weak=False)), "S5b", "Lehrer")
        self.assertRule(run(lambda a: a["Rad fahren"]["senses"][0]["forms"].pop("pret")), "S5c", "Rad fahren")
        self.only(run(lambda a: a["Rad fahren"]["senses"][0]["forms"].update(pret=None)), "S5c", "Rad fahren")
        self.assertRule(run(lambda a: a["Haus"]["senses"][0].update(plural="")), "S5d", "Haus")
        self.assertRule(run(lambda a: a["gern"]["senses"][0].update(comp=None, sup=None)), "S5d", "gern")
        self.assertRule(run(lambda a: a["Lehrer"]["senses"][0].update(fem=None)), "S5d", "Lehrer")
        self.assertRule(run(lambda a: a["Stadtplan"]["senses"][0].update(parts="Stadt+Plan")), "S5d", "Stadtplan")

    def test_s5c_defective_needs_paradigm(self):
        self.assertEqual(run()["counts"]["ERROR"], 0)                 # möchten 的 null 靠 paradigm 放行
        res = run(paradigm=None)
        self.only(res, "S5c", "möchten")
        self.assertTrue(any("--paradigm" in x for x in res["skipped"]))

    def test_s6(self):
        self.assertRule(run(lambda a: a["Eltern"]["senses"][0].update(gender=["f"])), "S6a", "Eltern")
        self.assertRule(run(lambda a: a["Eltern"]["senses"][0].pop("plural_only")), "S6a", "Eltern")
        self.only(run(lambda a: a["Rad fahren"]["senses"][0].update(refl_optional=True)), "S6b", "Rad fahren")
        self.only(run(lambda a: a["Plan"]["senses"][0].update(fem_plural="Pläninnen")), "S6c", "Plan")
        self.only(run(lambda a: a["Stadtplan"]["senses"][0].pop("parts_form")), "S6d", "Stadtplan")
        self.assertRule(run(lambda a: a["Stadtplan"]["senses"][0].update(parts=["Stadtplan"], parts_form=["Stadtplan"])), "S6d")

    def test_s7(self):
        for k, v in (("plural", "die Pläne"), ("plural", "Pläne/Plane"), ("fem", "Lehrerin (f)")):
            w = "Plan" if k == "plural" else "Lehrer"
            self.assertRule(run(lambda a, w=w, k=k, v=v: a[w]["senses"][0].update({k: v})), "S7", w)
        res = run(lambda a: a["beeilen"]["senses"][0]["forms"].update(pres3="beeilt sich"))
        self.assertRule(res, "S7", "beeilen")

        def mut(a):   # besichtigt、gesichert 含 sich 字樣但不是 sich 這個字
            a["Rad fahren"]["senses"][0]["forms"].update(pres3="besichtigt", perf="hat gesichert")
        self.assertNoRule(run(mut), "S7")

    def test_s8(self):
        self.only(run(lambda a: a["Rad fahren"]["senses"][0]["forms"].update(perf="Rad gefahren")), "S8a", "Rad fahren")
        res = run(lambda a: a["gern"]["senses"][0].update(sup="liebsten"))
        self.assertRule(res, "S8b", "gern")
        for bad in ("mit", "mit Dat", "mit + Dativ", "+ Nom", "mit+Dat", "mit + Dat + Akk"):
            self.assertRule(run(lambda a, bad=bad: a["anfangen"]["senses"][0].update(gov=bad)), "S8c", "anfangen")
        for good in ("+ Dat", "mit + Dat", "bis zu + Dat"):
            self.assertNoRule(run(lambda a, good=good: a["anfangen"]["senses"][0].update(gov=good)), "S8c")

    def test_s9(self):
        self.only(run(lambda a: a["Stadtplan"]["senses"][0].update(parts_form=["Stad", "plan"])), "S9a", "Stadtplan")      # 少一個字母：串起來不等於詞條
        res = run(lambda a: a["anfangen"]["senses"][0].update(sep="auf"))
        self.assertRule(res, "S9b", "anfangen")
        self.assertRule(run(lambda a: a["Lieblings-"]["senses"][0].update(pos="adj.", comp=None, sup=None)), "S9c", "Lieblings-")
        self.assertRule(run(lambda a: a["und"]["senses"][0].update(pos="affix")), "S9c", "und")


class TestS10toS15(Base):
    def test_s10(self):
        self.only(run(lambda a: a["Haus"].update(topics=["日常"])), "S10a", "Haus")
        self.only(run(lambda a: a["Haus"].update(topics=[])), "S10a", "Haus")
        self.only(run(lambda a: a["Haus"].update(topics=["日常生活", "抽象概念與其他"])), "S10a", "Haus")
        self.only(run(lambda a: a["Haus"].update(topics=["日常生活", "日常生活"])), "S10a", "Haus")
        for bad in ("🪨", "🏠🏡", "house", 5):          # Emoji 13、兩個、文字、不是字串
            self.only(run(lambda a, bad=bad: a["Haus"].update(emoji=bad)), "S10b", "Haus")
        for bad in ("a b c d", "Häuschen", "", 3):
            self.only(run(lambda a, bad=bad: a["Haus"].update(image_query=bad)), "S10c", "Haus")

    def test_s11(self):
        self.only(run(lambda a: a["Haus"]["senses"][0].update(zh=["软件"])), "S11", "Haus")
        self.only(run(lambda a: a["mein"]["senses"][0].update(note="当代名詞用")), "S11", "mein")

    def test_s13(self):
        res = run(lambda a: a["anfangen"]["senses"][0]["forms"].update(pres3="anfängt"))
        self.assertRule(res, "S13a", "anfangen")
        res = run(lambda a: a["anfangen"]["senses"][0]["forms"].update(perf="hat gefangen"))
        self.assertRule(res, "S13b", "anfangen")

    def test_s14(self):
        self.assertRule(run(lambda a: a["Haus"]["senses"][0].update(plural="häuser")), "S14a", "Haus")
        self.only(run(lambda a: a["gut"]["senses"].append({"pos": "n.", "zh": ["好事"], "gender": ["n"], "plural": None})), "S14b", "gut")
        self.only(run(lambda a: a["Haus"]["senses"].append({"pos": "adj.", "zh": ["家的"], "comp": None, "sup": None})), "S14c", "Haus")
        self.assertEqual([D.case_letter(x) for x in ("2-Zimmer-Wohnung", "1980er-Jahre", "400-Euro-Job", "E-Mail", "-mal", "123")],
                         ["Z", "J", "E", "E", "m", None])

    def test_s14_digit_words(self):
        """1980er-Jahre（小寫 e 開頭的數字段）不該被當成小寫詞條。"""
        rnd = {"round": "T9002", "words": [{"seq": 1, "word": "1980er-Jahre", "level": "B1", "given": {"plural_only": True}, "hints": {"pos": ["n."]}},
                                            {"seq": 2, "word": "2-Zimmer-Wohnung", "level": "A2", "given": {"gender": ["f"], "plural": "2-Zimmer-Wohnungen"}, "hints": {"pos": ["n."]}}]}
        out = [{"word": "1980er-Jahre", "senses": [{"pos": "n.", "zh": ["八零年代"], "gender": [], "plural": None, "plural_only": True}], "topics": ["歷史與地理"], "emoji": None, "image_query": None},
               {"word": "2-Zimmer-Wohnung", "senses": [{"pos": "n.", "zh": ["兩房公寓"], "gender": ["f"], "plural": "2-Zimmer-Wohnungen"}], "topics": ["日常生活"], "emoji": None, "image_query": None}]
        res = D.check_file(out, [], rnd, make_ctx())
        self.assertEqual(res["counts"]["ERROR"], 0, res["errors"])

    def test_s15(self):
        res = run(lambda a: a["können"]["senses"][0]["forms"].update(perf="hat können"))
        self.assertRule(res, "S15", "können")
        res = run(lambda a: a["möchten"]["senses"][0]["forms"].update(pret="mochte"))
        self.only(res, "S15", "möchten")
        self.assertNoRule(run(lambda a: a["können"]["senses"][0]["forms"].update(perf="hat können"), paradigm=None), "S15")


class TestLock(Base):
    def test_each_given_field(self):
        cases = [("Haus", lambda s: s.update(gender=["m"]), "given.gender"),
                 ("Haus", lambda s: s.update(plural="Hause"), "given.plural"),
                 ("Lehrer", lambda s: s.pop("fem"), "given.fem"),
                 ("Deutschland", lambda s: s.update(plural="Deutschlands"), "given.sg_only"),
                 ("anfangen", lambda s: s.pop("sep"), "given.sep"),
                 ("anfangen", lambda s: s["forms"].update(pret="fangte an"), "given.forms.pret"),
                 ("beeilen", lambda s: s.pop("refl"), "given.refl_use"),
                 ("beeilen", lambda s: s.update(refl_optional=True), "given.refl_use"),
                 ("gut", lambda s: s.update(comp="guter"), "given.comp"),
                 ("gern", lambda s: s.update(sup="am gernsten"), "given.sup")]
        for word, change, path in cases:
            res = run(lambda a, word=word, change=change: change(a[word]["senses"][0]))
            got = {f["path"] for f in res["errors"] if f["rule"] == "L" and f["word"] == word}
            self.assertIn(path, got, (word, path, res["errors"]))

    def test_plural_only_and_no_pos(self):
        def mut(a):
            a["Eltern"]["senses"][0].update(gender=["m"], plural="Eltern")
            a["Eltern"]["senses"][0].pop("plural_only")
        self.only(run(mut), "L", "Eltern")
        res = run(lambda a: a["Haus"].update(senses=[{"pos": "interj.", "zh": ["家"]}]))
        self.assertRule(res, "L", "Haus")
        self.assertIn("沒有 n. 義項", [f["msg"] for f in res["errors"] if f["rule"] == "L"][0])

    def test_exists_semantics_and_w1(self):
        """鎖定是「存在」：有一個義項符合就過；其他義項不同記 W1。"""
        def mut(a):
            a["Plan"]["senses"].append({"pos": "n.", "zh": ["名次"], "gender": ["m"], "plural": "Plane"})
        res = run(mut)
        self.assertEqual(res["counts"]["ERROR"], 0)
        self.only(res, "W1", "Plan", "warns")
        w = [f for f in res["warns"] if f["rule"] == "W1"][0]
        self.assertEqual(w["path"], "senses[1]")
        self.assertTrue(w["respond"])
        self.assertIn("plural", w["msg"])

    def test_multi_gender_given(self):
        """given 有兩個性別（der／die Leiter）：兩個義項各一個不算「與 given 不同」；第三種性別才算。"""
        def rnd_mut(r):
            r["Plan"]["given"] = {"gender": ["f", "m"]}

        def mut(a):
            a["Plan"]["senses"].append({"pos": "n.", "zh": ["梯子"], "gender": ["f"], "plural": "Planen"})
        res = run(mut, rnd_mut)
        self.assertEqual((res["counts"]["ERROR"], res["counts"]["WARN"]), (0, 0), res["warns"])
        self.only(run(lambda a: mut(a) or a["Plan"]["senses"].append({"pos": "n.", "zh": ["其他"], "gender": ["n"], "plural": "Planen"}), rnd_mut),
                  "W1", "Plan", "warns")
        self.only(run(None, rnd_mut), "L", "Plan")       # 只有 m：f 沒出現 → 鎖定違反

    def test_downgrade_needs_value_in_given(self):
        """given 沒有那一格時不能當成「值來自 given」（werden、wissen、tun 的 pret 字表是空的）。"""
        def rnd_mut(r):
            r["können"]["given"]["forms"].pop("pret")
        res = run(lambda a: a["können"]["senses"][0]["forms"].update(pret=None), rnd_mut)
        self.assertEqual(res["gate"], "FAIL")
        self.assertEqual(rules_of(res), {"S5c", "S15"})
        self.assertEqual(res["doubts"], [])
        res = run(lambda a: a["können"]["senses"][0]["forms"].update(pret="konnt"), rnd_mut)
        self.only(res, "S15", "können")

    def test_refl_some_has_no_w1(self):
        def rnd_mut(r):
            r["beeilen"]["given"]["refl_use"] = "some"

        def mut(a):
            a["beeilen"]["senses"].append({"pos": "v.", "zh": ["催促"], "forms": {"pres3": "beeilt", "pret": "beeilte", "perf": "hat beeilt"}, "gov": "+ Akk"})
        res = run(mut, rnd_mut)
        self.assertNoRule(res, "W1", "warns")
        self.assertEqual(res["counts"]["ERROR"], 0)
        res = run(mut)                                  # refl_use: only → 沒有 refl 的義項要回應
        self.assertRule(res, "W1", "beeilen", "warns")

    def test_from_given_downgrade(self):
        """檢查沒過、但值全部來自 given：降為 WARN、寫入疑義，不擋關。"""
        def rnd_mut(r):
            r["Haus"]["given"]["plural"] = "häuser"
        res = run(lambda a: a["Haus"]["senses"][0].update(plural="häuser"), rnd_mut)
        self.assertEqual(res["gate"], "PASS")
        w = [f for f in res["warns"] if f["rule"] == "S14a"][0]
        self.assertTrue(w["from_given"])
        self.assertNotIn("respond", w)
        self.assertEqual(res["doubts"][0]["path"], "given.plural")
        self.assertEqual(res["doubts"][0]["from"][0]["by"], "D")


class TestF(Base):
    def test_f1_f2_by_stage(self):
        long_note = "很長的附註" * 13                     # 65 字
        for mut, rule, word in ((lambda a: a["mein"]["senses"][0].update(note=long_note), "F1", "mein"),
                                (lambda a: a["Haus"].update(topics=["日常生活", "飲食", "動物", "科學"]), "F2", "Haus")):
            res = run(mut, stage="A")
            self.assertEqual(res["gate"], "PASS")
            self.only(res, rule, word, "warns")
            self.assertEqual(run(mut, stage="P")["gate"], "REPORT")
            res = run(mut, stage="F")
            self.assertEqual(res["gate"], "FAIL")
            self.only(res, rule, word)


class TestWarn(Base):
    def w(self, mut, rule, word=None, **kw):
        res = run(mut, **kw)
        self.assertEqual(res["counts"]["ERROR"], 0, res["errors"])
        self.assertRule(res, rule, word, "warns")
        return res

    def test_w2(self):
        def add(a, word, sep, perf, pres3, pret):
            a["Rad fahren"].update(word=word, senses=[{"pos": "v.", "zh": ["測試"], "sep": sep, "forms": {"pres3": pres3, "pret": pret, "perf": perf}}])

        def rnd(word):
            return lambda r: r["Rad fahren"].update(word=word)
        self.w(lambda a: add(a, "aufmachen", "auf", "hat aufmacht", "macht auf", "machte auf"), "W2a", "aufmachen", rnd_mut=rnd("aufmachen"))
        for word, sep, perf in (("anprobieren", "an", "hat anprobiert"), ("vorbereiten", "vor", "hat vorbereitet"),
                                ("anerkennen", "an", "hat anerkannt"), ("aufmachen", "auf", "hat aufgemacht")):
            res = run(lambda a: add(a, word, sep, perf, "x " + sep, "y " + sep), rnd(word))
            self.assertNoRule(res, "W2a", "warns")
        self.w(lambda a: a["Rad fahren"]["senses"][0].update(sep="Rad"), "W2b", "Rad fahren")

    def test_w3(self):
        self.w(lambda a: a["Stadtplan"]["senses"][0].update(gender=["m", "f"]), "W3a", "Stadtplan")

        def rnd_mut(r):                                  # 不鎖 Stadtplan，才看得到 W3 單獨作用
            r["Stadtplan"]["given"] = {}
        self.w(lambda a: a["Stadtplan"]["senses"][0].update(plural="Stadtplane"), "W3b", "Stadtplan", rnd_mut=rnd_mut)
        res = run(lambda a: a["Stadtplan"]["senses"][0].update(parts=["Plan", "Stadt"], parts_form=["Stadt", "plan"]))
        self.assertEqual(res["stats"]["w3_nodata"], 1)   # 末成分 Stadt 不在輪次檔 → 無資料
        res = run(lambda a: a["Stadtplan"]["senses"][0].update(gender=["f"]), rnd_mut, given_index=None)
        self.assertNoRule(res, "W3a", "warns")
        self.assertTrue(any("W3" in x for x in res["skipped"]))

    def test_w4(self):
        def unlock(r):
            r["gut"]["given"] = {}
            r["gern"]["given"] = {}
        self.w(lambda a: a["gut"]["senses"][0].update(comp="gute"), "W4a", "gut", rnd_mut=unlock)
        self.w(lambda a: a["gut"]["senses"][0].update(sup="am gutes"), "W4a", "gut", rnd_mut=unlock)
        self.w(lambda a: a["gut"]["senses"][0].update(sup=None), "W4b", "gut", rnd_mut=unlock)
        self.w(lambda a: a["gern"]["senses"][0].pop("sup"), "W4b", "gern", rnd_mut=unlock)
        self.w(lambda a: a["gut"]["senses"][0].update(indecl=True), "W4c", "gut")

    def test_w5(self):
        self.w(lambda a: a["Lehrer"]["senses"][0].update(gender=["m", "f"]) or a["Plan"]["senses"][0].update(gender=["f"], weak=True),
               "W5", "Plan", rnd_mut=lambda r: r["Plan"].update(given={}))

    def test_w6(self):
        self.w(lambda a: a["und"]["senses"].append({"pos": "conj.", "zh": ["以及"]}), "W6a", "und")
        self.w(lambda a: a["mein"]["senses"].append({"pos": "pron.", "zh": ["我的（東西）"]}), "W6b", "mein")
        self.w(lambda a: a["und"]["senses"][0].update(pos="phr."), "W6c", "und")
        self.w(lambda a: a["und"]["senses"][0].update(pos="part."), "W6d", "und")
        self.assertNoRule(run(), "W6d", "warns")        # mein：提示 det.＋pron.、只立 det. 不報

    def test_w7(self):
        self.w(lambda a: a["Haus"]["senses"][0].update(zh=["軟件"]), "W7a", "Haus")
        self.assertNoRule(run(lambda a: a["Haus"]["senses"][0].update(zh=["地鐵"])), "W7a", "warns")   # U-Bahn＝地鐵，德語版不報
        self.w(lambda a: a["Haus"]["senses"][0].update(zh=["房子（Haus）"]), "W7b", "Haus")
        self.assertNoRule(run(lambda a: a["Haus"]["senses"][0].update(zh=["CD 播放器"])), "W7b", "warns")
        self.w(lambda a: a["Haus"]["senses"][0].update(zh=["房子,家"]), "W7c", "Haus")
        self.w(lambda a: a["mein"]["senses"][0].update(note="也可當代名詞用(少見)"), "W7c", "mein")
        res = run(lambda a: a["mein"]["senses"][0].update(note="接 Dativ，如 mit meinem Freund"))
        self.assertEqual(res["counts"]["WARN"], 0, res["warns"])

    def test_w8(self):
        self.w(lambda a: a["Haus"].update(emoji="🍎"), "W8a", "Haus")
        self.w(lambda a: a["Plan"].update(emoji="🏠"), "W8a", "Plan")
        self.w(lambda a: a["Haus"].update(emoji="🇩🇪"), "W8b", "Haus")
        self.assertNoRule(run(lambda a: a["Haus"].update(emoji="🍎"), used_emoji=None), "W8a", "warns")

    def test_w8_same_concept_shared(self):
        """essen／Essen 這種只差大小寫的字可以共用 emoji。"""
        rnd = {"round": "T9003", "words": [{"seq": 1, "word": "Essen", "level": "A1", "given": {}, "hints": {"pos": ["n."]}},
                                            {"seq": 2, "word": "essen", "level": "A1", "given": {}, "hints": {"pos": ["v."]}}]}
        out = [{"word": "Essen", "senses": [{"pos": "n.", "zh": ["食物"], "gender": ["n"], "plural": "Essen"}], "topics": ["飲食"], "emoji": "🍽️", "image_query": "meal"},
               {"word": "essen", "senses": [{"pos": "v.", "zh": ["吃"], "forms": {"pres3": "isst", "pret": "aß", "perf": "hat gegessen"}}], "topics": ["飲食"], "emoji": "🍽️", "image_query": "eating"}]
        res = D.check_file(out, [], rnd, make_ctx())
        self.assertEqual((res["counts"]["ERROR"], res["counts"]["WARN"]), (0, 0), res["warns"])

    def test_w9(self):
        self.w(lambda a: a["anfangen"]["senses"][0].update(gov="mitt + Dat"), "W9a", "anfangen")
        self.w(lambda a: a["anfangen"]["senses"][0].pop("gov"), "W9b", "anfangen")

    def test_info(self):
        res = run(lambda a: a["Stadtplan"]["senses"][0].update(parts=["Stadt", "Planz"]))
        self.assertRule(res, "I1", "Stadtplan", "info")
        res = run(lambda a: a["Haus"]["senses"][0].update(zh=["房屋"]))
        self.assertRule(res, "I2", "Haus", "info")
        res = run(rnd_mut=lambda r: r["Haus"]["hints"].update(zh_hints=["（zu Hause sein）", "（das Haus）房子"]))
        self.assertEqual(res["counts"]["INFO"], 0, res["info"])   # 德文搭配的括號不算漏收
        self.assertEqual(res["counts"]["ERROR"], 0)


class TestRulesFile(Base):
    def rules_with(self, rid, level):
        r = D.Rules(RULES)
        r.rules[rid] = dict(r.rules[rid], level=level)
        return r

    def test_level_comes_from_rules_file(self):
        mut = lambda a: a["anfangen"]["senses"][0]["forms"].update(pres3="anfängt")   # noqa: E731
        self.assertEqual(run(mut, rnd_mut=lambda r: r["anfangen"]["given"]["forms"].pop("pres3"))["gate"], "FAIL")
        res = run(mut, rnd_mut=lambda r: r["anfangen"]["given"]["forms"].pop("pres3"), rules=self.rules_with("S13a", "WARN"))
        self.assertEqual(res["gate"], "PASS")
        self.assertRule(res, "S13a", "anfangen", "warns")
        res = run(mut, rnd_mut=lambda r: r["anfangen"]["given"]["forms"].pop("pres3"), rules=self.rules_with("S13a", "OFF"))
        self.assertEqual(res["counts"], {"ERROR": 0, "WARN": 0, "INFO": 0, "respond": 0})

    def test_rules_file_shape(self):
        d = load(RULES)
        ids = [r["id"] for r in d["rules"]]
        self.assertEqual(len(ids), len(set(ids)))
        groups = {r["group"] for r in d["rules"]}
        for g in [f"S{i}" for i in range(1, 15)] + ["L"] + [f"W{i}" for i in range(1, 10)]:
            self.assertIn(g, groups)
        respond = {r["group"] for r in d["rules"] if r.get("respond")}
        self.assertEqual(respond, {"W1", "W2", "W3", "W4", "W5", "W6", "W9"})   # 形態類 WARN

    def test_signature(self):
        mut = lambda a: a["Haus"]["senses"][0].update(plural="Hause")   # noqa: E731
        a, b = run(mut), run(mut)
        self.assertEqual(a["signature"], b["signature"])
        self.assertEqual(len(a["signature"]), 16)
        self.assertNotEqual(a["signature"], run(lambda x: x["Haus"]["senses"][0].update(gender=["m"]))["signature"])


class TestAnswers(Base):
    ANS = {"Haus": {"gender": ["n"], "plural": "Häuser"},
           "anfangen": {"sep": "an", "forms": {"pres3": "fängt an", "pret": "fing an", "perf": "hat angefangen"}},
           "Lehrer": {"gender": ["m"], "plural": "Lehrer", "fem": "Lehrerin"},
           "beeilen": {"forms": {"pres3": "beeilt", "pret": "beeilte", "perf": "hat beeilt"}, "refl_use": "only"}}

    def test_all_correct(self):
        res = D.check_answers(copy.deepcopy(BASE_A), self.ANS, [r["word"] for r in BASE_ROUND["words"]])
        self.assertEqual(res["words"], 4)
        self.assertEqual(res["groups"]["全部欄位"]["wrong"], 0)
        self.assertEqual(res["groups"]["主指標合計"]["total"], 2 + 2 + 6)
        self.assertEqual(res["wrong"], [])

    def test_wrong_missing_and_first_sense(self):
        out = {e["word"]: e for e in copy.deepcopy(BASE_A)}
        out["Haus"]["senses"][0]["gender"] = ["m"]                       # 冠詞錯
        out["anfangen"]["senses"][0]["forms"]["pret"] = "fangte an"      # 三態錯一格
        out["Lehrer"]["senses"].insert(0, {"pos": "n.", "zh": ["教練"], "gender": ["f"], "plural": "Lehrern"})   # 答案只在第二個義項
        out["beeilen"] = {"word": "beeilen", "error": "不會"}            # 沒輸出
        res = D.check_answers(list(out.values()), self.ANS)
        g = res["groups"]
        self.assertEqual((g["冠詞（gender）"]["wrong"], g["冠詞（gender）"]["total"]), (1, 2))
        self.assertEqual(g["冠詞（gender）"]["rate"], 0.5)
        self.assertEqual(g["冠詞（gender）"]["wrong_first"], 2)          # Lehrer 第一個義項不符
        self.assertEqual(g["複數（plural）"]["wrong"], 0)
        self.assertEqual(g["複數（plural）"]["wrong_first"], 1)
        self.assertEqual((g["三態（forms 三格）"]["wrong"], g["三態（forms 三格）"]["unscored"]), (1, 3))
        self.assertEqual(g["三態（forms 三格）"]["rate"], round(1 / 3, 4))
        self.assertEqual(g["三態（forms 三格）"]["rate_all"], round(4 / 6, 4))    # 沒評到的 3 格算錯
        self.assertEqual(res["unscored_words"], {"beeilen": "error"})
        self.assertEqual(res["verbs"], {"total": 2, "scored": 1, "any_wrong": 1, "rate": 1.0, "rate_all": 1.0})
        self.assertTrue(res["eligible"])                 # {word,error} 不算缺筆，但那幾格算錯
        self.assertEqual({(x["word"], x["field"]) for x in res["wrong"]}, {("Haus", "gender"), ("anfangen", "forms.pret")})

    def test_same_function_as_lock(self):
        """對答案與鎖定是同一支函式：把答案當 given 放進輪次檔，L 的結果要一樣。"""
        mut = lambda a: a["Haus"]["senses"][0].update(gender=["m"])   # noqa: E731
        res = run(mut)
        out = copy.deepcopy(BASE_A)
        mut({e["word"]: e for e in out})
        ans = D.check_answers(out, {"Haus": BASE_ROUND["words"][0]["given"]})
        self.assertEqual({f["path"] for f in res["errors"] if f["rule"] == "L"}, {"given." + x["field"] for x in ans["wrong"]})


def synth_from_sample(rnd, answers):
    """用樣本輪次檔＋答案檔合成一份「全對」的輸出（沒有答案的字照 hints.pos 給最小的義項）。"""
    out = []
    for r in rnd["words"]:
        w, ans = r["word"], copy.deepcopy(answers.get(r["word"], {}))
        pos = r["hints"]["pos"][0]
        s = {"pos": pos, "zh": ["測試"]}
        if pos == "n.":
            s.update(gender=ans.get("gender", ["m"]), plural=ans.get("plural"))
            if "fem" in ans:
                s["fem"] = ans["fem"]
        elif pos == "v.":
            s["forms"] = ans.get("forms", {"pres3": "macht", "pret": "machte", "perf": "hat gemacht"})
            if "sep" in ans:
                s["sep"] = ans["sep"]
            if "refl_use" in ans:
                s["refl"] = "akk"
        elif pos == "adj.":
            s.update(comp=None, sup=None)
        elif pos == "prep.":
            s["case"] = ["Dat"]
        out.append({"word": w, "senses": [s], "topics": ["抽象概念與其他"], "emoji": None, "image_query": None})
    return out


@unittest.skipUnless(os.path.exists(SAMPLE), "找不到 de_sample_100.json")
class TestSample(Base):
    def setUp(self):
        self.rnd = load(SAMPLE)
        self.answers = load(ANSWERS)["answers"] if os.path.exists(ANSWERS) else {}

    # 公開 repo 的測試不寫死樣本裡哪個字的答案是什麼：執行時從答案檔挑字、算出一個一定錯的值。
    # 三個挑字函式各自獨立，只挑「做得出錯值」的字；挑不到就用斷言說明少了哪個測試條件。
    def _first(self, cands, need):
        self.assertTrue(cands, "答案檔裡找不到適合的字：" + need)
        return cands[0]

    def pick_gender_noun(self, order, min_len=1, exclude=()):
        """有性別答案、而且還有沒用到的性別可以當錯值的名詞。"""
        return self._first([w for w in order if w not in exclude and len(w) >= min_len
                            and isinstance(self.answers.get(w, {}).get("gender"), list)
                            and 0 < len(self.answers[w]["gender"]) < 3], "有可改錯的性別")

    def pick_plural_noun(self, order, exclude=()):
        """複數答案是非空字串（null＝沒有複數，不能拿來加字尾）的名詞。"""
        return self._first([w for w in order if w not in exclude
                            and isinstance(self.answers.get(w, {}).get("plural"), str)
                            and self.answers[w]["plural"]], "複數是字串")

    def pick_perf_verb(self, order):
        """完成式以 hat 或 ist 開頭、可以換助動詞的動詞（forms 可能是 null 或不是物件，先確認）。"""
        def perf(w):
            f = (self.answers.get(w) or {}).get("forms")
            return f.get("perf") if isinstance(f, dict) else None
        return self._first([w for w in order if isinstance(perf(w), str) and perf(w).startswith(("hat ", "ist "))],
                           "完成式以 hat 或 ist 開頭")

    def wrong_gender(self, w):
        return next(g for g in ("m", "f", "n") if g not in self.answers[w]["gender"])

    def wrong_perf(self, w):
        p = self.answers[w]["forms"]["perf"]
        return ("ist " + p[4:]) if p.startswith("hat ") else ("hat " + p[4:])

    def test_pickers_skip_unusable(self):
        """合成資料（不用答案檔）：挑字函式跳過做不出錯值的字；沒有可用的字時是清楚的斷言，不是當掉。"""
        self.answers = {"Aa": {"gender": ["m", "f", "n"], "plural": None},
                        "Bb": {"gender": ["f"], "plural": "Bbs"},
                        "bb": {"forms": None}, "cc": {"forms": {"perf": None}}, "dd": {"forms": {"perf": "ist gedd"}}}
        order = ["Aa", "Bb", "bb", "cc", "dd"]                  # bb、cc 排在有效的 dd 前面
        self.assertEqual(self.pick_gender_noun(order), "Bb")
        self.assertEqual(self.pick_plural_noun(order), "Bb")
        self.assertEqual(self.pick_perf_verb(order), "dd")
        self.assertEqual(self.wrong_perf("dd"), "hat gedd")
        with self.assertRaisesRegex(AssertionError, "複數是字串"):
            self.pick_plural_noun(order, exclude=("Bb",))

    def test_sample_structure_and_truncation(self):
        out = synth_from_sample(self.rnd, self.answers)
        ctx = make_ctx(index=None, given_index=None, used_emoji=None)
        res = D.check_file(out, [], self.rnd, ctx)
        self.assertEqual((res["expected"], res["got"]), (100, 100))
        self.assertEqual(res["counts"]["ERROR"], 0, res["errors"][:5])
        self.assertEqual(len(res["stats"]["bands"]), 4)
        res = D.check_file(out[:60], [], self.rnd, make_ctx(attempt=3, index=None, given_index=None, used_emoji=None))
        self.assertTrue(res["truncated"])
        self.assertEqual(len(res["pending"]), 40)
        self.assertEqual(res["missing_ratio"], 0.4)      # 超過 10% 要不要短暫停由總管判斷

    @unittest.skipUnless(os.path.exists(ANSWERS), "沒有答案檔（答案檔不進公開 repo）")
    def test_sample_answers(self):
        out = synth_from_sample(self.rnd, self.answers)
        order = [r["word"] for r in self.rnd["words"]]
        res = D.check_answers(out, self.answers, order)
        self.assertEqual(res["words"], 78)
        self.assertEqual(res["groups"]["全部欄位"]["wrong"], 0, res["wrong"][:5])
        self.assertEqual(res["fields"]["gender"]["total"], 53)
        self.assertEqual(res["fields"]["plural"]["total"], 53)
        self.assertEqual(res["fields"]["forms.pret"]["total"], 25)
        self.assertEqual(res["verbs"]["total"], 25)
        by = {e["word"]: e for e in out}
        gw = self.pick_gender_noun(order)
        pw = self.pick_plural_noun(order, exclude=(gw,))
        vw = self.pick_perf_verb(order)
        by[gw]["senses"][0]["gender"] = [self.wrong_gender(gw)]
        by[vw]["senses"][0]["forms"]["perf"] = self.wrong_perf(vw)
        by[pw]["senses"][0]["plural"] = self.answers[pw]["plural"] + "x"
        res = D.check_answers(out, self.answers, order)
        self.assertEqual(res["groups"]["主指標合計"]["wrong"], 3)
        self.assertEqual(res["groups"]["冠詞（gender）"]["rate"], round(1 / 53, 4))
        self.assertEqual(sum(b["wrong"] for b in res["bands"]), 3)
        self.assertEqual([(b["from"], b["to"]) for b in res["bands"]], [(1, 25), (26, 50), (51, 75), (76, 100)])
        self.assertEqual(sum(b["words"] for b in res["bands"]), 78)

    @unittest.skipUnless(os.path.exists(ANSWERS), "沒有答案檔（答案檔不進公開 repo）")
    def test_cli_answers_do_not_print_answers(self):
        """answers 子命令預設不把答案印到畫面（公開 repo 的執行紀錄誰都看得到）。"""
        out = synth_from_sample(self.rnd, self.answers)
        order = [r["word"] for r in self.rnd["words"]]
        hw = self.pick_gender_noun(order, min_len=7)        # 長一點的字：不會碰巧出現在統計輸出裡
        {e["word"]: e for e in out}[hw]["senses"][0]["gender"] = [self.wrong_gender(hw)]
        with tempfile.TemporaryDirectory() as d:
            p, j, m = (os.path.join(d, x) for x in ("o.json", "r.json", "r.md"))
            write(p, json.dumps(out, ensure_ascii=False))
            cmd = [sys.executable, "-I", os.path.join(SCRIPTS, "de_check_word.py"), "answers", p, ANSWERS, "--round", SAMPLE, "--json", j, "--out", m]
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn(hw, r.stdout)
            self.assertIn("冠詞", r.stdout)
            self.assertIn(hw, read(m))
            self.assertEqual(load(j)["wrong"][0]["word"], hw)
            r = subprocess.run(cmd + ["--print"], capture_output=True, text=True, encoding="utf-8")
            self.assertIn(hw, r.stdout)


class TestRobust(Base):
    def test_never_crashes_on_wrong_types(self):
        """把基準檔每個位置輪流換成各種型態：檢查程式只能回報，不能當掉（總管靠它判斷）。"""
        junk = [None, 0, 1.5, "", "x", True, False, [], ["x"], [None], {}, {"a": 1}, [[]], "sich", "der die/das",
                " ", "\t\n", " x ", "a b", "\ud800", "-", "+ ", [" "], {"pres3": " ", "pret": "", "perf": "hat"}]
        ctx = make_ctx()

        def paths(o, pre=()):
            if isinstance(o, dict):
                for k, v in o.items():
                    yield pre + (k,)
                    yield from paths(v, pre + (k,))
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    yield pre + (i,)
                    yield from paths(v, pre + (i,))

        n = 0
        for ei, entry in enumerate(BASE_A):
            for path in paths(entry):
                for j in junk:
                    out = copy.deepcopy(BASE_A)
                    o = out[ei]
                    for k in path[:-1]:
                        o = o[k]
                    o[path[-1]] = j
                    for stage in ("A", "F"):
                        res = D.check_file(out, [], BASE_ROUND, D.Ctx(ctx.rules, stage, 1, ctx.paradigm, ctx.index, ctx.given_index, ctx.used_emoji))
                        self.assertNotIn("X0", res["stats"]["by_rule"], (path, j))   # 保險絲不能被用到
                        D.render_check(res, "x").encode("utf-8")
                        json.dumps(res, ensure_ascii=False).encode("utf-8")
                    a = D.check_answers(out, {r["word"]: r["given"] for r in BASE_ROUND["words"] if r["given"]})
                    "".join(D.render_answers(a, "x")).encode("utf-8")
                    n += 1
        self.assertGreater(n, 3000)

    def test_weird_top_level(self):
        for out in ([None], [[]], [{}], [{"word": None}], [{"word": "Haus"}], [{"word": "Haus", "senses": None}], [1, "x"], []):
            res = D.check_file(out, [], BASE_ROUND, make_ctx())
            self.assertEqual(res["gate"], "FAIL")
            D.render_check(res, "x")
            self.assertEqual(D.check_answers(out, {"Haus": {"gender": ["n"]}})["groups"]["全部欄位"]["rate_all"], 1.0)


class TestReviewFixes(Base):
    """ChatGPT 審查（D0013）指出的問題，各留一個回歸測試。"""

    def mini(self, word, sense, hints_pos, given=None):
        rnd = {"round": "T9004", "words": [{"seq": 1, "word": word, "level": "A1", "given": given or {}, "hints": {"pos": [hints_pos]}}]}
        out = [{"word": word, "senses": [dict({"pos": hints_pos, "zh": ["測試"]}, **sense)], "topics": ["日常生活"], "emoji": None, "image_query": None}]
        return D.check_file(out, [], rnd, make_ctx())

    def test_blank_string_does_not_crash(self):
        """P1-2：pres3 只有空白時要正常回報，不能在寫報告前當掉。"""
        res = run(lambda a: a["anfangen"]["senses"][0]["forms"].update(pres3=" "))
        self.assertRule(res, "S5c", "anfangen")
        self.assertNotIn("X0", rules_of(res))
        raw = read(os.path.join(FIX, "T9001A.json"))
        with tempfile.TemporaryDirectory() as d:
            for name, text, rule in (("space", raw.replace('"pres3":"fängt an"', '"pres3":" "'), "S5c"),
                                     ("surrogate_word", raw.replace('"word":"Haus"', '"word":"\\ud800"'), "S1a"),
                                     ("surrogate_zh", raw.replace('"zh":["房子","家"]', '"zh":["房\\udc00子"]'), "S1a")):
                p, j, m = (os.path.join(d, name + x) for x in (".json", ".r.json", ".md"))
                write(p, text)
                r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "de_check_word.py"), "check", p,
                                    os.path.join(FIX, "word", "T9001.json"), "--stage", "A", "--paradigm", PARADIGM, "--json", j, "--out", m],
                                   capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 1, (name, r.stderr))
                self.assertEqual(r.stderr, "", name)
                self.assertIn(rule, {f["rule"] for f in load(j)["errors"]}, name)
                self.assertIn("**FAIL**", read(m), name)

    def test_internal_error_is_reported_not_raised(self):
        """最後一道保險：某個詞條讓檢查程式出錯，照樣產出報告並擋關（X0）。"""
        orig = D.check_sense

        def boom(rep, idx, rec, si, s, topics=None):
            if rec["word"] == "gut":
                raise RuntimeError("測試用的錯")
            return orig(rep, idx, rec, si, s, topics)
        D.check_sense = boom
        try:
            res = run()
        finally:
            D.check_sense = orig
        self.only(res, "X0", "gut")
        self.assertEqual(res["gate"], "FAIL")
        D.render_check(res, "x")

    def test_answers_coverage_and_eligibility(self):
        """P1-3：缺答、重複、語法錯誤不能得到 0% 還進排名。"""
        ans = {"Haus": {"gender": ["n"]}, "Plan": {"gender": ["m"]}}
        haus = {"word": "Haus", "senses": [{"pos": "n.", "zh": ["x"], "gender": ["n"], "plural": None}]}
        res = D.check_answers([haus], ans, ["Haus", "Plan"])
        t = res["groups"]["全部欄位"]
        self.assertEqual((t["total"], t["unscored"], t["wrong"], t["rate"], t["rate_all"]), (2, 1, 0, 0.0, 0.5))
        self.assertEqual((res["coverage"], res["words_scored"], res["eligible"]), (0.5, 1, False))
        self.assertEqual(res["absent_words"], ["Plan"])
        self.assertEqual(res["unscored_words"], {"Plan": "missing"})
        dup = [{"word": "Haus", "senses": [{"pos": "n.", "zh": ["x"], "gender": ["m"], "plural": None}]}, haus]
        res = D.check_answers(dup, {"Haus": {"gender": ["n"]}})
        self.assertEqual((res["eligible"], res["unscored_words"], res["groups"]["全部欄位"]["rate_all"]), (False, {"Haus": "duplicate"}, 1.0))
        res = D.check_answers([haus], {"Haus": {"gender": ["n"]}}, syntax_bad=[("Plan", 3, "x")], meta={"whole_ok": False, "error": "x", "cut_tail": False})
        self.assertFalse(res["eligible"])
        self.assertEqual(len(res["ineligible_reasons"]), 2)
        full = D.check_answers([haus], {"Haus": {"gender": ["n"]}}, ["Haus"])
        self.assertEqual((full["eligible"], full["coverage"]), (True, 1.0))

    def test_answers_extra_values(self):
        """多報：答案的值有出現，但同詞性還有別的值。L 算對，extra 另外記。"""
        ans = {"Haus": {"gender": ["n"], "plural": "Häuser"}}
        out = [{"word": "Haus", "senses": [{"pos": "n.", "zh": ["x"], "gender": ["n", "f"], "plural": "Häuser"},
                                           {"pos": "n.", "zh": ["y"], "gender": ["n"], "plural": "Hause"}]}]
        res = D.check_answers(out, ans)
        self.assertEqual((res["fields"]["gender"]["wrong"], res["fields"]["gender"]["extra"]), (0, 1))
        self.assertEqual((res["fields"]["plural"]["wrong"], res["fields"]["plural"]["extra"]), (0, 1))
        out[0]["senses"][0]["gender"] = ["n"]
        out[0]["senses"][1]["plural"] = None             # 不可數的義項寫 null 不算多報
        res = D.check_answers(out, ans)
        self.assertEqual((res["fields"]["gender"]["extra"], res["fields"]["plural"]["extra"]), (0, 0))

    def test_answers_cli_reports_invalid_output(self):
        raw = read(os.path.join(FIX, "T9001A.json"))
        ans = {"round": "T9001", "answers": {"Haus": {"gender": ["n"], "plural": "Häuser"}, "Plan": {"gender": ["m"], "plural": "Pläne"}}}
        with tempfile.TemporaryDirectory() as d:
            a, p = os.path.join(d, "ans.json"), os.path.join(d, "o.json")
            write(a, json.dumps(ans, ensure_ascii=False))
            base = [sys.executable, "-I", os.path.join(SCRIPTS, "de_check_word.py"), "answers", p, a, "--round", os.path.join(FIX, "word", "T9001.json")]
            write(p, raw)
            r = subprocess.run(base, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("**符合**", r.stdout)
            self.assertNotIn("Häuser", r.stdout)
            write(p, raw.replace('"word":"Plan","senses":[', '"word":"Plan","senses":[[', 1))   # Plan 那一行壞掉
            r = subprocess.run(base, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("**不符合**", r.stdout)
            self.assertIn("語法錯誤 1 筆", r.stdout)
            self.assertEqual(subprocess.run(base + ["--band", "0"], capture_output=True, text=True, encoding="utf-8").returncode, 2)
        with self.assertRaises(D.Fatal):
            D.check_answers([], {"Haus": {"gender": ["n"]}}, None, 0)

    # --- 獨立複驗（D0016）指出的三項 ---

    def test_answers_rank_counts_extra(self):
        """D0016 第 1 項：多報不能在排名用的數字拿到 0%。rate_rank＝（錯＋多報＋沒評到）／全部格數。"""
        ans = TestAnswers.ANS
        order = [r["word"] for r in BASE_ROUND["words"]]
        clean = D.check_answers(copy.deepcopy(BASE_A), ans, order)
        self.assertEqual({c["rate_rank"] for c in clean["groups"].values()}, {0.0})
        out = {e["word"]: e for e in copy.deepcopy(BASE_A)}
        out["Haus"]["senses"][0]["gender"] = ["m", "f", "n"]              # 性別全寫
        more = copy.deepcopy(out["anfangen"]["senses"][0])
        more["forms"] = {k: v + "x" for k, v in more["forms"].items()}    # 多一個三態都不同的義項
        out["anfangen"]["senses"].append(more)
        out["beeilen"] = {"word": "beeilen", "error": "不會"}             # 3 格三態沒評到
        res = D.check_answers(list(out.values()), ans, order, 2)
        g = res["groups"]
        self.assertTrue(res["eligible"])
        c = g["冠詞（gender）"]
        self.assertEqual((c["total"], c["wrong"], c["extra"], c["rate_all"], c["rate_rank"]), (2, 0, 1, 0.0, 0.5))
        c = g["三態（forms 三格）"]
        self.assertEqual((c["total"], c["wrong"], c["extra"], c["unscored"], c["rate_all"], c["rate_rank"]), (6, 0, 3, 3, 0.5, 1.0))
        t = g["全部欄位"]
        self.assertEqual(t["rate_rank"], round((t["wrong"] + t["extra"] + t["unscored"]) / t["total"], 4))
        self.assertGreater(t["rate_rank"], t["rate_all"])
        first = res["bands"][0]                                           # 第 1～2 個字：Haus、anfangen
        self.assertEqual((first["words"], first["wrong"], first["extra"], first["rate_all"]), (2, 0, 4, 0.0))
        self.assertEqual(first["rate_rank"], round(4 / first["cells"], 4))
        self.assertEqual(sum(b["extra"] for b in res["bands"]), t["extra"])
        summary, _ = D.render_answers(res, "x")
        self.assertIn("排名用", summary)
        # 型態不對的值也算多報，不能靠寫成陣列躲掉
        out = {e["word"]: e for e in copy.deepcopy(BASE_A)}
        out["Haus"]["senses"].append(dict(out["Haus"]["senses"][0], plural=["Häuser", "Hause"], gender="n"))
        res = D.check_answers(list(out.values()), ans, order)
        self.assertEqual((res["fields"]["plural"]["extra"], res["fields"]["gender"]["extra"]), (1, 1))

    # --- ChatGPT 複驗（D0018）指出的四項 ---

    def test_answers_refl_only_and_bad_forms_count_as_extra(self):
        """D0018：只能反身的動詞多一個非反身義項、整個 forms 寫成陣列放在正確義項旁，都不能拿 0%。"""
        ans, order = TestAnswers.ANS, [r["word"] for r in BASE_ROUND["words"]]
        self.assertEqual(ans["beeilen"]["refl_use"], "only")

        def score(mut):
            out = {e["word"]: e for e in copy.deepcopy(BASE_A)}
            mut(out)
            return D.check_answers(list(out.values()), ans, order)

        def add_sense(word, **change):
            def mut(out):
                s = copy.deepcopy(out[word]["senses"][0])
                for k, v in change.items():
                    if v is DROP:
                        s.pop(k, None)
                    else:
                        s[k] = v
                out[word]["senses"].append(s)
            return mut

        DROP = object()
        for name, mut in (("沒有 refl 的義項", add_sense("beeilen", refl=DROP)), ("refl_optional 的義項", add_sense("beeilen", refl_optional=True))):
            c = score(mut)["fields"]["refl_use"]
            self.assertEqual((c["total"], c["wrong"], c["extra"], c["rate_all"], c["rate_rank"]), (1, 0, 1, 0.0, 1.0), name)
        c = score(add_sense("beeilen"))["fields"]["refl_use"]            # 一樣是反身的第二個義項不算
        self.assertEqual((c["wrong"], c["extra"], c["rate_rank"]), (0, 0, 0.0))
        for bad in (["fängt an", "fing an", "hat angefangen"], "fängt an"):
            f = score(add_sense("anfangen", forms=bad))["fields"]
            self.assertEqual([(f[k]["wrong"], f[k]["extra"]) for k in ("forms.pres3", "forms.pret", "forms.perf")], [(0, 1)] * 3, bad)
        f = score(add_sense("anfangen", forms=None))["fields"]             # null 照舊不算
        self.assertEqual(f["forms.pres3"]["extra"], 0)

    def test_array_boundaries_only_at_ends(self):
        """D0018：兩個陣列接在一起、收尾的 ] 後面又接東西、連續兩個逗號，都不算截斷，第 3 次也要擋關。"""
        lines = read(os.path.join(FIX, "T9001A.json")).split("\n")       # lines[0] 是 [，lines[1..18] 一行一筆
        cut = '{"word":"mit","sens'
        cases = {
            "中間夾 ] 與 [": lines[:4] + ["]", "["] + lines[4:6] + [cut],
            "] 後面接說明文字": lines[:6] + ["]", "以上是前五個字，剩下的下次再給。"],
            "] 後面接半筆": lines[:6] + ["]", cut],
            "連續兩個逗號": lines[:2] + [lines[2] + ","] + lines[3:6] + [cut],
            "中間又出現開頭的 [": lines[:4] + ["["] + lines[4:6] + [cut],
            # D0020：最後一行壞掉，但不是寫到一半
            "最後一筆連續兩個逗號": lines[:5] + [lines[5] + ","],
            "最後一筆連續三個逗號": lines[:5] + [lines[5] + ",,"],
            "] 和說明在同一行": lines[:6] + ["] 其餘省略"],
            "] 和半筆在同一行": lines[:6] + ["]" + cut],
            # D0022：換個寫法的假中斷，以及只到前段時的外層首行
            "兩個逗號中間有空白": lines[:5] + [lines[5] + " ,"],
            "單獨一行逗號": lines[:6] + [","],
            "] 接在最後一筆的同一行": lines[:5] + [lines[5][:-1] + "] 其餘省略"],
            "最後一筆後面直接接說明": lines[:5] + [lines[5] + " 其餘省略"],
            "外層有重複的鍵": ['{"words":0,"words":['] + lines[1:6] + [cut],
            "外層語法錯誤": ['{"round":???,"words":['] + lines[1:6] + [cut],
            "外層有 NaN": ['{"round":NaN,"words":['] + lines[1:6] + [cut],
            "外層有孤立代理字元": ['{"round":"\\ud800","words":['] + lines[1:6] + [cut],
            "半筆裡有 NaN": lines[:6] + ['{"word":"mit","seq":NaN,"sens'],
            # D0024：首行最後開著的陣列不是 words；JSON 不允許的空白
            "首行開的是 meta 陣列＋半筆": ['{"words":[],"meta":['] + lines[1:6] + [cut],
            "首行開的是 meta 陣列": ['{"words":[],"meta":['] + lines[1:6],
            "首行 words 出現在巢狀裡": ['{"meta":{"words":['] + lines[1:6] + [cut],
            "行首有不換行空白": lines[:3] + ["\u00a0" + lines[3]] + lines[4:6] + [cut],
            "檔案開頭有不換行空白": ["\u00a0["] + lines[1:6] + [cut],
            "半筆裡有溢位的數字": lines[:6] + ['{"word":"mit","seq":1e400,"sens'],
        }
        keep = {                                                          # 照舊收前 5 筆的
            "最後一行是純說明文字": lines[:6] + ["…其餘省略"],
            "半筆停在沒寫完的字串裡": lines[:6] + ['{"word":"mit","senses":[{"zh":["仍在寫,,'],
            "包裝的值裡有大括號": ['{"round":"{T9001}","words":['] + lines[1:6] + [cut],
            "包裝裡 words 前面有別的陣列": ['{"meta":[],"words":['] + lines[1:6] + [cut],
            "BOM 與 Markdown 圍欄": ["\ufeff```json"] + lines[:6] + [cut],
            "行尾有空格與 Tab": [x + " \t" for x in lines[:6]] + [cut],
            "CRLF 換行": None,
        }
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.json")
            write(p, "\n".join(lines[:6] + [cut]))                        # 對照：乾淨的檔尾中斷，第 3 次照收前 5 筆
            res = run_file(p, attempt=3)
            self.assertEqual((res["gate"], res["got"], res["truncated"], len(res["pending"])), ("PASS", 5, True, 13))
            for name, body in keep.items():
                write(p, "\r\n".join(lines[:6] + [cut]) if body is None else "\n".join(body))
                res = run_file(p, attempt=3)
                self.assertEqual((res["gate"], res["got"], res["truncated"], len(res["pending"])), ("PASS", 5, True, 13), name)
                self.assertEqual(run_file(p, attempt=1)["gate"], "FAIL", name)
            for name, body in cases.items():
                write(p, "\n".join(body))
                for attempt in (1, 3):
                    res = run_file(p, attempt=attempt)
                    self.assertEqual((res["gate"], res["pending"], res["truncated"]), ("FAIL", [], False), (name, attempt))
                    self.assertRule(res, "S1a")

    def test_only_closing_bracket_missing(self):
        """D0018：字全部到齊、每行完整、只少收尾的 ]，到了會收前段的那一次要照收；其他情況照舊擋關。"""
        lines = read(os.path.join(FIX, "T9001A.json")).split("\n")
        full = lines[:19]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.json")
            wrapped = ['{"round":"T9001","words":['] + full[1:]
            braces = ['{"round":"{T9001}","words":['] + full[1:]
            for name, body in (("最後一筆沒有逗號", full), ("最後一筆有逗號", full[:18] + [full[18] + ","]), ("words 包裝少 ]}", wrapped),
                               ("包裝的值裡有大括號", braces)):
                write(p, "\n".join(body))
                res = run_file(p, attempt=3)
                self.assertEqual((res["gate"], res["got"], res["pending"], res["truncated"], res["missing_ratio"]), ("PASS", 18, [], False, 0), name)
                self.assertEqual(res["errors"], [], name)
                self.assertRule(res, "S1t", "(整體)", level="info")
                for stage, attempt in (("A", 1), ("A", 2), ("F", 3)):
                    res = run_file(p, stage=stage, attempt=attempt)
                    self.assertEqual(res["gate"], "FAIL", (name, stage, attempt))
                    self.assertRule(res, "S1a")
                    self.assertNoRule(res, "S1t", level="info")
            still_bad = {
                "最後一筆是重複的鍵": full[:18] + ['{"word":"und","emoji":null,"emoji":null,"senses":[]}'],
                "兩筆對調": [full[0], full[2], full[1]] + full[3:],
                "多一個不在輪次檔的字": full[:18] + [full[18] + ",", '{"word":"Extra","error":"x"}'],
                "同一個字兩次": full[:18] + [full[18] + ",", full[18]],
                "內容有錯": [x.replace('"plural":"Häuser"', '"plural":""') for x in full],
                # D0020：補上收尾後整份仍然不能嚴格解析的，不能當成只少收尾
                "外層有重複的鍵": ['{"words": 0, "words":['] + full[1:],
                "外層語法錯誤": ['{"round": ???, "words":['] + full[1:],
                "最後一筆連續兩個逗號": full[:18] + [full[18] + ",,"],
                # D0022
                "兩個逗號中間有空白": full[:18] + [full[18] + ", ,"],
                "外層有 NaN": ['{"round":NaN,"words":['] + full[1:],
                "外層有 Infinity": ['{"round":Infinity,"words":['] + full[1:],
                "外層有 -Infinity": ['{"round":-Infinity,"words":['] + full[1:],
                "外層有孤立代理字元": ['{"round":"\\ud800","words":['] + full[1:],
                "外層的鍵有孤立代理字元": ['{"\\ud800":1,"words":['] + full[1:],
                "外層開的是 meta 陣列": ['{"words":[],"meta":['] + full[1:],        # D0024
            }
            for name, body in still_bad.items():
                self.assertNotEqual(body, full, name)
                write(p, "\n".join(body))
                res = run_file(p, attempt=3)
                self.assertEqual((res["gate"], res["pending"]), ("FAIL", []), name)
            for name in [k for k in still_bad if k.startswith(("外層", "最後一筆", "兩個逗號"))]:
                write(p, "\n".join(still_bad[name]))
                res = run_file(p, attempt=3)
                self.assertRule(res, "S1a")
                self.assertNoRule(res, "S1t", level="info")
                self.assertFalse(D.load_output(p)[2]["closable"], name)
            for name, tail in (("檔尾多一個不完整的 UTF-8 位元組", b"\xe4"), ("最後一筆有逗號再接半個字元", b",\n\xe4\xb8")):
                with open(p, "wb") as f:                                  # D0020：字全到，但檔尾的字元被切掉一半
                    f.write("\n".join(full).encode("utf-8") + tail)
                res = run_file(p, attempt=3)
                self.assertEqual((res["gate"], res["got"], res["pending"]), ("FAIL", 18, []), name)
                self.assertRule(res, "S1a")
                self.assertNoRule(res, "S1t", level="info")
            for name, body in (("詞條裡有 NaN", [x.replace('"image_query":"house"', '"image_query":NaN') for x in full]),
                               ("外層有 NaN", ['{"round":NaN,"words":['] + full[1:]),
                               ("外層有孤立代理字元", ['{"round":"\\ud800","words":['] + full[1:]),
                               ("開頭有不換行空白", ["\u00a0["] + full[1:]),                      # D0024
                               ("結尾有不換行空白", full[:18] + [full[18] + "\u00a0"]),
                               ("詞條裡有溢位的數字", [x.replace('"image_query":"house"', '"image_query":1e400') for x in full])):
                closer = "]}" if body[0].startswith("{") else "]"       # D0022：完整的檔案（有收尾）也一樣不是合法的 JSON
                write(p, "\n".join(body + [closer]))
                for attempt in (1, 3):
                    res = run_file(p, attempt=attempt)
                    self.assertEqual((res["gate"], res["parse"]["whole_ok"]), ("FAIL", False), (name, attempt))
                    self.assertRule(res, "S1a")
            p2 = os.path.join(d, "r.json")
            write(p, "\n".join(full))
            r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "de_check_word.py"), "check", p, os.path.join(FIX, "word", "T9001.json"),
                                "--stage", "A", "--attempt", "3", "--paradigm", PARADIGM, "--json", p2], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual((r.returncode, r.stderr, load(p2)["gate"]), (0, "", "PASS"))

    def test_answers_report_is_always_valid_json(self):
        """D0024：輸出裡有溢位的數字（1e400）時，answers 的 JSON 報告也要能用同一個嚴格的解析器讀回來。"""
        raw = read(os.path.join(FIX, "T9001A.json"))
        bad = raw.replace('"pret":"fing an"', '"pret":1e400')
        self.assertNotEqual(bad, raw)
        ans = {"round": "T9001", "answers": TestAnswers.ANS}
        with tempfile.TemporaryDirectory() as d:
            a, p, j, m = (os.path.join(d, x) for x in ("ans.json", "o.json", "r.json", "r.md"))
            write(a, json.dumps(ans, ensure_ascii=False))
            write(p, bad)
            r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "de_check_word.py"), "answers", p, a,
                                "--round", os.path.join(FIX, "word", "T9001.json"), "--json", j, "--out", m],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual((r.returncode, r.stderr), (1, ""))
            res = D.loads(read(j))                                        # 讀得回來
            self.assertFalse(res["eligible"])
            self.assertIn("**不符合**", read(m))
            for text in (read(j), read(m)):
                self.assertNotIn("Infinity", text)
            res = run_file(p, attempt=3)
            self.assertEqual((res["gate"], res["parse"]["whole_ok"]), ("FAIL", False))
            self.assertRule(res, "S1a")
        # 保險：就算結果裡混進不是有限數的浮點數，報告也寫得出來、讀得回來
        back = D.loads(D.dump_report({"got": [float("inf"), float("-inf"), float("nan"), 1.5], "x": {"y": (float("inf"),)}}))
        self.assertEqual(back, {"got": ["inf", "-inf", "nan", 1.5], "x": {"y": ["inf"]}})
        for text in ("[1e400]", "[-1e400]", '{"a": 1E999}'):
            with self.assertRaises(ValueError):
                D.loads(text)
        self.assertEqual(D.loads("[1e300, -2.5, 3]"), [1e300, -2.5, 3])

    def test_answers_unhashable_value_does_not_crash(self):
        """D0016 第 2 項：答對的欄位在同詞性另一個義項是陣列或物件時，answers 不能當掉。"""
        base = copy.deepcopy(BASE_A)
        out = {e["word"]: e for e in base}
        out["Haus"]["senses"].append(dict(out["Haus"]["senses"][0], plural=["Häuser", "Hause"]))
        verb = copy.deepcopy(out["anfangen"]["senses"][0])
        verb["forms"]["pres3"] = {"a": 1}
        out["anfangen"]["senses"].append(verb)
        ans = {"round": "T9001", "answers": {w: TestAnswers.ANS[w] for w in ("Haus", "anfangen")}}
        with tempfile.TemporaryDirectory() as d:
            a, p, j, m = (os.path.join(d, x) for x in ("ans.json", "o.json", "r.json", "r.md"))
            write(a, json.dumps(ans, ensure_ascii=False))
            write(p, "[\n" + ",\n".join(json.dumps(e, ensure_ascii=False) for e in base) + "\n]\n")
            r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "de_check_word.py"), "answers", p, a,
                                "--round", os.path.join(FIX, "word", "T9001.json"), "--json", j, "--out", m],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stderr, "")
            res = load(j)
            self.assertEqual((res["fields"]["plural"]["wrong"], res["fields"]["plural"]["extra"]), (0, 1))
            self.assertEqual((res["fields"]["forms.pres3"]["wrong"], res["fields"]["forms.pres3"]["extra"]), (0, 1))
            self.assertIn("排名用", read(m))

    def test_too_deep_nesting_is_reported_not_raised(self):
        """D0016 第 3 項：巢狀太深（RecursionError）要當成整份不合法（S1a），照樣產出報告。"""
        raw = read(os.path.join(FIX, "T9001A.json"))
        ans = {"round": "T9001", "answers": {"Haus": {"gender": ["n"], "plural": "Häuser"}}}
        script = os.path.join(SCRIPTS, "de_check_word.py")
        rnd = os.path.join(FIX, "word", "T9001.json")
        with tempfile.TemporaryDirectory() as d:
            a, p, j, m = (os.path.join(d, x) for x in ("ans.json", "o.json", "r.json", "r.md"))
            write(a, json.dumps(ans, ensure_ascii=False))
            for name, text in (("one_entry_5000", raw.replace('"image_query":"house"', '"image_query":"house","x":' + "[" * 5000 + "]" * 5000, 1)),
                               ("one_entry_600", raw.replace('"plural":"Häuser"', '"plural":' + "[" * 600 + "]" * 600, 1)),
                               ("whole_file", "[" * 100000)):
                self.assertNotEqual(text, raw, name)
                write(p, text)
                entries, bad, meta = D.load_output(p)
                self.assertEqual((entries, bad, meta["whole_ok"], meta["error"], meta["cut_tail"]), ([], [], False, D.TOO_DEEP, False), name)
                for at in ("1", "3"):                        # 第 3 次也不能當成截斷放行
                    for f in (j, m):
                        if os.path.exists(f):
                            os.remove(f)
                    r = subprocess.run([sys.executable, "-I", script, "check", p, rnd, "--stage", "A", "--attempt", at,
                                        "--paradigm", PARADIGM, "--json", j, "--out", m], capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual((r.returncode, r.stderr), (1, ""), name)
                    res = load(j)
                    self.assertEqual((res["gate"], res["got"], res["pending"]), ("FAIL", 0, []), name)
                    self.assertIn("S1a", {f["rule"] for f in res["errors"]}, name)
                    self.assertIn("**FAIL**", read(m), name)
                os.remove(j)
                r = subprocess.run([sys.executable, "-I", script, "answers", p, a, "--round", rnd, "--json", j],
                                   capture_output=True, text=True, encoding="utf-8")
                self.assertEqual((r.returncode, r.stderr), (1, ""), name)
                self.assertIn("**不符合**", r.stdout, name)
                self.assertEqual((load(j)["eligible"], load(j)["groups"]["全部欄位"]["rate_rank"]), (False, 1.0), name)

    def test_s7_inflected_article(self):
        res = self.mini("Haus", {"gender": ["n"], "plural": "Häuser", "gen": "des Hauses"}, "n.")
        self.only(res, "S7", "Haus")
        self.assertEqual(self.mini("Haus", {"gender": ["n"], "plural": "Häuser", "gen": "Hauses"}, "n.")["counts"]["ERROR"], 0)

    def test_s9a_sharp_s_is_not_ss(self):
        res = self.mini("Maßband", {"gender": ["n"], "plural": "Maßbänder", "parts": ["Maß", "Band"], "parts_form": ["Mass", "band"]}, "n.")
        self.only(res, "S9a", "Maßband")
        res = self.mini("Maßband", {"gender": ["n"], "plural": "Maßbänder", "parts": ["Maß", "Band"], "parts_form": ["Maß", "band"]}, "n.")
        self.assertEqual(res["counts"]["ERROR"], 0)

    def test_s14a_plural_without_letters(self):
        self.only(self.mini("Haus", {"gender": ["n"], "plural": "123"}, "n."), "S14a", "Haus")

    def test_s11_known_traditional_char_outside_big5(self):
        self.assertEqual(self.mini("Haus", {"gender": ["n"], "plural": "Häuser", "zh": ["祢"]}, "n.")["counts"]["ERROR"], 0)
        self.assertRule(self.mini("Haus", {"gender": ["n"], "plural": "Häuser", "zh": ["这"]}, "n."), "S11")

    def test_w2a_real_wrong_participles(self):
        def verb(word, sep, perf):
            return self.mini(word, {"sep": sep, "forms": {"pres3": "x " + sep, "pret": "y " + sep, "perf": perf}}, "v.")
        for word, sep, perf in (("aufgeben", "auf", "hat aufgabt"), ("einfrieren", "ein", "ist einfroren"), ("einschmieren", "ein", "hat einschmiert")):
            self.assertRule(verb(word, sep, perf), "W2a", word, "warns")
        for word, sep, perf in (("aufgeben", "auf", "hat aufgegeben"), ("einfrieren", "ein", "ist eingefroren"), ("angehören", "an", "hat angehört"),
                                ("anprobieren", "an", "hat anprobiert"), ("ausprobieren", "aus", "hat ausprobiert")):
            self.assertNoRule(verb(word, sep, perf), "W2a", "warns")

    def test_w4a_mehr_is_fine(self):
        self.assertEqual(self.mini("viel", {"comp": "mehr", "sup": "am meisten"}, "adj.")["counts"]["WARN"], 0)

    def test_w8a_arm_and_arm_are_different_concepts(self):
        rnd = {"round": "T9005", "words": [{"seq": 1, "word": "Arm", "level": "A1", "given": {}, "hints": {"pos": ["n."]}},
                                            {"seq": 2, "word": "arm", "level": "A1", "given": {}, "hints": {"pos": ["adj."]}}]}
        out = [{"word": "Arm", "senses": [{"pos": "n.", "zh": ["手臂"], "gender": ["m"], "plural": "Arme"}], "topics": ["健康與身體"], "emoji": "💪", "image_query": "arm"},
               {"word": "arm", "senses": [{"pos": "adj.", "zh": ["貧窮的"], "comp": "ärmer", "sup": "am ärmsten"}], "topics": ["社會與法律"], "emoji": "💪", "image_query": None}]
        res = D.check_file(out, [], rnd, make_ctx())
        self.only(res, "W8a", "arm", "warns")
        self.assertTrue(D.same_concept("essen", "Essen") and D.same_concept("Leben", "leben"))
        self.assertFalse(D.same_concept("Arm", "arm") or D.same_concept("Essen", "Essen") or D.same_concept("essen", "Tessen"))


class TestCli(Base):
    def cli(self, *args):
        cmd = [sys.executable, "-I", os.path.join(SCRIPTS, "de_check_word.py"), *args]
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")

    def test_exit_codes_and_outputs(self):
        a, rnd = os.path.join(FIX, "T9001A.json"), os.path.join(FIX, "word", "T9001.json")
        common = ["--paradigm", PARADIGM, "--index", os.path.join(FIX, "de_word_index.json"),
                  "--rounds-dir", os.path.join(FIX, "word"), "--used-emoji", os.path.join(FIX, "de_used_emoji.txt")]
        with tempfile.TemporaryDirectory() as d:
            j, m = os.path.join(d, "r.json"), os.path.join(d, "r.md")
            r = self.cli("check", a, rnd, "--stage", "A", *common, "--json", j, "--out", m)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertEqual(load(j)["gate"], "PASS")
            self.assertIn("**PASS**", read(m))
            bad = os.path.join(d, "bad.json")
            out = copy.deepcopy(BASE_A)
            out[0]["senses"][0]["plural"] = "Hause"
            write(bad, json.dumps(out, ensure_ascii=False))
            self.assertEqual(self.cli("check", bad, rnd, "--stage", "A", *common).returncode, 1)
            self.assertEqual(self.cli("check", bad, rnd, "--stage", "P", *common).returncode, 0)
            self.assertEqual(self.cli("check", a, os.path.join(d, "nope.json"), "--stage", "A").returncode, 2)
            self.assertEqual(self.cli("check", a, rnd, "--stage", "A", "--rules", os.path.join(d, "nope.json")).returncode, 2)


if __name__ == "__main__":
    unittest.main()
