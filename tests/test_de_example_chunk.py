#!/usr/bin/env python3
"""de_example_chunk.py、de_example_src.py 的單元測試（例句管線第 2 步：切輪、來源版本、指紋、槽位清冊）。

執行（在 repo 根目錄）：python3 -I -m unittest discover -s tests -p test_de_example_chunk.py -v
- 用 repo 裡真的成品 final/de_final.json 與 de_word_index.json 切試跑三輪（只讀，不寫 repo 的任何檔；輸出到暫存資料夾）。
- 斷言的是性質（配額、風險類、不重複、順序、核對），不寫死挑到哪些字：成品重產之後測試照樣成立。
- 對不上的情況（zh 換順序、改 note、缺欄位與 null、改級別、義項重排、檔被改、不同批）用改過的來源或檔重現（D0208 R05、R07）。
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..")
SCRIPTS = os.path.join(REPO, "scripts")
sys.path.insert(0, SCRIPTS)
import de_check_example as E   # noqa: E402
import de_example_chunk as C   # noqa: E402
import de_example_src as S     # noqa: E402

TOOL = os.path.join(SCRIPTS, "de_example_chunk.py")
CHECK = os.path.join(SCRIPTS, "de_check_example.py")
FINAL = os.path.join(REPO, S.FINAL_REL)
INDEX = os.path.join(REPO, S.INDEX_REL)
REPORT = os.path.join(REPO, S.REPORT_REL)
RULES_V = E.Rules(os.path.join(SCRIPTS, "de_check_rules_example.json")).version


def rb(p):
    with open(p, "rb") as f:
        return f.read()


FINAL_B, INDEX_B = rb(FINAL), rb(INDEX)
SRC = S.Source(FINAL_B, INDEX_B, rb(REPORT))
FILES = C.build(SRC, RULES_V, C.DEFAULT_BATCH, C.DEFAULT_SEED, C.DEFAULT_ROUNDS, C.DEFAULT_SIZES)
MAN_NAME = f"manifest_{C.DEFAULT_BATCH}.json"
MAN = json.loads(FILES[MAN_NAME])
ROUNDS = {r: json.loads(FILES[f"{r}.json"]) for r in C.DEFAULT_ROUNDS}


def source_with(mutate_final=None, mutate_index=None):
    final, index = json.loads(FINAL_B), json.loads(INDEX_B)
    if mutate_final:
        mutate_final({e["word"]: e for e in final})
    if mutate_index:
        mutate_index(index)
    return S.Source(json.dumps(final, ensure_ascii=False).encode("utf-8"), json.dumps(index, ensure_ascii=False).encode("utf-8"))


def first_word(pred):
    """試跑裡第一個符合條件的字（輪次、字的紀錄）。"""
    for rid in C.DEFAULT_ROUNDS:
        for r in ROUNDS[rid]["words"]:
            if pred(r):
                return rid, r
    raise AssertionError("試跑裡找不到符合條件的字")


class SelectTest(unittest.TestCase):
    def test_sizes_and_quotas(self):
        self.assertEqual(C.quotas(100), {"A1": 34, "A2": 33, "B1": 33})
        self.assertEqual(C.quotas(50), {"A1": 17, "A2": 17, "B1": 16})
        self.assertEqual(C.quotas(25), {"A1": 9, "A2": 8, "B1": 8})
        for rid, size in zip(C.DEFAULT_ROUNDS, C.DEFAULT_SIZES):
            ws = ROUNDS[rid]["words"]
            self.assertEqual(len(ws), size)
            self.assertEqual(ROUNDS[rid]["count"], size)
            got = {lv: sum(1 for r in ws if r["level"] == lv) for lv in S.CEFR}
            self.assertEqual(got, C.quotas(size))

    def test_no_reuse_and_levels(self):
        all_words = [r["word"] for rid in C.DEFAULT_ROUNDS for r in ROUNDS[rid]["words"]]
        self.assertEqual(len(all_words), len(set(all_words)))
        for w in all_words:
            self.assertIn(w, SRC.level)

    def test_risk_classes(self):
        fold = {}
        for e in SRC.entries:
            fold[e["word"].casefold()] = fold.get(e["word"].casefold(), 0) + 1
        cover = {rid: set() for rid in C.DEFAULT_ROUNDS}
        for rid in C.DEFAULT_ROUNDS:
            for r in ROUNDS[rid]["words"]:
                cover[rid] |= C.classes_of(SRC.entry(r["word"]), fold)
        for c, _, scope in C.CLASSES:
            if scope == "round":
                for rid in C.DEFAULT_ROUNDS:
                    self.assertIn(c, cover[rid], f"{rid} 缺 {c}")
            else:
                self.assertTrue(any(c in cover[rid] for rid in C.DEFAULT_ROUNDS), c)
        self.assertEqual(MAN["selection"]["coverage"][C.DEFAULT_ROUNDS[0]]["moechten"], 1)

    def test_case_pair_same_round(self):
        for rid in C.DEFAULT_ROUNDS:
            ws = [r["word"] for r in ROUNDS[rid]["words"]]
            pairs = [w for w in ws if sum(1 for x in ws if x.casefold() == w.casefold()) == 2]
            self.assertGreaterEqual(len(pairs), 2, rid)
            self.assertEqual(MAN["selection"]["coverage"][rid]["casepair"], len(pairs) // 2, rid)   # 記的是完整組數（D0213 R06）

    def test_case_pair_counts_complete_groups(self):
        # D0213 R06 的合成例：möchten 有了搭檔 Möchten；先選到 möchten（另一類）不能算成一組
        final, index = json.loads(FINAL_B), json.loads(INDEX_B)
        m = next(e for e in final if e["word"] == "möchten")
        final.append(dict(copy.deepcopy(m), word="Möchten"))
        index["words"]["Möchten"] = "A1"
        index["count"] += 1
        src = S.Source(json.dumps(final, ensure_ascii=False).encode("utf-8"), json.dumps(index, ensure_ascii=False).encode("utf-8"))
        plan, sel = C.select(src, C.DEFAULT_ROUNDS, C.DEFAULT_SIZES, C.DEFAULT_SEED)
        for rid in C.DEFAULT_ROUNDS:
            ws = plan[rid]
            groups = {w.casefold() for w in ws if sum(1 for x in ws if x.casefold() == w.casefold()) == 2}
            self.assertEqual(sel["coverage"][rid]["casepair"], len(groups), rid)
            self.assertGreaterEqual(len(groups), 1, rid)

    def test_classes_reserved_for_later_rounds(self):
        # D0213 R06：種子 14134 舊做法在 E9001 補滿時用掉兩個後綴、E9002 挑不出；先替每一輪挑風險類就不會
        plan, sel = C.select(SRC, C.DEFAULT_ROUNDS, C.DEFAULT_SIZES, 14134)
        self.assertGreaterEqual(sel["coverage"]["E9002"]["suffix"], 1)                  # suffix 的 home 是 E9002

    def test_more_than_four_meanings(self):
        # D0213 第四節第 2 點：n＝max(4, 意思數)，五個意思的義項要 5 句（合成，只驗句數）
        final = json.loads(FINAL_B)
        w = ROUNDS["E9001"]["words"][0]["word"]
        next(e for e in final if e["word"] == w)["senses"][0]["zh"] = [f"測試{n}" for n in range(5)]
        src = S.Source(json.dumps(final, ensure_ascii=False).encode("utf-8"), INDEX_B)
        files = C.build(src, RULES_V, "test5", C.DEFAULT_SEED, C.DEFAULT_ROUNDS, C.DEFAULT_SIZES)
        C.self_check(files, src, RULES_V)
        m = json.loads(files["manifest_test5.json"])
        slot = next(x for x in m["slots"] if x["word"] == w and x["i"] == 0)
        self.assertEqual(slot["n"], 5)
        self.assertEqual(m["rounds"][0]["sentences"], MAN["rounds"][0]["sentences"] + 1)

    def test_order_and_seq(self):
        for rid in C.DEFAULT_ROUNDS:
            ws = ROUNDS[rid]["words"]
            key = [(S.CEFR.index(r["level"]), r["seq"]) for r in ws]
            self.assertEqual(key, sorted(key))
            for r in ws:
                self.assertEqual(SRC.entries[r["seq"] - 1]["word"], r["word"])

    def test_senses_full_and_payload(self):
        for rid in C.DEFAULT_ROUNDS:
            for r in ROUNDS[rid]["words"]:
                src_ss = SRC.entry(r["word"])["senses"]
                self.assertEqual([s["i"] for s in r["senses"]], list(range(len(src_ss))))
                for s, o in zip(r["senses"], src_ss):
                    self.assertEqual(s["n"], max(4, len(o["zh"])))
                    self.assertNotIn("parts", s)
                    self.assertNotIn("parts_form", s)
                    self.assertEqual(list(s)[:3], ["i", "n", "fp"])
                    self.assertEqual({k: v for k, v in s.items() if k not in ("i", "n", "fp")},
                                     {k: v for k, v in o.items() if k not in S.SKIP_SENSE_KEYS})

    def test_deterministic_and_seed(self):
        again = C.build(SRC, RULES_V, C.DEFAULT_BATCH, C.DEFAULT_SEED, C.DEFAULT_ROUNDS, C.DEFAULT_SIZES)
        self.assertEqual(again, FILES)
        other = C.build(SRC, RULES_V, C.DEFAULT_BATCH, C.DEFAULT_SEED + 1, C.DEFAULT_ROUNDS, C.DEFAULT_SIZES)
        self.assertNotEqual(other["E9001.json"], FILES["E9001.json"])

    def test_bad_args(self):
        with self.assertRaises(S.Fatal):
            C.select(SRC, ("E9001", "E9001"), (100, 50), 1)
        with self.assertRaises(S.Fatal):
            C.select(SRC, ("E9001",), (10,), 1)                            # 放不下風險類
        with self.assertRaises(S.Fatal):
            C.select(SRC, ("X9001",), (100,), 1)
        with self.assertRaises(S.Fatal):
            C.select(SRC, ("E0001",), (25,), 1)                            # D0213 R04：試跑不能用正式輪號
        with self.assertRaises(S.Fatal):
            C.select(SRC, (), (), 1)                                         # D0213 R09：空的清單
        with self.assertRaises(S.Fatal):
            C.build(SRC, RULES_V, "批次", 1, C.DEFAULT_ROUNDS, C.DEFAULT_SIZES)

    def test_self_check_passes(self):
        C.self_check(FILES, SRC, RULES_V)


class FingerprintTest(unittest.TestCase):
    BASE = {"pos": "n.", "zh": ["湖", "海"], "gender": ["m"], "plural": "Seen"}

    def fp(self, **kw):
        s = dict(self.BASE)
        s.update(kw)
        return S.fingerprint("See", "A1", s)

    def test_sensitive(self):
        base = S.fingerprint("See", "A1", self.BASE)
        self.assertNotEqual(base, S.fingerprint("See", "A2", self.BASE))                   # 級別
        self.assertNotEqual(base, S.fingerprint("see", "A1", self.BASE))                   # 大小寫
        self.assertNotEqual(base, self.fp(zh=["海", "湖"]))                                  # zh 順序
        self.assertNotEqual(base, self.fp(note="x"))                                       # note
        self.assertNotEqual(base, self.fp(parts=["a", "b"]))                               # 不給 A 的欄位也算
        with_null = dict(self.BASE, fem=None)
        self.assertNotEqual(base, S.fingerprint("See", "A1", with_null))                   # 缺欄位 ≠ null

    def test_key_order_does_not_matter(self):
        rev = dict(reversed(list(self.BASE.items())))
        self.assertEqual(S.fingerprint("See", "A1", self.BASE), S.fingerprint("See", "A1", rev))

    def test_git_blob(self):
        self.assertEqual(S.git_blob(b""), "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")         # git hash-object /dev/null
        self.assertEqual(S.git_blob(b"hello\n"), "ce013625030ba8dba906f756967f9e9ca394464a")


class VerifyTest(unittest.TestCase):
    def verify(self, rid, src=SRC, man=MAN, rnd=None, raw=None):
        rnd = rnd if rnd is not None else copy.deepcopy(ROUNDS[rid])
        raw = raw if raw is not None else FILES[f"{rid}.json"]
        return S.verify_round(E.validate_round(rnd, RULES_V), raw, src, man)

    def mismatch(self, *a, **kw):
        with self.assertRaises(S.Mismatch) as cm:
            self.verify(*a, **kw)
        return "；".join(cm.exception.msgs)

    def test_all_pass(self):
        for rid in C.DEFAULT_ROUNDS:
            self.assertEqual(self.verify(rid), ["來源", "清冊"])

    def test_identity(self):
        # D0213 R01：別輪的檔放到 E9001.json，檔名與預期輪次都要抓得到；清冊本身合法也一樣
        rnd = E.validate_round(copy.deepcopy(ROUNDS["E9002"]), RULES_V)
        self.assertEqual(S.check_identity(rnd, "word/E9002.json", "E9002", C.DEFAULT_BATCH), ["檔名", "預期輪次", "預期批次"])
        for args in (("word/E9001.json",), (None, "E9001"), (None, None, "trial2")):
            with self.assertRaises(S.Mismatch):
                S.check_identity(rnd, *args)
        self.assertEqual(S.check_identity(rnd, "tmp/x.json"), [])            # 非標準檔名：靠明傳的輪號
        with self.assertRaises(S.Fatal):
            S.verify_round(rnd, None, SRC, MAN)                               # 核對清冊一定要原始位元組

    def test_commit_strict(self):
        # D0213 R02：給了預期的提交，輪次檔記 null 也不收
        src = S.Source(FINAL_B, INDEX_B, commit="a" * 40)
        msg = self.mismatch("E9001", src=src, man=None)
        self.assertIn("null", msg)

    def test_source_changed(self):
        rid, r = first_word(lambda r: len(r["senses"][0]["zh"]) >= 2)
        w = r["word"]
        msg = self.mismatch(rid, src=source_with(lambda d: d[w]["senses"][0]["zh"].reverse()))
        self.assertIn(f"{w} 義項 0", msg)
        self.assertIn("zh", msg)
        self.assertIn("來源版本", msg)
        msg = self.mismatch(rid, src=source_with(lambda d: d[w]["senses"][0].update(note="新的附註")))
        self.assertIn("note", msg)

    def test_null_vs_missing(self):
        rid, r = first_word(lambda r: r["senses"][0]["pos"] == "n." and "fem" not in r["senses"][0])
        w = r["word"]
        msg = self.mismatch(rid, src=source_with(lambda d: d[w]["senses"][0].update(fem=None)))
        self.assertIn(f"{w} 義項 0", msg)

    def test_parts_change_only_fp(self):
        rid, r = first_word(lambda r: True)
        w = r["word"]
        msg = self.mismatch(rid, src=source_with(lambda d: d[w]["senses"][0].update(parts=["X", "Y"], parts_form=["X", "Y"])))
        self.assertIn("fp", msg)

    def test_level_changed(self):
        rid, r = first_word(lambda r: r["level"] == "A1")
        w = r["word"]
        msg = self.mismatch(rid, src=source_with(mutate_index=lambda ix: ix["words"].update({w: "B1"})))
        self.assertIn(f"{w}：level", msg)

    def test_senses_reordered_or_removed(self):
        rid, r = first_word(lambda r: len(r["senses"]) >= 2)
        w = r["word"]
        msg = self.mismatch(rid, src=source_with(lambda d: d[w]["senses"].reverse()))
        self.assertIn(f"{w} 義項 0", msg)
        msg = self.mismatch(rid, src=source_with(lambda d: d[w]["senses"].pop()))
        self.assertIn("完整輪要全部義項", msg)

    def test_word_order_in_source(self):
        rid, r = first_word(lambda r: True)
        w = r["word"]
        final = json.loads(FINAL_B)
        k = next(n for n, e in enumerate(final) if e["word"] == w)
        final.append(final.pop(k))
        src = S.Source(json.dumps(final, ensure_ascii=False).encode("utf-8"), INDEX_B)
        msg = self.mismatch(rid, src=src)
        self.assertIn(f"{w}：seq", msg)

    def test_round_file_dropped_sense(self):
        rid, r = first_word(lambda r: len(r["senses"]) >= 2)
        rnd = copy.deepcopy(ROUNDS[rid])
        rec = next(x for x in rnd["words"] if x["word"] == r["word"])
        rec["senses"].pop()
        msg = self.mismatch(rid, rnd=rnd, raw=json.dumps(rnd, ensure_ascii=False).encode("utf-8"))
        self.assertIn("完整輪要全部義項", msg)
        self.assertIn("檔案 sha256", msg)
        self.assertIn("清冊有、輪次檔沒有", msg)

    def test_manifest_other_batch(self):
        other = C.build(SRC, RULES_V, "trial2", C.DEFAULT_SEED + 7, C.DEFAULT_ROUNDS, C.DEFAULT_SIZES)
        man = json.loads(other["manifest_trial2.json"])
        msg = self.mismatch("E9001", man=man)
        self.assertIn("batch_id", msg)
        self.assertIn("slots_sha256", msg)

    def test_manifest_missing_round(self):
        man = copy.deepcopy(MAN)
        man["rounds"] = [x for x in man["rounds"] if x["round"] != "E9003"]
        msg = self.mismatch("E9003", man=man)
        self.assertIn("清冊裡沒有 E9003", msg)

    def test_only_format_without_source(self):
        self.assertEqual(S.verify_round(E.validate_round(copy.deepcopy(ROUNDS["E9002"]), RULES_V)), [])


class ManifestFormatTest(unittest.TestCase):
    def bad(self, fn, rules_version=None):
        m = copy.deepcopy(MAN)
        fn(m)
        with self.assertRaises(S.Fatal):
            S.check_manifest(m, E.NORM_VERSION, rules_version)

    def test_good(self):
        S.check_manifest(copy.deepcopy(MAN), E.NORM_VERSION, RULES_V)

    def test_bad(self):
        def resign(m):
            m["slots_sha256"] = S.slots_sha(m["slots"])
        self.bad(lambda m: m.update(kind="x"))
        self.bad(lambda m: m.update(mode="formal"))
        self.bad(lambda m: m.update(extra=1))
        self.bad(lambda m: m.update(seed=True))
        self.bad(lambda m: m["slots"][0].update(n=5))                                    # 沒重簽：slots_sha256 不符
        self.bad(lambda m: (m["slots"][0].update(adopted="E9001"), resign(m)))
        self.bad(lambda m: (m["slots"].append(dict(m["slots"][0])), resign(m)))          # (word, i) 重複
        self.bad(lambda m: (m["slots"][0].update(n=99), resign(m)))                       # rounds 的句數對不上
        self.bad(lambda m: (m["slots"][0].update(round="E9999"), resign(m)))
        self.bad(lambda m: m["rounds"][0].update(file_sha256="X" * 64))
        self.bad(lambda m: m.update(norm_version=2))
        self.bad(lambda m: m["source"]["final"].update(path="final/x.json"))
        self.bad(lambda m: m["source"].update(commit="abc"))
        self.bad(lambda m: None, rules_version=RULES_V + 1)
        # D0213 R04、R05
        self.bad(lambda m: m.update(chunker={"name": "de_example_chunk", "version": 999}))
        self.bad(lambda m: m.update(chunker={"name": "de_example_chunk", "version": 1}))
        self.bad(lambda m: m.update(schema_version=1.0))
        self.bad(lambda m: m.update(fp_version=1.0))
        self.bad(lambda m: m.update(selection={}))
        self.bad(lambda m: m["rounds"].reverse())
        self.bad(lambda m: m["selection"]["quotas"]["E9001"].update(A1=99))
        self.bad(lambda m: m["selection"]["sizes"].update(E9001=99))
        self.bad(lambda m: (m["slots"].reverse(), resign(m)))
        # D0215 N03：selection 的結構與型別
        self.bad(lambda m: m["selection"]["coverage"].update(E9001=None))
        self.bad(lambda m: m["selection"]["sizes"].update(E9001=100.0))
        self.bad(lambda m: m["selection"]["quotas"]["E9001"].update(A1=34.0))
        self.bad(lambda m: m["selection"].update(classes=None))
        self.bad(lambda m: m["selection"].update(pool=0))
        self.bad(lambda m: m["selection"].update(order=[]))
        self.bad(lambda m: m["selection"].update(quota_rule=False))
        self.bad(lambda m: m["selection"]["classes"][0].pop("home"))
        self.bad(lambda m: m["selection"]["coverage"]["E9001"].pop("casepair_words"))
        self.bad(lambda m: m["selection"]["coverage"]["E9001"].update(prep=1.0))
        self.bad(lambda m: m["selection"]["pool"]["classes"].update(prep=True))
        # D0215 N04：孤立代理碼（讀得進來、算不了雜湊）
        self.bad(lambda m: m["slots"][0].update(word="\ud800"))
        with self.assertRaises(S.Fatal):
            S.check_manifest(copy.deepcopy(MAN), E.NORM_VERSION, RULES_V, require_commit=True)   # 預覽（commit null）不能進批

    def test_trial_round_names(self):
        m = copy.deepcopy(MAN)
        for x in m["rounds"]:
            x["round"] = x["round"].replace("E9", "E0")
        for x in m["slots"]:
            x["round"] = x["round"].replace("E9", "E0")
        for k in ("sizes", "quotas", "coverage"):
            m["selection"][k] = {r.replace("E9", "E0"): v for r, v in m["selection"][k].items()}
        m["slots_sha256"] = S.slots_sha(m["slots"])
        with self.assertRaises(S.Fatal):
            S.check_manifest(m, E.NORM_VERSION, RULES_V)


class RoundFieldsTest(unittest.TestCase):
    def bad(self, fn, rules_version=None):
        r = copy.deepcopy(ROUNDS["E9003"])
        fn(r)
        with self.assertRaises(E.Fatal):
            E.validate_round(r, rules_version)

    def test_new_fields(self):
        self.bad(lambda r: r.pop("schema_version"))
        self.bad(lambda r: r.update(schema_version=2))
        self.bad(lambda r: r.update(mode="supplement"))
        self.bad(lambda r: r.update(batch_id="批次"))
        self.bad(lambda r: r.update(norm_version=2))
        self.bad(lambda r: r.update(fp_version=True))
        self.bad(lambda r: r.update(chunker={"name": "x", "version": 1}))
        self.bad(lambda r: r.update(chunker={"name": "de_example_chunk", "version": 999}))   # D0213 R05
        self.bad(lambda r: r.update(chunker={"name": "de_example_chunk", "version": 1}))
        self.bad(lambda r: r.update(fp_version=1.0))
        self.bad(lambda r: r.update(schema_version=1.0))
        self.bad(lambda r: r.update(slots_sha256="0" * 63))
        self.bad(lambda r: r.update(extra=1))
        self.bad(lambda r: r["source"].pop("commit"))
        self.bad(lambda r: r["source"]["index"].update(sha256="A" * 64))
        self.bad(lambda r: r["words"][0].pop("seq"))
        self.bad(lambda r: r["words"][0].update(seq=0))
        self.bad(lambda r: r["words"][0].update(note="x"))
        self.bad(lambda r: r["words"][0]["senses"][0].update(fp="0"))
        self.bad(lambda r: r["words"][0]["senses"][0].update(parts=["a", "b"]))
        self.bad(lambda r: None, rules_version=RULES_V + 1)                               # 規則改過：要重切

    def test_forms_null_ok(self):
        r = next(x for x in ROUNDS[C.DEFAULT_ROUNDS[0]]["words"] if x["word"] == "möchten")
        self.assertIsNone(r["senses"][0]["forms"]["pret"])
        E.validate_round(copy.deepcopy(ROUNDS[C.DEFAULT_ROUNDS[0]]), RULES_V)
        rid, rec = first_word(lambda r: "forms" in r["senses"][0])
        rnd = copy.deepcopy(ROUNDS[rid])
        next(x for x in rnd["words"] if x["word"] == rec["word"])["senses"][0]["forms"].pop("pret")
        with self.assertRaises(E.Fatal):
            E.validate_round(rnd)


class SourceTest(unittest.TestCase):
    def test_report_mismatch(self):
        with self.assertRaises(S.Fatal):
            S.Source(FINAL_B, INDEX_B, b"no sha here")

    def test_reserved_keys_and_sets(self):
        with self.assertRaises(S.Fatal):
            source_with(lambda d: d["möchten"]["senses"][0].update(fp="x"))
        with self.assertRaises(S.Fatal):
            source_with(mutate_index=lambda ix: (ix["words"].pop("möchten"), ix.update(count=ix["count"] - 1)))
        with self.assertRaises(S.Fatal):
            S.Source(FINAL_B, INDEX_B, commit="HEAD")
        with self.assertRaises(S.Fatal):                                      # D0213 R09：perf 是空字串
            source_with(lambda d: d["fahren"]["senses"][0]["forms"].update(perf=""))
        with self.assertRaises(S.Fatal):                                      # D0215 N04：gender 的型別
            source_with(lambda d: d["Abfahrt"]["senses"][0].update(gender=1))
        with self.assertRaises(S.Fatal):
            source_with(lambda d: d["Abfahrt"]["senses"][0].update(gender=["x"]))
        final = json.loads(FINAL_B)
        next(e for e in final if e["word"] == "Abfahrt")["senses"][0]["note"] = "\ud800"     # JSON 的 \ud800 跳脫
        with self.assertRaises(S.Fatal):
            S.Source(json.dumps(final).encode("ascii"), INDEX_B)


class CliTest(unittest.TestCase):
    def cli(self, tool, *args):
        p = subprocess.run([sys.executable, "-I", tool, *args], capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout, p.stderr

    def test_trial_write_verify_round(self):
        with tempfile.TemporaryDirectory() as top:
            d = os.path.join(top, "out")
            code, out, err = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d)
            self.assertEqual(code, 0, err)
            self.assertEqual(sorted(os.listdir(d)), sorted(FILES))
            for n, data in FILES.items():
                self.assertEqual(rb(os.path.join(d, n)), data)
                self.assertEqual(os.stat(os.path.join(d, n)).st_mode & 0o777, 0o644)
            code, _, err = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d)              # 不覆蓋
            self.assertEqual(code, 2)
            self.assertIn("不覆蓋", err)
            code, out, _ = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d, "--verify")
            self.assertEqual(code, 0)
            man = os.path.join(d, MAN_NAME)
            for rid in C.DEFAULT_ROUNDS:
                code, out, err = self.cli(CHECK, "round", os.path.join(d, f"{rid}.json"), "--final", FINAL, "--index", INDEX, "--manifest", man)
                self.assertEqual(code, 0, err)
                self.assertIn("已核對：檔名、來源、清冊", out)
                code, out, err = self.cli(CHECK, "round", os.path.join(d, f"{rid}.json"), "--expect-round", rid,
                                          "--expect-batch", C.DEFAULT_BATCH, "--manifest", man)
                self.assertEqual(code, 0, err)
            self.assertEqual(os.listdir(top), ["out"])                                         # 暫存資料夾沒有留下來
            # D0213 R01：別輪的完整檔放錯路徑
            sw = os.path.join(top, "swap")
            shutil.copytree(d, sw)
            shutil.copy(os.path.join(sw, "E9002.json"), os.path.join(sw, "E9001.json"))
            code, _, err = self.cli(CHECK, "round", os.path.join(sw, "E9001.json"), "--final", FINAL, "--index", INDEX,
                                    "--manifest", os.path.join(sw, MAN_NAME))
            self.assertEqual(code, 1)
            self.assertIn("檔名是 E9001.json", err)
            code, _, err = self.cli(CHECK, "round", os.path.join(sw, "E9002.json"), "--expect-round", "E9001")
            self.assertEqual(code, 1)
            code, _, err = self.cli(CHECK, "check", os.path.join(REPO, "tests", "fixtures", "example", "E9901A.json"),
                                    os.path.join(sw, "E9001.json"), "--stage", "A")
            self.assertEqual(code, 2)                                                            # check：身分不對＝停批，不是 A 的錯
            self.assertIn("檔名", err)
            for opt in ("--final", "--manifest", "--expect-round", "--source-commit"):
                code, _, err = self.cli(CHECK, "round", os.path.join(d, "E9001.json"), opt, "")
                self.assertEqual(code, 2, opt)                                                   # 空字串不是省略
            code, _, err = self.cli(CHECK, "round", os.path.join(d, "E9001.json"), "--source-commit", "a" * 40)
            self.assertEqual(code, 2)                                                            # 要和 --final 一起給
            code, _, err = self.cli(CHECK, "round", os.path.join(d, "E9001.json"), "--final", FINAL, "--index", INDEX,
                                    "--source-commit", "a" * 40)
            self.assertEqual(code, 1)                                                            # 檔裡記 null
            code, _, _ = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", sw, "--verify")
            self.assertEqual(code, 1)
            os.remove(os.path.join(sw, "E9001.json"))
            shutil.copy(os.path.join(d, "E9001.json"), os.path.join(sw, "E9001.json"))
            shutil.copy(os.path.join(d, "E9001.json"), os.path.join(sw, "E9009.json"))
            code, _, err = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", sw, "--verify")
            self.assertEqual(code, 1)                                                            # 多出來的輪次檔
            self.assertIn("E9009.json", err)
            p = os.path.join(d, "E9002.json")
            with open(p, "ab") as f:
                f.write(b" ")                                                               # 只多一個空白：內容一樣、位元組不同
            code, _, err = self.cli(CHECK, "round", p, "--manifest", man)
            self.assertEqual(code, 1)
            self.assertIn("sha256", err)
            code, _, err = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d, "--verify")
            self.assertEqual(code, 1)
            self.assertIn("E9002.json", err)
            code, _, err = self.cli(CHECK, "round", p, "--final", FINAL)
            self.assertEqual(code, 2)

    def test_bad_inputs_exit_2(self):
        # D0215 N04：清冊有孤立代理碼、成品的 gender 型別錯 → 2，不是 traceback 的 1；N07：選用路徑給空字串 → 2
        fx = os.path.join(REPO, "tests", "fixtures", "example")
        with tempfile.TemporaryDirectory() as top:
            d = os.path.join(top, "out")
            self.assertEqual(self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d)[0], 0)
            man = os.path.join(d, MAN_NAME)
            m = json.loads(rb(man))
            m["slots"][0]["word"] = "\ud800"
            with open(man, "w", encoding="utf-8") as f:
                json.dump(m, f)
            for args in (("round", os.path.join(d, "E9001.json"), "--manifest", man),
                         ("check", os.path.join(fx, "E9901A.json"), os.path.join(d, "E9001.json"), "--stage", "A", "--manifest", man)):
                code, _, err = self.cli(CHECK, *args)
                self.assertEqual(code, 2, args)
                self.assertNotIn("Traceback", err)
            bad = os.path.join(top, "bad")
            os.makedirs(os.path.join(bad, "final"))
            shutil.copy(INDEX, bad)
            data = json.loads(FINAL_B)
            next(s for e in data for s in e["senses"] if s["pos"] == "n.")["gender"] = 1
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            with open(os.path.join(bad, S.FINAL_REL), "wb") as f:
                f.write(raw)
            with open(os.path.join(bad, S.REPORT_REL), "w", encoding="utf-8") as f:
                f.write("成品 de_final.json sha256 `" + S.sha256(raw) + "`")
            code, _, err = self.cli(TOOL, "trial", "--repo", bad, "--out-dir", os.path.join(top, "g"))
            self.assertEqual(code, 2)
            self.assertNotIn("Traceback", err)
        for opt in ("--lexicon", "--json", "--out"):
            code, _, err = self.cli(CHECK, "check", os.path.join(fx, "E9901A.json"), os.path.join(fx, "E9901.json"), "--stage", "F", opt, "")
            self.assertEqual(code, 2, opt)

    def test_env_errors(self):
        with tempfile.TemporaryDirectory() as d:
            new = os.path.join(d, "o")
            self.assertEqual(self.cli(TOOL, "trial", "--repo", d, "--out-dir", new)[0], 2)           # 沒有成品
            self.assertEqual(self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d)[0], 2)             # 已經存在
            self.assertEqual(self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", os.path.join(d, "no", "x"))[0], 2)
            self.assertEqual(self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", new, "--sizes", "100,50")[0], 2)
            self.assertEqual(self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", new, "--source-commit", "0" * 40)[0], 2)
            self.assertEqual(self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", new, "--rounds", "E0001", "--sizes", "25")[0], 2)
            for bad in ((",", ","), ("E9001,", "100,"), ("", "")):                                    # D0213 R09
                code, _, err = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", new, "--rounds", bad[0], "--sizes", bad[1])
                self.assertEqual(code, 2, bad)
                self.assertNotIn("Traceback", err)
            self.assertEqual(os.listdir(d), [])

    def test_publish_all_or_nothing(self):
        # D0213 R08：寫到一半失敗，不留下任何檔；發布前 out-dir 被別人建出來就不覆蓋
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "o")
            real_open = open
            calls = []

            def flaky(path, mode="r", *a, **kw):
                if "x" in mode:
                    calls.append(path)
                    if len(calls) == 2:
                        raise OSError(28, "No space left on device")
                return real_open(path, mode, *a, **kw)
            with mock.patch("builtins.open", flaky):
                with self.assertRaises(OSError):
                    C.publish(out, FILES, SRC, RULES_V)
            self.assertEqual(os.listdir(d), [])
            real = C._rename_noreplace
            # D0215 N05：檢查之後、改名之前被別人建出來——非空、空的資料夾都不替換
            for content in (b"other", None):
                out = os.path.join(d, "o" if content else "e")

                def race(a, b):
                    os.mkdir(b)
                    if content:
                        with real_open(os.path.join(b, "E9001.json"), "wb") as f:
                            f.write(content)
                    race.ino = os.stat(b).st_ino
                    return real(a, b)
                with mock.patch.object(C, "_rename_noreplace", race):
                    with self.assertRaises((S.Fatal, OSError)):
                        C.publish(out, FILES, SRC, RULES_V)
                self.assertEqual(os.stat(out).st_ino, race.ino)
                self.assertEqual(os.listdir(out), ["E9001.json"] if content else [])
            self.assertEqual(sorted(os.listdir(d)), ["e", "o"])

    def test_publish_paths(self):
        # D0215 N05：不收含 .. 的路徑；publish 與 verify 用同一個解析，經過符號連結也寫在驗的位置
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "real", "child"))
            os.symlink(os.path.join(d, "real", "child"), os.path.join(d, "link"))
            with self.assertRaises(S.Fatal):
                C.publish(os.path.join(d, "link", "..", "x"), FILES, SRC, RULES_V)
            with self.assertRaises(S.Fatal):
                C.verify(os.path.join(d, "link", "..", "x"), FILES)
            where = C.publish(os.path.join(d, "link", "x"), FILES, SRC, RULES_V)
            self.assertEqual(where, os.path.join(os.path.realpath(os.path.join(d, "real", "child")), "x"))
            self.assertEqual(C.verify(os.path.join(d, "link", "x"), FILES), [])
            self.assertEqual(sorted(os.listdir(d)), ["link", "real"])

    def test_source_commit(self):
        p = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True, text=True)
        if p.returncode != 0:
            self.skipTest("不是 git 工作目錄")
        head = p.stdout.strip()
        q = subprocess.run(["git", "-C", REPO, "rev-parse", f"{head}:{S.FINAL_REL}"], capture_output=True, text=True)
        if q.returncode != 0 or q.stdout.strip() != SRC.info["final"]["git_blob"] or \
                subprocess.run(["git", "-C", REPO, "rev-parse", f"{head}:{S.INDEX_REL}"], capture_output=True, text=True).stdout.strip() != SRC.info["index"]["git_blob"]:
            self.skipTest("工作目錄的成品和 HEAD 不同")
        with tempfile.TemporaryDirectory() as top:
            d = os.path.join(top, "o")
            code, _, err = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d, "--source-commit", head)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(rb(os.path.join(d, "E9001.json")))["source"]["commit"], head)
            code, _, err = self.cli(CHECK, "round", os.path.join(d, "E9001.json"), "--final", FINAL, "--index", INDEX,
                                    "--manifest", os.path.join(d, MAN_NAME), "--source-commit", head)
            self.assertEqual(code, 0, err)
            tree = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD^{tree}"], capture_output=True, text=True).stdout.strip()
            code, _, err = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", os.path.join(top, "t"), "--source-commit", tree)
            self.assertEqual(code, 2)                                                            # D0213 R02：tree 不是 commit
            self.assertIn("不是 commit", err)


if __name__ == "__main__":
    unittest.main()
