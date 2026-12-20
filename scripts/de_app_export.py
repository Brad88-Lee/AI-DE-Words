#!/usr/bin/env python3
"""de_app_export.py — 把單字成品 final/de_final.json 與例句成品 final/de_examples.json 併成 App 後台匯入用的檔。
不用 AI、不改成品與任何管線的檔。

用法：
  python3 -I scripts/de_app_export.py --repo . --out final [--expect-words 5566] [--expect-sentences 25060] [--verify]

做的事：
  1. 讀 <repo>/final/de_final.json（de_finalize.py 的成品）與 <repo>/de_word_index.json（每個詞條的級別）。
  2. 檢查：成品每筆剛好是 round、word、senses、topics、emoji、image_query 六個鍵；詞條不重複、是 NFC、
     沒有前後空白、連續空白或空格以外的空白字元；其他字串也都是 NFC；成品的詞條集合等於索引檔的；
     級別只有 A1、A2、B1；final/de_final_report.md 記的成品 sha256 等於現在的成品
     （不等＝成品被手改過，或重產到一半）。有一項不過就失敗，什麼都不寫。
  3. 每筆加上 level（從索引檔）、round 改名 source_round，其他欄位原樣照抄；順序同成品。
  4. 把例句放進各義項的 examples（義項的最後一個鍵），每句只帶 de、zh、m、form；len、lemmas 留在例句成品，不進 App。
     檢查：例句成品的詞條與順序、每個詞條的義項和單字成品一一對應；final/de_examples_report.md 記的 sha256 等於現在的
     例句成品；每句照 App 後台的匯入規則看過（字串、m 的範圍、form 找得到、同一詞條的句子不重複、每義項 1～8 句），
     另外每個意思至少要有一句（App 只警告，這裡當失敗）。例句成品讀不到就失敗，不會產生沒有例句的檔。
  5. 兩個檔都先寫成暫存檔，再換上去：<out>/de_app_import.json（JSON 陣列，一個詞條一行）
     與 <out>/de_app_import_report.md（記匯入檔與輸入的 sha256，以及匯入後用來核對的統計數字）。
  --verify：不寫檔。重產一次，和 <out> 裡現有的兩個檔逐位元比；不同就結束碼 1
           （成品、索引檔或這支程式改了卻沒重產時用）。

這支程式不重跑成品的檢查：成品有沒有照現在的定稿與覆蓋檔重產，用 de_finalize.py --verify 查。
匯入檔的欄位：word、level、source_round、senses、topics、emoji、image_query。
de_example_finalize.py 的報告記了這支程式的 sha256（它用這裡的讀檔與結構檢查）：改了這支程式，
先重產例句成品（內容不會變、報告會變），再重產匯入檔。

結束碼：0＝成功；1＝詞條集合對不上、成品和它的報告對不上、或 --verify 發現不同；2＝用法、環境或輸入檔的結構錯誤。
"""
import argparse
import collections
import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata

FINAL_KEYS = ("round", "word", "senses", "topics", "emoji", "image_query")
LEVELS = ("A1", "A2", "B1")
ROUND = re.compile(r"^W\d{4}$")
OUT_FILES = ("de_app_import.json", "de_app_import_report.md")
FINAL_PATH = ("final", "de_final.json")
FINAL_REPORT_PATH = ("final", "de_final_report.md")
EXAMPLES_PATH = ("final", "de_examples.json")
EXAMPLES_REPORT_PATH = ("final", "de_examples_report.md")
EXAMPLE_ROW_KEYS = {"round", "word", "senses"}
EXAMPLE_KEYS = {"de", "zh", "m", "form", "len", "lemmas"}
APP_EXAMPLE_KEYS = ("de", "zh", "m", "form")      # 進 App 的欄位
MAX_EXAMPLES = 8                                  # App 的匯入規則：每個義項 1～8 句
EXAMPLE_ROUND = re.compile(r"^E\d{4}$")
INDEX_PATH = ("de_word_index.json",)
SHOW = 10      # 錯誤訊息最多列幾個詞條


class Fatal(Exception):
    """用法、環境或輸入檔的結構錯誤（結束碼 2）。"""


class Mismatch(Exception):
    """詞條集合對不上、成品和它的報告對不上、--verify 不同（結束碼 1）。"""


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


def sha(data):
    return hashlib.sha256(data).hexdigest()


