#!/usr/bin/env python3
"""de_example_chunk.py — 例句管線（輪次前綴 E）的切輪程式。不用 AI；只讀成品，不改成品、輪次、state.json 或任何管線的檔。

用法：
  python3 -I scripts/de_example_chunk.py trial --repo . --out-dir <資料夾> [--batch-id trial1] [--seed 20261217]
          [--rounds E9001,E9002,E9003] [--sizes 100,50,25] [--source-commit <40 碼>] [--verify]
  python3 -I scripts/de_example_chunk.py formal --repo . --out-dir <資料夾> --batch-id formal-A1｜formal-A2｜formal-B1
          --prior <已收的 F 清單.json> [--max-words 100] [--source-commit <40 碼>] [--verify]

trial：照 D0206 第七節＋D0208 R12 挑試跑的字、切三輪，寫出三個輪次檔（<輪次>.json）與一份槽位清冊
       （manifest_<批次>.json）。--out-dir 要是**還不存在**的資料夾（D0213 R08）：先寫進同一層的暫存資料夾、
       從磁碟讀回來用 de_check_example.py 的格式檢查與 de_example_src.verify_round 核對，過了才把整個資料夾改名成 --out-dir
       （一次發布：不會只留下前幾個檔；--out-dir 已經存在就停下、不覆蓋，空資料夾也一樣；不收含 .. 的路徑）。
       輪號只收 E9xxx（試跑；正式輪號另外切）。
  --verify：不寫檔。重切一次，和 --out-dir 裡現有的檔逐位元比，資料夾裡多出的輪次檔或清冊也算不同；不同就結束碼 1
       （給第 3 步搬進 word/ 前、或審查時重現）。
  --source-commit：成品所在的提交（40 碼）。給了就用 git 確認它是 commit 物件（不是 tree 或 blob），且這個提交裡的
       final/de_final.json、de_word_index.json 和讀到的檔相同，再記進輪次檔與清冊。不給就記 null：只能當本機預覽，
       進批（第 3 步的切批入口）一定要給（D0213 R02）。

挑字（試跑）：
  1. 每輪的級別配額＝字數的三分之一，餘數照 A1、A2、B1 的順序補（100 → 34／33／33、50 → 17／17／16、25 → 9／8／8）。
  2. 風險類（CLASSES）分兩種：「每輪必有」每一輪都至少一個字；「三輪合計必有」排到固定的一輪（home）。
     第一階段：照輪次、再照 CLASSES 的順序，替每一輪還沒涵蓋的類挑一個字（固定亂數種子、候選照成品順序）；
     第二階段：全部輪次的風險類都挑完之後，才照級別配額隨機補滿（先補滿前一輪不會吃掉後一輪的候選，D0213 R06）。
     「只差大小寫」一次挑一組（兩個字放同一輪），涵蓋照「同一輪裡兩個字都在」的完整組數算。三輪的字不重複。
     前綴 affix 只有 29 字、卻是「每輪必有」：明列的例外（D0213 第二節第 4 點）。
  3. 一輪裡的字照「級別 A1→A2→B1、同級別照成品的順序」排；seq＝成品裡的位置（1 起算）。
  4. 每個字帶全部義項（完整輪）；義項帶 i、n＝max(4, 意思數)、fp（指紋）與成品的欄位（不帶 parts、parts_form）。

formal（正式批，D0232）：一個級別一批，批次名決定級別；輪號接在已收的正式輪之後（formal-A1 從 E0001 起）。不用亂數。
  --prior：總管給的 {"prior":[{"round","batch_id","f_sha256"}…],"failed":[{"round","batch_id"}…]}：已經收下的每一份 F
     （試跑與之前的正式批）與試跑明確失敗的輪，都照輪號排。試跑三輪全失敗時 prior 是空的，全部的字都要生（D0234 M3）。
  1. 先核對歷史（read_prior、check_prior；D0234 H1、M1）：word/ 裡的 E####F.json 剛好是 prior、sha256 相同、沒有錯名的 F；
     每一批的清冊在、輪次檔的 sha256 和清冊相同、輪次齊（正式批每一輪都有 F；試跑的每一輪不是有 F 就是在 failed）；
     已經做完的正式批：它的 prior、failed 和現在的清單一致、採用的槽和試跑清冊逐筆相同，而且用**現在的成品**重算涵蓋
     （成品改過、或詞條換了級別，就停下由人決定遷移或重生；只有 seq 移位不擋）。
  2. 試跑的句子佔槽（adopt，R07）：每一份試跑的 F 用現在的規則重跑 D 檢查（階段 F、帶全部已收的 F），ERROR 要是 0；
     這個級別的字，輪次檔裡的義項要和現在的成品逐欄相同（含指紋）。有一項不過就停（結束碼 2），不猜、不自動改成重生。
  3. 要生的字＝這個級別的字扣掉採用的，照成品的順序、平均分成最少的輪數，每輪不超過 --max-words。
  4. 清冊列 slots（要生的）與 adopted（採用的），合起來剛好是這個級別的全部義項（de_example_src.check_coverage）。
  切輪程式的版本沒有升（長度表與試跑的切法不變，trial1 重切仍逐位元相同）；用清冊的 mode 分辨。

結束碼：0＝成功；1＝--verify 發現不同；2＝用法、環境或輸入檔錯誤（含挑不出某個風險類、--out-dir 已經存在、空的清單）。
規格：D0206 第二、七節＋D0208 第三節 R05、R07、R12＋D0211 第二節；正式批是 D0232。
"""
import argparse
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_example as E   # noqa: E402
import de_example_src as S     # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
Fatal = S.Fatal
DEFAULT_ROUNDS = ("E9001", "E9002", "E9003")
DEFAULT_SIZES = (100, 50, 25)
DEFAULT_SEED = 20261217
DEFAULT_BATCH = "trial1"

