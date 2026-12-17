#!/usr/bin/env python3
"""de_check_example.py 的單元測試（例句管線的 D 檢查）。

執行（在 repo 根目錄）：python3 -I -m unittest tests.test_de_check_example -v
- 基準檔：tests/fixtures/example/E9901.json（輪次檔，合成的 7 字 8 義項 32 句）＋ E9901A.json（全部通過的 A 輸出）。
- 每條規則至少一個不會過的例子；D0207、D0210 的反例都在 TargetTest、LemmaTest、DuplicateTest、RoundFileTest、CliTest。
- tests/fixtures/example/norm_vectors.json 是正規化的合成向量：私有端的比對程式用同一組核對（D0208 R09）。
"""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
import de_check_example as E   # noqa: E402

ROOT = os.path.join(HERE, "..")
FIX = os.path.join(HERE, "fixtures", "example")
ROUND = os.path.join(FIX, "E9901.json")
OUT_A = os.path.join(FIX, "E9901A.json")
RULES_PATH = os.path.join(SCRIPTS, "de_check_rules_example.json")
TOOL = os.path.join(SCRIPTS, "de_check_example.py")


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def dump(p, obj):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


RULES = E.Rules(RULES_PATH)
BASE_ROUND = E.validate_round(load(ROUND))
BASE_A = load(OUT_A)


def run(mutate=None, stage="A", rnd_mutate=None, accepted=None, meta=None, raw_error=None):
    out, rnd = copy.deepcopy(BASE_A), copy.deepcopy(BASE_ROUND)
    if mutate:
        r = mutate(out)
        out = r if isinstance(r, list) else out          # 回傳串列的是「換掉整份」；其他回傳值（pop 等）不管
    if rnd_mutate:
        rnd_mutate(rnd)
    return E.check_file(out, [], rnd, RULES, stage, 1, meta, accepted, raw_error=raw_error)


def ex(out, word, k, j):
    """取 A 輸出裡某一句（可改）。"""
    return next(e for e in out if e["word"] == word)["senses"][k]["examples"][j]


def rules_of(res, level=None):
    items = {"ERROR": res["errors"], "WARN": res["warns"]}.get(level, res["errors"] + res["warns"] + res["info"])
    return {f["rule"] for f in items}


V = {"pos": "v.", "zh": ["x"]}
N = {"pos": "n.", "zh": ["x"]}
AFF = {"pos": "affix", "zh": ["x"]}
AUF_STEHEN = {"pos": "v.", "zh": ["起床"], "sep": "auf", "forms": {"pres3": "steht auf", "pret": "stand auf", "perf": "ist aufgestanden"}}
AUF_MACHEN = {"pos": "v.", "zh": ["打開"], "sep": "auf", "forms": {"pres3": "macht auf", "pret": "machte auf", "perf": "hat aufgemacht"}}
KENNEN = {"pos": "v.", "zh": ["認識"], "sep": "kennen", "forms": {"pres3": "lernt kennen", "pret": "lernte kennen", "perf": "hat kennengelernt"}}


def tf(de, word, form, sense=V, pos_set=None, lemmas=()):
    """回傳 (目標字各段的文字或 None, 規則集合)。"""
    r = E.analyze(de, word, sense, form, list(lemmas), pos_set)
    return ([de[a:b] for a, b in r["target"]] if r["target"] else None), {x for x, _ in r["findings"]}


class BaseTest(unittest.TestCase):
    def test_fixture_passes_all_stages(self):
        for stage, gate in (("A", "PASS"), ("P", "REPORT"), ("F", "PASS")):
            res = run(stage=stage)
            self.assertEqual(res["gate"], gate, res["errors"])
            self.assertEqual(res["counts"]["ERROR"], 0)
            self.assertEqual(res["counts"]["WARN"], 0, res["warns"])
            self.assertEqual(res["signature"], "none")
            self.assertEqual((res["expected_sentences"], res["received_sentences"], res["checked_sentences"]), (32, 32, 32))
            self.assertFalse(res["truncated"])

    def test_rules_registered_both_ways(self):
        with open(TOOL, encoding="utf-8") as f:
            code = f.read()
        used = set(re.findall(r'"(E\d+[a-z]|X0)"', code))
        reg = set(RULES.rules)
        self.assertEqual(used - reg, set(), "程式用到、規則檔沒有登記")
        self.assertEqual(reg - used, set(), "規則檔有、程式沒有用到")
        self.assertNotIn("E9d", reg)                               # D0210 R01：程式不判定第二次用法

    def test_unknown_rule_is_fatal(self):
        rep = E.Report(RULES, "A")
        with self.assertRaises(E.Fatal):
            rep.add("E99", 0, "x", "", "x")

    def test_stats(self):
        st = run()["stats"]
        self.assertEqual(st["per_100_base"], "checked_sentences")
        self.assertEqual(st["len_dist"]["A2"]["長"]["count"], 1)
        self.assertGreater(st["lemmas_bytes"], 0)
        self.assertEqual(st["errors_per_100"], 0.0)
        self.assertEqual(st["bands"][0]["sentences_expected"], 32)
        self.assertEqual(st["bands"][0]["sentences_checked"], 32)

    def test_filewide_errors_not_in_bands(self):
        res = run(lambda o: o + [{"word": "Haus", "senses": []}])
        self.assertEqual(res["stats"]["filewide_errors"], 1)
        self.assertEqual(res["stats"]["bands"][0]["errors"], 0)

    def test_received_vs_checked(self):
        res = run(lambda o: ex(o, "fahren", 0, 0).update(m=True))
        self.assertEqual((res["received_sentences"], res["checked_sentences"]), (32, 31))


class RulesFileTest(unittest.TestCase):
    def bad(self, fn):
        d = load(RULES_PATH)
        fn(d)
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "r.json")
            dump(p, d)
            with self.assertRaises(E.Fatal):
                E.Rules(p)

    def test_rules_file(self):
        self.bad(lambda d: d["rules"].append(dict(d["rules"][0])))              # id 重複
        self.bad(lambda d: d["rules"][0].update(level="FATAL"))
        self.bad(lambda d: d["rules"][0].update(level={"A": "ERROR"}))
        self.bad(lambda d: d["rules"][0].update(respond="yes"))
        self.bad(lambda d: d["params"].update(band=0))
        self.bad(lambda d: d["params"].update(search_limit="20000"))
        self.bad(lambda d: d["params"].update(norm_version=2))
        self.bad(lambda d: d.update(version=None))
        self.bad(lambda d: d.update(rules=[]))


