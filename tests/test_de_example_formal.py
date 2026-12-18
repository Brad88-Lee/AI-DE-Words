#!/usr/bin/env python3
"""例句管線的正式批（D0232）：切輪（平均分、連號、採用試跑的句子）、清冊、總管的換批順序與存檔、舊批 F 的核對、到上限的處理。

執行（在 repo 根目錄）：python3 -I -m unittest discover -s tests -p test_de_example_formal.py -v
- 架子同 tests/example_env.py：暫存的 git repo、真的成品與索引。試跑三輪的 F 用 repo 裡真的 word/E900*F.json
  （切法固定，暫存 repo 切出來的字與 repo 的試跑輪相同）；正式輪的 F 是合成的佔位句。
"""
import contextlib
import copy
import io
import json
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import example_env as X            # noqa: E402
import de_check_example as E       # noqa: E402
import de_example_chunk as C       # noqa: E402
import de_example_src as SRC       # noqa: E402

S, W = X.S, X.W
TRIAL = ["E9001", "E9002", "E9003"]
RULES = os.path.join(X.SCRIPTS, "de_check_rules_example.json")
PLAN = {"formal-A1": ("E0001", "E0018", 1787, 8040), "formal-A2": ("E0019", "E0031", 1323, 5788), "formal-B1": ("E0032", "E0055", 2456, 11232)}


def put(e, rel, text):
    with open(e.path(rel), "w", encoding="utf-8", newline="") as f:
        f.write(text)


def finish(e, rounds, failed=()):
    """把目前這一批當成做完：failed 以外的輪次 word/ 裡要已經有 F。直接寫 state（不跑 A、B、C）。"""
    b = e.state()["batch"]
    for r in rounds:
        b["results"][r] = ({"outcome": "failed", "stage": "A", "reason": "a_file_error", "deliveries": {"A": 3, "B": 0, "C": 0}}
                           if r in failed else {"outcome": "ok", "f_sha256": S.sha256_file(e.path(f"word/{r}F.json"))})
    e.set_state(batch=b, round=rounds[-1], stage="done", status="done", pause_level=0)


def trial_done(e, failed=()):
    for r in TRIAL:
        if r not in failed:
            shutil.copy(os.path.join(X.ROOT, "word", f"{r}F.json"), e.path(f"word/{r}F.json"))
    finish(e, TRIAL, failed)


def forge_f(e, rid):
    """正式輪的 F：合成句，開頭換成輪號，跨輪不重複。"""
    put(e, f"word/{rid}F.json", X.a_text(X.synth_a(e.round_json(rid))).replace("Nr", rid))


class Base(unittest.TestCase):
    batch = "formal-A1"                                                  # None：停在試跑做完

    def setUp(self):
        self.e = X.Env(start=False)
        self.addCleanup(self.e.close)
        trial_done(self.e)
        if self.batch:
            self.e.switch(batch=self.batch)

    def st(self):
        return self.e.state()

    def man(self, batch="formal-A1"):
        return W.jread(self.e.path(f"word/manifest_{batch}.json"))

    def refused(self, batch="formal-A1", word=None, **kw):
        before = self.e.snapshot()
        with self.assertRaises(S.Fatal) as cm:
            self.e.switch(batch=batch, **kw)
        self.assertEqual(self.e.snapshot(), before)
        if word:
            self.assertIn(word, str(cm.exception))


