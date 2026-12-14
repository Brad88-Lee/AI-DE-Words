#!/usr/bin/env python3
"""de_finalize.py — 把覆蓋檔套到各輪定稿（word/W####F.json），產生合併後的成品。不用 AI、不改定稿與輪次檔。

用法：
  python3 -I scripts/de_finalize.py --repo . --overrides fix/de_overrides.json --out final
          --expect-rounds 56 --expect-words 5566 [--verify]

做的事：
  1. 讀 word/ 底下全部正式輪次（W####）。輪次檔與定稿要一對一、輪號從 W0001 連續、seq 跨輪連續、
     定稿的詞條與順序同輪次檔、同一個詞條只出現一次、全部詞條的集合等於 de_word_index.json、
     輪數與字數等於 --expect-rounds／--expect-words。沒有覆蓋項目時也照驗。
  2. 照覆蓋檔的 items 逐筆修改記憶體裡的定稿。每筆先核對：詞條在那一輪、義項的 zh（sense_zh）、
     現值（old；值與型別都要相同，布林和數字不通用）。對不上就失敗，什麼都不寫。
  3. 覆蓋檔的 given：鎖定值的更正。只在第 4 步取代輪次檔的 given，輪次檔本身不動。
  4. 每一輪都跑兩次 de_check_word.py check --stage F：改之前（原定稿、原 given）、改之後（新定稿、新 given）。
     比對時把路徑與訊息裡的義項序號換成義項的來源（原本第幾個，或哪一筆 add_sense 加的），依筆數比。
     改之後多出 ERROR，或 ERROR 落在新加的義項、被改的欄位上（就算改之前同一處也有），就失敗。
     新增的 WARN 列在報告，不擋。原本就有、沒被動到的 ERROR 不擋。
  5. 兩個檔都先寫成暫存檔，再換上去：<out>/de_final.json（全部詞條，依輪次與輪次檔的順序，每筆多一個 round）
     與 <out>/de_final_report.md（記成品與全部輸入的 sha256）。
  --verify：不寫檔。重產一次，和 <out> 裡現有的兩個檔逐位元比；不同就結束碼 1（輸入改了卻沒重產時用）。

覆蓋檔的格式（JSON）：
  {"schema_version": 1,
   "items": [
     {"round": "W0003", "word": "…", "sense": 1, "sense_zh": ["…"], "op": "set", "path": "plural",
      "old": null, "new": "…", "basis": "根據", "date": "2026-12-14"},
     {"round": …, "word": …, "sense": 1, "sense_zh": […], "op": "remove", "path": "plural_only", "old": true,
      "basis": …, "date": …},
     {"round": …, "word": …, "op": "add_sense", "at": 2, "count": 1, "sense": {…}, "basis": …, "date": …}],
   "given": [
     {"round": "W0003", "word": "…", "old": {…}, "new": {…}, "basis": …, "date": …}]}
  sense、at 從 1 起算，指「這一筆套用當下」的義項順序；sense_zh 是那個義項現在的 zh（第二個定位條件）。
  path 是那個義項的詞性允許的鍵，或 forms.<pres3｜pret｜perf>。set、remove 的鍵都要已經存在
  （現值是 JSON 的 null 時 old 寫 null；不支援用 set 新增原本沒有的鍵）。add_sense 的 count 是套用前的義項數。

結束碼：0＝成功；1＝覆蓋檔對不上、檢查沒過、或 --verify 發現不同；2＝用法、環境或輸入檔的結構錯誤。
"""
import argparse
import collections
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
sys.path.insert(0, HERE)
import de_schema as S          # noqa: E402

ROUND = re.compile(r"^W\d{4}$")
OPS = ("set", "remove", "add_sense")
ITEM_KEYS = {"set": {"round", "word", "sense", "sense_zh", "op", "path", "old", "new", "basis", "date"},
             "remove": {"round", "word", "sense", "sense_zh", "op", "path", "old", "basis", "date"},
             "add_sense": {"round", "word", "op", "at", "count", "sense", "basis", "date"}}
