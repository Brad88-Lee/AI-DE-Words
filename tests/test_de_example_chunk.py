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
import subprocess
import sys
import tempfile
import unittest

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


class CliTest(unittest.TestCase):
    def cli(self, tool, *args):
        p = subprocess.run([sys.executable, "-I", tool, *args], capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout, p.stderr

    def test_trial_write_verify_round(self):
        with tempfile.TemporaryDirectory() as d:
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
                self.assertIn("已核對：來源、清冊", out)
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

    def test_env_errors(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.cli(TOOL, "trial", "--repo", d, "--out-dir", d)[0], 2)           # 沒有成品
            self.assertEqual(self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", os.path.join(d, "x"))[0], 2)
            self.assertEqual(self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d, "--sizes", "100,50")[0], 2)
            self.assertEqual(self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d, "--source-commit", "0" * 40)[0], 2)
            self.assertEqual(os.listdir(d), [])

    def test_source_commit(self):
        p = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True, text=True)
        if p.returncode != 0:
            self.skipTest("不是 git 工作目錄")
        head = p.stdout.strip()
        q = subprocess.run(["git", "-C", REPO, "rev-parse", f"{head}:{S.FINAL_REL}"], capture_output=True, text=True)
        if q.returncode != 0 or q.stdout.strip() != SRC.info["final"]["git_blob"] or \
                subprocess.run(["git", "-C", REPO, "rev-parse", f"{head}:{S.INDEX_REL}"], capture_output=True, text=True).stdout.strip() != SRC.info["index"]["git_blob"]:
            self.skipTest("工作目錄的成品和 HEAD 不同")
        with tempfile.TemporaryDirectory() as d:
            code, _, err = self.cli(TOOL, "trial", "--repo", REPO, "--out-dir", d, "--source-commit", head)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(rb(os.path.join(d, "E9001.json")))["source"]["commit"], head)


if __name__ == "__main__":
    unittest.main()