class Switch(Base):
    def test_formal_a1(self):
        e, st, man = self.e, self.st(), self.man()
        b = st["batch"]
        self.assertEqual((st["round"], st["last_round"], st["stage"], st["status"]), ("E0001", "E0018", "A", "stopped"))
        self.assertEqual((b["mode"], b["past_batches"], b["results"], b["log"]), ("formal", ["trial1"], {}, {}))
        self.assertEqual(b["prev"]["round"], "E9003")
        self.assertEqual([r["words"] for r in man["rounds"]], [96] * 17 + [95])
        self.assertEqual([p["round"] for p in man["prior"]], TRIAL)
        # 每個槽恰好一個來源：要生的＋採用的＝這個級別的全部義項（R07）
        src = SRC.Source.from_paths(e.path("final/de_final.json"), e.path("de_word_index.json"))
        want = [(x["word"], k) for x in src.entries if src.level[x["word"]] == "A1" for k in range(len(x["senses"]))]
        got = [(s["word"], s["i"]) for s in man["slots"] + man["adopted"]]
        self.assertEqual((sorted(got), len(set(got))), (sorted(want), len(want)))
        trial_a1 = {w["word"] for r in TRIAL for w in e.round_json(r)["words"] if w["level"] == "A1"}
        self.assertEqual({a["word"] for a in man["adopted"]}, trial_a1)
        words = [w["word"] for r in b["rounds"] for w in e.round_json(r)["words"]]
        self.assertFalse(set(words) & trial_a1)
        self.assertEqual(words, sorted(words, key=src.pos.get))           # 照成品的順序
        # 上一批存檔，換批紀錄
        arch = W.jread(e.path("metrics/de_example_batch_trial1.json"))["batch"]
        self.assertEqual((arch["batch_id"], sorted(arch["results"])), ("trial1", TRIAL))
        self.assertIn("formal-A1（formal）：E0001～E0018，採用試跑 260 句", e.jobs())
        self.assertIsNone(e.act["wake"])
        for r in ("E0001", "E0018"):
            code, err = S.run_tool("de_check_example.py", ["round", e.path(f"word/{r}.json"), *S._example_round_args(e.repo, st, r)])
            self.assertEqual(code, 0, err)

    def test_whole_order(self):
        """A1 → A2 → B1：連號、舊批的 F 都帶著、三批加起來剛好是全部的句子；B1 之後沒有下一批。"""
        e = self.e
        for bid, (first, last, words, sents) in PLAN.items():
            if bid != "formal-A1":
                e.switch(batch=bid)
            b, man = self.st()["batch"], self.man(bid)
            self.assertEqual((b["rounds"][0], b["rounds"][-1]), (first, last))
            self.assertEqual((man["selection"]["total"]["words"], man["selection"]["total"]["sentences"]), (words, sents))
            self.assertLessEqual(max(r["words"] for r in man["rounds"]), 100)
            self.assertEqual(len(man["prior"]), 3 + int(first[1:]) - 1)
            for r in b["rounds"]:
                forge_f(e, r)
            finish(e, b["rounds"])
        self.assertEqual(self.st()["batch"]["past_batches"], ["trial1", "formal-A1", "formal-A2"])
        self.assertIsNone(S.next_batch(self.st()["batch"]))
        self.refused("formal-B1", "最後一批")