GIVEN_KEYS = {"round", "word", "old", "new", "basis", "date"}
CHECK_FILES = ("de_check_word.py", "de_check_rules.json", "de_schema.py", "de_taiwan_terms.py", "de_finalize.py")
DATA_FILES = ("de_paradigm.json", "de_word_index.json", "de_used_emoji.txt")
SENSE_IDX = re.compile(r"senses\[(\d+)\]")
OUT_FILES = ("de_final.json", "de_final_report.md")


class Fatal(Exception):
    """用法、環境或輸入檔的結構錯誤（結束碼 2）。"""


class Mismatch(Exception):
    """覆蓋檔和定稿對不上、檢查沒過、--verify 不同（結束碼 1）。"""


# ---------- 讀寫 ----------

def _no_dup(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f"重複的鍵：{k}")
        d[k] = v
    return d


def _no_const(name):
    raise ValueError(f"不是標準 JSON 的值：{name}")


def jparse(data, what):
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_no_dup, parse_constant=_no_const)
    except (ValueError, UnicodeDecodeError, RecursionError) as e:
        raise Fatal(f"{what}不是合法的 JSON（{e}）")


def read_bytes(path, what):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as e:
        raise Fatal(f"{what}讀不到：{path}（{e}）")


def jdump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1, allow_nan=False) + "\n"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def same(a, b):
    """值與型別都相同（True 不等於 1、1 不等於 1.0），遞迴比。"""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def _int(v):
    return type(v) is int


# ---------- 讀輪次與定稿 ----------

def load_rounds(repo, expect_rounds=None, expect_words=None):
    """回傳 (輪次清單, {輪次: 輪次檔}, {輪次: 定稿}, {詞條: 輪次}, [(相對路徑, sha256)])。"""
    word_dir = os.path.join(repo, "word")
    names = {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(word_dir, "W*.json"))}
    rids = sorted(n for n in names if ROUND.match(n))
    fins = sorted(n[:-1] for n in names if n.endswith("F") and ROUND.match(n[:-1]))
    if not rids:
        raise Fatal(f"找不到正式輪次檔：{word_dir}")
    if rids != fins:
        raise Fatal(f"輪次檔與定稿沒有一對一：只有輪次檔 {sorted(set(rids) - set(fins))}、"
                    f"只有定稿 {sorted(set(fins) - set(rids))}")
    want_ids = [f"W{n:04d}" for n in range(1, len(rids) + 1)]
    if rids != want_ids:
        raise Fatal(f"輪號要從 W0001 連續：缺 {sorted(set(want_ids) - set(rids))[:5]}、"
                    f"多 {sorted(set(rids) - set(want_ids))[:5]}")
    rounds, finals, where, inputs, seq = {}, {}, {}, [], 0
    for rid in rids:
        blobs = [read_bytes(os.path.join(word_dir, rid + sfx + ".json"), "定稿" if sfx else "輪次檔") for sfx in ("", "F")]
        inputs += [(f"word/{rid}.json", sha(blobs[0])), (f"word/{rid}F.json", sha(blobs[1]))]
        rnd, fin = jparse(blobs[0], f"輪次檔 {rid} "), jparse(blobs[1], f"定稿 {rid} ")
        if not isinstance(rnd, dict) or rnd.get("round") != rid or not isinstance(rnd.get("words"), list) or not rnd["words"]:
            raise Fatal(f"輪次檔格式不對或沒有字：{rid}")
        rows = rnd["words"]
        for r in rows:
            if not isinstance(r, dict) or not isinstance(r.get("word"), str) or not r["word"] or not _int(r.get("seq")) \
                    or not isinstance(r.get("given", {}), dict):
                raise Fatal(f"輪次檔 {rid} 有格式不對的詞條記錄")
        seqs = [r["seq"] for r in rows]
        if seqs != list(range(seq + 1, seq + len(rows) + 1)):
            raise Fatal(f"輪次檔 {rid} 的 seq 沒有接著上一輪連續（應從 {seq + 1} 起）")
        if not (_int(rnd.get("count")) and rnd["count"] == len(rows) and _int(rnd.get("seq_from"))
                and _int(rnd.get("seq_to")) and rnd["seq_from"] == seqs[0] and rnd["seq_to"] == seqs[-1]):
            raise Fatal(f"輪次檔 {rid} 的 count、seq_from、seq_to 和 words 對不上")
        seq = seqs[-1]
        if not isinstance(fin, list) or not all(isinstance(e, dict) and isinstance(e.get("word"), str) for e in fin):
            raise Fatal(f"定稿格式不對：{rid}")
        if any("round" in e for e in fin):
            raise Fatal(f"定稿 {rid} 的詞條不該有 round 這個鍵")
        want = [r["word"] for r in rows]
        if [e["word"] for e in fin] != want:
            raise Fatal(f"定稿的詞條或順序和輪次檔不同：{rid}")
        for w in want:
            if w in where:
                raise Fatal(f"詞條出現兩次：{w}（{where[w]}、{rid}）")
            where[w] = rid
        rounds[rid], finals[rid] = rnd, fin
    index = jparse(read_bytes(os.path.join(repo, "de_word_index.json"), "索引檔"), "索引檔")
    if not isinstance(index, dict) or not isinstance(index.get("words"), dict):
        raise Fatal("索引檔格式不對")
    if set(index["words"]) != set(where):
        miss, extra = sorted(set(index["words"]) - set(where)), sorted(set(where) - set(index["words"]))
        raise Fatal(f"詞條的集合和 de_word_index.json 不同：少 {len(miss)} 個（{miss[:5]}）、多 {len(extra)} 個（{extra[:5]}）")
    if expect_rounds is not None and len(rids) != expect_rounds:
        raise Fatal(f"輪數是 {len(rids)}，--expect-rounds 是 {expect_rounds}")
    if expect_words is not None and len(where) != expect_words:
        raise Fatal(f"字數是 {len(where)}，--expect-words 是 {expect_words}")
    return rids, rounds, finals, where, inputs