# 風險類（D0206 第七節、D0208 R12）：(id, 說明, scope)。scope：round＝每輪必有；total＝三輪合計必有。
# 順序就是挑字的順序：候選少的排前面。
CLASSES = (
    ("moechten", "möchten（pret、perf 是 null）", "total"),
    ("suffix", "後綴 affix（-mal、-weise）", "total"),
    ("gender", "同一個字不同義項不同性別（die／der See）", "total"),
    ("aux", "同一個動詞不同義項的完成式助動詞不同（fahren）", "total"),
    ("prefix", "前綴 affix（Lieblings-）", "round"),
    ("casepair", "只差大小寫的一組（essen／Essen，兩個都選）", "round"),
    ("prep", "介系詞", "round"),
    ("many", "有意思 4 個以上的義項", "round"),
    ("refl", "反身動詞", "round"),
    ("sep", "可分動詞", "round"),
    ("multiword", "多字詞條", "round"),
    ("multi", "多義項的字", "round"),
)


def classes_of(entry, fold_count):
    w, ss = entry["word"], entry["senses"]
    out = set()
    if w == "möchten":
        out.add("moechten")
    if len(w) > 1 and w.startswith("-"):
        out.add("suffix")
    if len(w) > 1 and w.endswith("-"):
        out.add("prefix")
    if len({tuple(s.get("gender") or ()) for s in ss if s["pos"] == "n."}) > 1:
        out.add("gender")
    aux = {s["forms"]["perf"].split()[0] for s in ss if isinstance(s.get("forms"), dict) and isinstance(s["forms"].get("perf"), str)}
    if len(aux) > 1:
        out.add("aux")
    if fold_count[w.casefold()] > 1:
        out.add("casepair")
    if any(s["pos"] == "prep." for s in ss):
        out.add("prep")
    if any(len(s["zh"]) >= 4 for s in ss):
        out.add("many")
    if any("refl" in s for s in ss):
        out.add("refl")
    if any("sep" in s for s in ss):
        out.add("sep")
    if " " in w:
        out.add("multiword")
    if len(ss) > 1:
        out.add("multi")
    return out


def quotas(size):
    base, rest = divmod(size, len(S.CEFR))
    return {lv: base + (1 if k < rest else 0) for k, lv in enumerate(S.CEFR)}


def complete_pairs(picked, mates):
    """picked 裡「只差大小寫」的完整組數（同一組的字都在 picked 裡）。"""
    have = set(picked)
    groups = {w.casefold() for w in picked if len(mates[w.casefold()]) > 1 and all(x in have for x in mates[w.casefold()])}
    return len(groups)


