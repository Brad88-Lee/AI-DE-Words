#!/usr/bin/env python3
"""de_finalize.py — 把覆蓋檔套到各輪定稿（word/W####F.json），產生合併後的成品。不用 AI、不改定稿。

用法：
  python3 -I scripts/de_finalize.py --repo . --overrides fix/de_overrides.json --out <資料夾> [--no-check]

做的事：
  1. 讀 word/ 底下全部正式輪次（W####）的輪次檔與定稿；每個詞條只能出現一次。
  2. 照覆蓋檔逐筆修改記憶體裡的定稿。每一筆都先核對現值（old）；對不上就失敗，什麼都不輸出。
  3. 覆蓋檔的 given：鎖定值的更正。只在第 4 步的檢查裡取代輪次檔的 given，輪次檔本身不動。
  4. 有被改到的輪次，改之前、改之後各跑一次 de_check_word.py check --stage F；
     改之後多出任何 ERROR 就失敗（--no-check 跳過這一步，輸出的報告會寫明沒檢查）。
  5. 輸出 <資料夾>/de_final.json（全部詞條，依輪次與輪次檔的順序；每筆多一個 round）與 de_final_report.md。

覆蓋檔的格式（JSON）：
  {"schema_version": 1,
   "items": [
     {"round": "W0003", "word": "…", "sense": 1, "op": "set", "path": "plural", "old": null, "new": "…",
      "basis": "根據", "date": "2026-12-14"},
     {"round": …, "word": …, "sense": 1, "op": "remove", "path": "plural_only", "old": true, "basis": …, "date": …},
     {"round": …, "word": …, "op": "add_sense", "at": 2, "count": 1, "sense": {…}, "basis": …, "date": …}],
   "given": [
     {"round": "W0003", "word": "…", "old": {…}, "new": {…}, "basis": …, "date": …}]}
  sense、at 從 1 起算，指的是「這一筆套用當下」的義項順序。path 是義項裡的鍵，或 forms.<鍵>。
  set 的 old 是 null 時，表示現值是 null 或沒有這個鍵。add_sense 的 count 是套用前的義項數。

結束碼：0＝成功；1＝覆蓋檔對不上或檢查沒過；2＝用法或環境錯誤。
"""
import argparse
import copy
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROUND = re.compile(r"^W\d{4}$")
OPS = ("set", "remove", "add_sense")
ITEM_KEYS = {"set": {"round", "word", "sense", "op", "path", "old", "new", "basis", "date"},
             "remove": {"round", "word", "sense", "op", "path", "old", "basis", "date"},
             "add_sense": {"round", "word", "op", "at", "count", "sense", "basis", "date"}}
GIVEN_KEYS = {"round", "word", "old", "new", "basis", "date"}
PATH = re.compile(r"^(?:[a-z_0-9]+|forms\.[a-z_0-9]+)$")


class Fatal(Exception):
    """用法或環境錯誤（結束碼 2）。"""


class Mismatch(Exception):
    """覆蓋檔和定稿對不上，或檢查沒過（結束碼 1）。"""


def _no_dup(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f"重複的鍵：{k}")
        d[k] = v
    return d


def jload(path, what):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f, object_pairs_hook=_no_dup)
    except (OSError, ValueError, UnicodeDecodeError) as e:
        raise Fatal(f"{what}讀不到或不是合法的 JSON：{path}（{e}）")


def jdump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def load_rounds(repo):
    """回傳 (輪次清單, {輪次: 輪次檔}, {輪次: 定稿}, {詞條: 輪次})。"""
    word_dir = os.path.join(repo, "word")
    rids = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(word_dir, "W????.json"))
                  if ROUND.match(os.path.basename(p)[:-5]))
    if not rids:
        raise Fatal(f"找不到正式輪次檔：{word_dir}")
    rounds, finals, where = {}, {}, {}
    for rid in rids:
        rnd = jload(os.path.join(word_dir, rid + ".json"), "輪次檔")
        fin = jload(os.path.join(word_dir, rid + "F.json"), "定稿")
        if not isinstance(rnd, dict) or rnd.get("round") != rid or not isinstance(rnd.get("words"), list):
            raise Fatal(f"輪次檔格式不對：{rid}")
        if not isinstance(fin, list) or not all(isinstance(e, dict) and isinstance(e.get("word"), str) for e in fin):
            raise Fatal(f"定稿格式不對：{rid}")
        want = [r.get("word") for r in rnd["words"]]
        if [e["word"] for e in fin] != want:
            raise Fatal(f"定稿的詞條或順序和輪次檔不同：{rid}")
        for w in want:
            if w in where:
                raise Fatal(f"詞條出現在兩輪：{w}（{where[w]}、{rid}）")
            where[w] = rid
        rounds[rid], finals[rid] = rnd, fin
    return rids, rounds, finals, where


