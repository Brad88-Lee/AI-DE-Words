#!/usr/bin/env python3
"""de_validate.py — B 檔、決定檔、回報檔的檢查（A4 第 ② 段）。規格：D0028 第 4、5 點與「D0029 的處理」。

用法：
  python3 -I de_validate.py b      <正規化 A> <B 檔> <輪次檔> <資料檔> [--json] [--out]
  python3 -I de_validate.py c      <正規化 A> <B 檔> <決定檔> <輪次檔> --report-a <A 回報檔> --a-attempt N
                                   --p-check <W####P_check.json> --out-f <F> [--keep-a 字…] [--placeholder-f 字…] <資料檔>
  python3 -I de_validate.py report <回報檔> <輪次檔> --stage A|B|C --attempt N [--a <正規化 A>] [--identity-only] <資料檔>
  資料檔：--paradigm、--index、--rounds-dir、--used-emoji（都要給，R02）；--rules 可省略。

c 一次做完：驗 p_check_id（R08）→ 驗決定檔 → 套用 → 檢查 F；全部通過才寫出 F（R07）。
  fail_class：stale（p_check_id 不符，不計 attempt）／structure（決定檔本身錯）／f_only（只因 F 的 ERROR）。
  --keep-a、--placeholder-f（R10）只在 f_only 的救援用：指定的字退回 A 版或換成佔位，其決定與 extra 照樣驗、不套用。
report：先驗身分（AGENT→noncompliant；ROUND、STAGE、ATTEMPT→stale），相符才驗內容（content）。
  --identity-only（D0041 3-1）：只做到身分那一段就回報，不需要 --a。總管用它在 A 檢查之前先擋掉晚到的舊交付。
結束碼：0＝通過；1＝內容失敗；2＝用法或環境錯誤。
"""
import argparse
import copy
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_word as D      # noqa: E402
import de_issue as I           # noqa: E402
import de_schema as S          # noqa: E402

AGENTS = {"A": "claude", "B": "codex", "C": "claude"}
KV = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_-]*)\s*[:：]\s*(.*?)\s*$")
HINT = re.compile(r"zh_hints:(0|[1-9][0-9]{0,4})")


def _e(lst, rule, msg, word="(整體)", path=""):
    lst.append({"rule": rule, "word": D.safe(word) if isinstance(word, str) else "(整體)",
                "path": D.safe(path) if isinstance(path, str) else "", "msg": D.safe(msg)})


def _nonempty(v):
    return isinstance(v, str) and v.strip() != "" and I.ok_text(v)


# ---------- 回報檔 ----------

def parse_report(text):
    """回傳 (fields, 重複的 KEY, 分隔線之後的文字)。檔頭到第一條 --- 為止；KEY 不分大小寫、全形冒號視同半形。"""
    lines = text.splitlines()
    fields, dups, tail = {}, [], ""
    for i, ln in enumerate(lines):
        if re.match(r"^\s*---+\s*$", ln):
            tail = "\n".join(lines[i + 1:])
            break
        m = KV.match(ln)
        if m:
            k = m.group(1).upper()
            if k in fields:
                dups.append(k)
            else:
                fields[k] = m.group(2)
    return fields, dups, tail


FENCE_LAST = re.compile(r"(?s)(?:.*\n)?[ \t]*```[ \t]*json[ \t]*\r?\n(.*?)\r?\n[ \t]*```[ \t]*\s*")


def _block(tail):
    """A 的結構化區塊（R11 收緊，2026-11-22 使用者決定，見 D0039）。分隔線之後只收兩種寫法：
    ① 自由文字＋最後一個 ```json 圍欄，圍欄之後只能有空白，整段只能有這一組 ```；
    ② 整段就是一個 JSON 物件，沒有其他文字。
    其他寫法一律 S12b。自由文字不掃描，裡面的括號怎麼寫都不影響。回傳 (dict 或 None, 錯誤訊息)。"""
    s = tail.strip()
    if not s:
        return None, "缺結構化區塊"
    if tail.count("```") == 2 and (m := FENCE_LAST.fullmatch(tail)):
        body = m.group(1)
    elif "```" in tail:
        return None, "圍欄格式不對：只能有一個 ```json 圍欄，放在最後，後面不能再有文字"
    elif s.startswith("{"):
        body = s
    else:
        return None, "結構化區塊要用 ```json 圍欄放在最後，或分隔線之後整段就是一個 JSON 物件"
    try:
        data = I.strict_load(body)
    except ValueError as e:
        return None, f"結構化區塊不是合法的 JSON：{D.safe(str(e))[:100]}"
    if not isinstance(data, dict):
        return None, "結構化區塊不是物件"
    return data, None


