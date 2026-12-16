#!/usr/bin/env python3
"""de_check_example.py 的單元測試（例句管線的 D 檢查）。

執行（在 repo 根目錄）：python3 -I -m unittest tests.test_de_check_example -v
- 基準檔：tests/fixtures/example/E9901.json（輪次檔，合成的 7 字 8 義項 32 句）＋ E9901A.json（全部通過的 A 輸出）。
- 每條規則至少一個不會過的例子；D0207 的反例（R04、R11）都在 TargetTest、LemmaTest。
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
import de_check_word as W      # noqa: E402

FIX = os.path.join(HERE, "fixtures", "example")
ROUND = os.path.join(FIX, "E9901.json")
OUT_A = os.path.join(FIX, "E9901A.json")
RULES_PATH = os.path.join(SCRIPTS, "de_check_rules_example.json")
TOOL = os.path.join(SCRIPTS, "de_check_example.py")


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


RULES = E.Rules(RULES_PATH)
BASE_ROUND = E.validate_round(load(ROUND))
BASE_A = load(OUT_A)


def run(mutate=None, stage="A", rnd_mutate=None, accepted=None, meta=None):
    out, rnd = copy.deepcopy(BASE_A), copy.deepcopy(BASE_ROUND)
    if mutate:
        r = mutate(out)
        out = r if isinstance(r, list) else out          # 回傳串列的是「換掉整份」；其他回傳值（pop 等）不管
    if rnd_mutate:
        rnd_mutate(rnd)
    return E.check_file(out, [], rnd, RULES, stage, 1, meta, accepted)


def ex(out, word, k, j):
    """取 A 輸出裡某一句（可改）。"""
    return next(e for e in out if e["word"] == word)["senses"][k]["examples"][j]


def rules_of(res, level=None):
    items = res["errors"] + res["warns"] + res["info"]
    if level == "ERROR":
        items = res["errors"]
    elif level == "WARN":
        items = res["warns"]
    return {f["rule"] for f in items}


SENSE_V = {"pos": "v.", "zh": ["x"]}


def tf(de, word, form, sense=None, pos_set=None):
    sense = sense or SENSE_V
    spans, found = E.target_findings(de, word, sense, form, pos_set or {sense["pos"]})
    return spans, {r for r, _ in found}


class BaseTest(unittest.TestCase):
    def test_fixture_passes_all_stages(self):
        for stage, gate in (("A", "PASS"), ("P", "REPORT"), ("F", "PASS")):
            res = run(stage=stage)
            self.assertEqual(res["gate"], gate, res["errors"])
            self.assertEqual(res["counts"]["ERROR"], 0)
            self.assertEqual(res["counts"]["WARN"], 0, res["warns"])
            self.assertEqual(res["signature"], "none")
            self.assertEqual((res["expected_sentences"], res["got_sentences"]), (32, 32))
            self.assertFalse(res["a_failed"])

    def test_rules_registered_both_ways(self):
        with open(TOOL, encoding="utf-8") as f:
            code = f.read()
        used = set(re.findall(r'"(E\d+[a-z]|X0)"', code))
        reg = set(RULES.rules)
        self.assertEqual(used - reg, set(), "程式用到、規則檔沒有登記")
        self.assertEqual(reg - used, set(), "規則檔有、程式沒有用到")

    def test_unknown_rule_is_fatal(self):
        rep = E.Report(RULES, "A")
        with self.assertRaises(E.Fatal):
            rep.add("E99", 0, "x", "", "x")

    def test_stats(self):
        res = run()
        st = res["stats"]
        self.assertEqual(st["sentences"], 32)
        self.assertEqual(st["len_dist"]["A2"]["長"]["count"], 1)
        self.assertGreater(st["lemmas_bytes"], 0)
        self.assertEqual(st["errors_per_100"], 0.0)


class FormatTest(unittest.TestCase):
    def test_missing_extra_dup_order_nonobject(self):
        self.assertIn("E1b", rules_of(run(lambda o: o[:3] + o[4:])))
        self.assertIn("E1c", rules_of(run(lambda o: o + [{"word": "Haus", "senses": []}])))
        self.assertIn("E1d", rules_of(run(lambda o: o + [copy.deepcopy(o[0])])))
        self.assertIn("E1e", rules_of(run(lambda o: [o[1], o[0]] + o[2:])))
        self.assertIn("E1f", rules_of(run(lambda o: o + [42])))

    def test_truncation_is_an_a_failure(self):
        res = run(lambda o: o[:5])                    # 合法的前段
        self.assertTrue(res["truncated"])
        self.assertTrue(res["a_failed"])
        self.assertIn("E1t", rules_of(res, "ERROR"))
        self.assertNotIn("E1b", rules_of(res))
        self.assertEqual(res["gate"], "FAIL")

    def test_error_entry_is_an_a_failure(self):
        res = run(lambda o: [o[0], {"word": "aufstehen", "error": "寫不出來"}] + o[2:])
        self.assertIn("E2e", rules_of(res, "ERROR"))
        self.assertTrue(res["a_failed"])
        res = run(lambda o: [o[0], {"word": "aufstehen", "error": "x", "senses": []}] + o[2:])
        self.assertIn("E2a", rules_of(res))

    def test_entry_keys(self):
        def m(o):
            o[0]["topics"] = []
        self.assertIn("E2a", rules_of(run(m)))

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
        nfd = "Fährst du morgen mit dem Auto zur Arbeit?"   # ä 拆成 a＋組合符號
        self.assertIn("E2d", rules_of(run(lambda o: ex(o, "fahren", 0, 2).update(de=nfd))))
        self.assertIn("E2d", rules_of(run(lambda o: ex(o, "fahren", 0, 0)["lemmas"][0].update(w=" Bus"))))


class CountTest(unittest.TestCase):
    def test_sentence_count(self):
        self.assertIn("E3a", rules_of(run(lambda o: o[0]["senses"][0]["examples"].pop())))

    def test_m_range_and_coverage(self):
        self.assertIn("E3b", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(m=4))))
        self.assertIn("E3b", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(m=0))))
        res = run(lambda o: ex(o, "fahren", 0, 1).update(m=1))   # 第 2 個意思沒有句子了
        self.assertIn("E3c", rules_of(res))

    def test_composition(self):
        self.assertIn("E3d", rules_of(run(lambda o: ex(o, "fahren", 0, 1).update(len="長"))))


class LengthTest(unittest.TestCase):
    def test_count_words(self):
        self.assertEqual(E.count_words("Das kostet 3,50 Euro."), 4)
        self.assertEqual(E.count_words("Wir treffen uns um 12:30 Uhr."), 6)
        self.assertEqual(E.count_words("Schreib mir eine E-Mail – bitte!"), 5)     # 獨立的破折號不算
        self.assertEqual(E.count_words("Das kostet 3,50 €."), 3)                    # 獨立的符號不算
        self.assertEqual(E.count_words("Ich stehe früh auf."), 4)                  # 分開的可分前綴算 1
        self.assertEqual(E.count_words("Das ist gut."), 3)                    # 不換行空白也切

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
        res = run(lambda o: ex(o, "fahren", 0, 0).update(de="Fahren!", lemmas=[]))
        self.assertIn("E4a", rules_of(res, "ERROR"))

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

    def test_end_punctuation(self):
        self.assertIn("E5a", self.one("Wir fahren mit dem Bus"))
        self.assertIn("E5a", self.one("Wir fahren mit dem Bus..."))
        self.assertIn("E5a", self.one("Wir fahren mit dem Bus…"))
        self.assertNotIn("E5a", self.one("Wir fahren mit dem Bus!"))

    def test_quotes_brackets_apostrophe(self):
        self.assertIn("E5b", self.one("Wir fahren mit dem „Bus“."))
        self.assertIn("E5b", self.one("Wir fahren (mit dem Bus)."))
        self.assertIn("E5b", self.one("Wir fahren mit dem 'Bus'."))
        self.assertNotIn("E5b", self.one("Wie geht's, fahren wir mit dem Bus?"))

    def test_whitespace(self):
        self.assertIn("E5c", self.one("Wir fahren mit  dem Bus."))
        self.assertIn("E5c", self.one("Wir fahren mit dem Bus."))

    def test_cjk_and_two_sentences(self):
        self.assertIn("E5d", self.one("Wir fahren mit dem 公車."))
        r = self.one("Komm, wir fahren. Der Bus ist da.")
        self.assertIn("E5w", r)


class DuplicateTest(unittest.TestCase):
    def test_normalize_vectors(self):
        for v in load(os.path.join(FIX, "norm_vectors.json"))["vectors"]:
            self.assertEqual(E.normalize(v["text"]), v["norm"], v["text"])
            self.assertEqual(E.norm_sha(v["text"]), v["sha256"], v["text"])

    def test_empty_after_normalize(self):
        self.assertIn("E6a", rules_of(run(lambda o: ex(o, "fahren", 0, 0).update(de="!!! ?"))))

    def test_same_round(self):
        # 只差大小寫與標點也算重複；報在後面那一句
        res = run(lambda o: ex(o, "fahren", 1, 0).update(de="wir FAHREN mit dem Bus!", form=["FAHREN"]))
        self.assertIn("E6b", rules_of(res, "ERROR"))

    def test_accepted_dir(self):
        with tempfile.TemporaryDirectory() as d:
            other = [{"word": "Bus", "senses": [{"i": 0, "examples": [{"de": "Der Zug fährt heute nicht nach München!"}]}]}]
            with open(os.path.join(d, "E9900F.json"), "w", encoding="utf-8") as f:
                json.dump(other, f, ensure_ascii=False)
            with open(os.path.join(d, "E9901F.json"), "w", encoding="utf-8") as f:     # 同一輪自己的 F：略過
                json.dump(BASE_A, f, ensure_ascii=False)
            with open(os.path.join(d, "W0001F.json"), "w", encoding="utf-8") as f:     # 單字的 F：不讀
                f.write("not json")
            acc = E.load_accepted(d, "E9901")
            res = run(accepted=acc)
            self.assertEqual(rules_of(res, "ERROR"), {"E6c"})
            self.assertIn("E9900", res["errors"][0]["msg"])
            with open(os.path.join(d, "E9902F.json"), "w", encoding="utf-8") as f:
                f.write("[")
            with self.assertRaises(E.Fatal):
                E.load_accepted(d, "E9901")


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
    """R04：四種詞條的定位；D0207 的反例。"""
    SEP_AUF = {"pos": "v.", "zh": ["打開"], "sep": "auf"}

    def test_d0207_separable_with_preposition(self):
        de = "Ich mache um acht auf und warte auf dich."
        spans, r = tf(de, "aufmachen", ["mache", "auf"], self.SEP_AUF)
        self.assertEqual(r, set())
        self.assertEqual([de[a:b] for a, b in spans], ["mache", "auf"])

    def test_wrong_form_for_separable(self):
        _, r = tf("Ich gehe früh nach Hause.", "aufstehen", ["gehe"], {"pos": "v.", "zh": ["x"], "sep": "auf"})
        self.assertEqual(r, {"E9c"})
        _, r = tf("Ich stehe früh auf.", "aufstehen", ["stehe", "an"], {"pos": "v.", "zh": ["x"], "sep": "auf"})
        self.assertEqual(r, {"E9c"})
        _, r = tf("Ich stehe früh auf.", "aufstehen", ["Ich", "stehe", "auf"], {"pos": "v.", "zh": ["x"], "sep": "auf"})
        self.assertEqual(r, {"E9e"})
        _, r = tf("Er ist früh aufgestanden.", "aufstehen", ["aufgestanden"], {"pos": "v.", "zh": ["x"], "sep": "auf"})
        self.assertEqual(r, set())

    def test_hyphen_word_is_one_word(self):
        noun = {"pos": "n.", "zh": ["x"]}
        _, r = tf("Wie ist deine E-Mail-Adresse?", "E-Mail", ["E-Mail"], noun)
        self.assertEqual(r, {"E9a"})
        _, r = tf("Ich schreibe eine E-Mail.", "Mail", ["Mail"], noun)
        self.assertEqual(r, {"E9a"})
        spans, r = tf("Ich schreibe eine E-Mail.", "E-Mail", ["E-Mail"], noun)
        self.assertEqual(r, set())

    def test_suffix_affix(self):
        aff = {"pos": "affix", "zh": ["次"]}
        _, r = tf("Ich war einmal in Wien.", "-mal", ["mal"], aff)
        self.assertEqual(r, set())
        _, r = tf("Komm mal her!", "-mal", ["mal"], aff)
        self.assertEqual(r, {"E9s"})                               # 單獨成字：交 B
        _, r = tf("Ich war einmal in Wien.", "-mal", ["einmal"], aff)
        self.assertEqual(r, {"E9e"})
        _, r = tf("Ich war einmal und zweimal da.", "-mal", ["mal"], aff)
        self.assertEqual(r, {"E9d"})
        _, r = tf("Das ist ein Maler.", "-mal", ["mal"], aff)          # mal 在字中間，不是字尾
        self.assertEqual(r, {"E9a"})

    def test_prefix_affix(self):
        aff = {"pos": "affix", "zh": ["最喜愛的"]}
        _, r = tf("Blau ist meine Lieblingsfarbe.", "Lieblings-", ["Lieblings"], aff)
        self.assertEqual(r, set())
        _, r = tf("Blau ist meine Lieblingsfarbe.", "Lieblings-", ["Liebling"], aff)
        self.assertEqual(r, {"E9e"})
        _, r = tf("Mein Lieblingsessen ist Pizza und mein Lieblingsgetränk ist Tee.", "Lieblings-", ["Lieblings"], aff)
        self.assertEqual(r, {"E9d"})
        _, r = tf("Sie kommt morgen zurück.", "zurück-", ["zurück"], aff)
        self.assertEqual(r, {"E9s"})
        _, r = tf("Er ist unglücklich.", "un-", ["un"], aff)
        self.assertEqual(r, set())

    def test_multi_word(self):
        v = {"pos": "v.", "zh": ["騎腳踏車"]}
        _, r = tf("Ich fahre gern Fahrrad.", "Fahrrad fahren", ["Fahrrad"], v)
        self.assertEqual(r, {"E9c"})
        _, r = tf("Ich wasche heute das Geschirr ab.", "Geschirr abwaschen", ["wasche", "Geschirr", "ab"], {"pos": "v.", "zh": ["洗碗"]})
        self.assertEqual(r, set())
        _, r = tf("Er geht schnell zum Bus.", "Fahrrad fahren", ["geht", "Bus"], v)
        self.assertEqual(r, {"E9m"})
        _, r = tf("Er ist so alt wie ich.", "genauso … wie", ["so", "wie"], {"pos": "phr.", "zh": ["x"]})
        self.assertEqual(r, set())                                # wie 和詞條相同：程式看不出缺了 genauso，交 B
        _, r = tf("Er ist so alt wie ich.", "genauso … wie", ["so", "alt"], {"pos": "phr.", "zh": ["x"]})
        self.assertEqual(r, {"E9m"})
        _, r = tf("Er ist genauso alt wie ich.", "genauso … wie", ["genauso", "wie"], {"pos": "phr.", "zh": ["x"]})
        self.assertEqual(r, set())

    def test_order_and_overlap(self):
        _, r = tf("Ich stehe früh auf.", "aufstehen", ["auf", "stehe"], self.SEP_AUF)
        self.assertEqual(r, {"E9c"})                              # 第二段不是前綴
        _, r = tf("Wir fahren gern Fahrrad.", "Fahrrad fahren", ["Fahrrad", "fahren"], {"pos": "v.", "zh": ["x"]})
        self.assertEqual(r, {"E9b"})                              # 順序和句子相反

    def test_second_use(self):
        _, r = tf("Wir fahren hin und fahren zurück.", "fahren", ["fahren"])
        self.assertEqual(r, {"E9d"})
        _, r = tf("Ich mache die Tür auf und mache das Fenster auf.", "aufmachen", ["mache", "auf"], self.SEP_AUF)
        self.assertEqual(r, {"E9d"})
        prep = {"pos": "prep.", "zh": ["在…上"]}
        _, r = tf("Ich warte auf dich auf der Straße.", "auf", ["auf"], prep, {"prep.", "adv."})
        self.assertEqual(r, {"E9w"})

    def test_reflexive_and_superlative(self):
        refl = {"pos": "v.", "zh": ["高興"], "refl": "akk"}
        _, r = tf("Ich freue mich sehr.", "freuen", ["mich"], refl)
        self.assertEqual(r, {"E9e"})
        _, r = tf("Ich freue mich sehr.", "freuen", ["freue"], refl)
        self.assertEqual(r, set())
        adj = {"pos": "adj.", "zh": ["好"]}
        _, r = tf("Das schmeckt am besten.", "gut", ["am besten"], adj)
        self.assertEqual(r, set())
        _, r = tf("Das ist sehr gut.", "gut", ["sehr gut"], adj)
        self.assertEqual(r, {"E9e"})

    def test_segment_edges(self):
        _, r = tf("Wir fahren, mit dem Bus.", "fahren", ["fahren,"])
        self.assertEqual(r, {"E9a"})
        _, r = tf("Wir fahren mit dem Bus.", "fahren", ["Bus."], {"pos": "v.", "zh": ["x"]})
        self.assertEqual(r, {"E9a"})

    def test_case_warnings(self):
        noun = {"pos": "n.", "zh": ["x"]}
        _, r = tf("Ich schreibe eine e-mail.", "E-Mail", ["e-mail"], noun)
        self.assertEqual(r, {"E9k"})
        _, r = tf("Wir Fahren morgen.", "fahren", ["Fahren"])
        self.assertEqual(r, {"E9k"})
        _, r = tf("Fahren wir morgen?", "fahren", ["Fahren"])
        self.assertEqual(r, set())

    def test_kannst_du_das_fuer_mich(self):
        # D0207 R11 的反例：können 的例句，沒有別的實詞；lemmas 空只是低信心 WARN
        spans, r = tf("Kannst du das für mich?", "können", ["Kannst"])
        self.assertEqual(r, set())
        self.assertEqual(E.count_words("Kannst du das für mich?"), 5)

    def test_in_pipeline(self):
        # 整份檢查裡也走同一條路
        res = run(lambda o: ex(o, "aufstehen", 0, 0).update(form=["stehe"]))
        self.assertIn("E9c", rules_of(res, "ERROR"))
        res = run(lambda o: ex(o, "Fahrrad fahren", 0, 0).update(de="Lisa fährt gern Fahrrad und fährt gern Fahrrad."))
        self.assertIn("E9d", rules_of(res, "ERROR"))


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
        # 同一個 lemma 出現兩次就各列一筆，照位置排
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
        res = run(lambda o: ex(o, "fahren", 0, 0).update(lemmas=[]))               # 5 字
        self.assertIn("E10w", rules_of(res))


class GrammarWarnTest(unittest.TestCase):
    def test_a1_long_subclause(self):
        de = "Wir fahren am Montag nach Berlin, weil meine Oma dort wohnt."
        res = run(lambda o: ex(o, "fahren", 0, 3).update(de=de, lemmas=[]))
        self.assertIn("E11a", rules_of(res, "WARN"))
        de = "Am Wochenende fahren wir mit dem Zug während der Ferien."
        res = run(lambda o: ex(o, "fahren", 0, 3).update(de=de, lemmas=[]))
        self.assertIn("E11b", rules_of(res, "WARN"))
        self.assertEqual(res["gate"], "PASS")

    def test_a1_subclause_only_for_long(self):
        res = run(lambda o: ex(o, "aufstehen", 0, 2))   # 中句有 wenn：不報
        self.assertNotIn("E11a", rules_of(res))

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
        self.bad(lambda r: r.update(kind="word"))
        self.bad(lambda r: r.update(count=6))
        self.bad(lambda r: r["words"][0]["senses"][0].update(n=3))
        self.bad(lambda r: r["words"][0].update(level="C1"))
        self.bad(lambda r: r["lengths"]["A1"].update(中=[6, 9]))
        self.bad(lambda r: r["words"][0]["senses"].reverse())
        self.bad(lambda r: r["words"].append(copy.deepcopy(r["words"][0])))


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
            bad = os.path.join(d, "E9901A.json")
            with open(OUT_A, encoding="utf-8") as f:
                lines = f.read().split("\n")
            with open(bad, "w", encoding="utf-8") as f:              # 截斷：少最後兩個字、沒有收尾
                f.write("\n".join(lines[:6]))
            code, out, _ = self.cli("check", bad, ROUND, "--stage", "A", "--json", js)
            self.assertEqual(code, 1)
            res = load(js)
            self.assertTrue(res["truncated"] and res["a_failed"])
            code, _, _ = self.cli("check", bad, ROUND, "--stage", "P")
            self.assertEqual(code, 0)
            wr = os.path.join(d, "W.json")
            r = load(ROUND)
            r["kind"] = "word"
            with open(wr, "w", encoding="utf-8") as f:
                json.dump(r, f, ensure_ascii=False)
            code, _, err = self.cli("check", OUT_A, wr, "--stage", "A")
            self.assertEqual(code, 2)
            self.assertIn("kind", err)
            code, _, _ = self.cli("check", os.path.join(d, "none.json"), ROUND, "--stage", "A")
            self.assertEqual(code, 2)

    def test_round_and_norm(self):
        code, out, _ = self.cli("round", ROUND)
        self.assertEqual(code, 0)
        self.assertIn("32 句", out)
        code, out, _ = self.cli("norm", "Straße, ÄRGER!")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["norm"], "straße ärger")


if __name__ == "__main__":
    unittest.main()