class FormatTest(unittest.TestCase):
    def test_missing_extra_dup_order_nonobject(self):
        self.assertIn("E1b", rules_of(run(lambda o: o[:3] + o[4:])))
        self.assertIn("E1c", rules_of(run(lambda o: o + [{"word": "Haus", "senses": []}])))
        self.assertIn("E1d", rules_of(run(lambda o: o + [copy.deepcopy(o[0])])))
        self.assertIn("E1e", rules_of(run(lambda o: [o[1], o[0]] + o[2:])))
        self.assertIn("E1f", rules_of(run(lambda o: o + [42])))

    def test_tail_missing(self):
        res = run(lambda o: o[:5])                    # 合法的前段
        self.assertTrue(res["truncated"])
        self.assertEqual(res["diagnosis"]["tail_missing_words"], 2)
        self.assertIn("E1t", rules_of(res, "ERROR"))
        self.assertNotIn("E1b", rules_of(res))
        self.assertEqual(res["gate"], "FAIL")

    def test_cut_tail_with_all_words(self):
        res = run(meta={"whole_ok": False, "error": "缺 ]", "cut_tail": True})
        self.assertTrue(res["truncated"])
        self.assertTrue(res["diagnosis"]["cut_tail"])
        self.assertEqual(res["diagnosis"]["tail_missing_words"], 0)
        self.assertIn("E1t", rules_of(res, "ERROR"))

    def test_error_entry(self):
        res = run(lambda o: [o[0], {"word": "aufstehen", "error": "寫不出來"}] + o[2:])
        self.assertIn("E2e", rules_of(res, "ERROR"))
        self.assertEqual(res["diagnosis"]["error_entries"], 1)
        self.assertFalse(res["truncated"])
        res = run(lambda o: [o[0], {"word": "aufstehen", "error": "x", "senses": []}] + o[2:])
        self.assertIn("E2a", rules_of(res))

    def test_raw_not_array(self):
        res = run(raw_error="最外層不是陣列")
        self.assertEqual(rules_of(res, "ERROR"), {"E1g"})
        self.assertEqual(run(raw_error="最外層不是陣列", stage="P")["gate"], "REPORT")

    def test_entry_keys(self):
        self.assertIn("E2a", rules_of(run(lambda o: o[0].update(topics=[]))))

    def test_senses_shape(self):
        def wrong_i(o):
            o[0]["senses"][1]["i"] = 2
        def bool_i(o):
            o[2]["senses"][0]["i"] = False             # False == 0 在 Python 裡成立，要擋
        def swapped(o):
            o[0]["senses"].reverse()
        def not_list(o):
            o[0]["senses"][0]["examples"] = {}
        def extra_key(o):
            o[0]["senses"][0]["note"] = "x"
        for m in (wrong_i, bool_i, swapped, not_list, extra_key):
            self.assertIn("E2b", rules_of(run(m)), m.__name__)

    def test_example_shape(self):
        cases = {
            "m_bool": lambda x: x.update(m=True),
            "m_str": lambda x: x.update(m="1"),
            "len_bad": lambda x: x.update(len="long"),
            "form_str": lambda x: x.update(form="fahren"),
            "form_empty": lambda x: x.update(form=[]),
            "lemmas_bad": lambda x: x.update(lemmas=[{"w": "Bus"}]),
            "lemmas_f_empty": lambda x: x.update(lemmas=[{"w": "Bus", "f": []}]),
            "extra_key": lambda x: x.update(note="x"),
            "missing_key": lambda x: x.pop("lemmas") and None,
        }
        for name, fn in cases.items():
            self.assertIn("E2c", rules_of(run(lambda o: fn(ex(o, "fahren", 0, 0)))), name)

    def test_strings_nfc_and_trim(self):
        self.assertIn("E2d", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(de="Wir fahren mit dem Bus. "))))
        self.assertIn("E2d", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(zh=""))))
        nfd = "Fa\u0308hrst du morgen mit dem Auto zur Arbeit?"   # ä 拆成 a＋組合符號
        self.assertIn("E2d", rules_of(run(lambda o: ex(o, "fahren", 0, 2).update(de=nfd))))
        self.assertIn("E2d", rules_of(run(lambda o: ex(o, "fahren", 0, 0)["lemmas"][0].update(w=" Bus"))))


class CountTest(unittest.TestCase):
    def test_sentence_count(self):
        self.assertIn("E3a", rules_of(run(lambda o: o[0]["senses"][0]["examples"].pop())))

    def test_m_range_and_coverage(self):
        self.assertIn("E3b", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(m=4))))
        self.assertIn("E3b", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(m=0))))
        self.assertIn("E3c", rules_of(run(lambda o: ex(o, "fahren", 0, 1).update(m=1))))

    def test_composition(self):
        self.assertIn("E3d", rules_of(run(lambda o: ex(o, "fahren", 0, 1).update(len="長"))))