def validate_report(text, stage, env, attempt, a_entries=None, identity_only=False):
    errors, warns, info = [], [], []
    res = {"tool": "de_validate", "cmd": "report", "stage": stage, "round": env.round_id, "attempt": attempt,
           "ok": False, "fail_class": None, "self_fail": False, "errors": errors, "warns": warns, "info": info,
           "doubts": [], "unsure": [], "hints_dropped": [], "skipped": []}
    if not I.ok_text(text):
        _e(errors, "S12a", "回報檔含無法編碼的字元")
        res["fail_class"] = "content"
        return res
    fields, dups, tail = parse_report(text)
    res["fields"] = {k: D.safe(v) for k, v in fields.items()}
    m = re.match(r"(?i)\s*(claude|codex)", fields.get("AGENT", ""))
    if not m or m.group(1).lower() != AGENTS[stage]:
        _e(errors, "R1", f"AGENT 應為 {AGENTS[stage]}，收到 {fields.get('AGENT') or '（缺）'}")
        res["fail_class"] = "noncompliant"
        return res
    if fields.get("ROUND", "").strip().upper() != str(env.round_id).upper():
        _e(errors, "R2", f"ROUND 應為 {env.round_id}，收到 {fields.get('ROUND') or '（缺）'}")
    if fields.get("STAGE", "").strip().upper() != stage:
        _e(errors, "R2", f"STAGE 應為 {stage}，收到 {fields.get('STAGE') or '（缺）'}")
    at = fields.get("ATTEMPT", "").strip()
    if not re.fullmatch(r"[0-9]{1,6}", at) or int(at) != attempt:
        _e(errors, "R2", f"ATTEMPT 應為 {attempt}，收到 {at or '（缺）'}")
    if errors:
        res["fail_class"] = "stale"
        return res
    if identity_only:                                          # D0041 3-1：身分相符就回報，不看內容
        res["ok"] = res["identity_only"] = True
        res["signature"] = D.signature(errors)
        return res
    for k in dups:
        _e(errors, "S12a", f"檔頭的 {k} 重複")
    gate = fields.get(f"GATE-{stage}")
    if gate is None:
        _e(errors, "S12a", f"缺 GATE-{stage}")
    elif gate.strip() not in ("PASS", "FAIL"):
        _e(errors, "S12a", f"GATE-{stage} 要完整等於 PASS 或 FAIL：{gate[:40]}")
    elif gate.strip() == "FAIL":
        res["self_fail"] = True
        _e(errors, "S12f", f"AI 自報 GATE-{stage}: FAIL")
    if not res["self_fail"] and fields.get("OUTPUT", "").strip() != f"word/{env.round_id}{stage}.json":
        _e(errors, "S12a", f"OUTPUT 應為 word/{env.round_id}{stage}.json，收到 {fields.get('OUTPUT') or '（缺）'}")
    for k in ("MODEL", "REPORTED_AT"):
        if not fields.get(k):
            _e(warns, "RW1", f"缺 {k}")
    if stage == "A" and not res["self_fail"]:
        data, err = _block(tail)
        if err:
            _e(errors, "S12b", err)
        else:
            for k in ("doubts", "unsure", "hints_dropped"):
                if not isinstance(data.get(k), list):
                    _e(errors, "S12b", f"結構化區塊的 {k} 缺少或不是陣列")
            for k in sorted(set(data) - {"doubts", "unsure", "hints_dropped"}):
                _e(warns, "S12w", f"結構化區塊有不認得的鍵 {k}")
            if not errors:
                _items(res, data, env, a_entries)
    if errors:
        res["fail_class"] = "content"
    else:
        res["ok"] = True
    res["signature"] = D.signature(errors)
    return res


