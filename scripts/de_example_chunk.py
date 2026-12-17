#!/usr/bin/env python3
"""de_example_chunk.py — 例句管線（輪次前綴 E）的切輪程式。不用 AI；只讀成品，不改成品、輪次、state.json 或任何管線的檔。

用法：
  python3 -I scripts/de_example_chunk.py trial --repo . --out-dir <資料夾> [--batch-id trial1] [--seed 20261217]
          [--rounds E9001,E9002,E9003] [--sizes 100,50,25] [--source-commit <40 碼>] [--verify]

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

結束碼：0＝成功；1＝--verify 發現不同；2＝用法、環境或輸入檔錯誤（含挑不出某個風險類、--out-dir 已經存在、空的清單）。
規格：D0206 第二、七節＋D0208 第三節 R05、R07、R12＋D0211 第二節。正式批（E0001 起）的切法等試跑之後再加。
"""
import argparse
import os
import random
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
