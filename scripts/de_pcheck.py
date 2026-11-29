#!/usr/bin/env python3
"""de_pcheck.py — 產生 W####P_check（A4 第 ② 段）。規格：D0028 第 5 點與「D0029 的處理」R08、R12、R13。

用法：
  python3 -I de_pcheck.py <正規化 A> <B 檔> <A 回報檔> <輪次檔> --a-attempt N --p <P> <資料檔>
          --json W0001P_check.json --out W0001P_check.md

- P 由 A＋B 決定：這裡重新產生一次，和 --p 逐位元比對，不同就拒絕（結束碼 1）。
- 同一份 P 跑兩次檢查：P 階段的結果發 w###（WARN）與 d###（疑義）；F 階段的 ERROR 發 e###（F 會擋的，含 F1、F2）。
- 第一行印 P_CHECK_ID（R08）：C 照抄到決定檔的 p_check_id；de_validate c 會用實際的輸入重算比對。
結束碼：0＝產生；1＝P 與 A＋B 不符；2＝用法或環境錯誤（含 B 檔或 A 回報檔沒通過）。
"""
import argparse
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_word as D      # noqa: E402
import de_issue as I           # noqa: E402
import de_validate as V        # noqa: E402


def _key(env, f):
    return (env.seq.get(f["word"]) or 0, f["path"], f["rule"], f["msg"])


def build(env, a_entries, a_bytes, b, b_bytes, report_text, report_bytes, a_attempt):
    """回傳 (P entries, B 的分類結果, P_check dict)。"""
    p, pres = I.build_p(env, a_entries, b)
    if p is None:
        e = pres["file_errors"][0]
        raise I.Reject(e["rule"], f"B 檔沒有通過檔案層級檢查，不能產生 P_check：{e['msg']}", word=e["word"], path=e["path"])
    ra = V.validate_report(report_text, "A", env, a_attempt, a_entries)
    if not ra["ok"]:
        e = ra["errors"][0]
        raise I.Reject(e["rule"], f"A 的回報檔沒有通過（{ra['fail_class']}），不能產生 P_check：{e['msg']}")
    res_p, res_f = env.check(p, "P"), env.check(p, "F")
    p_report = copy.deepcopy(res_p)                                   # 原樣保留（下面發編號會改到 res_p 裡的物件）
    f_keys = {(e["rule"], e["word"], e["path"]) for e in res_f["errors"]}
    errors = sorted(res_f["errors"], key=lambda f: _key(env, f))
    warns = sorted([w for w in res_p["warns"] if (w["rule"], w["word"], w["path"]) not in f_keys],
                   key=lambda f: _key(env, f))
    for i, e in enumerate(errors, 1):
        e["id"] = f"e{i:03d}"
    for i, w in enumerate(warns, 1):
        w["id"] = f"w{i:03d}"
        w["respond"] = bool(w.get("respond"))
    # 疑義：A 的 doubts、B 的 given_doubt（只收單筆有效的）、D 從鎖定值降級的；同一字同一欄位合併
    merged = {}

    def put(word, path, item):
        d = merged.get((word, path))
        if d is None:
            d = merged[(word, path)] = {"word": word, "seq": env.seq.get(word), "path": path,
                                        "given": _given_value(env, word, path), "from": []}
        d["from"].append(item)

    for x in ra["doubts"]:
        put(x["word"], x["path"], {"by": "A", "reason": x["reason"], "suggest": x["suggest"]})
    for r in pres["rows"]:
        if r["status"] == "given":
            row = b["issues"][r["n"]]
            item = {"by": "B", "reason": D.safe(str(row.get("reason") or row.get("detail") or "")), "suggest": row["fix"]}
            if row["fix"] is None:
                item["suggest_given"] = True
            put(r["word"], r["path"], item)
    for x in res_p["doubts"]:
        for fr in x["from"]:
            put(x["word"], x["path"], {"by": "D", "reason": fr["reason"]})
    order = {"A": 0, "B": 1, "D": 2}
    doubts = sorted(merged.values(), key=lambda d: (d["seq"] or 0, d["path"]))
    for i, d in enumerate(doubts, 1):
        d["from"].sort(key=lambda f: order[f["by"]])
        d["id"] = f"d{i:03d}"
        d["suggest"] = next((f.get("suggest") for f in d["from"] if f.get("suggest") is not None), None)
        d["respond"] = any(f["by"] in ("A", "B") for f in d["from"])
    pid = I.p_check_id(env, a_bytes, b_bytes, report_bytes)
    pc = {"tool": "de_pcheck", "ok": True, "p_check_id": pid, "round": env.round_id,
          "errors": errors, "warns": warns, "doubts": [_pub_doubt(d) for d in doubts],
          "issues": {"counts": I.counts(pres["rows"]),
                     "attention": [I.row_public(r) for r in pres["rows"]
                                   if r["status"] in ("invalid", "conflict") or r.get("breaks_lock")]},
          "unsure": ra["unsure"], "hints_dropped": ra["hints_dropped"],
          "p_report": p_report,                                          # R13：P 階段那一次的結果原樣附上
          "signature": res_f["signature"],                             # F 會擋的（e###）的簽章
          "f_preview": {"counts": res_f["counts"], "signature": res_f["signature"]}}
    return p, pres, pc