def select(src, rounds, sizes, seed):
    """回傳 ({輪次: [詞條,…]（已排序）}, selection 紀錄)。"""
    if not rounds or len(rounds) != len(sizes) or len(set(rounds)) != len(rounds):
        raise Fatal("--rounds 與 --sizes 要非空、個數一樣、輪次不能重複")
    for r in rounds:
        if not S.TRIAL_ROUND.fullmatch(r):
            raise Fatal(f"試跑的輪次要是 E9 加 3 個 ASCII 數字（E9001～）：{r!r}（正式輪號不能用在試跑，D0213 R04）")
    if any(s < 2 * len(CLASSES) for s in sizes):
        raise Fatal(f"每輪至少 {2 * len(CLASSES)} 字（風險類要放得下）")
    rng = random.Random(seed)
    words = [e["word"] for e in src.entries]
    fold_count = {}
    for w in words:
        fold_count[w.casefold()] = fold_count.get(w.casefold(), 0) + 1
    cls = {e["word"]: classes_of(e, fold_count) for e in src.entries}
    mates = {}
    for w in words:
        mates.setdefault(w.casefold(), []).append(w)
    totals = [c for c, _, sc in CLASSES if sc == "total"]
    home = {c: rounds[k % len(rounds)] for k, c in enumerate(totals)}
    used, plan, record = set(), {}, {"sizes": dict(zip(rounds, sizes)), "quotas": {}, "coverage": {}}
    left = {rid: quotas(size) for rid, size in zip(rounds, sizes)}
    picked = {rid: [] for rid in rounds}

    def take(rid, unit):
        for w in unit:
            picked[rid].append(w)
            used.add(w)
            left[rid][src.level[w]] -= 1

    def covered(c, rid):
        if c == "casepair":
            return complete_pairs(picked[rid], mates) > 0
        return any(c in cls[w] for w in picked[rid])

    # 第一階段：每一輪的風險類
    for rid in rounds:
        for c, label, scope in CLASSES:
            if scope == "total" and home[c] != rid:
                continue
            if covered(c, rid):
                continue
            units = []
            for w in words:
                if c not in cls[w] or w in used:
                    continue
                unit = sorted(mates[w.casefold()], key=src.pos.get) if c == "casepair" else [w]
                if c == "casepair" and (unit[0] != w or len(unit) != 2 or any(x in used for x in unit)):
                    continue
                need = {}
                for x in unit:
                    need[src.level[x]] = need.get(src.level[x], 0) + 1
                if all(left[rid][lv] >= n for lv, n in need.items()):
                    units.append(unit)
            if not units:
                raise Fatal(f"{rid} 挑不出「{label}」的字（級別配額或已用過的字擋住了）")
            take(rid, rng.choice(units))
    # 第二階段：各輪照級別配額補滿
    for rid, size in zip(rounds, sizes):
        for lv in S.CEFR:
            pool = [w for w in words if src.level[w] == lv and w not in used]
            if left[rid][lv] < 0 or len(pool) < left[rid][lv]:
                raise Fatal(f"{rid} 的 {lv} 配額補不滿")
            take(rid, rng.sample(pool, left[rid][lv]))
        got = sorted(picked[rid], key=lambda w: (S.CEFR.index(src.level[w]), src.pos[w]))
        plan[rid] = got
        record["quotas"][rid] = quotas(size)
        cov = {c: sum(1 for w in got if c in cls[w]) for c, _, _ in CLASSES}
        cov["casepair"] = complete_pairs(got, mates)                     # 完整組數（D0213 R06）
        cov["casepair_words"] = sum(1 for w in got if "casepair" in cls[w])   # 成品裡有搭檔的字數（含搭檔不在這一輪的）
        record["coverage"][rid] = cov
    for c, label, scope in CLASSES:
        got = [record["coverage"][r][c] for r in rounds]
        if (scope == "round" and min(got) < 1) or (scope == "total" and sum(got) < 1):
            raise Fatal(f"風險類「{label}」沒有涵蓋到（程式錯誤）")
    record["classes"] = [{"id": c, "label": label, "scope": scope, **({"home": home[c]} if scope == "total" else {})}
                         for c, label, scope in CLASSES]
    record["pool"] = {"words": {lv: sum(1 for w in words if src.level[w] == lv) for lv in S.CEFR},
                      "classes": {c: sum(1 for w in words if c in cls[w]) for c, _, _ in CLASSES}}
    record["order"] = S.ORDER_RULE
    record["quota_rule"] = S.QUOTA_RULE
    return plan, record