def _items(res, data, env, a_entries):
    """R12：三種陣列各自驗；寫壞的一項記 S12w、丟掉。"""
    warns = res["warns"]
    a_by = {e["word"]: e for e in a_entries} if a_entries is not None else None
    if a_by is None:
        res["skipped"].append("unsure 的 path 定位（沒有 --a）")
    for n, x in enumerate(data["doubts"]):
        w = x.get("word") if isinstance(x, dict) else None
        if not isinstance(x, dict) or not isinstance(w, str) or w not in env.rec:
            _e(warns, "S12w", f"doubts[{n}]：不是物件，或 word 不在這一輪", w)
            continue
        p = x.get("path")
        if isinstance(p, str) and not p.startswith("given."):
            p = "given." + p
        parsed = S.parse_path(p)
        if not parsed or parsed[0] not in ("given", "given_form") or I.locate({}, parsed, env.rec[w]):
            _e(warns, "S12w", f"doubts[{n}]：path 不是 given 裡有的欄位", w, p)
            continue
        actual = _given_at(env.rec[w], parsed)
        if "given" not in x or not I.same(x["given"], actual):
            _e(warns, "S12w", f"doubts[{n}]：given 與輪次檔不同", w, p)
            continue
        if not _nonempty(x.get("reason")):
            _e(warns, "S12w", f"doubts[{n}]：reason 要是非空字串", w, p)
            continue
        sug = x.get("suggest")
        if not I.ok_text(sug):
            _e(warns, "S12w", f"doubts[{n}]：suggest 含無法編碼的字元", w, p)
            continue
        res["doubts"].append({"word": w, "path": p, "given": actual, "suggest": sug, "reason": x["reason"]})
    for n, x in enumerate(data["unsure"]):
        w = x.get("word") if isinstance(x, dict) else None
        if not isinstance(x, dict) or not isinstance(w, str) or w not in env.rec:
            _e(warns, "S12w", f"unsure[{n}]：不是物件，或 word 不在這一輪", w)
            continue
        parsed = S.parse_path(x.get("path"))
        if not parsed or parsed[0] in ("given", "given_form"):
            _e(warns, "S12w", f"unsure[{n}]：path 不合語法（不能是 given）", w, x.get("path"))
            continue
        if a_by is not None and I.locate(a_by[w], parsed, env.rec[w]):
            _e(warns, "S12w", f"unsure[{n}]：path 在 A 裡指不到", w, x["path"])
            continue
        if not _nonempty(x.get("reason")):
            _e(warns, "S12w", f"unsure[{n}]：reason 要是非空字串", w, x["path"])
            continue
        res["unsure"].append({"word": w, "path": x["path"], "reason": x["reason"]})
        _e(res["info"], "I3", f"A 沒把握：{x['reason'][:60]}", w, x["path"])
    for n, x in enumerate(data["hints_dropped"]):
        w = x.get("word") if isinstance(x, dict) else None
        if not isinstance(x, dict) or not isinstance(w, str) or w not in env.rec:
            _e(warns, "S12w", f"hints_dropped[{n}]：不是物件，或 word 不在這一輪", w)
            continue
        hints = (env.rec[w].get("hints") or {}).get("zh_hints") or []
        m = HINT.fullmatch(x["hint"]) if isinstance(x.get("hint"), str) else None
        if not m or int(m.group(1)) >= len(hints):
            _e(warns, "S12w", f"hints_dropped[{n}]：hint 要是 zh_hints:N（N 從 0 起，在範圍內）", w)
            continue
        if not _nonempty(x.get("reason")):
            _e(warns, "S12w", f"hints_dropped[{n}]：reason 要是非空字串", w)
            continue
        res["hints_dropped"].append({"word": w, "hint": x["hint"], "reason": x["reason"]})


def _given_at(rec, parsed):
    g = rec.get("given") or {}
    return (g.get("forms") or {}).get(parsed[1]) if parsed[0] == "given_form" else g.get(parsed[1])