def _given_value(env, word, path):
    given = env.rec[word].get("given") or {}
    if path.startswith("given.forms."):
        return (given.get("forms") or {}).get(path[len("given.forms."):])
    return given.get(path[len("given."):])


def _pub_doubt(d):
    return {k: d[k] for k in ("id", "word", "seq", "path", "given", "suggest", "respond", "from")}


def render(pc):
    L = [f"P_CHECK_ID: {pc['p_check_id']}", "", f"# P 檢查：{pc['round']}", "",
         "決定檔頂層的 p_check_id 要照抄上面那一行的值。", "",
         f"## F 會擋的（e###，{len(pc['errors'])} 筆；不處理 F 就會失敗）"]
    L += [f"- {e['id']} {e['rule']} {e['word']} {e['path']}：{e['msg']}" for e in pc["errors"]] or ["- 無"]
    L += ["", f"## WARN（w###，{len(pc['warns'])} 筆；標「要回應」的要在 warn_views 逐筆回應）"]
    L += [f"- {w['id']} {w['rule']}{'（要回應）' if w['respond'] else ''} {w['word']} {w['path']}：{w['msg']}"
          for w in pc["warns"]] or ["- 無"]
    L += ["", f"## 疑義（d###，{len(pc['doubts'])} 筆；標「要回應」的要在 doubt_views 逐筆回應）"]
    for d in pc["doubts"]:
        src = "、".join(f"{f['by']}：{f['reason']}" for f in d["from"])
        L.append(f"- {d['id']}{'（要回應）' if d['respond'] else ''} {d['word']} {d['path']}＝{D.safe(repr(d['given']))}"
                 f"，建議 {D.safe(repr(d['suggest']))}（{src}）")
    if not pc["doubts"]:
        L.append("- 無")
    L += ["", f"## B 的 issue（{pc['issues']['counts']}）；要注意的："]
    L += [f"- #{r['n']} {r['status']}{'、會破壞鎖定' if r.get('breaks_lock') else ''} {r['word']} {r['path']}（{r['type']}）{r['reason']}"
          for r in pc["issues"]["attention"]] or ["- 無"]
    if pc["unsure"]:
        L += ["", "## A 沒把握的值（I3）"] + [f"- {u['word']} {u['path']}：{u['reason']}" for u in pc["unsure"]]
    return "\n".join(L) + "\n"


def _main(argv):
    ap = argparse.ArgumentParser(description="產生 P_check")
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("report")
    ap.add_argument("round")
    ap.add_argument("--a-attempt", type=D._positive, required=True)
    ap.add_argument("--p", required=True)
    I.add_env_args(ap)
    args = ap.parse_args(argv)
    env = I.env_from(args)

    def go():
        a = I.load_norm_a(args.a, env)
        b, err = I.load_json_file(args.b, "B 檔")
        if err:
            raise I.Reject("B1", err)
        try:
            report_text = I.read_text(args.report, "A 回報檔")
        except ValueError as e:
            raise I.Reject("S12a", str(e))
        p, _, pc = build(env, a, I.read_bytes(args.a, "正規化 A"), b, I.read_bytes(args.b, "B 檔"),
                         report_text, I.read_bytes(args.report, "A 回報檔"), args.a_attempt)
        if I.render_entries(p).encode("utf-8") != I.read_bytes(args.p, "P"):
            raise I.Reject("U2", "--p 和 A＋B 重新產生的 P 不同", fail_class="p_mismatch")
        return I.finish(pc, args, render(pc), 0, "de_pcheck")
    return I.guard(args, env, "de_pcheck", "pcheck", go)


def main(argv=None):
    return I.run_main(_main, argv, "de_pcheck")


if __name__ == "__main__":
    sys.exit(main())
