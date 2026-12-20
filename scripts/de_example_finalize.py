#!/usr/bin/env python3
"""de_example_finalize.py — 把例句的覆蓋檔套到各輪定稿（word/E####F.json），統一 lemmas，產生合併後的例句成品。
不用 AI，不改定稿、輪次檔、清冊與單字成品。做法照 de_finalize.py（單字）。

用法：
  python3 -I scripts/de_example_finalize.py --repo . --overrides fix/de_example_overrides.json --out final
          --expect-rounds 58 --expect-senses 6265 --expect-sentences 25060 [--verify]

做的事：
  1. 讀 word/manifest_*.json（例句的切批清冊）與它們列的每一輪。輪次檔照 de_check_example.py 的規則驗格式，
     並和單字成品、索引檔、清冊核對；定稿的 sha256 要等於總管收件時記的（metrics/de_example_batch_*.json、state.json）。
     word/ 裡的 E#### 輪次檔、定稿要和清冊列的輪次一一對應。單字成品的每個義項剛好出現一次。
  2. 套覆蓋檔。每筆先核對原句（整個例句物件的 sha256），對不上就失敗，什麼都不寫。
  3. 統一 lemmas：DROP 的字不列、ADD 的字漏列就補上（見下面兩個常數）。目標字佔的位置不算。
  4. 每一輪改之前、改之後各跑一次 de_check_example 的 F 階段檢查。改之前或改之後有任何 ERROR 就失敗；
     改之後新增的 WARN 列在報告，不擋。全部輪次合起來再查一次句子重複（正規化後相同就失敗）。
  5. 兩個檔都先寫成暫存檔，再換上去：<out>/de_examples.json（一個詞條一行，順序同單字成品）
     與 <out>/de_examples_report.md（記成品與全部輸入的 sha256）。
  --verify：不寫檔。重產一次，和 <out> 裡現有的兩個檔逐位元比；不同就結束碼 1。

覆蓋檔的格式（JSON）：
  {"schema_version": 1,
   "items": [
     {"round": "E0001", "word": "…", "sense": 0, "example": 2, "old_sha256": "64 碼", "new": {整個例句物件},
      "basis": "根據", "date": "2026-12-20"}]}
  sense 是輪次檔裡的義項序號 i（0 起算），example 是這個義項的第幾句（0 起算）。
  old_sha256 是原本整個例句物件的 sha256：鍵排序、沒有多餘空白、UTF-8 的 JSON（de_example_src.canon）。
  同一句只能有一筆。

成品的格式：[{"round": "E####", "word": "…", "senses": [{"i": 0, "examples": [例句物件, …]}]}, …]

結束碼：0＝完成（或核對通過）、1＝資料對不上或檢查沒過、2＝用法或環境錯誤。1、2 都不寫任何檔。
"""
import argparse
import copy
import datetime
import glob
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import de_check_example as C      # noqa: E402
import de_example_src as S        # noqa: E402
from de_finalize import Fatal, Mismatch, jparse, read_bytes, sha   # noqa: E402

OUT_FILES = ("de_examples.json", "de_examples_report.md")
FINAL, INDEX = "final/de_final.json", "de_word_index.json"
CODE_FILES = ("de_app_export.py", "de_check_example.py", "de_check_rules_example.json", "de_check_word.py", "de_example_src.py",
              "de_example_finalize.py", "de_finalize.py", "de_schema.py", "de_taiwan_terms.py")
ITEM_KEYS = {"round", "word", "sense", "example", "old_sha256", "new", "basis", "date"}
# lemmas 的約定（和 prompts/de_prompt_A_example.md 相同）。只處理剛好是這個拼法的字（大小寫不分），不動變化形。
DROP = ("nur", "auch", "sogar", "denn")                  # 不列
ADD = ("noch", "schon", "erst", "sehr", "ganz", "viel")  # 要列
WEDER = re.compile(r"\bweder\b.*\bnoch\b", re.I)         # weder … noch 的 noch 是連接詞，不補


def _int(v):
    return type(v) is int


# ---------- 讀 ----------