def render_report(res):
    L = [f"# 回報檔檢查：{res['round']} {res['stage']}（attempt {res['attempt']}）", "",
         f"- 結果：{'通過' if res['ok'] else res['fail_class']}；doubts {len(res['doubts'])}、unsure {len(res['unsure'])}、"
         f"hints_dropped {len(res['hints_dropped'])}"]
    for lv, lst in (("ERROR", res["errors"]), ("WARN", res["warns"]), ("INFO", res["info"])):
        L += [f"- {lv} {x['rule']} {x['word']} {x['path']}：{x['msg']}" for x in lst]
    return "\n".join(L) + "\n"


# ---------- B 檔 ----------

def validate_b(env, a_entries, b):
    res = I.check_b(env, a_entries, b)
    out = {"tool": "de_validate", "cmd": "b", "round": env.round_id, "ok": not res["file_errors"],
           "fail_class": "file" if res["file_errors"] else None, "self_fail": res["self_fail"],
           "errors": res["file_errors"], "warns": res["warns"], "signature": D.signature(res["file_errors"]),
           "rows": [I.row_public(r) for r in res["rows"]], "counts": I.counts(res["rows"])}
    return out


def render_b(res):
    L = [f"# B 檔檢查：{res['round']}", "", f"- 結果：{'通過' if res['ok'] else '整份失敗'}；各狀態：{res['counts']}"]
    L += [f"- ERROR {e['rule']} {e['word']} {e['path']}：{e['msg']}" for e in res["errors"]]
    L += [f"- WARN {w['rule']} {D.safe(w['word'])} {D.safe(w['path'])}：{D.safe(w['msg'])}" for w in res["warns"]]
    L += [f"- {r['status']} #{r['n']} {r['word']} {r['path']}（{r['type']}）{r['reason']}"
          for r in res["rows"] if r["status"] not in ("valid",)]
    return "\n".join(L) + "\n"


# ---------- 決定檔 ----------

TOP_C = ("decisions", "extra", "doubt_views", "warn_views", "p_check_id")