class LengthTest(unittest.TestCase):
    def test_count_words(self):
        self.assertEqual(E.count_words("Das kostet 3,50 Euro."), 4)
        self.assertEqual(E.count_words("Wir treffen uns um 12:30 Uhr."), 6)
        self.assertEqual(E.count_words("Schreib mir eine E-Mail – bitte!"), 5)     # 獨立的破折號不算
        self.assertEqual(E.count_words("Das kostet 3,50 €."), 3)                    # 獨立的符號不算（R09 的補充）
        self.assertEqual(E.count_words("Ich stehe früh auf."), 4)                  # 分開的可分前綴算 1
        self.assertEqual(E.count_words("Das kostet 3,50\u00a0Euro."), 4)           # 不換行空白也切

    def test_boundaries_a1(self):
        # A1：長 10～12；ERROR 是 <3 或 ≥14；13 只 WARN
        def set_len(n):
            de = " ".join(["Am", "Wochenende", "fahren"] + ["sehr"] * (n - 3)) + "."
            return lambda o: ex(o, "fahren", 0, 3).update(de=de, lemmas=[])
        self.assertNotIn("E4w", rules_of(run(set_len(12))))
        res = run(set_len(13))
        self.assertIn("E4w", rules_of(res, "WARN"))
        self.assertNotIn("E4a", rules_of(res))
        self.assertIn("E4a", rules_of(run(set_len(14)), "ERROR"))
        self.assertIn("E4w", rules_of(run(set_len(9)), "WARN"))
        self.assertIn("E4a", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(de="Fahren!", lemmas=[])), "ERROR"))

    def test_boundaries_a2(self):
        # E-Mail 是 A2：長 11～14，≥16 才 ERROR
        def set_len(n):
            de = " ".join(["Ich", "schreibe", "eine", "E-Mail"] + ["heute"] * (n - 4)) + "."
            return lambda o: ex(o, "E-Mail", 0, 3).update(de=de, lemmas=[])
        self.assertNotIn("E4w", rules_of(run(set_len(14))))
        self.assertIn("E4w", rules_of(run(set_len(15)), "WARN"))
        self.assertIn("E4a", rules_of(run(set_len(16)), "ERROR"))


class GermanFormatTest(unittest.TestCase):
    def one(self, de, j=0):
        return rules_of(run(lambda o: ex(o, "fahren", 0, j).update(de=de)))

    def test_end_punctuation_and_ellipsis(self):
        self.assertIn("E5a", self.one("Wir fahren mit dem Bus"))
        self.assertIn("E5a", self.one("Wir fahren mit dem Bus..."))
        self.assertIn("E5a", self.one("Wir fahren mit dem Bus…"))
        self.assertIn("E5a", self.one("Wir fahren … mit dem Bus."))               # 句中的省略號
        self.assertIn("E5a", self.one("Wir fahren mit dem Bus?!"))                 # 連用
        self.assertNotIn("E5a", self.one("Wir fahren mit dem Bus!"))

    def test_quotes_brackets_apostrophe(self):
        self.assertIn("E5b", self.one("Wir fahren mit dem „Bus“."))
        self.assertIn("E5b", self.one("Wir fahren (mit dem Bus)."))
        self.assertIn("E5b", self.one("Wir fahren mit dem 'Bus'."))
        self.assertNotIn("E5b", self.one("Wie geht's, fahren wir mit dem Bus?"))
        self.assertNotIn("E5b", self.one("Wir fahren mit Max’ Bus."))              # 詞尾的撇號（Duden）

    def test_whitespace(self):
        self.assertIn("E5c", self.one("Wir fahren mit  dem Bus."))
        self.assertIn("E5c", self.one("Wir fahren mit\tdem Bus."))
        r = self.one("Wir fahren mit\u00a0dem Bus.")
        self.assertIn("E5n", r)
        self.assertNotIn("E5c", r)
        for sp in (" \u00a0", "\u00a0\u00a0", "\u00a0 "):                      # D0213 R10：連續空白含不換行空白也擋
            r = self.one(f"Wir fahren mit{sp}dem Bus.")
            self.assertIn("E5c", r, repr(sp))
            self.assertIn("E5n", r, repr(sp))

    def test_cjk_and_two_sentences(self):
        self.assertIn("E5d", self.one("Wir fahren mit dem 公車."))
        self.assertIn("E5w", self.one("Komm, wir fahren. Der Bus ist da."))


class DuplicateTest(unittest.TestCase):
    def test_normalize_vectors(self):
        for v in load(os.path.join(FIX, "norm_vectors.json"))["vectors"]:
            self.assertEqual(E.normalize(v["text"]), v["norm"], v["text"])
            self.assertEqual(E.norm_sha(v["text"]), v["sha256"], v["text"])

    def test_empty_after_normalize(self):
        self.assertIn("E6a", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(de="!!! ?"))))

    def test_same_round(self):
        res = run(lambda o: ex(o, "fahren", 1, 0).update(de="wir FAHREN mit dem Bus!", form=["FAHREN"]))
        self.assertIn("E6b", rules_of(res, "ERROR"))

    def test_accepted_dir(self):
        with tempfile.TemporaryDirectory() as d:
            acc, info = E.load_accepted(d, "E9901")                      # 空資料夾：合法的首輪
            self.assertEqual((acc, info), ({}, {"rounds": [], "sentences": 0}))
            dump(os.path.join(d, "E9900F.json"),
                 [{"word": "Bus", "senses": [{"i": 0, "examples": [{"de": "Der Zug fährt heute nicht nach München!"}]}]}])
            dump(os.path.join(d, "E9901F.json"), BASE_A)                # 同一輪自己的 F：略過
            with open(os.path.join(d, "W0001F.json"), "w", encoding="utf-8") as f:     # 單字的 F：不讀
                f.write("not json")
            acc, info = E.load_accepted(d, "E9901")
            self.assertEqual(info, {"rounds": ["E9900"], "sentences": 1})
            res = run(accepted=acc)
            self.assertEqual(rules_of(res, "ERROR"), {"E6c"})
            self.assertIn("E9900", res["errors"][0]["msg"])

    def test_both_duplicates_reported(self):
        acc = {E.normalize("Wir fahren mit dem Bus."): "E9900 Bus senses[0].examples[0]"}
        res = run(lambda o: ex(o, "fahren", 1, 0).update(de="Wir fahren mit dem Bus!", form=["fahren"]), accepted=acc)
        r = [f["rule"] for f in res["errors"] if f["path"] == "senses[1].examples[0]"]
        self.assertIn("E6b", r)
        self.assertIn("E6c", r)

    def test_accepted_dir_bad(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(E.Fatal):
                E.load_accepted(os.path.join(d, "none"), "E9901")       # 不存在
            p = os.path.join(d, "x.json")
            dump(p, [])
            with self.assertRaises(E.Fatal):
                E.load_accepted(p, "E9901")                              # 是檔案不是資料夾
            for bad in ([{"word": "test", "senses": []}],                # 零句的詞條
                        {"words": []},                                   # 包成物件
                        [{"word": "x", "senses": [{"i": 0, "examples": [{"zh": "x"}]}]}]):
                dump(os.path.join(d, "E9902F.json"), bad)
                with self.assertRaises(E.Fatal):
                    E.load_accepted(d, "E9901")
            with open(os.path.join(d, "E9902F.json"), "w", encoding="utf-8") as f:
                f.write("[")
            with self.assertRaises(E.Fatal):
                E.load_accepted(d, "E9901")
            dump(os.path.join(d, "E9902F.json"), [])                    # D0213 R03：已收的 F 是空陣列＝查重來源壞了
            with self.assertRaises(E.Fatal):
                E.load_accepted(d, "E9901")
        with self.assertRaises(E.Fatal):
            E.load_accepted("", "E9901")                                 # 空字串不是「省略」


class ChineseTest(unittest.TestCase):
    def one(self, zh):
        return rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(zh=zh)))

    def test_zh(self):
        self.assertIn("E7a", self.one("我们搭公车。"))
        self.assertIn("E7b", self.one("我們傳短信。"))
        self.assertIn("E7c", self.one("我們搭公車."))
        self.assertIn("E7w", self.one("我們搭公車"))
        self.assertEqual(self.one("我們搭公車！"), set())


