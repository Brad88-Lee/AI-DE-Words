#!/usr/bin/env python3
"""de_calibrate_given.py — 用輪次檔的鎖定值（given）校準 D 的形態規則：在標準答案上誤判幾筆。

用法：python3 -I de_calibrate_given.py <輪次檔資料夾> [--paradigm de_paradigm.json] [--rules de_check_rules.json] [--out 報告.md]

做法：把每個詞條的 given 與 hints.pos 直接組成義項（沒有的欄位不補），只開形態規則去檢查。
given 是字表的標準答案，所以這裡每一筆命中都是「規則誤判」或「字表本身有問題」，兩種都要看。
升 ERROR 的條件（架構討論 5-5 第 5 點）：誤判 0 筆。規則等級改在 de_check_rules.json。
"""
import argparse
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_word as D   # noqa: E402

# 只看值就能判斷的規則
CAL = ("S7", "S8a", "S8b", "S9b", "S9c", "S13a", "S13b", "S14a", "S14b", "S14c", "S15", "W2a", "W2b", "W4a", "W4b", "W6c")
NOUN = ("gender", "plural", "plural_only", "fem", "fem_plural")
VERB = ("sep", "forms")
ADJ = ("comp", "sup")


def build(rec):
    """given ＋ hints.pos → 義項（只放 given 有的值）。"""
    g, senses = rec["given"], []
    for pos in rec["hints"]["pos"]:
        s = {"pos": pos, "zh": ["校準"]}
        keys = NOUN if pos == "n." else VERB if pos == "v." else ADJ if pos in ("adj.", "adv.") else ()
        for k in keys:
            if k in g:
                s[k] = dict(g[k]) if isinstance(g[k], dict) else g[k]
        senses.append(s)
    return {"word": rec["word"], "senses": senses, "topics": ["抽象概念與其他"], "emoji": None, "image_query": None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rounds_dir")
    ap.add_argument("--paradigm")
    ap.add_argument("--rules", default=os.path.join(D.HERE, "de_check_rules.json"))
    ap.add_argument("--out")
    a = ap.parse_args()
    try:
        rules = D.Rules(a.rules)
        for rid, r in rules.rules.items():
            rules.rules[rid] = dict(r, level="WARN" if rid in CAL else "OFF", respond=False)
        ctx = D.Ctx(rules, "F", 1, paradigm=D.load_paradigm(a.paradigm) if a.paradigm else None)
        files = sorted(f for f in glob.glob(os.path.join(a.rounds_dir, "*.json")) if D.ROUND_FILE.match(os.path.basename(f)))
        if not files:
            raise D.Fatal(f"資料夾裡沒有輪次檔：{a.rounds_dir}")
        hits, n = [], {"詞條": 0, "單字詞條": 0, "有複數的名詞": 0, "可分動詞（有 sep 與至少一格 forms）": 0,
                       "有分詞的可分動詞": 0, "有 perf 的動詞": 0, "有 comp／sup": 0, "頭尾連字號": 0}
        for f in files:
            rnd = D.read_json(f, "輪次檔")
            for r in rnd["words"]:
                g, multi = r["given"], D.is_multi(r["word"])
                n["詞條"] += 1
                n["單字詞條"] += not multi
                n["有複數的名詞"] += "plural" in g and not multi
                n["可分動詞（有 sep 與至少一格 forms）"] += "sep" in g and "forms" in g and not multi
                n["有分詞的可分動詞"] += "sep" in g and "perf" in g.get("forms", {}) and not multi
                n["有 perf 的動詞"] += "perf" in g.get("forms", {})
                n["有 comp／sup"] += "comp" in g or "sup" in g
                n["頭尾連字號"] += r["word"].startswith("-") or r["word"].endswith("-")
            res = D.check_file([build(r) for r in rnd["words"]], [], rnd, ctx)
            hits += [(rnd["round"], x) for x in res["warns"]]
    except D.Fatal as e:
        print(f"[de_calibrate_given] {e}", file=sys.stderr)
        return 2
    by = {rid: [h for h in hits if h[1]["rule"] == rid] for rid in CAL}
    out = ["# D 形態規則校準（對輪次檔的鎖定值）", "", f"輪次檔 {len(files)} 個。", "", "| 母數 | 筆數 |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in n.items()]
    out += ["", "| 規則 | 目前等級 | 命中（誤判或字表有問題） | 說明 |", "|---|---|---|---|"]
    orig = D.Rules(a.rules)
    for rid in CAL:
        if rid == "S15" and not a.paradigm:
            out.append(f"| {rid} | {orig.level(rid, 'F')} | 略過（沒有 --paradigm） | {orig.rules[rid]['desc']} |")
        else:
            out.append(f"| {rid} | {orig.level(rid, 'F')} | {len(by[rid])} | {orig.rules[rid]['desc']} |")
    out += ["", "## 命中明細", ""]
    out += [f"- {rnd} #{x['seq']} {x['word']}｜{x['rule']}｜{x['path']}｜{x['msg']}" for rnd, x in hits] or ["- 無"]
    text = "\n".join(out) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