def load_recorded(repo):
    """總管收件時記的定稿 sha256：{輪次: sha256}。已換批的在 metrics/，最後一批還在 state.json。"""
    out = {}
    paths = sorted(glob.glob(os.path.join(repo, "metrics", "de_example_batch_*.json"))) + [os.path.join(repo, "state.json")]
    for p in paths:
        d = jparse(read_bytes(p, "批次紀錄"), f"批次紀錄 {os.path.basename(p)} ")
        b = d.get("batch") if isinstance(d, dict) else None
        if not isinstance(b, dict) or b.get("kind") != "example":
            continue
        if not isinstance(b.get("results"), dict):
            raise Fatal(f"批次紀錄的 results 不是物件：{p}")
        for rid, r in b["results"].items():
            h = r.get("f_sha256") if isinstance(r, dict) else None
            if h is None:
                continue
            if out.setdefault(rid, h) != h:
                raise Mismatch(f"{rid} 的定稿在兩份批次紀錄裡的 sha256 不同")
    return out


def load_all(repo, rules):
    """回傳 (來源, [輪次], {輪次: 輪次檔}, {輪次: 定稿}, 輸入的 [(路徑, sha256)])。"""
    word = os.path.join(repo, "word")
    fb, ib = read_bytes(os.path.join(repo, FINAL), "單字成品"), read_bytes(os.path.join(repo, INDEX), "索引檔")
    source = S.Source(fb, ib)
    inputs = [(FINAL, sha(fb)), (INDEX, sha(ib))]
    where = {}
    for p in sorted(glob.glob(os.path.join(word, "manifest_*.json"))):
        raw = read_bytes(p, "清冊")
        name = os.path.basename(p)
        man = S.check_manifest(jparse(raw, f"清冊 {name} "), C.NORM_VERSION, rules.version, require_commit=True)
        if name != f"manifest_{man['batch_id']}.json":
            raise Mismatch(f"清冊的檔名和批次不同：{name}（{man['batch_id']}）")
        inputs.append(("word/" + name, sha(raw)))
        for r in man["rounds"]:
            if r["round"] in where:
                raise Mismatch(f"{r['round']} 出現在兩份清冊")
            where[r["round"]] = man
    if not where:
        raise Fatal("word/ 裡沒有例句的清冊")
    names = os.listdir(word)
    for what, pat in (("輪次檔", r"(E\d{4})\.json"), ("定稿", r"(E\d{4})F\.json")):
        got = {m.group(1) for m in (re.fullmatch(pat, n) for n in names) if m}
        if got != set(where):
            raise Mismatch(f"{what}和清冊列的輪次不同：少 {sorted(set(where) - got)}、多 {sorted(got - set(where))}")
    recorded = load_recorded(repo)
    rids, rounds, finals, home = sorted(where), {}, {}, {}
    for rid in rids:
        raw = read_bytes(os.path.join(word, rid + ".json"), "輪次檔")
        rnd = C.validate_round(jparse(raw, f"輪次檔 {rid} "), rules.version)
        S.check_identity(rnd, rid + ".json", rid, where[rid]["batch_id"])
        S.verify_round(rnd, raw, source, where[rid])
        f = read_bytes(os.path.join(word, rid + "F.json"), "定稿")
        if recorded.get(rid) != sha(f):
            raise Mismatch(f"{rid} 的定稿和總管收件時記的 sha256 不同（或沒有紀錄）")
        rounds[rid], finals[rid] = rnd, jparse(f, f"定稿 {rid}F ")
        inputs += [(f"word/{rid}.json", sha(raw)), (f"word/{rid}F.json", sha(f))]
        for w in rnd["words"]:
            if w["word"] in home:
                raise Mismatch(f"「{w['word']}」同時在 {home[w['word']]} 與 {rid}")
            home[w["word"]] = rid
    lost = [e["word"] for e in source.entries if e["word"] not in home]
    if lost:
        raise Mismatch(f"單字成品有 {len(lost)} 個詞條沒有例句：{'、'.join(lost[:5])}")
    return source, rids, rounds, finals, inputs