class Refusals(Base):
    batch = None

    def test_order(self):
        for bid in ("trial1", "trial2", "formal-A2", "formal-B1", "formal1"):
            self.refused(bid, "只能是 formal-A1")

    def test_first_batch_cannot_be_formal(self):
        e = X.Env(switch=False)
        self.addCleanup(e.close)
        with self.assertRaises(S.Fatal):
            e.switch(batch="formal-A1")

    def test_prior_files(self):
        e = self.e
        rel = "word/E9002F.json"
        good = e.text(rel)
        put(e, rel, good + "\n")
        self.refused(word="sha256")                                       # 收下之後被改過
        os.remove(e.path(rel))
        self.refused(word="缺少")
        put(e, rel, good)
        put(e, "word/E0007F.json", good)
        self.refused(word="多出")                                         # 孤立的 F
        os.remove(e.path("word/E0007F.json"))
        put(e, "word/E0001A.json", "[]")
        self.refused(word="已經有產物")
        os.remove(e.path("word/E0001A.json"))
        put(e, "metrics/de_example_batch_trial1.json", "{}")
        self.refused(word="已經存在")
        os.remove(e.path("metrics/de_example_batch_trial1.json"))
        put(e, "word/manifest_trial1.json", e.text("word/manifest_trial1.json") + " ")
        self.refused(word="manifest_trial1")

    def test_trial_recheck_error(self):
        """試跑的 F 用現在的規則重驗有 ERROR（就算 sha256 對得上）→ 不能佔槽、不換批。"""
        e = self.e
        f = W.jread(e.path("word/E9003F.json"))
        f[0]["senses"][0]["examples"][0]["form"] = ["Nichtimsatz"]
        put(e, "word/E9003F.json", X.a_text(f))
        finish(e, TRIAL)
        self.refused(word="重驗沒過")

    def test_rules_version_changed(self):
        e = self.e
        path = os.path.join(e.root, "rules.json")
        rules = W.jread(RULES)
        rules["version"] += 1
        S.jsave(path, rules)
        prior = os.path.join(e.root, "prior.json")
        S.jsave(prior, S._history(e.repo, self.st()["batch"]))
        args = ["formal", "--repo", e.repo, "--out-dir", os.path.join(e.root, "o"), "--batch-id", "formal-A1", "--prior", prior]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            codes = [C.main([*args, *x]) for x in (["--rules", path], [], ["--verify"], ["--max-words", "101", "--verify"])]
        self.assertEqual(codes, [2, 0, 0, 2])

    def test_source_changed_after_trial(self):
        """試跑之後成品改了試跑用過的字 → 停下，不猜；改了別的字不影響佔槽。"""
        e = self.e
        rules = E.Rules(RULES)
        hist = S._history(e.repo, self.st()["batch"])
        prior = hist["prior"]
        final = W.jread(e.path("final/de_final.json"))
        index = json.dumps(W.jread(e.path("de_word_index.json"))).encode()
        trial = {w["word"] for r in TRIAL for w in e.round_json(r)["words"]}

        def src(pick):
            data = copy.deepcopy(final)
            x = next(x for x in data if pick(x["word"]))
            x["senses"][0]["zh"] = x["senses"][0]["zh"] + ["測試"]
            return SRC.Source(json.dumps(data, ensure_ascii=False).encode(), index)
        trials = C.check_prior(e.repo, src(lambda w: w not in trial), prior, hist["failed"], rules)
        self.assertEqual(len(C.adopt(e.repo, src(lambda w: w not in trial), rules, "A1", prior, trials)), 65)
        with self.assertRaises(SRC.Fatal) as cm:
            C.adopt(e.repo, src(lambda w: w in trial), rules, "A1", prior, trials)
        self.assertIn("成品改過 1 個字", str(cm.exception))

    def test_failed_trial_round_goes_back_to_slots(self):
        """試跑失敗的輪沒有 F：它的字回正式清單（R07）。"""
        e = X.Env(start=False)
        self.addCleanup(e.close)
        trial_done(e, failed=("E9002",))
        e.switch(batch="formal-A1")
        man = W.jread(e.path("word/manifest_formal-A1.json"))
        self.assertEqual([p["round"] for p in man["prior"]], ["E9001", "E9003"])
        back = {w["word"] for w in e.round_json("E9002")["words"] if w["level"] == "A1"}
        self.assertLessEqual(back, {s["word"] for s in man["slots"]})
        self.assertEqual(man["selection"]["total"]["sentences"], 8040)