def check_overrides(ov):
    if not isinstance(ov, dict) or ov.get("schema_version") != 1:
        raise Fatal("覆蓋檔的 schema_version 要是 1")
    if set(ov) - {"schema_version", "items", "given"}:
        raise Fatal(f"覆蓋檔頂層有不認得的鍵：{sorted(set(ov) - {'schema_version', 'items', 'given'})}")
    items, given = ov.get("items", []), ov.get("given", [])
    if not isinstance(items, list) or not isinstance(given, list):
        raise Fatal("覆蓋檔的 items、given 要是陣列")
    for n, it in enumerate(items, 1):
        op = it.get("op") if isinstance(it, dict) else None
        if op not in OPS:
            raise Fatal(f"items[{n}]：op 要是 {OPS} 之一")
        if set(it) != ITEM_KEYS[op]:
            raise Fatal(f"items[{n}]：{op} 的鍵要剛好是 {sorted(ITEM_KEYS[op])}")
        if op != "add_sense" and (not isinstance(it["path"], str) or not PATH.match(it["path"])
                                  or type(it["sense"]) is not int or it["sense"] < 1):
            raise Fatal(f"items[{n}]：path 或 sense 不對")
        if op == "add_sense" and (type(it["at"]) is not int or it["at"] < 1 or type(it["count"]) is not int
                                  or not isinstance(it["sense"], dict)):
            raise Fatal(f"items[{n}]：at、count 要是整數，sense 要是物件")
        if op == "remove" and it["old"] is None:
            raise Fatal(f"items[{n}]：remove 的 old 不能是 null")
        _basis(it, f"items[{n}]")
    seen = set()
    for n, g in enumerate(given, 1):
        if not isinstance(g, dict) or set(g) != GIVEN_KEYS or not isinstance(g["old"], dict) \
                or not isinstance(g["new"], dict):
            raise Fatal(f"given[{n}]：鍵要剛好是 {sorted(GIVEN_KEYS)}，old、new 要是物件")
        if g["word"] in seen:
            raise Fatal(f"given[{n}]：同一個詞條只能有一筆：{g['word']}")
        seen.add(g["word"])
        _basis(g, f"given[{n}]")
    return items, given


def _basis(it, label):
    for k in ("round", "word", "basis", "date"):
        if not isinstance(it[k], str) or not it[k].strip():
            raise Fatal(f"{label}：{k} 要是非空字串")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", it["date"]):
        raise Fatal(f"{label}：date 要是 YYYY-MM-DD")


def _entry(finals, where, it, label):
    if where.get(it["word"]) != it["round"]:
        raise Mismatch(f"{label}：{it['word']} 不在 {it['round']}（實際：{where.get(it['word'])}）")
    e = next(e for e in finals[it["round"]] if e["word"] == it["word"])
    if not isinstance(e.get("senses"), list):
        raise Mismatch(f"{label}：{it['word']} 沒有 senses")
    return e


