#!/usr/bin/env python3
"""de_example_chunk.py — 例句管線（輪次前綴 E）的切輪程式。不用 AI；只讀成品，不改成品、輪次、state.json 或任何管線的檔。

用法：
  python3 -I scripts/de_example_chunk.py trial --repo . --out-dir <資料夾> [--batch-id trial1] [--seed 20261217]
          [--rounds E9001,E9002,E9003] [--sizes 100,50,25] [--source-commit <40 碼>] [--verify]

trial：照 D0206 第七節＋D0208 R12 挑試跑的字、切三輪，寫出三個輪次檔（<輪次>.json）與一份槽位清冊
       （manifest_<批次>.json）到 --out-dir。資料夾裡已經有同名的檔就停下（不覆蓋）。寫完自己再讀回來，
       用 de_check_example.py 的格式檢查與 de_example_src.verify_round 核對一次。
  --verify：不寫檔。重切一次，和 --out-dir 裡現有的檔逐位元比；不同就結束碼 1（給第 3 步搬進 word/ 前、或審查時重現）。
  --source-commit：成品所在的提交。給了就用 git 核對這個提交裡的 final/de_final.json、de_word_index.json 和讀到的檔相同，
       再記進輪次檔與清冊；不給就記 null（sha256 與 git blob 照記，內容一樣就認得出來）。

挑字（試跑）：
  1. 每輪的級別配額＝字數的三分之一，餘數照 A1、A2、B1 的順序補（100 → 34／33／33、50 → 17／17／16、25 → 9／8／8）。
  2. 風險類（CLASSES）分兩種：「每輪必有」每一輪都至少一個字；「三輪合計必有」排到固定的一輪（home）。
     先照 CLASSES 的順序替還沒涵蓋的類挑一個字（固定亂數種子、候選照成品順序），再照級別配額隨機補滿。
     「只差大小寫」一次挑一組（兩個字放同一輪）。三輪的字不重複。
  3. 一輪裡的字照「級別 A1→A2→B1、同級別照成品的順序」排；seq＝成品裡的位置（1 起算）。
  4. 每個字帶全部義項（完整輪）；義項帶 i、n＝max(4, 意思數)、fp（指紋）與成品的欄位（不帶 parts、parts_form）。

結束碼：0＝成功；1＝--verify 發現不同；2＝用法、環境或輸入檔錯誤（含挑不出某個風險類、out-dir 已有同名的檔）。
規格：D0206 第二、七節＋D0208 第三節 R05、R07、R12＋D0211 第二節。正式批（E0001 起）的切法等試跑之後再加。
"""
import argparse
import os
import random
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


def select(src, rounds, sizes, seed):
    """回傳 ({輪次: [詞條,…]（已排序）}, selection 紀錄)。"""
    if len(rounds) != len(sizes) or len(set(rounds)) != len(rounds):
        raise Fatal("--rounds 與 --sizes 的個數要一樣、輪次不能重複")
    for r in rounds:
        if not S.ROUND_NAME.fullmatch(r):
            raise Fatal(f"輪次要是 E 加 4 個 ASCII 數字：{r!r}")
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
    for rid, size in zip(rounds, sizes):
        q = quotas(size)
        left = dict(q)
        picked = []

        def take(unit):
            for w in unit:
                picked.append(w)
                used.add(w)
                left[src.level[w]] -= 1

        for c, label, scope in CLASSES:
            if scope == "total" and home[c] != rid:
                continue
            if any(c in cls[w] for w in picked):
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
                if all(left[lv] >= n for lv, n in need.items()):
                    units.append(unit)
            if not units:
                raise Fatal(f"{rid} 挑不出「{label}」的字（級別配額或已用過的字擋住了）")
            take(rng.choice(units))
        for lv in S.CEFR:
            pool = [w for w in words if src.level[w] == lv and w not in used]
            if left[lv] < 0 or len(pool) < left[lv]:
                raise Fatal(f"{rid} 的 {lv} 配額補不滿")
            take(rng.sample(pool, left[lv]))
        picked.sort(key=lambda w: (S.CEFR.index(src.level[w]), src.pos[w]))
        plan[rid] = picked
        record["quotas"][rid] = q
        record["coverage"][rid] = {c: sum(1 for w in picked if c in cls[w]) for c, _, _ in CLASSES}
    for c, label, scope in CLASSES:
        got = [record["coverage"][r][c] for r in rounds]
        if (scope == "round" and min(got) < 1) or (scope == "total" and sum(got) < 1):
            raise Fatal(f"風險類「{label}」沒有涵蓋到（程式錯誤）")
    record["classes"] = [{"id": c, "label": label, "scope": scope, **({"home": home[c]} if scope == "total" else {})}
                         for c, label, scope in CLASSES]
    record["pool"] = {"words": {lv: sum(1 for w in words if src.level[w] == lv) for lv in S.CEFR},
                      "classes": {c: sum(1 for w in words if c in cls[w]) for c, _, _ in CLASSES}}
    record["order"] = "級別 A1→A2→B1，同級別照成品的順序"
    record["quota_rule"] = "字數的三分之一，餘數照 A1、A2、B1 的順序補"
    return plan, record