class History(Base):
    """D0234：換批時重驗已經做完的批次（H1、M1）、結果要齊（M2）、三輪全失敗（M3）、錯名的 F（L1）。"""
    batch = None

    def run_batch(self, *levels):
        for lv in levels:
            self.e.switch(batch=f"formal-{lv}")
            rounds = self.st()["batch"]["rounds"]
            for x in rounds:
                forge_f(self.e, x)
            finish(self.e, rounds)

    def commit(self, rel, data):
        e = self.e
        S.jsave(e.path(rel), data)
        who = ("-c", "user.name=t", "-c", "user.email=t@t")
        X.git(e.repo, *who, "add", rel)
        X.git(e.repo, *who, "commit", "-q", "-m", "test")
        e.head = X.git(e.repo, "rev-parse", "HEAD")

    def test_h1_level_swap_after_a1(self):
        """A1 做完後兩個詞對調級別：各級別的總數都不變，但一個義項會重複、另一個會漏掉 → 不換批。"""
        self.run_batch("A1")
        ix = W.jread(self.e.path("de_word_index.json"))
        d = ix["words"]
        d["abfahren"], d["Ahnung"] = d["Ahnung"], d["abfahren"]
        self.commit("de_word_index.json", ix)
        before = self.e.snapshot()
        with self.assertRaises(S.Fatal) as cm:
            self.e.switch(batch="formal-A2")
        self.assertIn("abfahren", str(cm.exception))
        self.assertIn("Ahnung", str(cm.exception))
        self.assertEqual(self.e.snapshot(), before)

    def test_h1_content_seq_and_commit(self):
        """已經做完的級別：意思改過 → 擋（隔一批也擋）；只有 seq 移位不擋。"""
        self.run_batch("A1", "A2")
        e = self.e
        src = SRC.Source.from_paths(e.path("final/de_final.json"), e.path("de_word_index.json"))
        man = self.man()
        moved = copy.deepcopy(man)
        for s in moved["slots"] + moved["adopted"]:
            s["seq"] += 1
        self.assertEqual(SRC.check_coverage(moved, src, seq=False), [])
        self.assertEqual(len(SRC.check_coverage(moved, src)), 2010)
        hist = S._history(e.repo, self.st()["batch"])
        word = man["slots"][0]["word"]
        data = copy.deepcopy(src.entries)
        next(x for x in data if x["word"] == word)["senses"][0]["zh"].append("測試")
        new = SRC.Source(json.dumps(data, ensure_ascii=False).encode(), W.read(e.path("de_word_index.json")).encode())
        C.check_prior(e.repo, src, hist["prior"], hist["failed"], E.Rules(RULES))
        with self.assertRaises(SRC.Fatal) as cm:
            C.check_prior(e.repo, new, hist["prior"], hist["failed"], E.Rules(RULES))
        self.assertIn(f"{word} 0", str(cm.exception))

    def test_m1_old_manifest_round_file_archive(self):
        e = self.e
        self.run_batch("A1", "A2")
        rel = "word/manifest_formal-A1.json"
        good = e.text(rel)
        m = W.jread(e.path(rel))
        for x in m["adopted"]:                                             # 整個字換成另一個真的有 F、但沒有這個字的試跑輪
            if x["word"] == "ankommen":
                self.assertEqual(x["round"], "E9001")
                x["round"] = "E9002"
        S.jsave(e.path(rel), m)
        self.refused("formal-B1", "manifest_formal-A1")                    # 總管：和存檔記的 sha256 不同
        hist = S._history
        with self.assertRaises(SRC.Fatal) as cm:                           # 切輪程式自己也抓得到來源輪次不對
            st = self.st()["batch"]
            arch = e.path("metrics/de_example_batch_formal-A1.json")
            keep = e.text("metrics/de_example_batch_formal-A1.json")
            x = W.jread(arch)
            x["batch"]["manifest_sha256"] = S.sha256_file(e.path(rel))
            S.jsave(arch, x)
            h = hist(e.repo, st)
            put(e, "metrics/de_example_batch_formal-A1.json", keep)
            src = SRC.Source.from_paths(e.path("final/de_final.json"), e.path("de_word_index.json"))
            C.check_prior(e.repo, src, h["prior"], h["failed"], E.Rules(RULES))
        self.assertIn("採用的槽", str(cm.exception))
        put(e, rel, good)
        for rel in ("word/E0001.json", "word/E9003.json", "metrics/de_example_batch_trial1.json", "metrics/de_example_batch_formal-A1.json"):
            keep = e.text(rel)
            os.remove(e.path(rel))
            self.refused("formal-B1", os.path.basename(rel))
            put(e, rel, keep)
        e.switch(batch="formal-B1")

    def test_m2_incomplete_results(self):
        e = self.e
        os.remove(e.path("word/E9003F.json"))
        b = self.st()["batch"]
        del b["results"]["E9003"]
        e.set_state(batch=b)
        for kw in ({"round": "E9002"}, {"round": "E9002", "last_round": "E9002", "batch": dict(b, rounds=b["rounds"][:2])}):
            raw = dict(W.jread(e.path("state.json")), **kw)
            S.jsave(e.path("state.json"), raw)
            before = e.snapshot()
            with self.assertRaises(S.Fatal):
                e.switch(batch="formal-A1")
            self.assertEqual(e.snapshot(), before)

    def test_m3_all_trial_rounds_failed(self):
        e = X.Env(start=False)
        self.addCleanup(e.close)
        trial_done(e, failed=TRIAL)
        e.switch(batch="formal-A1")
        man = W.jread(e.path("word/manifest_formal-A1.json"))
        self.assertEqual((man["prior"], man["adopted"], [x["round"] for x in man["failed"]]), ([], [], TRIAL))
        self.assertEqual(man["selection"]["total"], {"words": 1787, "senses": 2010, "sentences": 8040})
        self.assertEqual(sum(x["sentences"] for x in man["rounds"]), 8040)
        e.human("continue")
        self.assertEqual(e.deliver("A")["verdict"], "pass")

    def test_cli_prior_must_match_earlier_batches(self):
        """直接呼叫切輪程式、清單少一份試跑的 F（檔也拿掉）：和 A1 清冊記的 prior 不同 → 拒絕；說成失敗也一樣。"""
        self.run_batch("A1")
        e = self.e
        h = S._history(e.repo, self.st()["batch"])
        os.remove(e.path("word/E9001F.json"))
        h["prior"] = [x for x in h["prior"] if x["round"] != "E9001"]
        path = os.path.join(e.root, "prior.json")
        args = ["formal", "--repo", e.repo, "--out-dir", os.path.join(e.root, "o"), "--batch-id", "formal-A2", "--prior", path]
        for failed in ([], [{"round": "E9001", "batch_id": "trial1"}]):
            S.jsave(path, dict(h, failed=failed))
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(C.main(args), 2)
            self.assertIn("對不上" if not failed else "不一致", err.getvalue())

    def test_l1_odd_f_names(self):
        e = self.e
        for name in ("E０００１F.json", "E001F.json", "e0001F.json"):
            put(e, f"word/{name}", "[]")
            self.refused(word="檔名不對")
            os.remove(e.path(f"word/{name}"))
        e.switch(batch="formal-A1")
        put(e, "word/E０００１F.json", "[]")
        e.human("continue")
        self.assertEqual((self.st()["status"], self.st()["pause_reason"]), ("stopped", "inconsistent"))

    def test_l2_prompt_example_words_are_adopted(self):
        """三份 prompt 的範例字在 formal-A1 是採用的、不會再生；採用它們的那一輪若失敗，字會回到 slots（那時要另挑範例字）。"""
        words = {"fernsehen", "Sache"}

        def where(e):
            e.switch(batch="formal-A1")
            m = W.jread(e.path("word/manifest_formal-A1.json"))
            return [words & {s["word"] for s in m[k]} for k in ("adopted", "slots")]
        self.assertEqual(where(self.e), [words, set()])
        e = X.Env(start=False)
        self.addCleanup(e.close)
        trial_done(e, failed=("E9001",))
        self.assertEqual(where(e), [set(), words])

    def test_shared_constants(self):
        self.assertEqual((S.F_FILE, S.FORMAL_BATCHES), (SRC.F_FILE, tuple(SRC.FORMAL_BATCH)))