def validate_c(env, a_entries, a_bytes, b, b_bytes, c, report_text, report_bytes, a_attempt, pc_file,
               keep_a=(), placeholder_f=()):
    """回傳 (F entries 或 None, 報告)。"""
    import de_pcheck                                           # 延後 import，避免循環（de_pcheck 引用本模組）
    errs, warns = [], []
    rep = {"tool": "de_validate", "cmd": "c", "round": env.round_id, "ok": False, "fail_class": None,
           "errors": errs, "warns": warns}
    for w in list(keep_a) + list(placeholder_f):
        if w not in env.rec:
            raise I.Fatal(f"--keep-a／--placeholder-f 的字不在輪次檔：{w}")
    p_entries, pres, pc = de_pcheck.build(env, a_entries, a_bytes, b, b_bytes, report_text, report_bytes, a_attempt)
    rep["p_check_id"] = pc["p_check_id"]
    if not isinstance(c, dict):
        _e(errs, "C1", "決定檔不是 JSON 物件")
        return _end(rep, "structure")
    file_id = pc_file.get("p_check_id") if isinstance(pc_file, dict) else None
    if not (isinstance(c.get("p_check_id"), str) and c["p_check_id"] == pc["p_check_id"] == file_id):
        _e(errs, "C3", f"p_check_id 不符：重算 {pc['p_check_id']}、P_check 檔 {D.safe(str(file_id))}、"
                       f"決定檔 {D.safe(str(c.get('p_check_id')))[:40]}")
        return _end(rep, "stale")
    for k in TOP_C:
        if k not in c:
            _e(errs, "C2", f"缺頂層鍵 {k}")
        elif k != "p_check_id" and not isinstance(c[k], list):
            _e(errs, "C2", f"{k} 要是陣列")
    for k in sorted(set(c) - set(TOP_C)):
        _e(errs, "C2", f"不認得的頂層鍵 {D.safe(k)[:40]}")
    if errs:
        return _end(rep, "structure")
    rows = pres["rows"]
    by_key = {r["key"]: r for r in rows if r["key"] is not None}
    need = {k for k, r in by_key.items() if r["status"] != "given"}
    applies, seen = set(), {}
    for n, d in enumerate(c["decisions"]):
        if not isinstance(d, dict) or not all(isinstance(d.get(k), str) for k in ("word", "path", "type")):
            _e(errs, "C4", f"decisions[{n}]：要是物件，word、path、type 要是字串")
            continue
        key = (d["word"], d["path"], d["type"])
        w, p = d["word"], d["path"]
        if d.get("action") not in ("apply", "skip") or not _nonempty(d.get("reason")):
            _e(errs, "C4", f"decisions[{n}]：action 要是 apply／skip，reason 要是非空字串", w, p)
            continue
        r = by_key.get(key)
        if r is None:
            _e(errs, "C5", f"decisions[{n}]：對應不到 B 的 issue", w, p)
            continue
        if r["status"] == "given":
            _e(warns, "CW1", "given.* 的 issue 不用決定（忽略）", w, p)
            continue
        if key in seen:
            _e(errs, "C6", f"decisions[{n}]：重複的決定（第 {seen[key]} 筆已有）", w, p)
            continue
        seen[key] = n
        if d["action"] == "apply":
            if r["status"] in ("uncertain", "invalid"):
                _e(errs, "C8", f"{r['status']} 的 issue 不能 apply", w, p)
                continue
            applies.add(r["n"])
    for k in sorted(need - set(seen), key=lambda k: by_key[k]["n"]):
        _e(errs, "C7", "B 的 issue 沒有決定", k[0], k[1])
    per_path = {}
    for n in applies:
        per_path.setdefault((rows[n]["word"], rows[n]["path"]), []).append(n)
    for (w, p), ns in sorted(per_path.items()):
        if len(ns) > 1:
            _e(errs, "C9", "同一 path 有兩筆 apply", w, p)
    # --- F：A → apply → extra ---
    f_entries, failed = I.apply_rows(env, a_entries, b["issues"] if isinstance(b.get("issues"), list) else [], applies)
    for n, why in failed:
        _e(errs, "C10", f"apply 的 issue 套不上：{why}", rows[n]["word"], rows[n]["path"])
    f_by = {e["word"]: e for e in f_entries}
    applied_paths = {}
    for n in applies:
        applied_paths.setdefault(rows[n]["word"], []).append(rows[n]["path"])
    p_src = I.senses_source(rows, set(pres["chosen"]))
    f_src = I.senses_source(rows, applies)
    extra_seen = {}
    for n, x in enumerate(c["extra"]):
        if not isinstance(x, dict) or not isinstance(x.get("word"), str) or not isinstance(x.get("path"), str) \
                or "value" not in x or not _nonempty(x.get("reason")):
            _e(errs, "C10", f"extra[{n}]：要是物件，有 word、path、value、非空的 reason")
            continue
        w, p = x["word"], x["path"]
        parsed = S.parse_path(p)
        if w not in env.rec or parsed is None or parsed[0] in ("given", "given_form"):
            _e(errs, "C10", f"extra[{n}]：word 不在這一輪，或 path 不合語法（不能是 given.*）", w, p)
            continue
        if any(I.overlap(p, q) for q in applied_paths.get(w, [])):
            _e(errs, "C11", f"extra[{n}]：與已 apply 的 issue path 相同或重疊", w, p)
            continue
        if any(I.overlap(p, q) for q in extra_seen.get(w, [])):
            _e(errs, "C11", f"extra[{n}]：同一字的 extra path 相同或重疊", w, p)
            continue
        extra_seen.setdefault(w, []).append(p)
        if p != "senses" and p.startswith("senses") and p_src.get(w) != f_src.get(w):
            _e(errs, "C12", f"extra[{n}]：這個字 P 與 F 套用的 senses 不同，義項序號對不上，只能用 path: senses", w, p)
            continue
        why = I.locate(f_by[w], parsed, env.rec[w])
        if why:
            _e(errs, "C10", f"extra[{n}]：{why}", w, p)
            continue
        t = I.trial(env, f_by[w], parsed, x["value"], w)
        if t["status"] == "invalid":
            _e(errs, "C10", f"extra[{n}]：{t['reason']}", w, p)
            continue
        if t["status"] == "noop":
            _e(warns, "CW2", f"extra[{n}]：與現值相同", w, p)
            continue
        f_by[w].clear()
        f_by[w].update(t["new"])
    # --- warn_views、doubt_views ---
    p_by = {e["word"]: e for e in p_entries}
    warn_ids = {w["id"]: w for w in pc["warns"]}
    _views(errs, c["warn_views"], warn_ids, "warn_views", ("fix", "accept"), "C13",
           lambda w: w["respond"],
           lambda wid, v: _changed(warn_ids[wid], p_by, f_by, p_src, f_src) or
           _e(errs, "C14", f"{wid} 回 fix，但 P 與 F 在這一塊沒有實際差異", warn_ids[wid]["word"], warn_ids[wid]["path"]))
    doubt_ids = {d["id"]: d for d in pc["doubts"]}
    _views(errs, c["doubt_views"], doubt_ids, "doubt_views", ("agree", "disagree", "unsure"), "C15",
           lambda d: d["respond"], None, optional_ok=True)
    rep["rows"] = []
    for r in rows:
        o = I.row_public(r)
        o["p_status"] = o.pop("status")
        o["f_status"] = ("given" if r["status"] == "given" else "kept_a" if r["word"] in keep_a and r["n"] in applies
                         else "applied" if r["n"] in applies else "skipped" if r["key"] in seen else "none")
        rep["rows"].append(o)
    rep["stats"] = {"apply": len(applies), "skip": len(seen) - len(applies), "extra": len(c["extra"]),
                    "warn_fix": sum(1 for v in c["warn_views"] if isinstance(v, dict) and v.get("view") == "fix"),
                    "warn_accept": sum(1 for v in c["warn_views"] if isinstance(v, dict) and v.get("view") == "accept"),
                    "kept_a": sorted(keep_a), "placeholder_f": sorted(placeholder_f)}
    if errs:
        return _end(rep, "structure")
    # --- F 檢查；救援只在「決定檔全部通過、只因 F 的 ERROR 失敗」時可用（R10、D0032 B03） ---
    f_list = [f_by[w] for w in env.words]
    fres = env.check(f_list, "F")
    rep["f_check"] = _f_summary(env, fres)
    if fres["gate"] == "PASS":
        if keep_a or placeholder_f:
            _e(errs, "C17", "F 本來就通過，不能用救援參數替換詞條")
            return _end(rep, "rescue_refused")
        rep["ok"] = True
        return f_list, rep
    if not (keep_a or placeholder_f):
        for e in fres["errors"]:
            _e(errs, "C16", f"F：{e['rule']} {e['msg']}", e["word"], e["path"])
        return _end(rep, "f_only")
    bad1 = set(rep["f_check"]["error_words"])
    wrong = sorted((set(keep_a) | set(placeholder_f)) - bad1)
    if wrong:
        _e(errs, "C17", f"救援參數只能指定 F 出 ERROR 的字：{wrong}")
        return _end(rep, "rescue_refused")
    a_by = {e["word"]: e for e in a_entries}

    def revert(entries_by, words):
        out = {w: copy.deepcopy(e) for w, e in entries_by.items()}
        for w in words:
            out[w] = copy.deepcopy(a_by[w])
        return out
    # --placeholder-f 的每個字：把它（和 keep-a 的字）退回 A 版之後，它自己仍要出 ERROR（D0034 B03）
    as_a = revert(f_by, set(keep_a) | set(placeholder_f))
    bad2 = set(_f_summary(env, env.check([as_a[w] for w in env.words], "F"))["error_words"])
    wrong = sorted(set(placeholder_f) - bad2)
    if wrong:
        _e(errs, "C17", f"--placeholder-f 只能指定退回 A 版之後仍出 ERROR 的字：{wrong}")
        return _end(rep, "rescue_refused")
    final = revert(f_by, keep_a)
    for w in placeholder_f:
        final[w] = I.placeholder(w, I.PLACEHOLDER_F)
    f_list = [final[w] for w in env.words]
    # 救援後用最終的 F 重驗 warn_views 的 fix：救援不能撤銷 C 宣稱已做的修正（D0034 B03）
    for v in c["warn_views"]:
        if isinstance(v, dict) and v.get("view") == "fix" and v.get("id") in warn_ids:
            w = warn_ids[v["id"]]
            if not _changed(w, p_by, final, p_src, f_src):
                _e(errs, "C14", f"{v['id']} 回 fix，但救援後 P 與 F 在這一塊沒有實際差異", w["word"], w["path"])
    if errs:
        return _end(rep, "rescue_refused")
    fres = env.check(f_list, "F")
    rep["f_check_rescued"] = _f_summary(env, fres)
    if fres["gate"] != "PASS":
        for e in fres["errors"]:
            _e(errs, "C16", f"F（救援後）：{e['rule']} {e['msg']}", e["word"], e["path"])
        return _end(rep, "f_only")
    rep["ok"] = True
    return f_list, rep