class TargetTest(unittest.TestCase):
    """R04 與 D0210 R01、R02：四種詞條的定位、第二次用法只警告、合法變體、缺部件。"""

    def test_separable_with_preposition_is_ambiguous_not_error(self):
        t, r = tf("Ich mache um acht auf und warte auf dich.", "aufmachen", ["mache", "auf"], AUF_MACHEN)
        self.assertEqual(r, {"E9p"})                               # 兩個 auf 都對得上：只警告
        self.assertEqual(t, ["mache", "auf"])

    def test_separable(self):
        self.assertEqual(tf("Ich gehe früh nach Hause.", "aufstehen", ["gehe"], AUF_STEHEN)[1], {"E9c"})
        self.assertEqual(tf("Ich stehe früh auf.", "aufstehen", ["stehe", "an"], AUF_STEHEN)[1], {"E9c"})
        self.assertEqual(tf("Ich stehe früh auf.", "aufstehen", ["Ich", "stehe", "auf"], AUF_STEHEN)[1], {"E9e"})
        self.assertEqual(tf("Er ist früh aufgestanden.", "aufstehen", ["aufgestanden"], AUF_STEHEN)[1], set())
        self.assertEqual(tf("Wann stehst du auf?", "aufstehen", ["stehst", "auf"], AUF_STEHEN)[1], set())
        self.assertEqual(tf("Er stand früh auf.", "aufstehen", ["stand", "auf"], AUF_STEHEN)[1], set())
        self.assertEqual(tf("Es ist schwer, früh aufzustehen.", "aufstehen", ["aufzustehen"], AUF_STEHEN)[1], set())

    def test_separable_shape_warnings(self):
        # D0210 R02：只剛好以前綴開頭的字、別的動詞＋介系詞
        self.assertEqual(tf("Ich warte heute auf den Bus.", "aufstehen", ["warte", "auf"], AUF_STEHEN)[1], {"E9f"})
        self.assertEqual(tf("Das Kind ist heute sehr aufgeregt.", "aufstehen", ["aufgeregt"], AUF_STEHEN)[1], {"E9f"})

    def test_split_infinitive(self):
        # Duden 允許 kennen lernen 分寫
        self.assertEqual(tf("Ich möchte dich gern kennen lernen.", "kennenlernen", ["kennen", "lernen"], KENNEN)[1], set())
        self.assertEqual(tf("Ich möchte dich gern kennen lernen.", "kennenlernen", ["kennen lernen"], KENNEN)[1], set())
        self.assertEqual(tf("Wir lernen uns morgen kennen.", "kennenlernen", ["lernen", "kennen"], KENNEN)[1], set())
        self.assertEqual(tf("Ich habe ihn gestern kennengelernt.", "kennenlernen", ["kennengelernt"], KENNEN)[1], set())

    def test_hyphen_word_is_one_word(self):
        self.assertEqual(tf("Wie ist deine E-Mail-Adresse?", "E-Mail", ["E-Mail"], N)[1], {"E9a"})
        self.assertEqual(tf("Ich schreibe eine E-Mail.", "Mail", ["Mail"], N)[1], {"E9a"})
        self.assertEqual(tf("Ich schreibe eine E-Mail.", "E-Mail", ["E-Mail"], N)[1], set())

    def test_suffix_affix(self):
        self.assertEqual(tf("Ich war einmal in Wien.", "-mal", ["mal"], AFF)[1], set())
        self.assertEqual(tf("Komm mal her!", "-mal", ["mal"], AFF)[1], {"E9s"})            # 單獨成字
        self.assertEqual(tf("Ich war einmal in Wien.", "-mal", ["einmal"], AFF)[1], {"E9e"})
        self.assertEqual(tf("Ich war einmal und zweimal da.", "-mal", ["mal"], AFF)[1], {"E9w"})
        self.assertEqual(tf("Ich war einmal an diesem Denkmal.", "-mal", ["mal"], AFF)[1], {"E9w"})  # D0210：只警告
        self.assertEqual(tf("Das ist ein Maler.", "-mal", ["mal"], AFF)[1], {"E9a"})       # 在字中間，不是字尾

    def test_prefix_affix(self):
        self.assertEqual(tf("Blau ist meine Lieblingsfarbe.", "Lieblings-", ["Lieblings"], AFF)[1], set())
        self.assertEqual(tf("Blau ist meine Lieblingsfarbe.", "Lieblings-", ["Liebling"], AFF)[1], {"E9e"})
        self.assertEqual(tf("Mein Lieblingsessen ist Pizza und mein Lieblingsgetränk ist Tee.", "Lieblings-", ["Lieblings"], AFF)[1], {"E9w"})
        self.assertEqual(tf("Sie kommt morgen zurück.", "zurück-", ["zurück"], AFF)[1], {"E9s"})
        # D0210 R01：und 的 un 不算詞綴用法
        t, r = tf("Er ist ungeduldig und wartet.", "un-", ["un"], AFF)
        self.assertEqual(r, set())
        self.assertEqual(t, ["un"])
        self.assertEqual(tf("Wir gehen und spielen.", "un-", ["un"], AFF)[1], {"E9s"})

    def test_multi_word(self):
        fahr = {"pos": "v.", "zh": ["騎腳踏車"], "forms": {"pres3": "fährt Fahrrad", "pret": "fuhr Fahrrad", "perf": "ist Fahrrad gefahren"}}
        self.assertEqual(tf("Ich fahre gern Fahrrad.", "Fahrrad fahren", ["Fahrrad"], fahr)[1], {"E9c"})
        self.assertEqual(tf("Er fuhr gestern Fahrrad.", "Fahrrad fahren", ["fuhr", "Fahrrad"], fahr)[1], set())
        wasch = {"pos": "v.", "zh": ["洗碗"], "forms": {"pres3": "wäscht Geschirr ab", "pret": "wusch Geschirr ab", "perf": "hat Geschirr abgewaschen"}}
        self.assertEqual(tf("Ich wasche heute das Geschirr ab.", "Geschirr abwaschen", ["wasche", "Geschirr", "ab"], wasch)[1], set())
        self.assertEqual(tf("Er geht schnell zum Bus.", "Fahrrad fahren", ["geht", "Bus"], fahr)[1], {"E9m"})
        phr = {"pos": "phr.", "zh": ["x"]}
        self.assertEqual(tf("Er ist so alt wie ich.", "genauso … wie", ["so", "wie"], phr)[1], {"E9m"})   # D0210 R02
        self.assertEqual(tf("Er ist genauso alt wie ich.", "genauso … wie", ["genauso", "wie"], phr)[1], set())
        # 冠詞、ein 類不算必要的字（D0210 R02）
        self.assertEqual(tf("Was für Bücher liest du gern?", "was für ein", ["Was für"], {"pos": "det.", "zh": ["x"]})[1], set())
        krank = {"pos": "v.", "zh": ["生病"], "forms": {"pres3": "ist krank", "pret": "war krank", "perf": "ist krank gewesen"}}
        self.assertEqual(tf("Er ist heute krank.", "krank sein", ["ist", "krank"], krank)[1], set())
        leine = {"pos": "v.", "zh": ["x"], "forms": {"pres3": "nimmt Hunde an die Leine", "pret": "nahm Hunde an die Leine", "perf": "hat Hunde an die Leine genommen"}}
        self.assertEqual(tf("Nimm den Hund an die Leine!", "Hunde an die Leine nehmen", ["Nimm", "Hund an die Leine"], leine)[1], set())

    def test_um_zu_needs_standalone_zu(self):
        # 決定：A 的 prompt 要求 zu 分開寫的句子；zu 藏在 aufzuräumen 裡就擋（D0210 R02 的處理）
        conj = {"pos": "conj.", "zh": ["x"]}
        self.assertEqual(tf("Er kommt gleich, um aufzuräumen.", "um … zu", ["um", "zu"], conj)[1], {"E9a"})
        self.assertEqual(tf("Er kommt, um zu helfen.", "um … zu", ["um", "zu"], conj)[1], set())

    def test_order_and_overlap(self):
        # 當分寫讀，順序和句子相反（E9b）；auf 不是能寫在前面分寫的前綴，另報 E9f（D0213 R07）
        self.assertEqual(tf("Ich stehe früh auf.", "aufstehen", ["auf", "stehe"], AUF_STEHEN)[1], {"E9f", "E9b"})
        self.assertEqual(tf("Wir fahren gern Fahrrad.", "Fahrrad fahren", ["Fahrrad", "fahren"], V)[1], {"E9b"})

    def test_wrong_word_in_phrase_or_sup(self):
        # D0213 R07：多字詞條一對一配對、固定成分不能被別的字的變化頂替；am … 要像 sup；前綴在前的分寫要相鄰
        src = {e["word"]: e["senses"][0] for e in load(os.path.join(ROOT, "final", "de_final.json"))}
        for word, de, form, rule in [("Ski fahren", "Ich fuhr gestern Rad.", ["fuhr", "Rad"], "E9m"),
                                     ("Geld verdienen", "Er hat Zeit.", ["hat", "Zeit"], "E9m"),
                                     ("gern", "Ich spiele am Montag.", ["am Montag"], "E9f"),
                                     ("gut", "Ich erkenne ihn am guten Geschmack.", ["am guten"], "E9f"),
                                     ("aufstehen", "Auf dem Tisch stehen zwei Tassen.", ["Auf", "stehen"], "E9f")]:
            self.assertIn(rule, tf(de, word, form, src[word])[1], word)
        for word, de, form in [("Ski fahren", "Ich fuhr gestern Ski.", ["fuhr", "Ski"]),
                               ("Geld verdienen", "Er hat viel Geld verdient.", ["Geld", "verdient"]),
                               ("zu sein", "Die Tür ist zu.", ["ist", "zu"]),
                               ("Chef werden", "Er wird bald Chef.", ["wird", "Chef"]),
                               ("gern", "Ich trinke am liebsten Tee.", ["am liebsten"]),
                               ("gut", "Sie singt am besten.", ["am besten"]),
                               ("kennenlernen", "Wir wollen uns kennen lernen.", ["kennen lernen"]),
                               ("kennenlernen", "Wir wollen uns kennen lernen.", ["kennen", "lernen"])]:
            self.assertEqual(tf(de, word, form, src[word])[1] & {"E9m", "E9f"}, set(), (word, de))

    def test_multi_word_verb_roles(self):
        # D0215 N01：動詞成分只能用這個動詞自己的變體去對；冠詞、前綴、完成式助動詞不能頂替。確定缺件 ERROR（E9c），
        # 可能是不規則形態才 WARN（E9m）。正確、完整的 form 不報。
        src = {e["word"]: e["senses"][0] for e in load(os.path.join(ROOT, "final", "de_final.json"))}
        for word, de, form, rule in [("ein Paket wiegen", "Ich hole ein Paket.", ["ein Paket"], "E9c"),
                                     ("Geschirr abtrocknen", "Ich hole das Geschirr ab.", ["Geschirr", "ab"], "E9c"),
                                     ("Geschirr abtrocknen", "Ich trockne das Geschirr ab.", ["trockne", "Geschirr"], "E9c"),
                                     ("Chef werden", "Er ist Chef.", ["ist", "Chef"], "E9c"),
                                     ("Müll rausbringen", "Ich bringe den Müll.", ["bringe", "Müll"], "E9c"),
                                     ("krank sein", "Ich bin krank.", ["bin", "krank"], "E9m")]:
            self.assertEqual(tf(de, word, form, src[word])[1], {rule}, (word, form))
        for word, de, form in [("ein Paket wiegen", "Ich wiege ein Paket.", ["wiege", "ein Paket"]),
                               ("Geschirr abtrocknen", "Ich trockne das Geschirr ab.", ["trockne", "Geschirr", "ab"]),
                               ("Geschirr abtrocknen", "Es hilft, das Geschirr abzutrocknen.", ["Geschirr", "abzutrocknen"]),
                               ("Chef werden", "Er ist Chef geworden.", ["Chef geworden"]),
                               ("Süßigkeiten essen", "Er aß Süßigkeiten.", ["aß", "Süßigkeiten"]),
                               ("Tee ziehen lassen", "Ich lasse den Tee ziehen.", ["lasse", "Tee ziehen"]),
                               ("geboren werden", "Ich wurde in Wien geboren.", ["wurde", "geboren"])]:
            self.assertEqual(tf(de, word, form, src[word])[1], set(), (word, form))
        # 整個母體：每個多字動詞義項拿掉動詞都要被報；三格（完成式去掉助動詞）與原形都不報
        data = load(os.path.join(ROOT, "final", "de_final.json"))
        verbs = [(e["word"], s) for e in data for s in e["senses"] if " " in e["word"] and s["pos"] == "v."]
        self.assertGreater(len(verbs), 100)

        def quiet(w, s, x):
            _, err, warn = E.target_spec(w, s, [x])
            return not (err or warn)
        self.assertEqual([w for w, s in verbs if quiet(w, s, w.rsplit(" ", 1)[0])], [])
        self.assertEqual([(w, k) for w, s in verbs for k, f in s["forms"].items()
                          if not quiet(w, s, f.split(" ", 1)[1] if k == "perf" else f)], [])
        self.assertEqual([w for w, s in verbs if not quiet(w, s, w)], [])

    def test_final_position_and_split_list(self):
        # D0215 N02：相鄰看和 lemmas 一起解出來的位置；同規則的多個理由併成一筆
        src = {e["word"]: e["senses"][0] for e in load(os.path.join(ROOT, "final", "de_final.json"))}
        de = "Wir kennen sie und wollen ihn kennen lernen."
        lem = [{"w": "kennen", "f": ["kennen"]}, {"w": "wollen", "f": ["wollen"]}]
        a = E.analyze(de, "kennenlernen", src["kennenlernen"], ["kennen", "lernen"], lem)
        self.assertEqual(a["target"], [(30, 36), (37, 43)])
        self.assertEqual([r for r, _ in a["findings"]], ["E9p"])
        a = E.analyze("Auf dem Tisch stehen zwei Tassen.", "aufstehen", src["aufstehen"], ["Auf", "stehen"])
        self.assertEqual([r for r, _ in a["findings"]], ["E9f"])
        # D0215 N06：kennen zu lernen 可以；不在清單裡的前綴在前分寫要報；am … 整個字比 sup
        for word, de, form, want in [("kennenlernen", "Es freut mich, dich kennen zu lernen.", ["kennen", "lernen"], set()),
                                     ("entgegennehmen", "Ich kann das Paket entgegen nehmen.", ["entgegen", "nehmen"], {"E9f"}),
                                     ("kaputtmachen", "Du kannst das Glas kaputt machen.", ["kaputt", "machen"], {"E9f"}),
                                     ("schön", "Er sitzt am schönen See.", ["am schönen"], {"E9f"}),
                                     ("schön", "Sie singt am schönsten.", ["am schönsten"], set())]:
            self.assertEqual(tf(de, word, form, src[word])[1], want, (word, de))

    def test_second_use_is_warn_only(self):
        # D0210 R01：同拼法再出現一次，可能是地名、別的構式；一律交 B
        self.assertEqual(tf("In Essen schmeckt das Essen gut.", "Essen", ["Essen"], N)[1], {"E9w"})
        self.assertEqual(tf("Wir fahren hin und fahren zurück.", "fahren", ["fahren"])[1], {"E9w"})
        self.assertEqual(tf("Ich stehe auf Schokolade und stehe morgen früh auf.", "aufstehen", ["stehe", "auf"], AUF_STEHEN)[1], {"E9w"})
        self.assertEqual(tf("Ich warte auf dich auf der Straße.", "auf", ["auf"], {"pos": "prep.", "zh": ["x"]})[1], {"E9w"})

    def test_shared_location_with_lemmas(self):
        # D0210 R01：檢查與之後的填空用同一個定位結果（和 lemmas 一起解出來的）
        auf_laden = {"pos": "v.", "zh": ["充電"], "sep": "auf", "forms": {"pres3": "lädt auf", "pret": "lud auf", "perf": "hat aufgeladen"}}
        de = "Laden Sie Ihr Handy im Laden auf."
        lem = [{"w": "Handy", "f": ["Handy"]}, {"w": "Laden", "f": ["Laden"]}]
        r = E.analyze(de, "aufladen", auf_laden, ["Laden", "auf"], lem)
        self.assertEqual(r["target"], [(0, 5), (len(de) - 4, len(de) - 1)])
        self.assertEqual([de[a:b] for g in r["lemmas"] for a, b in g], ["Handy", "Laden"])
        self.assertEqual(r["lemmas"][1][0][0], de.index("im Laden") + 3)
        self.assertTrue(r["ambiguous"])
        self.assertEqual({x for x, _ in r["findings"]}, {"E9p"})

    def test_reflexive_and_superlative(self):
        refl = {"pos": "v.", "zh": ["高興"], "refl": "akk"}
        self.assertEqual(tf("Ich freue mich sehr.", "freuen", ["mich"], refl)[1], {"E9e"})
        self.assertEqual(tf("Ich freue mich sehr.", "freuen", ["freue"], refl)[1], set())
        adj = {"pos": "adj.", "zh": ["好"], "comp": "besser", "sup": "am besten"}
        self.assertEqual(tf("Das schmeckt am besten.", "gut", ["am besten"], adj)[1], set())
        self.assertEqual(tf("Das ist besser.", "gut", ["besser"], adj)[1], set())
        self.assertEqual(tf("Das ist sehr gut.", "gut", ["sehr gut"], adj)[1], {"E9e"})
        self.assertEqual(tf("Das ist am schönsten.", "gut", ["am schönsten"], adj)[1], {"E9f"})   # am 不是萬用通行證

    def test_noun_shape(self):
        haus = {"pos": "n.", "zh": ["房子"], "plural": "Häuser"}
        self.assertEqual(tf("Die Häuser sind alt.", "Haus", ["Häuser"], haus)[1], set())
        self.assertEqual(tf("Die Wohnung ist alt.", "Haus", ["Wohnung"], haus)[1], {"E9f"})

    def test_segment_edges(self):
        self.assertEqual(tf("Wir fahren, mit dem Bus.", "fahren", ["fahren,"])[1], {"E9a"})
        self.assertEqual(tf("Wir fahren mit dem Bus.", "fahren", ["Bus."])[1], {"E9a"})

    def test_case_warnings(self):
        self.assertEqual(tf("Ich schreibe eine e-mail.", "E-Mail", ["e-mail"], N)[1], {"E9k"})
        self.assertEqual(tf("Wir Fahren morgen.", "fahren", ["Fahren"])[1], {"E9k"})
        self.assertEqual(tf("Fahren wir morgen?", "fahren", ["Fahren"])[1], set())

    def test_kannst_du_das_fuer_mich(self):
        # D0207 R11 的反例：können 的例句，沒有別的實詞；lemmas 空只是低信心 WARN
        self.assertEqual(tf("Kannst du das für mich?", "können", ["Kannst"])[1], set())
        self.assertEqual(E.count_words("Kannst du das für mich?"), 5)

    def test_in_pipeline(self):
        self.assertIn("E9c", rules_of(run(lambda o: ex(o, "aufstehen", 0, 0).update(form=["stehe"])), "ERROR"))
        res = run(lambda o: ex(o, "Fahrrad fahren", 0, 0).update(de="Lisa fährt gern Fahrrad und fährt gern Fahrrad."))
        self.assertIn("E9w", rules_of(res, "WARN"))
        self.assertEqual(res["counts"]["ERROR"], 0)