class Run(Base):
    def test_round_ok_then_prior_is_watched(self):
        e = self.e
        e.human("continue")
        for res in e.run_round_ok():
            self.assertEqual(res["verdict"], "pass", (res["reasons"], res["errors"][:2]))
        st = self.st()
        self.assertEqual((st["round"], st["stage"], st["status"]), ("E0002", "A", "waiting"))
        self.assertEqual(st["batch"]["results"]["E0001"]["outcome"], "ok")
        # 試跑晚到的交付：只關、不計數
        late = e.validate({"word/E9001A.json": "[]", "word_log/E9001A_done.md": "x\n"})
        self.assertEqual(late["verdict"], "drop")
        # 之前批次的 F 被改過、或多出來路不明的 F：收件時停批、PR 留著、不扣次數
        good = e.text("word/E9001F.json")
        for rel, text, why in (("word/E9001F.json", good + "\n", "之前的批次"), ("word/E9777F.json", good, "來路不明")):
            put(e, rel, text)
            res = e.deliver("A", apply=False)
            self.assertEqual((res["verdict"], res["halt"]), ("halt", "inconsistent"))
            self.assertIn(why, " ".join(res["reasons"]))
            if rel == "word/E9001F.json":
                put(e, rel, good)
            else:
                os.remove(e.path(rel))
        self.assertEqual(e.deliver("A")["verdict"], "pass")

    def test_limit_pauses_and_never_skips(self):
        """正式批到上限：短暫停、到期自動恢復多一次、再失敗就停止等人；redo 之後走完。從頭到尾不記 failed、不接下一輪（R03）。"""
        e = self.e
        e.human("continue")
        bad = X.synth_a(e.round_json())
        bad[0]["senses"][0]["examples"][0]["len"] = "長"
        for _ in range(3):
            self.assertEqual(e.deliver("A", out=X.a_text(bad))["verdict"], "fail")
        st = self.st()
        self.assertEqual((st["round"], st["status"], st["pause_reason"]), ("E0001", "paused", "a_file_error"))
        self.assertEqual(st["batch"]["results"], {})
        self.assertNotIn("試跑批", e.text("attempts/E0001A-try3/check_report.md"))
        e.now = st["paused_until"]
        S.on_resume_due(e.repo, e.now)
        self.assertEqual((self.st()["round"], self.st()["status"]), ("E0001", "waiting"))
        self.assertEqual(e.deliver("A", out=X.a_text(bad))["verdict"], "fail")
        st = self.st()
        self.assertEqual((st["round"], st["status"], st["batch"]["results"]), ("E0001", "stopped", {}))
        e.human("redo", stage="A")
        self.assertEqual([x["verdict"] for x in e.run_round_ok()], ["pass"] * 3)
        st = self.st()
        self.assertEqual((st["round"], sorted(st["batch"]["results"])), ("E0002", ["E0001"]))
        self.assertEqual(st["batch"]["results"]["E0001"]["deliveries"], {"A": 5, "B": 1, "C": 1})

    def test_manual_continue_resets_pause(self):
        """到期之前人工 continue：短暫停的額度歸零，再失敗是再一次短暫停（手冊寫明的差異，D0234 第二節第 3 題）。"""
        e = self.e
        e.human("continue")
        for _ in range(3):
            e.deliver("A", out="[]")
        e.human("continue")
        e.deliver("A", out="[]")
        self.assertEqual((self.st()["round"], self.st()["status"]), ("E0001", "paused"))

    def test_last_round_asks_human(self):
        e = self.e
        b = self.st()["batch"]
        for r in b["rounds"][:-1]:
            forge_f(e, r)
            b["results"][r] = {"outcome": "ok", "f_sha256": S.sha256_file(e.path(f"word/{r}F.json"))}
        e.set_state(batch=b, round="E0018")
        e.human("continue")
        for res in e.run_round_ok():
            self.assertEqual(res["verdict"], "pass", (res["reasons"], res["errors"][:2]))
        self.assertEqual(self.st()["status"], "done")
        note = e.act["open_issue"]
        self.assertIn("[批次結束] formal-A1", note["title"])
        self.assertIn("formal-A2", note["body"])
        self.assertNotIn("試跑", note["body"])
        with self.assertRaises(S.Fatal):
            e.human("continue")


