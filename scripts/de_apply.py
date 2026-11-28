#!/usr/bin/env python3
"""de_apply.py — 正規化 A、產生 P（A4 第 ② 段）。規格：D0028 第 3 點與「D0029 的處理」R01、R02、R07。

用法：
  python3 -I de_apply.py norm <A 原檔> <輪次檔> --attempt N [--placeholder 字 …] <資料檔> --out-a <正規化 A> [--json 報告]
  python3 -I de_apply.py p    <正規化 A> <B 檔> <輪次檔> <資料檔> --out-p <P> [--json 報告] [--out 報告.md]
  資料檔：--paradigm、--index、--rounds-dir、--used-emoji（都要給，R02）；--rules 可省略。

norm：自己重跑一次 A 的檢查（同樣的 --attempt 與資料檔，R01）。通過才寫；截斷缺的字依 pending 補佔位；
      --placeholder 只能換「有具名內容錯誤的字」，檔案層級的錯（S1a～S1f、X0）一律拒絕；換完再檢查一次。
      收不收截斷（missing_ratio）由總管決定，這裡只照抄到報告。
p   ：B 檔通過檔案層級檢查才產生 P（套用全部有效、非 uncertain 的 issue；衝突取嚴重度高、同級取先出現）。
F 不在這裡產生：只有 de_validate c 驗過決定檔之後才寫出 F（R07）。
結束碼：0＝通過；1＝拒絕或 B 檔失敗；2＝用法或環境錯誤。
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_word as D      # noqa: E402
import de_issue as I           # noqa: E402

FILE_RULES = ("S1a", "S1b", "S1c", "S1d", "S1e", "S1f", "X0")


def norm(env, a_path, attempt, placeholders):
    """回傳 (正規化的詞條或 None, 報告)。"""
    unknown = sorted(set(placeholders) - set(env.words))
    if unknown:
        raise I.Fatal(f"--placeholder 的字不在輪次檔：{unknown}")
    entries, bad, meta = D.load_output(a_path)
    res = D.check_file(entries, bad, env.rnd, env.ctx("A", attempt), meta)
    rep = {"tool": "de_apply", "cmd": "norm", "round": env.round_id, "attempt": attempt, "ok": False,
           "fail_class": None, "reasons": [],
           "a_check": {k: res[k] for k in ("gate", "signature", "truncated", "missing_ratio", "counts")},
           "pending": [p["word"] for p in res["pending"]], "placeholders": sorted(placeholders, key=env.words.index)}
    reasons = rep["reasons"]
    err_words = set()
    for e in res["errors"]:
        if e["rule"] in FILE_RULES or e["word"] == "(整體)" or e["word"] not in env.rec:
            reasons.append(f"檔案層級的錯，不能用佔位處理：{e['rule']} {e['word']} {e['path']}")
        else:
            err_words.add(e["word"])
    left = sorted(err_words - set(placeholders), key=env.words.index)
    if left:
        reasons.append(f"這些字有 ERROR 但沒有列在 --placeholder：{left}")
    healthy = sorted(set(placeholders) - err_words, key=env.words.index)
    if healthy:
        reasons.append(f"這些字沒有具名的內容 ERROR，不能換成佔位：{healthy}")         # D0032 B01
    limit = env.rules.param("truncate_accept_attempt", 3)
    if placeholders and attempt < limit:
        reasons.append(f"--placeholder 只能在第 {limit} 次以上的嘗試使用（這次是第 {attempt} 次）")
    if reasons:
        rep["fail_class"] = "refused"
        return None, rep
    got = {}
    for e in entries:
        if isinstance(e, dict) and isinstance(e.get("word"), str) and e["word"] not in got:
            got[e["word"]] = e
    pend = set(rep["pending"])
    out = []
    for w in env.words:
        if w in placeholders:
            out.append(I.placeholder(w, I.PLACEHOLDER_A))
        elif w in got:
            out.append(got[w])
        elif w in pend:
            out.append(I.placeholder(w, I.PLACEHOLDER_CUT))
        else:
            reasons.append(f"{w} 沒有輸出，也不在 pending")
    if not reasons:
        again = env.check(out, "A", attempt)
        rep["recheck"] = {"gate": again["gate"], "signature": again["signature"]}
        if again["gate"] != "PASS":
            reasons.append(f"換完佔位後檢查仍不通過：{[(e['rule'], e['word']) for e in again['errors'][:5]]}")
    if reasons:
        rep["fail_class"] = "refused"
        return None, rep
    rep["ok"] = True
    return out, rep


def render_norm(rep):
    lines = [f"# de_apply norm：{rep['round']}（attempt {rep['attempt']}）", "",
             f"- 結果：{'通過' if rep['ok'] else '拒絕'}；A 檢查 {rep['a_check']['gate']}；missing_ratio {rep['a_check']['missing_ratio']}",
             f"- 截斷補佔位：{rep['pending'] or '無'}；--placeholder：{rep['placeholders'] or '無'}"]
    lines += [f"- 拒絕原因：{D.safe(r)}" for r in rep["reasons"]]
    return "\n".join(lines) + "\n"


def p_stage(env, a_path, b_path):
    a = I.load_norm_a(a_path, env)
    b, err = I.load_json_file(b_path, "B 檔")
    rep = {"tool": "de_apply", "cmd": "p", "round": env.round_id, "ok": False, "fail_class": None}
    if err:
        res = {"file_errors": [{"rule": "B1", "word": "(整體)", "path": "", "msg": err}], "rows": [], "warns": []}
        p = None
    else:
        p, res = I.build_p(env, a, b)
    rep["file_errors"] = res["file_errors"]
    rep["signature"] = D.signature(res["file_errors"])
    rep["warns"] = res["warns"]
    rep["rows"] = [I.row_public(r) for r in res["rows"]]
    rep["counts"] = I.counts(res["rows"])
    rep["senses_replaced"] = sum(1 for r in res["rows"] if r["status"] == "applied" and r["path"] == "senses")
    if p is None:
        rep["fail_class"] = "file"
    else:
        rep["ok"] = True
    return p, rep


def render_p(rep):
    lines = [f"# de_apply p：{rep['round']}", "",
             f"- 結果：{'通過' if rep['ok'] else 'B 檔失敗'}；各狀態：{rep['counts']}；整個 senses 被取代 {rep['senses_replaced']} 次"]
    for e in rep["file_errors"]:
        lines.append(f"- ERROR {e['rule']} {D.safe(e['word'])} {D.safe(e['path'])}：{D.safe(e['msg'])}")
    for w in rep["warns"]:
        lines.append(f"- WARN {w['rule']} {D.safe(w['word'])} {D.safe(w['path'])}：{D.safe(w['msg'])}")
    for r in rep["rows"]:
        if r["status"] not in ("applied",):
            lines.append(f"- {r['status']} #{r['n']} {r['word']} {r['path']}（{r['type']}）{r['reason']}")
    return "\n".join(lines) + "\n"


def _main(argv):
    ap = argparse.ArgumentParser(description="正規化 A、產生 P")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("norm")
    n.add_argument("a")
    n.add_argument("round")
    n.add_argument("--attempt", type=D._positive, required=True)
    n.add_argument("--placeholder", nargs="*", action="extend", default=[])   # 可重複給；開頭是 - 的字寫成 --旗標=字（D0045）
    n.add_argument("--out-a", required=True)
    I.add_env_args(n)
    p = sub.add_parser("p")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("round")
    p.add_argument("--out-p", required=True)
    I.add_env_args(p)
    args = ap.parse_args(argv)
    env = I.env_from(args)

    def go():
        if args.cmd == "norm":
            out, rep = norm(env, args.a, args.attempt, args.placeholder)
            if out is not None:
                I.write_text(args.out_a, I.render_entries(out))
            return I.finish(rep, args, render_norm(rep), 0 if rep["ok"] else 1, "de_apply")
        out, rep = p_stage(env, args.a, args.b)
        if out is not None:
            I.write_text(args.out_p, I.render_entries(out))
        return I.finish(rep, args, render_p(rep), 0 if rep["ok"] else 1, "de_apply")
    return I.guard(args, env, "de_apply", args.cmd, go)


def main(argv=None):
    return I.run_main(_main, argv, "de_apply")


if __name__ == "__main__":
    sys.exit(main())
