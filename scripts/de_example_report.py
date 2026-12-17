#!/usr/bin/env python3
"""de_example_report.py — 例句管線（輪次前綴 E）的回報檔檢查。總管在 A、B、C 的交付時呼叫（例句管線第 3 步）。

用法：
  python3 -I de_example_report.py report <回報檔> <輪次檔> --stage A|B|C --attempt N --batch <批次>
          [--identity-only] [--json 結果.json] [--out 報告.md]

回報檔的格式（和單字管線同一個檔頭寫法，見 de_validate.parse_report）：檔頭到第一條 --- 為止，每行 KEY: 值。
  必有：AGENT（A、C 是 claude，B 是 codex；去掉頭尾空白後完整相同，模型寫在 MODEL）、ROUND、STAGE、ATTEMPT、
        BATCH（這一批的 batch_id）、GATE-<階段>（PASS 或 FAIL）、OUTPUT（word/<輪次><階段>.json；GATE 是 FAIL 時可以不寫）、
        檔頭之後一行 ---（分隔線，必有；D0218 S08）。
  建議：MODEL、REPORTED_AT（缺了只 WARN）。
  分隔線之後是給人看的文字，可以空白、不檢查（例句管線沒有單字管線 A 的結構化區塊：疑義、待補、hints 都不適用）。
身分（D0208 R01：晚到的交付依批次與派工身分判定）：身分欄位（AGENT、ROUND、STAGE、ATTEMPT、BATCH）有重複，或 AGENT 不對
  → noncompliant；ROUND、STAGE、ATTEMPT、BATCH 任一個和派工不同 → stale。結果的 fields 一律帶回讀到的檔頭（總管用 BATCH
  認出已知的舊批，D0218 S07）。
  --identity-only：身分相符就回報通過，不看內容（總管在 A 檢查之前先擋掉晚到的舊交付）。
內容：檔頭的 KEY 重複、GATE 不是 PASS／FAIL、AI 自報 FAIL、OUTPUT 不對 → content。
結束碼：0＝通過；1＝失敗（fail_class 是 noncompliant、stale 或 content）；2＝用法或環境錯誤（讀不到檔、輪次檔格式不對）。
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_example as E   # noqa: E402
import de_check_word as W      # noqa: E402
import de_example_src as S     # noqa: E402
from de_validate import parse_report   # noqa: E402  單字管線的檔頭解析（同一套寫法）

AGENTS = {"A": "claude", "B": "codex", "C": "claude"}
IDENTITY = ("AGENT", "ROUND", "STAGE", "ATTEMPT", "BATCH")
Fatal = W.Fatal


def has_separator(text):
    """檔頭有沒有用一行 --- 結束（parse_report 讀到第一條 --- 為止；沒有就整份都當檔頭）。"""
    return any(re.match(r"^\s*---+\s*$", ln) for ln in text.splitlines())


def _e(lst, rule, msg):
    lst.append({"rule": rule, "word": "(整體)", "path": "", "msg": W.safe(msg)})


def validate(text, stage, round_id, batch_id, attempt, identity_only=False):
    """回傳結果 dict（格式和 de_validate report 相同的欄位：ok、fail_class、errors、warns、fields、signature）。"""
    errors, warns = [], []
    res = {"tool": "de_example_report", "cmd": "report", "stage": stage, "round": round_id, "batch": batch_id,
           "attempt": attempt, "ok": False, "fail_class": None, "self_fail": False, "errors": errors, "warns": warns,
           "fields": {}, "skipped": []}
    if W._unencodable(text):
        _e(errors, "S12a", "回報檔含無法編碼的字元")
        res["fail_class"] = "content"
        res["signature"] = W.signature(errors)
        return res
    fields, dups, _tail = parse_report(text)
    res["fields"] = {k: W.safe(v) for k, v in fields.items()}
    res["identity_dups"] = sorted({k for k in dups if k in IDENTITY})
    if res["identity_dups"]:                                    # 身分欄位寫了兩次：不猜哪一個算數（D0218 S07）
        _e(errors, "R1", f"檔頭的身分欄位重複：{'、'.join(res['identity_dups'])}")
        res["fail_class"] = "noncompliant"
        res["signature"] = W.signature(errors)
        return res
    if fields.get("AGENT", "").strip() != AGENTS[stage]:        # 完整比對（D0218 S08）；模型寫在 MODEL
        _e(errors, "R1", f"AGENT 應為 {AGENTS[stage]}，收到 {fields.get('AGENT') or '（缺）'}")
        res["fail_class"] = "noncompliant"
        res["signature"] = W.signature(errors)
        return res
    if fields.get("ROUND", "").strip().upper() != round_id.upper():
        _e(errors, "R2", f"ROUND 應為 {round_id}，收到 {fields.get('ROUND') or '（缺）'}")
    if fields.get("STAGE", "").strip().upper() != stage:
        _e(errors, "R2", f"STAGE 應為 {stage}，收到 {fields.get('STAGE') or '（缺）'}")
    at = fields.get("ATTEMPT", "").strip()
    if not re.fullmatch(r"[0-9]{1,6}", at) or int(at) != attempt:
        _e(errors, "R2", f"ATTEMPT 應為 {attempt}，收到 {at or '（缺）'}")
    if fields.get("BATCH", "").strip() != batch_id:
        _e(errors, "R2", f"BATCH 應為 {batch_id}，收到 {fields.get('BATCH') or '（缺）'}")
    if errors:
        res["fail_class"] = "stale"
        res["signature"] = W.signature(errors)
        return res
    if identity_only:
        res["ok"] = res["identity_only"] = True
        res["signature"] = W.signature(errors)
        return res
    for k in dups:
        _e(errors, "S12a", f"檔頭的 {k} 重複")
    if not has_separator(text):
        _e(errors, "S12a", "檔頭之後要有一行 ---（分隔線）；分隔線之後是給人看的文字，可以空白")
    gate = fields.get(f"GATE-{stage}")
    if gate is None:
        _e(errors, "S12a", f"缺 GATE-{stage}")
    elif gate.strip() not in ("PASS", "FAIL"):
        _e(errors, "S12a", f"GATE-{stage} 要完整等於 PASS 或 FAIL：{gate[:40]}")
    elif gate.strip() == "FAIL":
        res["self_fail"] = True
        _e(errors, "S12f", f"AI 自報 GATE-{stage}: FAIL")
    if not res["self_fail"] and fields.get("OUTPUT", "").strip() != f"word/{round_id}{stage}.json":
        _e(errors, "S12a", f"OUTPUT 應為 word/{round_id}{stage}.json，收到 {fields.get('OUTPUT') or '（缺）'}")
    for k in ("MODEL", "REPORTED_AT"):
        if not fields.get(k):
            _e(warns, "RW1", f"缺 {k}")
    if errors:
        res["fail_class"] = "content"
    else:
        res["ok"] = True
    res["signature"] = W.signature(errors)
    return res


def render(res):
    out = [f"# 回報檔檢查（例句）：{res['round']} {res['stage']}（attempt {res['attempt']}，批次 {res['batch']}）", "",
           f"- 結果：{'通過' if res['ok'] else res['fail_class']}"]
    for lv, lst in (("ERROR", res["errors"]), ("WARN", res["warns"])):
        out += [f"- {lv} {x['rule']}：{x['msg']}" for x in lst]
    return "\n".join(out) + "\n"


def read_round_id(path):
    """輪次檔的 round 與 batch_id（格式照 de_check_example.validate_round 驗；不合是 Fatal）。"""
    try:
        with open(path, "rb") as f:
            raw = f.read()
        data = W.loads(raw.decode("utf-8"))
    except OSError as ex:
        raise Fatal(f"輪次檔讀不到：{path}（{ex.strerror}）")
    except (ValueError, UnicodeDecodeError) as ex:
        raise Fatal(f"輪次檔不是合法的 JSON：{path}（{W.safe(str(ex))[:80]}）")
    rnd = E.validate_round(data)
    return rnd["round"], rnd["batch_id"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="例句管線的回報檔檢查")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("report")
    p.add_argument("report")
    p.add_argument("round")
    p.add_argument("--stage", required=True, choices=("A", "B", "C"))
    p.add_argument("--attempt", required=True, type=int)
    p.add_argument("--batch", required=True)
    p.add_argument("--identity-only", action="store_true")
    p.add_argument("--json", dest="jsonout")
    p.add_argument("--out")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        for k, flag in (("jsonout", "--json"), ("out", "--out"), ("batch", "--batch")):
            if getattr(args, k) == "":
                raise Fatal(f"{flag} 是空字串")
        if args.attempt < 1:
            raise Fatal("--attempt 要是正整數")
        if not S.BATCH_ID.fullmatch(args.batch):
            raise Fatal(f"--batch 格式不對：{args.batch!r}")
        rid, batch = read_round_id(args.round)
        if batch != args.batch:
            raise Fatal(f"輪次檔的 batch_id 是 {batch}，--batch 給的是 {args.batch}（總管的批次紀錄和輪次檔不一致）")
        try:
            with open(args.report, "rb") as f:
                raw = f.read()
        except OSError as ex:
            raise Fatal(f"回報檔讀不到：{args.report}（{ex.strerror}）")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            res = {"tool": "de_example_report", "cmd": "report", "stage": args.stage, "round": rid, "batch": batch,
                   "attempt": args.attempt, "ok": False, "fail_class": "content", "self_fail": False,
                   "errors": [{"rule": "S12a", "word": "(整體)", "path": "", "msg": "回報檔不是 UTF-8"}],
                   "warns": [], "fields": {}, "skipped": []}
            res["signature"] = W.signature(res["errors"])
        else:
            res = validate(text, args.stage, rid, batch, args.attempt, args.identity_only)
        if args.jsonout is not None:
            W._write(args.jsonout, W.dump_report(res))
        text_out = render(res)
        if args.out is not None:
            W._write(args.out, text_out)
    except Fatal as ex:
        print(f"[de_example_report] {ex}", file=sys.stderr)
        return 2
    except OSError as ex:
        print(f"[de_example_report] 讀寫檔案失敗：{ex.strerror or ex}（{getattr(ex, 'filename', '')}）", file=sys.stderr)
        return 2
    print(text_out)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