class Shape(Base):
    def test_state(self):
        e, good = self.e, self.st()

        def bad(fn):
            st = copy.deepcopy(good)
            fn(st["batch"], st)
            S.jsave(e.path("state.json"), st)
            with self.assertRaises(S.Fatal):
                S.load_state(e.repo)
        bad(lambda b, st: b.update(mode="trial"))
        bad(lambda b, st: b.update(mode="x"))
        bad(lambda b, st: b.update(batch_id="trial2", manifest="word/manifest_trial2.json"))
        bad(lambda b, st: (st.update(round="E0002"), b["results"].update(E0001={"outcome": "failed"})))     # 正式批沒有 failed
        bad(lambda b, st: b.update(rounds=b["rounds"][:-1] + ["E9018"]))
        S.jsave(e.path("state.json"), good)
        S.load_state(e.repo)

    def test_manifest(self):
        rv = E.Rules(RULES).version
        good = self.man()
        SRC.check_manifest(copy.deepcopy(good), E.NORM_VERSION, rv, require_commit=True)
        src = SRC.Source.from_paths(self.e.path("final/de_final.json"), self.e.path("de_word_index.json"))
        self.assertEqual(SRC.check_coverage(good, src), [])

        def bad(fn):
            m = copy.deepcopy(good)
            fn(m)
            with self.assertRaises(SRC.Fatal):
                SRC.check_manifest(m, E.NORM_VERSION, rv)
        bad(lambda m: m.update(mode="trial"))
        bad(lambda m: m.update(mode=["formal"]))
        bad(lambda m: m.update(batch_id="formal-A2"))
        bad(lambda m: m.update(batch_id="x"))
        bad(lambda m: m.update(level="A2"))
        bad(lambda m: m.update(seed=1))
        bad(lambda m: m.update(prior=[]))
        bad(lambda m: m.update(failed=[{"round": "E9001", "batch_id": "trial1"}]))              # 同一輪又有 F 又失敗
        bad(lambda m: m.update(failed=[{"round": "E0001", "batch_id": "formal-A1"}]))
        bad(lambda m: m["prior"].reverse())
        bad(lambda m: m["prior"][0].update(f_sha256="x"))
        bad(lambda m: m["prior"][0].update(batch_id="formal-A1"))
        bad(lambda m: m["prior"].insert(0, {"round": "E0001", "batch_id": "formal-A1", "f_sha256": "0" * 64}))
        bad(lambda m: m["adopted"].reverse())
        bad(lambda m: m["adopted"].pop())                                  # total 對不上
        bad(lambda m: m["adopted"][0].update(round="E9009"))
        bad(lambda m: m["adopted"][0].update(word=m["slots"][0]["word"]))
        bad(lambda m: m["adopted"][0].update(i=True))
        bad(lambda m: m["selection"].update(max_words=101))
        bad(lambda m: m["selection"].update(max_words=99.0))
        bad(lambda m: m["selection"].update(split="x"))
        bad(lambda m: m["selection"]["total"].update(words=1))
        bad(lambda m: m["selection"]["sizes"].update(E0001=95))
        m = copy.deepcopy(good)                                            # 格式對、但和成品不同：涵蓋檢查抓得到
        m["adopted"][0]["fp"] = "0" * 64
        SRC.check_manifest(m, E.NORM_VERSION, rv)
        self.assertEqual(len(SRC.check_coverage(m, src)), 1)

    def test_even_sizes(self):
        self.assertEqual(SRC.even_sizes(1727, 100), [96] * 17 + [95])
        self.assertEqual(SRC.even_sizes(100, 100), [100])
        self.assertEqual(SRC.even_sizes(101, 100), [51, 50])
        self.assertEqual(SRC.even_sizes(0, 100), [])


class RealState(unittest.TestCase):
    def test_repo_state_loads(self):
        """repo 現在的 state.json（試跑做完，或之後的任何一批）這一版程式都讀得懂。"""
        S.load_state(X.ROOT)


if __name__ == "__main__":
    unittest.main()