def build(src, rules_version, batch_id, seed, rounds, sizes):
    """回傳 {檔名: 位元組}（三個輪次檔與清冊）。不寫檔。"""
    if not S.BATCH_ID.fullmatch(batch_id) or batch_id in S.FORMAL_BATCH:
        raise Fatal(f"--batch-id 要是 1～40 個英數字、底線、點、連字號（英數字開頭），也不能是正式批的名字：{batch_id!r}")
    plan, record = select(src, rounds, sizes, seed)
    common = {"batch_id": batch_id, "chunker": dict(S.CHUNKER), "rules_version": rules_version,
              "norm_version": E.NORM_VERSION, "fp_version": S.FP_VERSION, "source": src.info}
    recs = {rid: [src.word_record(w) for w in plan[rid]] for rid in rounds}
    slots = [{"word": r["word"], "i": s["i"], "level": r["level"], "seq": r["seq"], "round": rid, "n": s["n"], "fp": s["fp"], "adopted": None}
             for rid in rounds for r in recs[rid] for s in r["senses"]]
    ssha = S.slots_sha(slots)
    files, entries = round_files(recs, common, ssha)
    head = {"schema_version": S.SCHEMA_VERSION, "kind": "example_manifest", "mode": "trial", **common, "seed": seed,
            "selection": record, "rounds": entries, "slots_sha256": ssha}
    files[f"manifest_{batch_id}.json"] = S.dump_lines(head, "slots", slots)
    return files


# ---------- 正式批（D0232） ----------

def read_prior(path):
    """總管給的已收 F 清單。只驗型別；輪號、批次、順序的關係由清冊檢查（de_example_src._check_formal）驗。"""
    data = E.W.read_json(path, "已收的 F 清單")
    if not isinstance(data, dict) or set(data) != {"prior", "failed"} or not (data["prior"] or data["failed"]):
        raise Fatal("--prior 要是 {prior, failed} 兩個陣列，不能兩個都空")
    out = []
    for name, keys in (("prior", S.PRIOR_KEYS), ("failed", S.FAILED_KEYS)):
        items = data[name]
        if not isinstance(items, list) or not all(
                isinstance(p, dict) and set(p) == set(keys) and all(isinstance(v, str) for v in p.values()) for p in items):
            raise Fatal(f"--prior 的 {name} 要是陣列，每筆剛好有 {'、'.join(keys)}（字串）")
        for p in items:
            if not S.ROUND_NAME.fullmatch(p["round"]) or not S.BATCH_ID.fullmatch(p["batch_id"]) \
                    or not S.HEX64.fullmatch(p.get("f_sha256", "0" * 64)):
                raise Fatal(f"--prior 的值不對：{p['round']!r}、{p['batch_id']!r}")
        rounds = [p["round"] for p in items]
        if rounds != sorted(set(rounds)):
            raise Fatal(f"--prior 的 {name} 要照輪號排、不重複")
        out.append([{k: p[k] for k in keys} for p in items])
    return tuple(out)


def _read(path, what):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as e:
        raise Fatal(f"{what}讀不到：{path}（{e.strerror}）")


def check_prior(repo, src, prior, failed, rules):
    """已經做完的批次和清單、清冊、輪次檔、現在的成品都對得上（R05、R07、D0234 H1、M1～M3）。回傳 {試跑的批次名: 清冊}。"""
    word = os.path.join(repo, "word")
    want = {p["round"]: p for p in prior}
    names = os.listdir(word)
    odd = sorted(n for n in names if n.endswith("F.json") and not re.fullmatch(S.F_FILE, n))
    if odd:
        raise Fatal(f"word/ 有檔名不對的 F：{odd[:3]}（先由人處理）")
    have = sorted(m.group(1) for m in map(E.ACCEPTED_F.fullmatch, names) if m)
    if have != sorted(want):
        raise Fatal(f"word/ 裡的 F 和已收的清單不同：多出 {sorted(set(have) - set(want))}、缺少 {sorted(set(want) - set(have))}")
    for rid, p in want.items():
        if S.sha256(_read(os.path.join(word, f"{rid}F.json"), "已收的 F ")) != p["f_sha256"]:
            raise Fatal(f"word/{rid}F.json 和收下時的 sha256 不同（被改過）")
    mans = {}
    for bid in sorted({p["batch_id"] for p in (*prior, *failed)}):
        formal = bid in S.FORMAL_BATCH
        man = S.check_manifest(E.W.read_json(os.path.join(word, f"manifest_{bid}.json"), f"批次 {bid} 的清冊"),
                               E.NORM_VERSION, None if formal else rules.version, require_commit=True)
        if man["batch_id"] != bid:
            raise Fatal(f"manifest_{bid}.json 裡的批次是 {man['batch_id']}")
        mine = [r["round"] for r in man["rounds"]]
        got = [p["round"] for p in prior if p["batch_id"] == bid]
        lost = [p["round"] for p in failed if p["batch_id"] == bid]
        if sorted(got + lost) != mine or (formal and lost):
            raise Fatal(f"批次 {bid} 已收 {got}、失敗 {lost}，和清冊的 {mine} 對不上（每一輪都要有結果）")
        for r in man["rounds"]:
            if S.sha256(_read(os.path.join(word, f"{r['round']}.json"), "輪次檔")) != r["file_sha256"]:
                raise Fatal(f"word/{r['round']}.json 和清冊 {bid} 記的 sha256 不同（被改過）")
        mans[bid] = man
    trials = {b: m for b, m in mans.items() if b not in S.FORMAL_BATCH}
    if len(trials) != 1:
        raise Fatal(f"正式批之前要剛好有一個試跑批：{sorted(trials)}")
    for bid, man in mans.items():
        if bid not in trials:
            _check_done(bid, man, src, prior, failed, next(iter(trials.values())))
    return trials