class LemmaTest(unittest.TestCase):
    """R11。"""
    def lem(self, lemmas, word="fahren", k=0, j=3):
        return rules_of(run(lambda o: ex(o, word, k, j).update(lemmas=lemmas)))

    def test_not_target(self):
        self.assertIn("E10a", self.lem([{"w": "fahren", "f": ["fahren"]}]))

    def test_whole_word_and_case(self):
        self.assertIn("E10b", self.lem([{"w": "Ende", "f": ["ende"]}]))              # Wochenende 的一部分
        self.assertIn("E10b", self.lem([{"w": "zug", "f": ["zug"]}]))                # 分大小寫
        self.assertIn("E10b", self.lem([{"w": "Zug", "f": ["Zug."]}]))

    def test_overlap_and_order(self):
        self.assertIn("E10c", self.lem([{"w": "Fahrt", "f": ["fahren"]}]))           # 和目標字同一段
        self.assertIn("E10c", self.lem([{"w": "Zug", "f": ["Zug"]}, {"w": "Zug2", "f": ["Zug"]}]))
        self.assertIn("E10d", self.lem([{"w": "Zug", "f": ["Zug"]}, {"w": "Wochenende", "f": ["Wochenende"]}]))

    def test_repeated_lemma_listed_separately(self):
        de = "Der Zug kommt, und der Zug fährt dann sofort weiter."
        lem = [{"w": "Zug", "f": ["Zug"]}, {"w": "kommen", "f": ["kommt"]}, {"w": "Zug", "f": ["Zug"]},
               {"w": "dann", "f": ["dann"]}, {"w": "sofort", "f": ["sofort"]}, {"w": "weiter", "f": ["weiter"]}]
        res = run(lambda o: ex(o, "fahren", 0, 1).update(de=de, form=["fährt"], lemmas=lem, len="長"))
        self.assertFalse({"E10b", "E10c", "E10d"} & rules_of(res), res["errors"])

    def test_separable_lemma_around_target(self):
        self.assertEqual(self.lem(ex(BASE_A, "-mal", 0, 3)["lemmas"], "-mal", 0, 3), set())

    def test_empty_lemmas_is_low_confidence_warn(self):
        res = run(lambda o: ex(o, "fahren", 0, 3).update(lemmas=[]))
        self.assertEqual(rules_of(res), {"E10w"})
        self.assertEqual(res["gate"], "PASS")
        self.assertNotIn("respond", res["warns"][0])
        self.assertIn("E10w", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(lemmas=[]))))   # 5 字