# ---------- 覆蓋檔 ----------

def check_overrides(ov):
    if not isinstance(ov, dict) or not _int(ov.get("schema_version")) or ov["schema_version"] != 1:
        raise Fatal("覆蓋檔的 schema_version 要是整數 1")
    if set(ov) - {"schema_version", "items", "given"}:
        raise Fatal(f"覆蓋檔頂層有不認得的鍵：{sorted(set(ov) - {'schema_version', 'items', 'given'})}")
    items, given = ov.get("items", []), ov.get("given", [])
    if not isinstance(items, list) or not isinstance(given, list):
        raise Fatal("覆蓋檔的 items、given 要是陣列")
    for n, it in enumerate(items, 1):
        op = it.get("op") if isinstance(it, dict) else None
        if not isinstance(op, str) or op not in OPS:
            raise Fatal(f"items[{n}]：op 要是 {OPS} 之一")
        if set(it) != ITEM_KEYS[op]:
            raise Fatal(f"items[{n}]：{op} 的鍵要剛好是 {sorted(ITEM_KEYS[op])}")
        if op == "add_sense":
            if not _int(it["at"]) or it["at"] < 1 or not _int(it["count"]) or it["count"] < 0 \
                    or not isinstance(it["sense"], dict):
                raise Fatal(f"items[{n}]：at、count 要是整數，sense 要是物件")
        else:
            if not isinstance(it["path"], str) or not _int(it["sense"]) or it["sense"] < 1 \
                    or not isinstance(it["sense_zh"], list) or not all(isinstance(z, str) for z in it["sense_zh"]):
                raise Fatal(f"items[{n}]：path 要是字串、sense 要是正整數、sense_zh 要是字串陣列")
            if op == "remove" and it["old"] is None:
                raise Fatal(f"items[{n}]：remove 的 old 不能是 null")
        _basis(it, f"items[{n}]")
    seen = set()
    for n, g in enumerate(given, 1):
        if not isinstance(g, dict) or set(g) != GIVEN_KEYS or not isinstance(g["old"], dict) \
                or not isinstance(g["new"], dict):
            raise Fatal(f"given[{n}]：鍵要剛好是 {sorted(GIVEN_KEYS)}，old、new 要是物件")
        _basis(g, f"given[{n}]")
        if g["word"] in seen:
            raise Fatal(f"given[{n}]：同一個詞條只能有一筆：{g['word']}")
        seen.add(g["word"])
    return items, given