def _check_done(bid, man, src, prior, failed, trial):
    """已經做完的正式批：和現在的清單、試跑清冊、現在的成品一致。各批對同一份成品都剛好涵蓋自己的級別，
    而一個詞條只有一個級別，所以批與批之間也不會有重複或漏掉的槽（D0234 H1）。"""
    before = S.CEFR[:S.CEFR.index(man["level"])]
    if man["failed"] != failed or man["prior"] != [p for p in prior if p["batch_id"] not in S.FORMAL_BATCH
                                                   or S.FORMAL_BATCH[p["batch_id"]] in before]:
        raise Fatal(f"清冊 {bid} 的 prior、failed 和現在的清單不一致（之前批次的 F 少了或換過）")
    ok = {p["round"] for p in prior}
    key = lambda s: (s["word"], s["i"], s["round"], s["n"], s["fp"])
    if sorted(map(key, man["adopted"])) != sorted(key(s) for s in trial["slots"] if s["level"] == man["level"] and s["round"] in ok):
        raise Fatal(f"清冊 {bid} 採用的槽和試跑清冊不同（來源輪次、句數或指紋）")
    bad = S.check_coverage(man, src, seq=False)
    if bad:
        raise Fatal(f"批次 {bid} 做完之後成品改過，{len(bad)} 處對不上：{'；'.join(bad[:6])}（先由人決定遷移或重生，R05）")


def recheck_trial(repo, rid, man, rules):
    """試跑的一輪用現在的規則重驗（R07）：輪次檔的格式、身分、和它自己的清冊；F 的 D 檢查要 PASS。回傳輪次檔。"""
    word = os.path.join(repo, "word")
    path = os.path.join(word, f"{rid}.json")
    raw = _read(path, "試跑的輪次檔")
    try:
        data = E.W.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise Fatal(f"{path} 不是合法的 JSON（{str(e)[:80]}）")
    rnd = E.validate_round(data, rules.version)
    try:
        S.check_identity(rnd, path, rid, man["batch_id"])
        S.verify_round(rnd, raw, None, man)
    except S.Mismatch as e:
        raise Fatal(f"試跑的輪次檔 {rid} 和清冊對不上：{'；'.join(e.msgs[:3])}")
    out = os.path.join(word, f"{rid}F.json")
    _raw, raw_error = E.read_strict_array(out, "試跑的 F")
    entries, bad, meta = E.W.load_output(out)
    accepted, info = E.load_accepted(word, rid)
    res = E.check_file(entries, bad, rnd, rules, "F", 1, meta, accepted, None, os.path.getsize(out),
                       raw_error=raw_error, accepted_info=info)
    if res["gate"] != "PASS" or res["counts"]["ERROR"] or res["checked_sentences"] != res["expected_sentences"]:
        raise Fatal(f"試跑的 {rid}F.json 用現在的規則重驗沒過（ERROR {res['counts']['ERROR']}）：不能佔槽，先由人決定怎麼處理")
    return rnd


def adopt(repo, src, rules, level, prior, trials):
    """這個級別採用試跑句子的槽（清冊的 adopted，照 seq、i）。"""
    out, seen, bad = [], set(), []
    for p in prior:
        if p["batch_id"] not in trials:
            continue
        rnd = recheck_trial(repo, p["round"], trials[p["batch_id"]], rules)
        for r in rnd["words"]:
            w = r["word"]
            if w not in src.pos or src.level[w] != r["level"] or r["senses"] != src.word_record(w)["senses"]:
                bad.append(f"{p['round']} {w}")                        # 任何級別都查：早一點發現成品改過
                continue
            if w in seen:
                raise Fatal(f"{w} 在兩個試跑輪都有：每個槽恰好一個來源（R07）")
            seen.add(w)
            if r["level"] == level:
                out += [{"word": w, "i": s["i"], "level": level, "seq": src.pos[w] + 1, "round": p["round"], "n": s["n"], "fp": s["fp"]}
                        for s in r["senses"]]
    if bad:
        raise Fatal(f"試跑之後成品改過 {len(bad)} 個字，例句可能對錯義項：{'、'.join(bad[:5])}（先由人決定重生或遷移，R05）")
    return sorted(out, key=lambda a: (a["seq"], a["i"]))