class GrammarWarnTest(unittest.TestCase):
    def test_a1_long_subclause(self):
        de = "Wir fahren am Montag nach Berlin, weil meine Oma dort wohnt."
        self.assertIn("E11a", rules_of(run(lambda o: ex(o, "fahren", 0, 3).update(de=de, lemmas=[])), "WARN"))
        de = "Am Wochenende fahren wir mit dem Zug während der Ferien."
        res = run(lambda o: ex(o, "fahren", 0, 3).update(de=de, lemmas=[]))
        self.assertIn("E11b", rules_of(res, "WARN"))
        self.assertEqual(res["gate"], "PASS")

    def test_hyphen_word_is_not_a_clue(self):
        self.assertNotIn("dass", E.clue_tokens("Der dass-Satz ist schwer."))
        self.assertIn("weil", E.clue_tokens("Ja, weil… gut."))

    def test_a1_subclause_only_for_long(self):
        self.assertNotIn("E11a", rules_of(run(lambda o: ex(o, "aufstehen", 0, 2))))   # 中句有 wenn：不報

    def test_same_start(self):
        res = run(lambda o: ex(o, "fahren", 0, 1).update(de="Wir fahren mit dem Zug nach Bonn.", lemmas=[{"w": "Zug", "f": ["Zug"]}], form=["fahren"]))
        self.assertIn("E12a", rules_of(res, "WARN"))