def _basis(it, label):
    for k in ("round", "word", "basis", "date"):
        if not isinstance(it[k], str) or not it[k].strip():
            raise Fatal(f"{label}：{k} 要是非空字串")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", it["date"]):
        raise Fatal(f"{label}：date 要是 YYYY-MM-DD")


def _allowed(sense):
    pos = sense.get("pos")
    pos = pos if isinstance(pos, str) else None
    keys = set(S.SENSE_COMMON) | set(S.SENSE_REQUIRED.get(pos, ())) | set(S.SENSE_OPTIONAL.get(pos, S.SENSE_OPTIONAL_DEFAULT))
    if "forms" in keys:
        keys |= {"forms." + k for k in S.FORM_KEYS}
    return keys - {"forms"}


def _entry(finals, where, it, label):
    if where.get(it["word"]) != it["round"]:
        raise Mismatch(f"{label}：{it['word']} 不在 {it['round']}（實際：{where.get(it['word'])}）")
    e = next(e for e in finals[it["round"]] if e["word"] == it["word"])
    if not isinstance(e.get("senses"), list) or not all(isinstance(s, dict) for s in e["senses"]):
        raise Mismatch(f"{label}：{it['word']} 的 senses 不是義項的陣列")
    return e


def apply_items(finals, where, items):
    """就地修改 finals。回傳 (紀錄, {詞條: [義項的來源]}, {(詞條, 來源, path)})。
    來源：原本的第 i 個義項是 o<i>（從 0 起，和檢查程式的 senses[i] 同一種數法）；第 n 筆 add_sense 加的是 n<n>。"""
    log, origins, touched = [], {}, set()
    for n, it in enumerate(items, 1):
        label = f"items[{n}]"
        e = _entry(finals, where, it, label)
        senses = e["senses"]
        ids = origins.setdefault(it["word"], [f"o{i}" for i in range(len(senses))])
        if it["op"] == "add_sense":
            if len(senses) != it["count"] or it["at"] > len(senses) + 1:
                raise Mismatch(f"{label}：{it['word']} 現在有 {len(senses)} 個義項，"
                               f"覆蓋檔寫 count={it['count']}、at={it['at']}")
            senses.insert(it["at"] - 1, copy.deepcopy(it["sense"]))
            ids.insert(it["at"] - 1, f"n{n}")
            log.append((it["round"], it["word"], f"加第 {it['at']} 個義項"))
            continue
        if it["sense"] > len(senses):
            raise Mismatch(f"{label}：{it['word']} 沒有第 {it['sense']} 個義項")
        sense = senses[it["sense"] - 1]
        if not same(sense.get("zh"), it["sense_zh"]):
            raise Mismatch(f"{label}：{it['word']} 第 {it['sense']} 個義項的 zh 是 {sense.get('zh')!r}，"
                           f"覆蓋檔的 sense_zh 是 {it['sense_zh']!r}")
        if it["path"] not in _allowed(sense):
            raise Mismatch(f"{label}：{it['word']} 第 {it['sense']} 個義項（{sense.get('pos')}）不能有 {it['path']}")
        box, key = sense, it["path"]
        if key.startswith("forms."):
            box, key = sense.get("forms"), key[6:]
            if not isinstance(box, dict):
                raise Mismatch(f"{label}：{it['word']} 第 {it['sense']} 個義項沒有 forms")
        if key not in box:
            raise Mismatch(f"{label}：{it['word']} 第 {it['sense']} 個義項沒有 {it['path']} 這個鍵")
        cur = box[key]
        if not same(cur, it["old"]):
            raise Mismatch(f"{label}：{it['word']} 的 {it['path']} 現值是 {cur!r}，覆蓋檔的 old 是 {it['old']!r}")
        show = json.dumps(cur, ensure_ascii=False)
        if it["op"] == "remove":
            del box[key]
            log.append((it["round"], it["word"], f"義項 {it['sense']} 拿掉 {it['path']}（原 {show}）"))
        else:
            if same(cur, it["new"]):
                raise Mismatch(f"{label}：{it['word']} 的 {it['path']} 新值和現值相同")
            box[key] = copy.deepcopy(it["new"])
            log.append((it["round"], it["word"],
                        f"義項 {it['sense']} {it['path']}：{show} → {json.dumps(it['new'], ensure_ascii=False)}"))
        touched.add((it["word"], ids[it["sense"] - 1], it["path"]))
    return log, origins, touched