def _f_summary(env, fres):
    return {"gate": fres["gate"], "counts": fres["counts"], "signature": fres["signature"],
            "error_words": sorted({e["word"] for e in fres["errors"] if e["word"] in env.rec}, key=env.words.index),
            "errors": fres["errors"][:50]}


def _views(errs, items, ids, name, allowed, rule, required, on_fix, optional_ok=False):
    seen = set()
    for n, v in enumerate(items):
        if not isinstance(v, dict) or not isinstance(v.get("id"), str):
            _e(errs, rule, f"{name}[{n}]：要是物件，id 要是字串")
            continue
        vid = v["id"]
        if vid not in ids:
            _e(errs, rule, f"{name}[{n}]：編號 {D.safe(vid)[:20]} 不存在")
            continue
        if vid in seen:
            _e(errs, rule, f"{name}[{n}]：{vid} 重複", ids[vid]["word"], ids[vid]["path"])
            continue
        seen.add(vid)
        if not required(ids[vid]) and not optional_ok:
            _e(errs, rule, f"{name}[{n}]：{vid} 不用回應", ids[vid]["word"], ids[vid]["path"])
            continue
        if v.get("view") not in allowed or not _nonempty(v.get("reason")):
            _e(errs, rule, f"{name}[{n}]：view 要是 {'／'.join(allowed)}，reason 要是非空字串", ids[vid]["word"], ids[vid]["path"])
            continue
        if on_fix and v["view"] == "fix":
            on_fix(vid, v)
    for vid, x in sorted(ids.items()):
        if required(x) and vid not in seen:
            _e(errs, rule, f"{name} 缺 {vid}", x["word"], x["path"])