class RoundFileTest(unittest.TestCase):
    def bad(self, fn):
        r = copy.deepcopy(BASE_ROUND)
        fn(r)
        with self.assertRaises(E.Fatal):
            E.validate_round(r)

    def test_round_file(self):
        self.bad(lambda r: r.update(round="W0001"))
        self.bad(lambda r: r.update(round="E９９０１"))                      # 全形數字
        self.bad(lambda r: r.update(round="E9901\n"))                       # 結尾換行
        self.bad(lambda r: r.update(kind="word"))
        self.bad(lambda r: r.update(count=6))
        self.bad(lambda r: r["lengths"].pop("B1"))
        self.bad(lambda r: r["lengths"]["A1"].update(中=[6, 9]))
        self.bad(lambda r: r["words"][0]["senses"][0].update(n=3))
        self.bad(lambda r: r["words"][0].update(level="C1"))
        self.bad(lambda r: r["words"][0].update(level=["A1"]))             # 不能變成 TypeError
        self.bad(lambda r: r["words"][0]["senses"].reverse())
        self.bad(lambda r: r["words"][0]["senses"][1].update(i=17))
        self.bad(lambda r: r["words"].append(copy.deepcopy(r["words"][0])))
        self.bad(lambda r: r["words"][0]["senses"][0].update(zh=[" "]))
        self.bad(lambda r: r["words"][0]["senses"][0].update(pos="verb"))
        self.bad(lambda r: r["words"][1]["senses"][0].update(sep={"x": 1}))
        self.bad(lambda r: r["words"][1]["senses"][0].update(sep="an"))     # 不是這個字的開頭
        self.bad(lambda r: r["words"][0]["senses"][0].update(refl="yes"))
        self.bad(lambda r: r["words"][0].update(word="fahren "))