def check_overrides(data):
    if not isinstance(data, dict) or set(data) != {"schema_version", "items"} or not _int(data["schema_version"]) \
            or data["schema_version"] != 1 or not isinstance(data["items"], list):
        raise Fatal("覆蓋檔要剛好有 schema_version（1）與 items（陣列）")
    S.check_encodable(data, "覆蓋檔")
    seen = set()
    for n, it in enumerate(data["items"], 1):
        at = f"覆蓋檔第 {n} 筆"
        if not isinstance(it, dict) or set(it) != ITEM_KEYS:
            raise Fatal(f"{at}的鍵要剛好是 {'、'.join(sorted(ITEM_KEYS))}")
        for k in ("round", "word", "old_sha256", "basis", "date"):
            if not isinstance(it[k], str) or not it[k].strip():
                raise Fatal(f"{at}的 {k} 要是非空字串")
        for k in ("sense", "example"):
            if not _int(it[k]) or it[k] < 0:
                raise Fatal(f"{at}的 {k} 要是 0 以上的整數")
        if not re.fullmatch(r"[0-9a-f]{64}", it["old_sha256"]):
            raise Fatal(f"{at}的 old_sha256 不是 64 個小寫十六進位字元")
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", it["date"]):
            raise Fatal(f"{at}的 date 要是 YYYY-MM-DD")
        try:
            datetime.date.fromisoformat(it["date"])
        except ValueError:
            raise Fatal(f"{at}的 date 不是真的日期：{it['date']}")
        bad = [m for part in C.example_shape(it["new"]) for m in part]
        if bad:
            raise Fatal(f"{at}的 new 不是完整的例句物件：{'；'.join(bad)}")
        key = (it["round"], it["word"], it["sense"], it["example"])
        if key in seen:
            raise Fatal(f"{at}和前面的某一筆改同一句：{key}")
        seen.add(key)
    return data["items"]


# ---------- 改 ----------

def locate(finals, it):
    """覆蓋檔這一筆指的那一句所在的陣列。定稿已經通過檢查，結構可以直接走。"""
    at = f"{it['round']} {it['word']} 義項 {it['sense']} 第 {it['example']} 句"
    if it["round"] not in finals:
        raise Mismatch(f"{at}：沒有這一輪")
    for e in finals[it["round"]]:
        if e["word"] == it["word"]:
            for s in e["senses"]:
                if s["i"] == it["sense"]:
                    if it["example"] < len(s["examples"]):
                        return s["examples"], at
                    raise Mismatch(f"{at}：這個義項只有 {len(s['examples'])} 句")
            raise Mismatch(f"{at}：沒有這個義項")
    raise Mismatch(f"{at}：這一輪沒有這個詞條")


def apply_items(finals, items):
    log = []
    for it in items:
        exs, at = locate(finals, it)
        old = exs[it["example"]]
        if S.sha256(S.canon(old)) != it["old_sha256"]:
            raise Mismatch(f"{at}：原句和覆蓋檔記的不同")
        new = {k: copy.deepcopy(it["new"][k]) for k in C.EXAMPLE_KEYS}
        diff = [k for k in C.EXAMPLE_KEYS if S.canon(old[k]) != S.canon(new[k])]
        if not diff:
            raise Mismatch(f"{at}：新值和原句相同，這一筆沒有作用")
        exs[it["example"]] = new
        log.append((at, diff, it["basis"], it["date"]))
    return log


def unify_lemmas(x, word, sense, pos_set, limit=20000):
    """照 DROP、ADD 統一一句的 lemmas。回傳 (新的 lemmas, 拿掉的字, 補上的字)；定位不了就 Mismatch。"""
    keep, removed = [], []
    for it in x["lemmas"]:
        if it["w"] in DROP and len(it["f"]) == 1 and it["f"][0].casefold() == it["w"]:
            removed.append(it["w"])
        else:
            keep.append(it)

    def where(lemmas):
        an = C.analyze(x["de"], word, sense, x["form"], lemmas, pos_set, limit)
        if an["target"] is None or an["lemmas"] is None:
            raise Mismatch(f"「{word}」的這一句定位不了目標字或 lemmas：{x['de']}（{'；'.join(m for _, m in an['findings'])}）")
        return an

    an = where(keep)
    used = list(an["target"]) + [sp for g in an["lemmas"] for sp in g]
    rows = [(g[0][0], it) for g, it in zip(an["lemmas"], keep)]
    added = []
    skip = {"noch"} if WEDER.search(x["de"]) else set()
    for m in re.finditer(r"[^\W\d_]+", x["de"]):
        w, sp = m.group().casefold(), m.span()
        if w in ADD and w not in skip and w != word and sp in C.candidates(x["de"], m.group(), "word") \
                and all(sp[1] <= a or sp[0] >= b for a, b in used):
            rows.append((sp[0], {"w": w, "f": [m.group()]}))
            added.append(w)
    if not removed and not added:
        return x["lemmas"], removed, added
    out = [it for _, it in sorted(rows, key=lambda r: r[0])]
    if where(out)["target"] != an["target"]:
        raise Mismatch(f"「{word}」的這一句統一 lemmas 之後，目標字的位置變了：{x['de']}")
    return out, removed, added