def build_formal(repo, src, rules, batch_id, prior, failed, max_words):
    """回傳 {檔名: 位元組}（輪次檔與清冊）。不寫檔。"""
    if batch_id not in S.FORMAL_BATCH:
        raise Fatal(f"正式批的批次名要是 {'、'.join(S.FORMAL_BATCH)} 之一：{batch_id!r}")
    if not 1 <= max_words <= S.FORMAL_MAX_WORDS:
        raise Fatal(f"--max-words 要是 1～{S.FORMAL_MAX_WORDS}：{max_words}")
    level = S.FORMAL_BATCH[batch_id]
    trials = check_prior(repo, src, prior, failed, rules)
    adopted = adopt(repo, src, rules, level, prior, trials)
    used = {a["word"] for a in adopted}
    words = [e["word"] for e in src.entries if src.level[e["word"]] == level and e["word"] not in used]
    if not words:
        raise Fatal(f"{level} 沒有要生的字")
    first = max([int(p["round"][1:]) for p in prior if p["batch_id"] in S.FORMAL_BATCH], default=0) + 1
    recs, k = {}, 0
    for j, size in enumerate(S.even_sizes(len(words), max_words)):
        recs[f"E{first + j:04d}"] = [src.word_record(w) for w in words[k:k + size]]
        k += size
    slots = [{"word": r["word"], "i": s["i"], "level": level, "seq": r["seq"], "round": rid, "n": s["n"], "fp": s["fp"], "adopted": None}
             for rid, rs in recs.items() for r in rs for s in r["senses"]]
    common = {"batch_id": batch_id, "chunker": dict(S.CHUNKER), "rules_version": rules.version,
              "norm_version": E.NORM_VERSION, "fp_version": S.FP_VERSION, "source": src.info}
    ssha = S.slots_sha(slots)
    files, entries = round_files(recs, common, ssha)
    selection = {"max_words": max_words, "split": S.SPLIT_RULE, "order": S.ORDER_RULE,
                 "sizes": {rid: len(rs) for rid, rs in recs.items()},
                 "total": {"words": len(words) + len(used), "senses": len(slots) + len(adopted),
                           "sentences": sum(s["n"] for s in (*slots, *adopted))}}
    head = {"schema_version": S.SCHEMA_VERSION, "kind": "example_manifest", "mode": "formal", **common, "level": level,
            "selection": selection, "prior": prior, "failed": failed, "rounds": entries, "slots_sha256": ssha, "adopted": adopted}
    files[f"manifest_{batch_id}.json"] = S.dump_lines(head, "slots", slots)
    return files


def round_files(recs, common, ssha):
    """{輪次: 詞條清單} → ({檔名: 位元組}, 清冊的 rounds)。試跑與正式批共用。"""
    files, entries = {}, []
    for rid, rs in recs.items():
        head = {"schema_version": S.SCHEMA_VERSION, "round": rid, "kind": "example", "mode": "full", **common,
                "slots_sha256": ssha, "count": len(rs), "lengths": S.LENGTHS}
        data = S.dump_lines(head, "words", rs)
        files[f"{rid}.json"] = data
        entries.append({"round": rid, "file_sha256": S.sha256(data), "words": len(rs),
                        "senses": sum(len(r["senses"]) for r in rs),
                        "sentences": sum(s["n"] for r in rs for s in r["senses"])})
    return files, entries


def self_check(files, src, rules_version):
    """寫出去之前，照讀檔的人會做的再驗一次：清冊格式、每個輪次檔的格式、和來源與清冊的核對。"""
    name = next(n for n in files if n.startswith("manifest_"))
    man = S.check_manifest(E.W.loads(files[name].decode("utf-8")), E.NORM_VERSION, rules_version)
    for n, data in files.items():
        if n == name:
            continue
        rnd = E.validate_round(E.W.loads(data.decode("utf-8")), rules_version)
        S.check_identity(rnd, n, expect_batch=man["batch_id"])
        S.verify_round(rnd, data, src, man)