class CliTest(unittest.TestCase):
    def cli(self, *args):
        p = subprocess.run([sys.executable, "-I", TOOL, *args], capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout, p.stderr

    def test_pass_fail_env(self):
        with tempfile.TemporaryDirectory() as d:
            js, md = os.path.join(d, "r.json"), os.path.join(d, "r.md")
            code, _, _ = self.cli("check", OUT_A, ROUND, "--stage", "A", "--json", js, "--out", md)
            self.assertEqual(code, 0)
            self.assertEqual(load(js)["gate"], "PASS")
            with open(OUT_A, encoding="utf-8") as f:
                text = f.read()
            lines = text.split("\n")
            bad = os.path.join(d, "E9901A.json")
            with open(bad, "w", encoding="utf-8") as f:              # 截斷：少最後兩個字、沒有收尾
                f.write("\n".join(lines[:6]))
            code, _, _ = self.cli("check", bad, ROUND, "--stage", "A", "--json", js)
            self.assertEqual(code, 1)
            self.assertTrue(load(js)["truncated"])
            code, _, _ = self.cli("check", bad, ROUND, "--stage", "P")
            self.assertEqual(code, 0)
            with open(bad, "w", encoding="utf-8") as f:              # 字都在、只少最外層的 ]
                f.write(text.rstrip().rstrip("]"))
            code, _, _ = self.cli("check", bad, ROUND, "--stage", "A", "--json", js)
            res = load(js)
            self.assertEqual(code, 1)
            self.assertTrue(res["truncated"] and res["diagnosis"]["cut_tail"])
            for wrapped in ('{"words":' + text + ',"other":"metadata"}', "```json\n" + text + "```\n"):
                with open(bad, "w", encoding="utf-8") as f:           # D0210 R04：包裝物件、程式碼圍欄
                    f.write(wrapped)
                code, _, _ = self.cli("check", bad, ROUND, "--stage", "F", "--json", js)
                self.assertEqual(code, 1)
                self.assertIn("E1g", {e["rule"] for e in load(js)["errors"]})

    def test_env_errors_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            wr = os.path.join(d, "R.json")
            r = load(ROUND)
            r["kind"] = "word"
            dump(wr, r)
            code, _, err = self.cli("check", OUT_A, wr, "--stage", "A")
            self.assertEqual(code, 2)
            self.assertIn("kind", err)
            r = load(ROUND)
            r["words"][0]["level"] = ["A1"]
            dump(wr, r)
            code, _, err = self.cli("round", wr)
            self.assertEqual(code, 2)
            self.assertNotIn("Traceback", err)
            self.assertEqual(self.cli("check", os.path.join(d, "none.json"), ROUND, "--stage", "A")[0], 2)
            self.assertEqual(self.cli("check", OUT_A, ROUND, "--stage", "F", "--accepted-dir", os.path.join(d, "none"))[0], 2)
            self.assertEqual(self.cli("check", OUT_A, ROUND, "--stage", "F", "--accepted-dir", OUT_A)[0], 2)
            code, _, err = self.cli("check", OUT_A, ROUND, "--stage", "A", "--out", os.path.join(d, "no", "dir", "r.md"))
            self.assertEqual(code, 2)
            self.assertNotIn("Traceback", err)

    def test_accepted_reported(self):
        with tempfile.TemporaryDirectory() as d:
            js = os.path.join(d, "r.json")
            code, out, _ = self.cli("check", OUT_A, ROUND, "--stage", "F", "--accepted-dir", d, "--json", js)
            self.assertEqual(code, 0)
            self.assertEqual(load(js)["accepted"], {"rounds": [], "sentences": 0})
            self.assertIn("查了 0 輪", out)
            self.cli("check", OUT_A, ROUND, "--stage", "F", "--json", js)
            self.assertTrue(any("E6c" in s for s in load(js)["skipped"]))

    def test_round_and_norm(self):
        code, out, _ = self.cli("round", ROUND)
        self.assertEqual(code, 0)
        self.assertIn("32 句", out)
        code, out, _ = self.cli("norm", "Straße, ÄRGER!")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["norm"], "straße ärger")


if __name__ == "__main__":
    unittest.main()