def unify_all(rids, rounds, finals, limit):
    count = {w: [0, 0] for w in DROP + ADD}
    touched = 0
    for rid in rids:
        for rec, e in zip(rounds[rid]["words"], finals[rid]):
            pos_set = {s["pos"] for s in rec["senses"]}
            for sense, s in zip(rec["senses"], e["senses"]):
                for x in s["examples"]:
                    x["lemmas"], removed, added = unify_lemmas(x, rec["word"], sense, pos_set, limit)
                    touched += bool(removed or added)
                    for w in removed:
                        count[w][0] += 1
                    for w in added:
                        count[w][1] += 1
    return count, touched


# ---------- 檢查 ----------

def run_check(rnd, entries, rules, tag):
    """F 階段檢查。有 ERROR 就 Mismatch；回傳 WARN 的集合。"""
    res = C.check_file(entries, [], rnd, rules, "F")
    if res["gate"] != "PASS" or res["checked_sentences"] != res["expected_sentences"]:
        lines = "\n".join(f"  {rnd['round']} {f['rule']} {f['word']} {f['path']}：{f['msg']}" for f in res["errors"][:20])
        raise Mismatch(f"{rnd['round']}（{tag}）檢查沒過：{res['counts']['ERROR']} 個 ERROR\n{lines}")
    return {(f["rule"], f["word"], f["path"], f["msg"]) for f in res["warns"]}


def check_unique(rids, finals):
    seen, dup = {}, []
    for rid in rids:
        for e in finals[rid]:
            for s in e["senses"]:
                for j, x in enumerate(s["examples"]):
                    at = f"{rid} {e['word']} 義項 {s['i']} 第 {j} 句"
                    first = seen.setdefault(C.normalize(x["de"]), at)
                    if first != at:
                        dup.append(f"{first} 與 {at}")
    if dup:
        raise Mismatch(f"有 {len(dup)} 組句子重複（正規化後相同）：" + "；".join(dup[:10]))


# ---------- 產生 ----------

def tidy(e):
    """固定鍵的順序（各輪定稿寫的順序可能不同），成品的位元組才固定。"""
    return {"round": e["round"], "word": e["word"], "senses": [
        {"i": s["i"], "examples": [
            {k: x[k] if k != "lemmas" else [{"w": it["w"], "f": it["f"]} for it in x[k]] for k in C.EXAMPLE_KEYS}
            for x in s["examples"]]} for s in e["senses"]]}