def jline(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _strings(obj):
    """物件裡全部的字串（含鍵）。"""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def _some(words):
    words = sorted(words)
    return "、".join(words[:SHOW]) + (f"…等 {len(words)} 個" if len(words) > SHOW else "")


# ---------- 檢查 ----------

def check_index(index):
    if not isinstance(index, dict) or set(index) != {"count", "words"} or not isinstance(index["words"], dict):
        raise Fatal("索引檔的結構不對：要是 {\"count\": 數字, \"words\": {詞條: 級別}}")
    words = index["words"]
    if type(index["count"]) is not int or index["count"] != len(words):
        raise Fatal(f"索引檔的 count（{index['count']}）和 words 的個數（{len(words)}）不同")
    bad = [w for w, lv in words.items() if lv not in LEVELS]
    if bad:
        raise Fatal(f"索引檔有不認得的級別（只能是 {'、'.join(LEVELS)}）：{_some(bad)}")
    return words


def check_final(final):
    if not isinstance(final, list) or not final:
        raise Fatal("成品的結構不對：要是非空的 JSON 陣列")
    seen = set()
    for n, e in enumerate(final, 1):
        if not isinstance(e, dict) or tuple(e) != FINAL_KEYS:
            raise Fatal(f"成品第 {n} 筆的鍵不是 {'、'.join(FINAL_KEYS)}（順序也要相同）")
        w = e["word"]
        if not isinstance(w, str) or not w:
            raise Fatal(f"成品第 {n} 筆的 word 不是非空字串")
        if w != w.strip() or "  " in w or re.search(r"\s", w.replace(" ", "")):
            raise Fatal(f"成品第 {n} 筆的 word 有前後空白、連續空白或空格以外的空白字元：{w!r}")
        if w in seen:
            raise Fatal(f"成品的詞條重複：{w}")
        seen.add(w)
        if not isinstance(e["round"], str) or not ROUND.match(e["round"]):
            raise Fatal(f"成品 {w} 的 round 不是 W 加四位數：{e['round']!r}")
        if not isinstance(e["senses"], list) or not e["senses"]:
            raise Fatal(f"成品 {w} 的 senses 不是非空陣列")
        if not isinstance(e["topics"], list) or not e["topics"]:
            raise Fatal(f"成品 {w} 的 topics 不是非空陣列")
        for s in _strings(e):
            if unicodedata.normalize("NFC", s) != s:
                raise Fatal(f"成品 {w} 有不是 NFC 的字串：{s!r}")
    return seen


def check_final_report(final_bytes, report_bytes):
    mark = f"成品 de_final.json sha256 `{sha(final_bytes)}`"
    if mark not in report_bytes.decode("utf-8", "replace"):
        raise Mismatch("final/de_final_report.md 記的成品 sha256 和現在的 final/de_final.json 不同："
                       "成品不是 de_finalize.py 完整產生的，先重產成品")


def locate_form(de, form):
    """目標字各段在句中的位置 [(開始, 結束)]；找不到回 None。和 App 的 locateDeForm 同一套規則：
    照順序、每段從前一段之後開始、分大小寫；先找前後都不是字母或數字的，沒有才退回第一個相同的子字串（詞綴）。"""
    out, pos = [], 0
    for f in form:
        hit, i = -1, de.find(f, pos)
        while i >= 0:
            end = i + len(f)
            if not (i and de[i - 1].isalnum()) and not (end < len(de) and de[end].isalnum()):
                hit = i
                break
            i = de.find(f, i + 1)
        if hit < 0:
            hit = de.find(f, pos)
        if hit < 0:
            return None
        pos = hit + len(f)
        out.append((hit, pos))
    return out


def _clean(s):
    return (isinstance(s, str) and bool(s) and s == s.strip() and "  " not in s
            and not re.search(r"\s", s.replace(" ", "")) and unicodedata.normalize("NFC", s) == s)


def check_example(ex, n_zh, where):
    if not isinstance(ex, dict) or set(ex) != EXAMPLE_KEYS:
        raise Fatal(f"{where}的鍵不是 {'、'.join(sorted(EXAMPLE_KEYS))}")
    for k in ("de", "zh"):
        if not _clean(ex[k]):
            raise Fatal(f"{where}的 {k} 是空的、有多餘或不是空格的空白、或不是 NFC：{ex[k]!r}")
    if type(ex["m"]) is not int or not 1 <= ex["m"] <= n_zh:
        raise Mismatch(f"{where}的 m 是 {ex['m']!r}，這個義項只有 {n_zh} 個意思")
    form = ex["form"]
    if not isinstance(form, list) or not form or not all(isinstance(f, str) and f for f in form):
        raise Fatal(f"{where}的 form 不是非空字串的陣列")
    if locate_form(ex["de"], form) is None:
        raise Mismatch(f"{where}的 form 在句子裡找不到：{form} ← {ex['de']}")


def load_examples(final, examples):
    """回傳 {詞條: [每個義項要放進匯入檔的例句]}。"""
    if not isinstance(examples, list) or not all(isinstance(e, dict) and set(e) == EXAMPLE_ROW_KEYS for e in examples):
        raise Fatal("例句成品的結構不對：要是陣列，每筆剛好 round、word、senses")
    if [e["word"] for e in examples] != [e["word"] for e in final]:
        raise Mismatch("例句成品的詞條或順序和單字成品不同，先重產例句成品")
    out = {}
    for row, e in zip(examples, final):
        w = e["word"]
        if not isinstance(row["round"], str) or not EXAMPLE_ROUND.match(row["round"]):
            raise Fatal(f"例句成品 {w} 的 round 不是 E 加四位數：{row['round']!r}")
        ss = row["senses"]
        if not isinstance(ss, list) or not all(isinstance(s, dict) and set(s) == {"i", "examples"} for s in ss):
            raise Fatal(f"例句成品 {w} 的 senses 結構不對：每筆剛好 i、examples")
        if [s["i"] for s in ss] != list(range(len(e["senses"]))):
            raise Mismatch(f"例句成品 {w} 的義項和單字成品對不上（單字成品有 {len(e['senses'])} 個）")
        seen, rows = set(), []
        for s, sense in zip(ss, e["senses"]):
            here = f"例句成品 {w} 義項 {s['i']}"
            if not isinstance(sense, dict) or not isinstance(sense.get("zh"), list) or "examples" in sense:
                raise Fatal(f"成品 {w} 義項 {s['i']} 沒有 zh 陣列，或已經有 examples")
            exs = s["examples"]
            if not isinstance(exs, list) or not 1 <= len(exs) <= MAX_EXAMPLES:
                raise Fatal(f"{here} 的例句不是 1～{MAX_EXAMPLES} 句")
            for n, ex in enumerate(exs):
                check_example(ex, len(sense["zh"]), f"{here} 第 {n} 句")
                if ex["de"] in seen:
                    raise Mismatch(f"{here} 第 {n} 句和同一個詞條的別句重複：{ex['de']}")
                seen.add(ex["de"])
            lost = set(range(1, len(sense["zh"]) + 1)) - {ex["m"] for ex in exs}
            if lost:
                raise Mismatch(f"{here} 的第 {'、'.join(map(str, sorted(lost)))} 個意思沒有例句")
            rows.append([{k: ex[k] for k in APP_EXAMPLE_KEYS} for ex in exs])
        out[w] = rows
    return out


def check_examples_report(examples_bytes, report_bytes):
    mark = f"成品 de_examples.json sha256 `{sha(examples_bytes)}`"
    if mark not in report_bytes.decode("utf-8", "replace"):
        raise Mismatch("final/de_examples_report.md 記的成品 sha256 和現在的 final/de_examples.json 不同："
                       "例句成品不是 de_example_finalize.py 完整產生的，先重產例句成品")


# ---------- 產生 ----------

def build(repo, expect_words=None, expect_sentences=None):
    """回傳 ({檔名: 內容（bytes）}, 詞條數)。不寫任何檔。"""
    final_bytes = read_bytes(os.path.join(repo, *FINAL_PATH), "成品")
    index_bytes = read_bytes(os.path.join(repo, *INDEX_PATH), "索引檔")
    final = jparse(final_bytes, "成品")
    levels = check_index(jparse(index_bytes, "索引檔"))
    words = check_final(final)
    check_final_report(final_bytes, read_bytes(os.path.join(repo, *FINAL_REPORT_PATH), "成品的報告"))
    if words != set(levels):
        only_final, only_index = words - set(levels), set(levels) - words
        msg = [f"只在成品：{_some(only_final)}"] if only_final else []
        msg += [f"只在索引檔：{_some(only_index)}"] if only_index else []
        raise Mismatch("成品和索引檔的詞條集合不同。" + "；".join(msg))
    if expect_words is not None and len(final) != expect_words:
        raise Mismatch(f"詞條數 {len(final)} 和 --expect-words {expect_words} 不同")
    examples_bytes = read_bytes(os.path.join(repo, *EXAMPLES_PATH), "例句成品")
    examples = load_examples(final, jparse(examples_bytes, "例句成品"))
    check_examples_report(examples_bytes, read_bytes(os.path.join(repo, *EXAMPLES_REPORT_PATH), "例句成品的報告"))
    per_sense = collections.Counter(len(x) for v in examples.values() for x in v)
    n_sent = sum(k * c for k, c in per_sense.items())
    if expect_sentences is not None and n_sent != expect_sentences:
        raise Mismatch(f"例句 {n_sent} 句和 --expect-sentences {expect_sentences} 不同")

    rows = [{"word": e["word"], "level": levels[e["word"]], "source_round": e["round"],
             "senses": [{**s, "examples": x} for s, x in zip(e["senses"], examples[e["word"]])],
             "topics": e["topics"], "emoji": e["emoji"], "image_query": e["image_query"]} for e in final]
    text = ("[\n" + ",\n".join(jline(r) for r in rows) + "\n]\n").encode("utf-8")

    by_level = collections.Counter(r["level"] for r in rows)
    by_pos = collections.Counter(s.get("pos") for r in rows for s in r["senses"] if isinstance(s, dict))
    by_senses = collections.Counter(len(r["senses"]) for r in rows)
    nouns = [s for r in rows for s in r["senses"] if isinstance(s, dict) and s.get("pos") == "n."]
    rounds = sorted({r["source_round"] for r in rows})
    here = os.path.abspath(__file__)
    rep = ["# de_app_export 報告", "",
           f"- 詞條 {len(rows)} 個、義項 {sum(by_senses[k] * k for k in by_senses)} 個；"
           f"輪次 {rounds[0]}～{rounds[-1]}（{len(rounds)} 輪）",
           f"- 匯入檔 de_app_import.json sha256 `{sha(text)}`（{len(text)} 位元組）",
           f"- 輸入 `final/de_final.json` sha256 `{sha(final_bytes)}`",
           f"- 輸入 `final/de_examples.json` sha256 `{sha(examples_bytes)}`",
           f"- 輸入 `de_word_index.json` sha256 `{sha(index_bytes)}`",
           f"- 程式 `scripts/de_app_export.py` sha256 `{sha(read_bytes(here, '這支程式'))}`",
           "- 檢查：詞條不重複、全部字串是 NFC、詞條集合等於索引檔、兩份成品的報告記的 sha256 等於成品；"
           "例句和義項一一對應，每個意思至少一句",
           "", "## 匯入後用來核對的數字", "",
           "- 級別：" + "、".join(f"{lv} {by_level[lv]}" for lv in LEVELS),
           "- 每個詞條的義項數：" + "、".join(f"{k} 個 {by_senses[k]} 字" for k in sorted(by_senses)),
           "- 各詞性的義項數：" + "、".join(f"{p} {c}" for p, c in sorted(by_pos.items(), key=lambda x: (-x[1], str(x[0])))),
           f"- 名詞義項 {len(nouns)} 個，其中 plural 是 null 的 {sum(1 for s in nouns if s.get('plural') is None)} 個",
           f"- emoji 不是 null 的 {sum(1 for r in rows if r['emoji'] is not None)} 個、"
           f"image_query 不是 null 的 {sum(1 for r in rows if r['image_query'] is not None)} 個",
           f"- 例句 {n_sent} 句；有例句的義項 {sum(per_sense.values())} 個（"
           + "、".join(f"{k} 句的 {per_sense[k]} 個" for k in sorted(per_sense)) + "）"]
    return ({"de_app_import.json": text, "de_app_import_report.md": ("\n".join(rep) + "\n").encode("utf-8")},
            len(rows))


def publish(out_dir, files):
    """兩個檔都先完整寫成暫存檔，再依序換上去；寫暫存檔時出錯，原有的檔不動。
    換到一半中斷的話，報告裡記的匯入檔 sha256 會和匯入檔對不上，--verify 查得出來。"""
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
        raise Mismatch("匯入檔不是用現在的輸入產生的，要重產：" + "；".join(diff))


def main(argv=None):
    ap = argparse.ArgumentParser(description="把成品轉成 App 後台匯入用的檔")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--expect-words", type=int)
    ap.add_argument("--expect-sentences", type=int)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)
    try:
        files, n = build(args.repo, args.expect_words, args.expect_sentences)
        if args.verify:
            verify(args.out, files)
            print(f"[de_app_export] 核對通過：{args.out} 的兩個檔和重產的結果相同（{n} 個詞條）")
        else:
            publish(args.out, files)
            print(f"[de_app_export] 完成：{n} 個詞條 → {args.out}")
        return 0
    except Mismatch as e:
        print(f"[de_app_export] {e}", file=sys.stderr)
        return 1
    except (Fatal, OSError) as e:
        print(f"[de_app_export] {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