def _git(repo, *args):
    try:
        p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise Fatal(f"--source-commit 要用 git 核對，git 跑不起來：{e}")
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def check_commit(repo, commit, src):
    """commit 要是 commit 物件（tree、blob 都不收，D0213 R02），而且裡面的成品與索引檔和讀到的相同。"""
    rc, out, err = _git(repo, "cat-file", "-t", commit)
    if rc != 0 or out != "commit":
        raise Fatal(f"--source-commit：{commit} 不是 commit 物件（git cat-file -t：{out or err[:120]}）")
    for rel, key in ((S.FINAL_REL, "final"), (S.INDEX_REL, "index")):
        rc, out, err = _git(repo, "rev-parse", f"{commit}:{rel}")
        if rc != 0:
            raise Fatal(f"--source-commit：在 {commit} 找不到 {rel}（{err[:120]}）")
        if out != src.info[key]["git_blob"]:
            raise Fatal(f"--source-commit：{commit} 裡的 {rel} 和讀到的檔不同")


def read_back(folder, files):
    """從磁碟讀回 files 裡的每個檔；回傳 {檔名: 位元組}。"""
    out = {}
    for n in files:
        with open(os.path.join(folder, n), "rb") as f:
            out[n] = f.read()
    return out


def resolve_out(out_dir):
    """--out-dir 的實際位置（publish 與 verify 共用，D0215 N05）：不收含 .. 的路徑（經過符號連結時 normpath 與
    檔案系統的解讀不同）；上一層照檔案系統解析（realpath），再接上最後一段名稱。"""
    if not out_dir:
        raise Fatal("--out-dir 是空字串")
    parts = out_dir.replace(os.sep, "/").split("/")
    if ".." in parts:
        raise Fatal(f"--out-dir 不能含 ..：{out_dir}（經過符號連結時，寫的位置和驗的位置可能不同；D0215 N05）")
    base = os.path.basename(os.path.normpath(out_dir))
    if base in ("", ".", "/"):
        raise Fatal(f"--out-dir 要指到一個資料夾名稱：{out_dir}")
    return os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(out_dir))), base)


def _rename_noreplace(src_dir, dst):
    """把 src_dir 改名成 dst，dst 已經存在（就算是空資料夾）就失敗、不替換。
    Linux 用 renameat2(RENAME_NOREPLACE)；其他系統或核心不支援時，退回「再查一次＋os.rename」，
    這時只靠單一寫入者（總管在自己的暫存父資料夾裡呼叫）保證（D0215 N05）。"""
    if sys.platform.startswith("linux"):
        try:
            import ctypes
            import errno
            libc = ctypes.CDLL(None, use_errno=True)
            fn = libc.renameat2
            fn.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
            fn.restype = ctypes.c_int
        except (OSError, AttributeError, ImportError):
            fn = None
        if fn is not None:
            at_fdcwd, noreplace = -100, 1
            if fn(at_fdcwd, os.fsencode(src_dir), at_fdcwd, os.fsencode(dst), noreplace) == 0:
                return
            err = ctypes.get_errno()
            if err == errno.EEXIST:
                raise Fatal(f"--out-dir 在檢查之後被建立了，不覆蓋：{dst}")
            if err not in (errno.ENOSYS, errno.EINVAL, getattr(errno, "ENOTSUP", errno.EINVAL)):
                raise OSError(err, os.strerror(err), dst)
    if os.path.lexists(dst):
        raise Fatal(f"--out-dir 在檢查之後被建立了，不覆蓋：{dst}")
    os.rename(src_dir, dst)