def patched_rounds(rounds, where, given):
    """回傳 ({輪次: 改過 given 的輪次檔}, 紀錄)。原本的 rounds 不動。"""
    out, log = {}, []
    for n, g in enumerate(given, 1):
        if where.get(g["word"]) != g["round"]:
            raise Mismatch(f"given[{n}]：{g['word']} 不在 {g['round']}（實際：{where.get(g['word'])}）")
        rnd = out.setdefault(g["round"], copy.deepcopy(rounds[g["round"]]))
        row = next(r for r in rnd["words"] if r["word"] == g["word"])
        if not same(row.get("given", {}), g["old"]):
            raise Mismatch(f"given[{n}]：{g['word']} 的 given 現值和覆蓋檔的 old 不同")
        if same(g["new"], g["old"]):
            raise Mismatch(f"given[{n}]：{g['word']} 的 given 新值和現值相同")
        row["given"] = copy.deepcopy(g["new"])
        log.append((g["round"], g["word"], f"given：{json.dumps(g['old'], ensure_ascii=False)} → "
                    f"{json.dumps(g['new'], ensure_ascii=False)}"))
    return out, log


# ---------- 檢查 ----------

def _diag(rows, what, rid):
    out = []
    for f in rows:
        if not isinstance(f, dict) or not all(isinstance(f.get(k), str) for k in ("rule", "word", "path", "msg")):
            raise Fatal(f"檢查結果的 {what} 有格式不對的項目（{rid}）")
        out.append((f["rule"], f["word"], f["path"], f["msg"]))
    return out


def run_check(repo, rounds_dir, rid, entries, tmp, tag, check_script=None):
    """跑一次 F 階段的檢查，並確認結果真的是這一輪、這個階段、這些詞條的。
    回傳 (ERROR 清單, WARN 清單)，元素是 (規則, 詞條, 路徑, 訊息)。"""
    out, res = os.path.join(tmp, f"{rid}F_{tag}.json"), os.path.join(tmp, f"{rid}_{tag}_result.json")
    with open(out, "w", encoding="utf-8") as f:
        f.write(jdump(entries))
    cmd = [sys.executable, "-I", check_script or os.path.join(HERE, "de_check_word.py"), "check", out,
           os.path.join(rounds_dir, rid + ".json"), "--stage", "F",
           "--paradigm", os.path.join(repo, "de_paradigm.json"), "--index", os.path.join(repo, "de_word_index.json"),
           "--rounds-dir", rounds_dir, "--used-emoji", os.path.join(repo, "de_used_emoji.txt"), "--json", res]
    p = subprocess.run(cmd, capture_output=True, text=True)
    where = f"（{rid}，{tag}）"
    if p.returncode not in (0, 1):
        raise Fatal(f"檢查程式執行失敗{where}：{p.stderr.strip()[-400:]}")
    d = jparse(read_bytes(res, "檢查結果"), "檢查結果")
    if not isinstance(d, dict) or not isinstance(d.get("errors"), list) or not isinstance(d.get("warns"), list) \
            or not isinstance(d.get("counts"), dict) or not isinstance(d.get("skipped"), list):
        raise Fatal(f"檢查結果的格式不認得{where}")
    errors, warns = _diag(d["errors"], "errors", rid), _diag(d["warns"], "warns", rid)
    n = len(entries)
    bad = [k for k, ok in (
        ("tool", d.get("tool") == "de_check_word"), ("round", d.get("round") == rid), ("stage", d.get("stage") == "F"),
        ("expected／got", _int(d.get("expected")) and _int(d.get("got")) and d["expected"] == n and d["got"] == n),
        ("truncated", d.get("truncated") is False),
        ("counts", d["counts"].get("ERROR") == len(errors) and d["counts"].get("WARN") == len(warns)),
        ("gate", d.get("gate") == ("FAIL" if errors else "PASS")),
        ("結束碼", p.returncode == (1 if errors else 0)),
        ("skipped", not any("沒有 --" in str(x) for x in d["skipped"]))) if not ok]
    if bad:
        raise Fatal(f"檢查結果和這次要檢查的東西對不上{where}：{'、'.join(bad)}")
    return errors, warns