def _changed(w, p_by, f_by, p_src, f_src):
    """R09：P 與 F 的實際內容要有差異；來源只決定比哪一塊。"""
    word, path = w["word"], w["path"]
    pe, fe = p_by.get(word), f_by.get(word)
    if pe is None or fe is None:
        return False
    m = re.match(r"senses\[(\d+)\]", path)
    if m and p_src.get(word) == f_src.get(word):
        i = int(m.group(1))
        ps = pe.get("senses") if isinstance(pe.get("senses"), list) else []
        fs = fe.get("senses") if isinstance(fe.get("senses"), list) else []
        return not I.same(ps[i] if i < len(ps) else I.MISSING, fs[i] if i < len(fs) else I.MISSING) \
            if (i < len(ps) or i < len(fs)) else False
    if path.startswith("senses") or m:
        return not I.same(pe.get("senses"), fe.get("senses"))
    return not I.same(pe, fe)


def _end(rep, cls):
    rep["fail_class"] = cls
    rep["signature"] = D.signature(rep["errors"])
    return None, rep


def render_c(res):
    L = [f"# 決定檔檢查：{res['round']}", "", f"- 結果：{'通過' if res['ok'] else res['fail_class']}；p_check_id {res.get('p_check_id')}"]
    if "stats" in res:
        L.append(f"- {res['stats']}")
    if "f_check" in res:
        L.append(f"- F 檢查：{res['f_check']['gate']}；有 ERROR 的字：{res['f_check']['error_words'] or '無'}")
    L += [f"- ERROR {e['rule']} {e['word']} {e['path']}：{e['msg']}" for e in res["errors"]]
    L += [f"- WARN {w['rule']} {w['word']} {w['path']}：{w['msg']}" for w in res["warns"]]
    return "\n".join(L) + "\n"