def apply_items(finals, where, items):
    """就地修改 finals。回傳 [(輪次, 詞條, 說明)]。"""
    log = []
    for n, it in enumerate(items, 1):
        label = f"items[{n}]"
        e = _entry(finals, where, it, label)
        senses = e["senses"]
        if it["op"] == "add_sense":
            if len(senses) != it["count"] or it["at"] > len(senses) + 1:
                raise Mismatch(f"{label}：{it['word']} 現在有 {len(senses)} 個義項，覆蓋檔寫 count={it['count']}、at={it['at']}")
            senses.insert(it["at"] - 1, copy.deepcopy(it["sense"]))
            log.append((it["round"], it["word"], f"加第 {it['at']} 個義項"))
            continue
        if it["sense"] > len(senses) or not isinstance(senses[it["sense"] - 1], dict):
            raise Mismatch(f"{label}：{it['word']} 沒有第 {it['sense']} 個義項")
        box, key = senses[it["sense"] - 1], it["path"]
        if key.startswith("forms."):
            box, key = box.get("forms"), key[6:]
            if not isinstance(box, dict):
                raise Mismatch(f"{label}：{it['word']} 第 {it['sense']} 個義項沒有 forms")
        cur = box.get(key)
        if it["op"] == "remove" and key not in box:
            raise Mismatch(f"{label}：{it['word']} 的 {it['path']} 不存在")
        if cur != it["old"] or type(cur) is not type(it["old"]):
            raise Mismatch(f"{label}：{it['word']} 的 {it['path']} 現值是 {cur!r}，覆蓋檔的 old 是 {it['old']!r}")
        if it["op"] == "remove":
            del box[key]
            log.append((it["round"], it["word"], f"義項 {it['sense']} 拿掉 {it['path']}（原 {json.dumps(cur, ensure_ascii=False)}）"))
        else:
            if it["new"] == cur and type(it["new"]) is type(cur):
                raise Mismatch(f"{label}：{it['word']} 的 {it['path']} 新值和現值相同")
            box[key] = copy.deepcopy(it["new"])
            log.append((it["round"], it["word"], f"義項 {it['sense']} {it['path']}："
                        f"{json.dumps(cur, ensure_ascii=False)} → {json.dumps(it['new'], ensure_ascii=False)}"))
    return log


def patched_rounds(rounds, where, given):
    """回傳 ({輪次: 改過 given 的輪次檔}, [(輪次, 詞條, 說明)])。原本的 rounds 不動。"""
    out, log = {}, []
    for n, g in enumerate(given, 1):
        if where.get(g["word"]) != g["round"]:
            raise Mismatch(f"given[{n}]：{g['word']} 不在 {g['round']}（實際：{where.get(g['word'])}）")
        rnd = out.setdefault(g["round"], copy.deepcopy(rounds[g["round"]]))
        row = next(r for r in rnd["words"] if r["word"] == g["word"])
        if row.get("given", {}) != g["old"]:
            raise Mismatch(f"given[{n}]：{g['word']} 的 given 現值和覆蓋檔的 old 不同")
        if g["new"] == g["old"]:
            raise Mismatch(f"given[{n}]：{g['word']} 的 given 新值和現值相同")
        row["given"] = copy.deepcopy(g["new"])
        log.append((g["round"], g["word"], f"given：{json.dumps(g['old'], ensure_ascii=False)} → "
                    f"{json.dumps(g['new'], ensure_ascii=False)}"))
    return out, log


def _errors(repo, rounds_dir, rid, entries, tmp, tag):
    """跑一次 F 階段的檢查，回傳 (ERROR 的集合, WARN 的集合)，元素是 (規則, 詞條, 路徑, 訊息)。"""
    out = os.path.join(tmp, f"{rid}F_{tag}.json")
    res = os.path.join(tmp, f"{rid}_{tag}_result.json")
    with open(out, "w", encoding="utf-8") as f:
        f.write(jdump(entries))
    cmd = [sys.executable, "-I", os.path.join(HERE, "de_check_word.py"), "check", out,
           os.path.join(rounds_dir, rid + ".json"), "--stage", "F",
           "--paradigm", os.path.join(repo, "de_paradigm.json"), "--index", os.path.join(repo, "de_word_index.json"),
           "--rounds-dir", rounds_dir, "--used-emoji", os.path.join(repo, "de_used_emoji.txt"), "--json", res]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode not in (0, 1):
        raise Fatal(f"檢查程式執行失敗（{rid}，{tag}）：{p.stderr.strip()[-400:]}")
    data = jload(res, "檢查結果")
    if not isinstance(data.get("errors"), list) or not isinstance(data.get("warns"), list):
        raise Fatal(f"檢查結果的格式不認得（{rid}，{tag}）")
    pick = lambda rows: {(f.get("rule"), f.get("word"), f.get("path"), f.get("msg")) for f in rows}
    return pick(data["errors"]), pick(data["warns"])


