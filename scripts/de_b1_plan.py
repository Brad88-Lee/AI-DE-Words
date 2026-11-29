#!/usr/bin/env python3
"""de_b1_plan.py — B1 測試的計畫檔與測試輪次檔（A4 第 ④ 段，規格 D0067 第 3 版第 2 節）。

命令列（只有檢查；切輪次檔、排編號是給 de_b1_next.py 用的函式）
  python3 -I scripts/de_b1_plan.py check <計畫檔> [--sample <樣本檔>] [--answers <答案檔>]
    格式、各項規則、sha256。有錯全部列出，結束碼 1；用法或環境錯誤 2；全過 0。

函式
  load_plan(path)、check_plan(plan)、check_files(plan, sample_path, answers_path)
  parse_sample(text)             樣本檔 → (檔頭, 每個詞條的原始那一行)
  round_text(parsed, spec)       一個輪次檔的文字；詞條照抄樣本檔的那一行（2-3）
  make_batches(plan, step, ids, first_round_no, first_batch_no, rerun_of=None)   排批與輪次（2-4）
  write_round_files(repo, specs, parsed)   寫進 word/<輪次>.json；已經有而內容不同就拒絕

不含答案、不讀答案的內容（答案檔只在 check 時算 sha256）。
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import de_check_word as D      # noqa: E402

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
VARIANT_RE = re.compile(r"^V[0-9]+$")
TOP_KEYS = ("plan", "version", "sample", "answers_sha256", "variants", "step1", "step2", "rerun_void", "scoring",
            "tie", "usage")


class Fatal(Exception):
    """用法或環境錯誤（結束碼 2）。"""


# ---------- 計畫檔 ----------

def load_plan(path):
    try:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8")
        return D.loads(text.lstrip("﻿").strip(" \t\r\n"))
    except OSError as e:
        raise Fatal(f"計畫檔讀不到：{path}（{e.strerror or e}）")
    except (ValueError, UnicodeDecodeError, RecursionError) as e:
        raise Fatal(f"計畫檔不是合法的 JSON：{path}（{str(e)[:120]}）")


def _int(x, lo=0):
    return type(x) is int and x >= lo


def _num(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0


def _keys(obj, where, required, optional=(), errs=None):
    """物件的鍵：必有的、可有的；別的都不認得。回傳是不是物件。"""
    if not isinstance(obj, dict):
        errs.append(f"{where} 要是物件")
        return False
    for k in required:
        if k not in obj:
            errs.append(f"{where} 缺 {k}")
    for k in obj:
        if k not in required and k not in optional:
            errs.append(f"{where} 有不認得的鍵：{k}")
    return True


def check_plan(plan):
    """檢查計畫檔的格式與各項規則（2-2）。回傳錯誤清單（空的＝合格）。"""
    errs = []
    if not _keys(plan, "計畫檔", TOP_KEYS, (), errs):
        return errs
    if plan.get("plan") != "b1-word":
        errs.append(f"plan 要是 \"b1-word\"：{plan.get('plan')!r}")
    if plan.get("version") != 1 or type(plan.get("version")) is not int:
        errs.append(f"version 要是 1：{plan.get('version')!r}")
    sample = plan.get("sample")
    count = None
    if _keys(sample, "sample", ("sha256", "count"), (), errs):
        if not (isinstance(sample.get("sha256"), str) and SHA_RE.match(sample["sha256"])):
            errs.append("sample.sha256 要是 64 個小寫十六進位字元")
        if _int(sample.get("count"), 1):
            count = sample["count"]
        else:
            errs.append("sample.count 要是正整數")
    if not (isinstance(plan.get("answers_sha256"), str) and SHA_RE.match(plan["answers_sha256"])):
        errs.append("answers_sha256 要是 64 個小寫十六進位字元")
    _check_variants(plan.get("variants"), count, errs)
    if _keys(plan.get("step1"), "step1", ("passes",), (), errs) and not _int(plan["step1"].get("passes"), 1):
        errs.append("step1.passes 要是正整數")
    s2 = plan.get("step2")
    if _keys(s2, "step2", ("finalists", "finalists_max", "passes"), (), errs):
        if not _int(s2.get("finalists"), 1):
            errs.append("step2.finalists 要是正整數")
        if not _int(s2.get("finalists_max"), 1):
            errs.append("step2.finalists_max 要是正整數")
        elif _int(s2.get("finalists"), 1) and s2["finalists_max"] < s2["finalists"]:
            errs.append("step2.finalists_max 不能小於 finalists")
        if not _int(s2.get("passes"), 1):
            errs.append("step2.passes 要是正整數")
    if plan.get("rerun_void") not in (0, 1) or type(plan.get("rerun_void")) is not int:
        errs.append(f"rerun_void 只收 0 或 1：{plan.get('rerun_void')!r}")
    _check_scoring(plan.get("scoring"), errs)
    if _keys(plan.get("tie"), "tie", ("threshold",), (), errs) and not _num(plan["tie"].get("threshold")):
        errs.append("tie.threshold 要是 0 以上的數字")
    u = plan.get("usage")
    if _keys(u, "usage", ("read_bytes_fixed", "out_bytes_per_word"), (), errs):
        for k in ("read_bytes_fixed", "out_bytes_per_word"):
            if not _int(u.get(k)):
                errs.append(f"usage.{k} 要是 0 以上的整數")
    return errs


def _check_variants(variants, count, errs):
    if not isinstance(variants, list) or not variants:
        errs.append("variants 要是非空的陣列")
        return
    seen, active = set(), 0
    for v in variants:
        if not _keys(v, "做法", ("id", "rounds"), ("skip",), errs):
            continue
        vid = v.get("id")
        where = f"做法 {vid}"
        if not (isinstance(vid, str) and VARIANT_RE.match(vid)):
            errs.append(f"做法的 id 要是 V 加數字：{vid!r}")
        elif vid in seen:
            errs.append(f"做法的 id 重複：{vid}")
        else:
            seen.add(vid)                                  # 只收格式對的字串（D0075 B09）
        if "skip" in v and type(v["skip"]) is not bool:
            errs.append(f"{where}：skip 要是布林")
        if v.get("skip") is not True:
            active += 1
        rounds = v.get("rounds")
        if not isinstance(rounds, list) or not rounds:
            errs.append(f"{where}：rounds 要是非空的陣列")
            continue
        expect = 1
        for i, r in enumerate(rounds, 1):
            w = f"{where} 第 {i} 輪"
            if not _keys(r, w, ("seq",), ("parts", "rest_minutes"), errs):
                continue
            seq = r.get("seq")
            ok = (isinstance(seq, list) and len(seq) == 2 and all(_int(x, 1) for x in seq) and seq[0] <= seq[1]
                  and (count is None or seq[1] <= count))
            if not ok:
                errs.append(f"{w}：seq 要是 [起, 訖]，1 ≤ 起 ≤ 訖 ≤ 樣本字數：{seq!r}")
                continue
            if seq[0] != expect:
                errs.append(f"{w}：seq 要從 {expect} 接下去（各輪不能重疊、要從 1 連續排）：{seq!r}")
            expect = seq[1] + 1
            if ("parts" in r) != ("rest_minutes" in r):
                errs.append(f"{w}：parts 與 rest_minutes 要同有同無")
            if "parts" in r:
                p = r["parts"]
                if not (isinstance(p, list) and len(p) >= 2 and all(_int(x, 1) for x in p)):
                    errs.append(f"{w}：parts 要是 2 個以上的正整數陣列")
                elif sum(p) != seq[1] - seq[0] + 1:
                    errs.append(f"{w}：parts 加起來要等於這一輪的字數 {seq[1] - seq[0] + 1}：{p!r}")
            if "rest_minutes" in r and not _int(r["rest_minutes"]):
                errs.append(f"{w}：rest_minutes 要是 0 以上的整數")
    if not active:
        errs.append("至少要有一個沒標跳過的做法")


def _check_scoring(sc, errs):
    if not _keys(sc, "scoring", ("answers", "first_errors", "tries", "placeholders", "error_words_max_ratio", "time",
                                 "rough"), (), errs):
        return
    for name, keys in (("answers", ("max", "per_cell")), ("first_errors", ("max", "per_error")),
                       ("placeholders", ("max", "per_word")), ("time", ("max",)), ("rough", ("max", "per_event"))):
        if _keys(sc.get(name), f"scoring.{name}", keys, (), errs):
            for k in keys:
                if not _num(sc[name].get(k)):
                    errs.append(f"scoring.{name}.{k} 要是 0 以上的數字")
    if _keys(sc.get("tries"), "scoring.tries", ("1", "2", "3"), (), errs):
        for k in ("1", "2", "3"):
            if not _num(sc["tries"].get(k)):
                errs.append(f"scoring.tries.{k} 要是 0 以上的數字")
    r = sc.get("error_words_max_ratio")
    if not (_num(r) and r <= 1):
        errs.append(f"scoring.error_words_max_ratio 要在 0～1 之間：{r!r}")


def sha256_file(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            h.update(f.read())
    except OSError as e:
        raise Fatal(f"讀不到檔案：{path}（{e.strerror or e}）")
    return h.hexdigest()


def check_files(plan, sample_path=None, answers_path=None):
    """計畫檔對上樣本檔、答案檔：sha256、字數。回傳錯誤清單。"""
    errs = []
    if sample_path:
        got = sha256_file(sample_path)
        if got != (plan.get("sample") or {}).get("sha256"):
            errs.append(f"樣本檔的 sha256 不符：計畫檔 {(plan.get('sample') or {}).get('sha256')}，實際 {got}")
        try:
            with open(sample_path, encoding="utf-8") as f:
                parsed = parse_sample(f.read())
        except Fatal as e:
            errs.append(str(e))
        else:
            if len(parsed["words"]) != (plan.get("sample") or {}).get("count"):
                errs.append(f"樣本檔有 {len(parsed['words'])} 個字，計畫檔寫 {(plan.get('sample') or {}).get('count')}")
    if answers_path:
        got = sha256_file(answers_path)
        if got != plan.get("answers_sha256"):
            errs.append(f"答案檔的 sha256 不符：計畫檔 {plan.get('answers_sha256')}，實際 {got}")
    return errs


# ---------- 樣本檔與測試輪次檔 ----------

def parse_sample(text):
    """樣本檔（de_chunk 的輸出格式：檔頭一行、每個詞條一行、結尾 ]}）→ {"head": 檔頭, "words": [詞條], "lines": [原始那一行]}。
    每一行都要能解析，而且和整份解析的結果相同；seq 要是 1、2、3…。"""
    try:
        data = D.loads(text.strip(" \t\r\n"))
    except (ValueError, RecursionError) as e:
        raise Fatal(f"樣本檔不是合法的 JSON：{str(e)[:120]}")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if (not isinstance(data, dict) or not isinstance(data.get("words"), list) or len(lines) != len(data["words"]) + 2
            or not lines[0].endswith('"words":[') or lines[-1] != "]}"):
        raise Fatal("樣本檔不是 de_chunk 的格式（檔頭一行、每個詞條一行、結尾 ]}）")
    raw = []
    for i, ln in enumerate(lines[1:-1]):
        ln = ln[:-1] if ln.endswith(",") else ln
        try:
            same = D.loads(ln) == data["words"][i]
        except (ValueError, RecursionError):
            same = False
        if not same or (i < len(data["words"]) - 1) != lines[1 + i].endswith(","):
            raise Fatal(f"樣本檔第 {i + 2} 行和整份解析的結果不同，或行尾的逗號不對")
        raw.append(ln)
    for i, w in enumerate(data["words"], 1):
        if not isinstance(w, dict) or w.get("seq") != i or not isinstance(w.get("word"), str):
            raise Fatal(f"樣本檔第 {i} 個詞條的 seq 要是 {i}")
        if w.get("given") != {}:                           # 2-3：given 都是 {}；不能把鎖定值派給交付的 AI（D0075 B08）
            raise Fatal(f"樣本檔第 {i} 個詞條（{w['word']}）的 given 要是空的物件 {{}}")
    return {"head": {k: v for k, v in data.items() if k != "words"}, "words": data["words"], "lines": raw}


def read_sample(path):
    try:
        with open(path, encoding="utf-8") as f:
            return parse_sample(f.read())
    except OSError as e:
        raise Fatal(f"樣本檔讀不到：{path}（{e.strerror or e}）")


def round_text(parsed, spec):
    """一個測試輪次檔的文字（2-3）。spec：{"round", "seq": [起, 訖], "stages"（可無）, "parts"、"rest_minutes"（可無）}。
    檔頭的鍵依序 round、seq_from、seq_to、count、stages、parts、rest_minutes、words；詞條照抄樣本檔的那一行。
    不出現做法代號。"""
    lo, hi = spec["seq"]
    if not (1 <= lo <= hi <= len(parsed["lines"])):
        raise Fatal(f"seq 超出樣本範圍：{spec['seq']!r}")
    head = {"round": spec["round"], "seq_from": lo, "seq_to": hi, "count": hi - lo + 1}
    if spec.get("stages"):
        head["stages"] = spec["stages"]
    if spec.get("parts"):
        head["parts"], head["rest_minutes"] = list(spec["parts"]), spec["rest_minutes"]
    first = json.dumps(head, ensure_ascii=False, separators=(",", ":"))[:-1] + ',"words":['
    body = parsed["lines"][lo - 1:hi]
    lines = [first] + [ln + ("," if i < len(body) - 1 else "") for i, ln in enumerate(body)] + ["]}"]
    return "\n".join(lines) + "\n"


def variant_map(plan):
    return {v["id"]: v for v in plan["variants"]}


def active_variants(plan):
    """沒標跳過的做法，照計畫檔的順序。"""
    return [v["id"] for v in plan["variants"] if v.get("skip") is not True]


def variant_words(variant):
    """這個做法涵蓋的字數（各輪字數加總）。"""
    return sum(r["seq"][1] - r["seq"][0] + 1 for r in variant["rounds"])


def round_label(no):
    return f"T{no:04d}"


def pass_order(ids, n):
    """第 n 遍（從 1 起）的做法順序：單數遍照原順序，雙數遍倒過來（2-4）。"""
    return list(ids) if n % 2 == 1 else list(reversed(ids))


def make_batches(plan, step, ids, first_round_no, first_batch_no, passes=None, rerun_of=None, pass_no=None):
    """排批與輪次（2-4）。ids：這一步要跑的做法（第一步＝沒跳過的全部，第二步＝名單，照名次）。
    一般：每一遍排一次，單數遍照 ids 的順序、雙數遍倒過來；補跑：passes 與 rerun_of、pass_no 另給（一批）。
    回傳 (批的清單, 輪次 spec 的清單)。批：{"id","step","pass","variant","rounds","rerun_of",…進度欄位的初始值}。
    第一步的輪次檔有 stages；第二步沒有。"""
    vm = variant_map(plan)
    batches, specs = [], []
    no_round, no_batch = first_round_no, first_batch_no
    plan_passes = passes if passes is not None else (plan["step1"] if step == 1 else plan["step2"])["passes"]
    for n in range(1, plan_passes + 1):
        for vid in pass_order(ids, n):
            rounds = []
            for r in vm[vid]["rounds"]:
                spec = {"round": round_label(no_round), "seq": list(r["seq"])}
                if step == 1:
                    spec["stages"] = "A"
                if "parts" in r:
                    spec["parts"], spec["rest_minutes"] = list(r["parts"]), r["rest_minutes"]
                specs.append(spec)
                rounds.append(spec["round"])
                no_round += 1
            batches.append({"id": f"b{no_batch:02d}", "step": step, "pass": pass_no if pass_no is not None else n,
                            "variant": vid, "rounds": rounds, "rerun_of": rerun_of, "status": "pending",
                            "collected": False, "commit": None, "stop": None, "snapshot": None})
            no_batch += 1
    return batches, specs


def write_round_files(repo, specs, parsed):
    """把輪次檔寫進 word/<輪次>.json。已經有同名的檔：內容相同就算了，不同就拒絕（不蓋掉）。"""
    for spec in specs:
        p = os.path.join(repo, "word", f"{spec['round']}.json")
        text = round_text(parsed, spec)
        if os.path.lexists(p):
            with open(p, encoding="utf-8") as f:
                if f.read() != text:
                    raise Fatal(f"輪次檔已經存在而且內容不同，不覆寫：word/{spec['round']}.json")
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


# ---------- 命令列 ----------

def _main(argv):
    ap = argparse.ArgumentParser(description="B1 測試的計畫檔檢查")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("plan")
    c.add_argument("--sample")
    c.add_argument("--answers")
    a = ap.parse_args(argv)
    plan = load_plan(a.plan)
    errs = check_plan(plan)
    if not errs:
        errs = check_files(plan, a.sample, a.answers)
    for e in errs:
        print(f"[de_b1_plan] {e}")
    if errs:
        print(f"計畫檔有 {len(errs)} 個問題")
        return 1
    print("計畫檔合格")
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        return _main(argv)
    except SystemExit as e:
        return 2 if e.code not in (0, None) else 0
    except Fatal as e:
        print(f"[de_b1_plan] {e}", file=sys.stderr)
        return 2
    except Exception as e:                                           # noqa: BLE001
        print(f"[de_b1_plan] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{str(e)[:200]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