def _norm(rows, ids_of):
    """把路徑與訊息裡的 senses[i] 換成義項的來源，回傳 Counter。ids_of(詞條) → 來源清單（None＝沒被動過）。"""
    c = collections.Counter()
    for rule, word, path, msg in rows:
        ids = ids_of(word)

        def sub(m, ids=ids):
            i = int(m.group(1))
            return f"senses[o{i}]" if ids is None else f"senses[{ids[i]}]" if i < len(ids) else m.group(0)
        c[(rule, word, SENSE_IDX.sub(sub, path), SENSE_IDX.sub(sub, msg))] += 1
    return c


def compare(before, after, origins, touched):
    """before、after：(ERROR 清單, WARN 清單)。回傳 (不能接受的 ERROR, 新增的 WARN, 原有的 ERROR 數)。"""
    e0, e1 = _norm(before[0], lambda w: None), _norm(after[0], origins.get)
    w0, w1 = _norm(before[1], lambda w: None), _norm(after[1], origins.get)
    bad = e1 - e0
    for key, cnt in e1.items():                       # 落在新義項、被改的欄位上的 ERROR：不管改之前有沒有，都不接受
        _, word, path, _ = key
        on_new = re.search(r"senses\[n\d+\]", path) is not None
        on_touched = any(word == w and (path == f"senses[{o}].{p}" or path.startswith((f"senses[{o}].{p}.", f"senses[{o}].{p}[")))
                         for w, o, p in touched)
        if on_new or on_touched:
            bad[key] = max(bad[key], cnt)
    return sorted(bad.elements(), key=repr), sorted((w1 - w0).elements(), key=repr), sum(e0.values())


def run_checks(repo, rids, rounds, finals_before, finals_after, patched, origins, touched, check_script=None):
    """每一輪改之前、改之後各檢查一次（W3 會跨輪讀末成分的 given，所以全部的輪次都跑）。"""
    bad, warns, base = [], [], 0
    with tempfile.TemporaryDirectory() as tmp:
        dirs = {}
        for tag, src in (("before", rounds), ("after", {**rounds, **patched})):
            dirs[tag] = os.path.join(tmp, "rounds_" + tag)
            os.mkdir(dirs[tag])
            for rid, rnd in src.items():
                with open(os.path.join(dirs[tag], rid + ".json"), "w", encoding="utf-8") as f:
                    f.write(jdump(rnd))
        for rid in rids:
            b = run_check(repo, dirs["before"], rid, finals_before[rid], tmp, "before", check_script)
            a = run_check(repo, dirs["after"], rid, finals_after[rid], tmp, "after", check_script)
            e, w, n = compare(b, a, origins, touched)
            bad += [(rid, x) for x in e]
            warns += [(rid, x) for x in w]
            base += n
    return bad, warns, base


# ---------- 產生、寫出、核對 ----------