def build(repo, ov_bytes, expect_rounds=None, expect_senses=None, expect_sentences=None):
    """回傳 ({檔名: 內容（bytes）}, 摘要)。不寫任何檔。"""
    rules = C.Rules(os.path.join(HERE, "de_check_rules_example.json"))
    limit = rules.param("search_limit", 20000)
    items = check_overrides(jparse(ov_bytes, "覆蓋檔"))
    source, rids, rounds, finals, inputs = load_all(repo, rules)
    before = {rid: run_check(rounds[rid], finals[rid], rules, "改之前") for rid in rids}
    log = apply_items(finals, items)
    count, touched = unify_all(rids, rounds, finals, limit)
    warns = [(rid, w) for rid in rids
             for w in sorted(run_check(rounds[rid], finals[rid], rules, "改之後") - before[rid])]
    check_unique(rids, finals)

    by_word = {e["word"]: {"round": rid, "word": e["word"], "senses": e["senses"]} for rid in rids for e in finals[rid]}
    merged = [by_word[e["word"]] for e in source.entries]
    n_senses = sum(len(e["senses"]) for e in merged)
    n_sent = sum(len(s["examples"]) for e in merged for s in e["senses"])
    for what, got, want in (("輪數", len(rids), expect_rounds), ("義項數", n_senses, expect_senses),
                            ("句數", n_sent, expect_sentences)):
        if want is not None and got != want:
            raise Mismatch(f"{what}是 {got}，預期 {want}")
    text = ("[\n" + ",\n".join(S.jline(tidy(e)) for e in merged) + "\n]\n").encode("utf-8")
    inputs += [("scripts/" + f, sha(read_bytes(os.path.join(HERE, f), f))) for f in CODE_FILES]
    inputs.append(("（覆蓋檔）", sha(ov_bytes)))
    inputs.sort()
    digest = sha("".join(f"{h}  {p}\n" for p, h in inputs).encode("utf-8"))
    rep = ["# de_example_finalize 報告", "",
           f"- 輪次 {len(rids)} 輪，詞條 {len(merged)} 個、義項 {n_senses} 個、例句 {n_sent} 句",
           f"- 成品 de_examples.json sha256 `{sha(text)}`",
           f"- 覆蓋檔 sha256 `{sha(ov_bytes)}`：{len(items)} 筆",
           f"- 輸入 {len(inputs)} 個檔的總雜湊 `{digest}`（每個檔一行「sha256、兩個空格、路徑」，依路徑排序後串接再算）",
           f"- 檢查：{len(rids)} 輪每一輪改之前、改之後各跑一次 F 階段檢查，都沒有 ERROR；全部句子沒有重複",
           "", "## 統一 lemmas", "", f"改了 {touched} 句。", "", "| 字 | 拿掉 | 補上 |", "|---|---|---|"]
    rep += [f"| {w} | {a} | {b} |" for w, (a, b) in count.items()]
    rep += ["", "## 覆蓋檔的修改", ""]
    rep += [f"- {at}：{'、'.join(diff)}（{basis}，{date}）" for at, diff, basis, date in log] or ["- 無"]
    rep += ["", "## 改之後新增的 WARN（不擋，要人看）", ""]
    rep += [f"- {rid} {r} {w} {p}：{m}" for rid, (r, w, p, m) in warns] or ["- 無"]
    rep += ["", "## 輪次檔、定稿以外的輸入", ""]
    rep += [f"- `{p}` `{h}`" for p, h in inputs if not re.match(r"word/E", p)]
    return ({"de_examples.json": text, "de_examples_report.md": ("\n".join(rep) + "\n").encode("utf-8")},
            f"{len(rids)} 輪、{n_senses} 個義項、{n_sent} 句；覆蓋 {len(items)} 筆、統一 lemmas {touched} 句、新增 WARN {len(warns)} 個")


def publish(out_dir, files):
    """兩個檔都先完整寫成暫存檔，再依序換上去；寫暫存檔時出錯，原有的檔不動。
    換到一半中斷的話，報告裡記的成品 sha256 會和成品對不上，--verify 查得出來。"""
    os.makedirs(out_dir, exist_ok=True)
    tmps = []
    try:
        for name in OUT_FILES:
            fd, tmp = tempfile.mkstemp(prefix="." + name + ".", dir=out_dir)
            tmps.append((tmp, name))
            with os.fdopen(fd, "wb") as f:
                f.write(files[name])
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, 0o644)
        for tmp, name in tmps:
            os.replace(tmp, os.path.join(out_dir, name))
    finally:
        for tmp, _ in tmps:
            if os.path.exists(tmp):
                os.unlink(tmp)


def verify(out_dir, files):
    diff = []
    for name in OUT_FILES:
        try:
            with open(os.path.join(out_dir, name), "rb") as f:
                if f.read() != files[name]:
                    diff.append(f"{name} 和重產的結果不同")
        except OSError:
            diff.append(f"{name} 讀不到")
    if diff:
        raise Mismatch("成品不是用現在的輸入產生的，要重產：" + "；".join(diff))


def main(argv=None):
    ap = argparse.ArgumentParser(description="把例句的覆蓋檔套到各輪定稿，產生合併後的例句成品")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--overrides", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--expect-rounds", type=int)
    ap.add_argument("--expect-senses", type=int)
    ap.add_argument("--expect-sentences", type=int)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)
    try:
        if not args.out or not args.repo:
            raise Fatal("--repo、--out 不能是空字串")
        files, note = build(args.repo, read_bytes(args.overrides, "覆蓋檔"),
                            args.expect_rounds, args.expect_senses, args.expect_sentences)
        if args.verify:
            verify(args.out, files)
            print(f"[de_example_finalize] 核對通過：{args.out} 的兩個檔和重產的結果相同（{note}）")
        else:
            publish(args.out, files)
            print(f"[de_example_finalize] 完成：{note} → {args.out}")
        return 0
    except (Mismatch, S.Mismatch) as e:
        print(f"[de_example_finalize] {e}", file=sys.stderr)
        return 1
    except (Fatal, S.Fatal, C.Fatal, OSError) as e:
        print(f"[de_example_finalize] {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