def build(src, rules_version, batch_id, seed, rounds, sizes):
    """回傳 {檔名: 位元組}（三個輪次檔與清冊）。不寫檔。"""
    if not S.BATCH_ID.fullmatch(batch_id):
        raise Fatal(f"--batch-id 要是 1～40 個英數字、底線、點、連字號（英數字開頭）：{batch_id!r}")
    plan, record = select(src, rounds, sizes, seed)
    common = {"batch_id": batch_id, "chunker": dict(S.CHUNKER), "rules_version": rules_version,
              "norm_version": E.NORM_VERSION, "fp_version": S.FP_VERSION, "source": src.info}
    recs = {rid: [src.word_record(w) for w in plan[rid]] for rid in rounds}
    slots = [{"word": r["word"], "i": s["i"], "level": r["level"], "seq": r["seq"], "round": rid, "n": s["n"], "fp": s["fp"], "adopted": None}
             for rid in rounds for r in recs[rid] for s in r["senses"]]
    ssha = S.slots_sha(slots)
    files, entries = {}, []
    for rid in rounds:
        head = {"schema_version": S.SCHEMA_VERSION, "round": rid, "kind": "example", "mode": "full", **common,
                "slots_sha256": ssha, "count": len(recs[rid]), "lengths": S.LENGTHS}
        data = S.dump_lines(head, "words", recs[rid])
        files[f"{rid}.json"] = data
        entries.append({"round": rid, "file_sha256": S.sha256(data), "words": len(recs[rid]),
                        "senses": sum(len(r["senses"]) for r in recs[rid]),
                        "sentences": sum(s["n"] for r in recs[rid] for s in r["senses"])})
    head = {"schema_version": S.SCHEMA_VERSION, "kind": "example_manifest", "mode": "trial", **common, "seed": seed,
            "selection": record, "rounds": entries, "slots_sha256": ssha}
    files[f"manifest_{batch_id}.json"] = S.dump_lines(head, "slots", slots)
    return files


def self_check(files, src, rules_version):
    """寫出去之前，照讀檔的人會做的再驗一次：清冊格式、每個輪次檔的格式、和來源與清冊的核對。"""
    name = next(n for n in files if n.startswith("manifest_"))
    man = S.check_manifest(E.W.loads(files[name].decode("utf-8")), E.NORM_VERSION, rules_version)
    for n, data in files.items():
        if n == name:
            continue
        rnd = E.validate_round(E.W.loads(data.decode("utf-8")), rules_version)
        S.verify_round(rnd, data, src, man)


def check_commit(repo, commit, src):
    for rel, key in ((S.FINAL_REL, "final"), (S.INDEX_REL, "index")):
        try:
            p = subprocess.run(["git", "-C", repo, "rev-parse", f"{commit}:{rel}"], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            raise Fatal(f"--source-commit 要用 git 核對，git 跑不起來：{e}")
        if p.returncode != 0:
            raise Fatal(f"--source-commit：在 {commit} 找不到 {rel}（{p.stderr.strip()[:120]}）")
        if p.stdout.strip() != src.info[key]["git_blob"]:
            raise Fatal(f"--source-commit：{commit} 裡的 {rel} 和讀到的檔不同")


def publish(out_dir, files):
    if not os.path.isdir(out_dir):
        raise Fatal(f"--out-dir 不是資料夾：{out_dir}")
    clash = [n for n in files if os.path.exists(os.path.join(out_dir, n))]
    if clash:
        raise Fatal(f"--out-dir 已經有同名的檔，不覆蓋：{'、'.join(sorted(clash))}")
    tmps = []
    try:
        for n, data in files.items():
            fd, tmp = tempfile.mkstemp(prefix=f".{n}.", dir=out_dir)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.chmod(tmp, 0o644)
            tmps.append((tmp, os.path.join(out_dir, n)))
        for tmp, dst in tmps:
            os.replace(tmp, dst)
    finally:
        for tmp, _ in tmps:
            if os.path.exists(tmp):
                os.remove(tmp)


def verify(out_dir, files):
    diff = []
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
    try:
        return tuple(conv(x.strip()) for x in v.split(",") if x.strip())
    except ValueError:
        raise argparse.ArgumentTypeError("格式不對")


def main(argv=None):
    ap = argparse.ArgumentParser(description="例句管線的切輪程式")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trial", help="切試跑三輪與槽位清冊")
    t.add_argument("--repo", default=".")
    t.add_argument("--out-dir", required=True)
    t.add_argument("--batch-id", default=DEFAULT_BATCH)
    t.add_argument("--seed", type=int, default=DEFAULT_SEED)
    t.add_argument("--rounds", type=_csv, default=DEFAULT_ROUNDS)
    t.add_argument("--sizes", type=lambda v: _csv(v, int), default=DEFAULT_SIZES)
    t.add_argument("--rules", default=os.path.join(HERE, "de_check_rules_example.json"))
    t.add_argument("--source-commit")
    t.add_argument("--verify", action="store_true")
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
        files = build(src, rules.version, args.batch_id, args.seed, args.rounds, args.sizes)
        self_check(files, src, rules.version)
        if args.verify:
            diff = verify(args.out_dir, files)
            if diff:
                print(f"[de_example_chunk] 和 {args.out_dir} 的檔不同：{'、'.join(diff)}", file=sys.stderr)
                return 1
            print(f"[de_example_chunk] {args.out_dir} 的 {len(files)} 個檔和重切的結果逐位元相同")
            return 0
        publish(args.out_dir, files)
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
    print(f"清冊：{man}；來源成品 sha256 {src.info['final']['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