# ---------- 命令列 ----------

def _load_or_fail(path, what):
    data, err = I.load_json_file(path, what)
    return data, err


def _main(argv):
    ap = argparse.ArgumentParser(description="B 檔、決定檔、回報檔的檢查")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pb = sub.add_parser("b")
    for x in ("a", "b", "round"):
        pb.add_argument(x)
    I.add_env_args(pb)
    pc = sub.add_parser("c")
    for x in ("a", "b", "c", "round"):
        pc.add_argument(x)
    pc.add_argument("--report-a", required=True)
    pc.add_argument("--a-attempt", type=D._positive, required=True)
    pc.add_argument("--p-check", required=True)
    pc.add_argument("--out-f", required=True)
    pc.add_argument("--keep-a", nargs="*", action="extend", default=[])   # 可重複給；開頭是 - 的字寫成 --旗標=字（D0045）
    pc.add_argument("--placeholder-f", nargs="*", action="extend", default=[])   # 可重複給；開頭是 - 的字寫成 --旗標=字（D0045）
    I.add_env_args(pc)
    pr = sub.add_parser("report")
    pr.add_argument("report")
    pr.add_argument("round")
    pr.add_argument("--stage", choices=("A", "B", "C"), required=True)
    pr.add_argument("--attempt", type=D._positive, required=True)
    pr.add_argument("--a")
    pr.add_argument("--identity-only", action="store_true")
    I.add_env_args(pr)
    args = ap.parse_args(argv)
    env = I.env_from(args)
    return I.guard(args, env, "de_validate", args.cmd, lambda: _run(args, env))


def _run(args, env):
    if args.cmd == "report":
        if args.stage == "A" and not args.a and not args.identity_only:
            raise I.Fatal("--stage A 要給 --a <正規化 A>（unsure 的 path 要能在 A 定位，D0032 N02）")
        a = I.load_norm_a(args.a, env) if args.a and not args.identity_only else None
        try:
            text = I.read_text(args.report, "回報檔")
        except ValueError as e:
            raise I.Reject("S12a", str(e), fail_class="content")
        res = validate_report(text, args.stage, env, args.attempt, a, identity_only=args.identity_only)
        return I.finish(res, args, render_report(res), 0 if res["ok"] else 1, "de_validate")
    a = I.load_norm_a(args.a, env)
    b, err = _load_or_fail(args.b, "B 檔")
    if args.cmd == "b":
        if err:
            raise I.Reject("B1", err, fail_class="file")
        res = validate_b(env, a, b)
        return I.finish(res, args, render_b(res), 0 if res["ok"] else 1, "de_validate")
    if err:
        raise I.Reject("B1", f"B 檔沒有通過，不應該派 C：{err}")
    try:
        report_text = I.read_text(args.report_a, "A 回報檔")
    except ValueError as e:
        raise I.Reject("S12a", str(e))
    pc_file, perr = _load_or_fail(args.p_check, "P_check 檔")
    if perr:
        raise I.Reject("U3", perr)
    c, cerr = _load_or_fail(args.c, "決定檔")
    if cerr:
        raise I.Reject("C1", cerr, fail_class="structure")
    f, res = validate_c(env, a, I.read_bytes(args.a, "正規化 A"), b, I.read_bytes(args.b, "B 檔"), c, report_text,
                        I.read_bytes(args.report_a, "A 回報檔"), args.a_attempt, pc_file, args.keep_a, args.placeholder_f)
    if f is not None:
        I.write_text(args.out_f, I.render_entries(f))
    return I.finish(res, args, render_c(res), 0 if res["ok"] else 1, "de_validate")


def main(argv=None):
    return I.run_main(_main, argv, "de_validate")


if __name__ == "__main__":
    sys.exit(main())