def run_checks(repo, rounds, finals_before, finals_after, patched, touched):
    """改之前（原 given）與改之後（新 given）各檢查一次。回傳 {輪次: (原有 ERROR 數, 新增的 ERROR, 新增的 WARN)}。"""
    result = {}
    with tempfile.TemporaryDirectory() as tmp:
        dirs = {}
        for tag, src in (("before", rounds), ("after", {**rounds, **patched})):
            d = os.path.join(tmp, "rounds_" + tag)
            os.mkdir(d)
            for rid, rnd in src.items():
                with open(os.path.join(d, rid + ".json"), "w", encoding="utf-8") as f:
                    f.write(jdump(rnd))
            dirs[tag] = d
        for rid in touched:
            e0, w0 = _errors(repo, dirs["before"], rid, finals_before[rid], tmp, "before")
            e1, w1 = _errors(repo, dirs["after"], rid, finals_after[rid], tmp, "after")
            result[rid] = (len(e0), sorted(e1 - e0, key=repr), sorted(w1 - w0, key=repr))
    return result


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description="把覆蓋檔套到各輪定稿，產生合併後的成品")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--overrides", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-check", action="store_true")
    args = ap.parse_args(argv)
    try:
        with open(args.overrides, encoding="utf-8") as f:
            ov_text = f.read()
        items, given = check_overrides(jload(args.overrides, "覆蓋檔"))
        rids, rounds, finals, where = load_rounds(args.repo)
        before = copy.deepcopy(finals)
        log = apply_items(finals, where, items)
        patched, glog = patched_rounds(rounds, where, given)
        touched = sorted({r for r, _, _ in log} | set(patched))
        checks = None if args.no_check else run_checks(args.repo, rounds, before, finals, patched, touched)
        new_errors = [(rid, e) for rid, (_, extra, _w) in (checks or {}).items() for e in extra]
        if new_errors:
            lines = "\n".join(f"  {rid} {e[0]} {e[1]} {e[2]}：{e[3]}" for rid, e in new_errors)
            raise Mismatch(f"套用之後多出 {len(new_errors)} 個 ERROR：\n{lines}")
        merged = [{"round": rid, **e} for rid in rids for e in finals[rid]]
        text = jdump(merged)
        rep = ["# de_finalize 報告", "",
               f"- 輪次 {rids[0]}～{rids[-1]}（{len(rids)} 輪），詞條 {len(merged)} 個",
               f"- 覆蓋檔 sha256 `{sha(ov_text)}`：items {len(items)} 筆、given {len(given)} 筆",
               f"- 成品 de_final.json sha256 `{sha(text)}`",
               "- 檢查：" + ("沒有跑（--no-check）" if checks is None else
                          f"{len(touched)} 輪改之前、改之後各跑一次 F 階段檢查，沒有新增的 ERROR"
                          f"（原有的 ERROR 合計 {sum(n for n, _, _ in checks.values())} 個）"),
               "", "## 定稿的修改", ""]
        rep += [f"- {r} {w}：{m}" for r, w, m in log] or ["- 無"]
        rep += ["", "## 鎖定值的更正（只用在檢查，輪次檔不動）", ""]
        rep += [f"- {r} {w}：{m}" for r, w, m in glog] or ["- 無"]
        rep += ["", "## 套用之後新增的 WARN（不擋，要人看）", ""]
        rep += [f"- {rid} {w[0]} {w[1]} {w[2]}：{w[3]}" for rid, (_, _, ws) in sorted((checks or {}).items()) for w in ws] \
            or ["- 無" if checks is not None else "- 沒有檢查"]
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "de_final.json"), "w", encoding="utf-8") as f:
            f.write(text)
        with open(os.path.join(args.out, "de_final_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(rep) + "\n")
        print(f"[de_finalize] 完成：{len(merged)} 個詞條，修改 {len(log)} 筆、given {len(glog)} 筆 → {args.out}")
        return 0
    except Mismatch as e:
        print(f"[de_finalize] {e}", file=sys.stderr)
        return 1
    except (Fatal, OSError) as e:
        print(f"[de_finalize] {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