def build(repo, ov_bytes, expect_rounds=None, expect_words=None, check_script=None):
    """回傳 ({檔名: 內容（bytes）}, (詞條數, 修改筆數, given 筆數))。不寫任何檔。"""
    items, given = check_overrides(jparse(ov_bytes, "覆蓋檔"))
    rids, rounds, finals, where, inputs = load_rounds(repo, expect_rounds, expect_words)
    before = copy.deepcopy(finals)
    log, origins, touched = apply_items(finals, where, items)
    patched, glog = patched_rounds(rounds, where, given)
    bad, warns, base = run_checks(repo, rids, rounds, before, finals, patched, origins, touched, check_script)
    if bad:
        lines = "\n".join(f"  {rid} {e[0]} {e[1]} {e[2]}：{e[3]}" for rid, e in bad)
        raise Mismatch(f"套用之後有 {len(bad)} 個不能接受的 ERROR（新增的，或落在新義項、被改的欄位上）：\n{lines}")
    merged = [{"round": rid, **e} for rid in rids for e in finals[rid]]
    if [(m["round"], m["word"]) for m in merged] != [(rid, r["word"]) for rid in rids for r in rounds[rid]["words"]] \
            or any(where[m["word"]] != m["round"] for m in merged):
        raise Fatal("成品的詞條與輪號和輪次檔對不上")
    text = jdump(merged).encode("utf-8")
    inputs += [(f, sha(read_bytes(os.path.join(repo, f), f))) for f in DATA_FILES]
    inputs += [("scripts/" + f, sha(read_bytes(os.path.join(HERE, f), f))) for f in CHECK_FILES]
    inputs.append(("（覆蓋檔）", sha(ov_bytes)))
    inputs.sort()
    digest = sha("".join(f"{h}  {p}\n" for p, h in inputs).encode("utf-8"))
    rep = ["# de_finalize 報告", "",
           f"- 輪次 {rids[0]}～{rids[-1]}（{len(rids)} 輪），詞條 {len(merged)} 個",
           f"- 覆蓋檔 sha256 `{sha(ov_bytes)}`：items {len(items)} 筆、given {len(given)} 筆",
           f"- 成品 de_final.json sha256 `{sha(text)}`",
           f"- 輸入 {len(inputs)} 個檔的總雜湊 `{digest}`（每個檔一行「sha256、兩個空格、路徑」，依路徑排序後串接再算；"
           "包含全部輪次檔、定稿、覆蓋檔，以及最後一節列的檔）",
           f"- 檢查：{len(rids)} 輪每一輪改之前、改之後各跑一次 F 階段檢查，沒有不能接受的 ERROR"
           f"（原有的 ERROR 合計 {base} 個）",
           "", "## 定稿的修改", ""]
    rep += [f"- {r} {w}：{m}" for r, w, m in log] or ["- 無"]
    rep += ["", "## 鎖定值的更正（只用在檢查，輪次檔不動）", ""]
    rep += [f"- {r} {w}：{m}" for r, w, m in glog] or ["- 無"]
    rep += ["", "## 套用之後新增的 WARN（不擋，要人看）", ""]
    rep += [f"- {rid} {w[0]} {w[1]} {w[2]}：{w[3]}" for rid, w in warns] or ["- 無"]
    rep += ["", "## 輪次檔、定稿以外的輸入", ""]
    rep += [f"- `{p}` `{h}`" for p, h in inputs if not p.startswith("word/")]
    return ({"de_final.json": text, "de_final_report.md": ("\n".join(rep) + "\n").encode("utf-8")},
            (len(merged), len(log), len(glog)))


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
    ap = argparse.ArgumentParser(description="把覆蓋檔套到各輪定稿，產生合併後的成品")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--overrides", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--expect-rounds", type=int)
    ap.add_argument("--expect-words", type=int)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)
    try:
        files, (n, a, g) = build(args.repo, read_bytes(args.overrides, "覆蓋檔"), args.expect_rounds, args.expect_words)
        if args.verify:
            verify(args.out, files)
            print(f"[de_finalize] 核對通過：{args.out} 的兩個檔和重產的結果相同（{n} 個詞條）")
        else:
            publish(args.out, files)
            print(f"[de_finalize] 完成：{n} 個詞條，修改 {a} 筆、given {g} 筆 → {args.out}")
        return 0
    except Mismatch as e:
        print(f"[de_finalize] {e}", file=sys.stderr)
        return 1
    except (Fatal, OSError) as e:
        print(f"[de_finalize] {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