def publish(out_dir, files, src, rules_version):
    """一次發布（D0213 R08、D0215 N05）：out_dir 要還不存在；先寫進同一層的暫存資料夾，讀回來和記憶體的位元組比、
    再照讀檔的人會做的核對一次（self_check），都過了才把暫存資料夾改名成 out_dir（不替換已存在的資料夾，空的也不行）。
    失敗就刪掉暫存資料夾，out_dir 不會出現。回傳實際的位置。"""
    out_dir = resolve_out(out_dir)
    parent = os.path.dirname(out_dir)
    if os.path.lexists(out_dir):
        raise Fatal(f"--out-dir 已經存在，不覆蓋：{out_dir}（要給一個還不存在的資料夾）")
    if not os.path.isdir(parent):
        raise Fatal(f"--out-dir 的上一層不是資料夾：{parent}")
    tmp = tempfile.mkdtemp(prefix=f".{os.path.basename(out_dir)}.", dir=parent)
    try:
        for n, data in files.items():
            with open(os.path.join(tmp, n), "xb") as f:
                f.write(data)
            os.chmod(os.path.join(tmp, n), 0o644)
        back = read_back(tmp, files)
        if back != files:
            raise Fatal("寫出去的檔讀回來和要寫的不同（磁碟或檔案系統的問題）")
        self_check(back, src, rules_version)
        os.chmod(tmp, 0o755)
        _rename_noreplace(tmp, out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return out_dir


def verify(out_dir, files):
    """和 out_dir 現有的檔逐位元比；out_dir 裡多出的輪次檔（E####.json）或清冊（manifest_*.json）也算不同。
    位置和 publish 用同一個解析（resolve_out）。"""
    out_dir = resolve_out(out_dir)
    diff = []
    try:
        names = os.listdir(out_dir)
    except OSError as e:
        raise Fatal(f"--out-dir 讀不到：{out_dir}（{e.strerror}）")
    for n in sorted(names):
        if n not in files and (S.ROUND_FILE.fullmatch(n) or (n.startswith("manifest_") and n.endswith(".json"))):
            diff.append(f"{n}（多出來的）")
    for n, data in files.items():
        p = os.path.join(out_dir, n)
        try:
            with open(p, "rb") as f:
                old = f.read()
        except OSError:
            diff.append(f"{n}（不存在）")
            continue
        if old != data:
            diff.append(n)
    return diff


def _csv(v, conv=str):
    parts = [x.strip() for x in v.split(",")]
    if not parts or any(not x for x in parts):
        raise argparse.ArgumentTypeError("要是逗號分開、沒有空項的清單（D0213 R09）")
    try:
        return tuple(conv(x) for x in parts)
    except ValueError:
        raise argparse.ArgumentTypeError("格式不對")


def main(argv=None):
    ap = argparse.ArgumentParser(description="例句管線的切輪程式")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trial", help="切試跑三輪與槽位清冊")
    t.add_argument("--batch-id", default=DEFAULT_BATCH)
    t.add_argument("--seed", type=int, default=DEFAULT_SEED)
    t.add_argument("--rounds", type=_csv, default=DEFAULT_ROUNDS)
    t.add_argument("--sizes", type=lambda v: _csv(v, int), default=DEFAULT_SIZES)
    f = sub.add_parser("formal", help="切正式批（一個級別）與槽位清冊")
    f.add_argument("--batch-id", required=True)
    f.add_argument("--prior", required=True)
    f.add_argument("--max-words", type=int, default=S.FORMAL_MAX_WORDS)
    for p in (t, f):
        p.add_argument("--repo", default=".")
        p.add_argument("--out-dir", required=True)
        p.add_argument("--rules", default=os.path.join(HERE, "de_check_rules_example.json"))
        p.add_argument("--source-commit")
        p.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        rules = E.Rules(args.rules)
        src = S.Source.from_paths(os.path.join(args.repo, S.FINAL_REL), os.path.join(args.repo, S.INDEX_REL),
                                  os.path.join(args.repo, S.REPORT_REL), args.source_commit)
        if args.source_commit:
            check_commit(args.repo, args.source_commit, src)
        if args.cmd == "formal":
            files = build_formal(args.repo, src, rules, args.batch_id, *read_prior(args.prior), args.max_words)
        else:
            files = build(src, rules.version, args.batch_id, args.seed, args.rounds, args.sizes)
        self_check(files, src, rules.version)
        if args.verify:
            diff = verify(args.out_dir, files)
            if diff:
                print(f"[de_example_chunk] 和 {args.out_dir} 的檔不同：{'、'.join(diff)}", file=sys.stderr)
                return 1
            print(f"[de_example_chunk] {args.out_dir} 的 {len(files)} 個檔和重切的結果逐位元相同")
            return 0
        where = publish(args.out_dir, files, src, rules.version)
    except Fatal as e:
        print(f"[de_example_chunk] {e}", file=sys.stderr)
        return 2
    except S.Mismatch as e:                                   # 自己切的檔核對不過：程式錯誤，不留檔
        print(f"[de_example_chunk] 自我核對失敗（程式錯誤）：{'；'.join(e.msgs[:5])}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"[de_example_chunk] 讀寫檔案失敗：{e.strerror or e}（{getattr(e, 'filename', '')}）", file=sys.stderr)
        return 2
    man = next(n for n in files if n.startswith("manifest_"))
    for n in files:
        print(f"{n}  sha256 {S.sha256(files[n])}  {len(files[n])} 位元組")
    print(f"寫到 {where}；清冊：{man}；來源成品 sha256 {src.info['final']['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
