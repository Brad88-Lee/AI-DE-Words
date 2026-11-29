#!/usr/bin/env python3
"""de_round.py — 每輪的寫檔與統計（A4 第 ③a 段）。規格：D0041 第 4 點。

沒有命令列，由 de_steward.py 呼叫。這裡只做兩件事：
  1. 從各命令的 JSON 報告算出要寫的內容（純函式：同輸入、同輸出，不讀時鐘）；
  2. 把內容寫進或附加到工作目錄的檔案（append_lines、append_csv、write_text）。
不讀也不改 state.json；狀態轉移全部在 de_steward.py。

引用順序（單向）：de_schema ← de_check_word ← de_issue ← de_apply ← de_validate ← de_pcheck ← de_round ← de_steward。
檢查一律由總管用命令列呼叫第 ①、② 段的程式；這裡只引用 de_check_word 的 loads、dump_report、signature（D0044）。

各檔的格式：
  de_used_emoji.txt             每行 emoji(詞條)                                              4-2
  word_log/de_doubts.jsonl      每行一筆疑義，編號＝輪次＋P_check 的編號（W0001-d003）         4-3
  word_log/de_pending.jsonl     每行一個待補的字，reason 五種                                  4-4
  metrics/de_rounds.csv         一輪一列（ROUNDS_HEADER）                                      4-5
  metrics/de_fields.csv         一輪乘一個欄位一列（FIELDS_HEADER）                            4-6
  metrics/de_files.csv          每個階段通過時，交付的檔與總管產生的檔各一列（FILES_HEADER）   4-7
  word_log/W####A_check.md、W####F_check.md                                                   4-8
"""
import csv
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_word as D      # noqa: E402

BAND = 25                                                   # a1_band_err、b_band_issues 的分段字數（同規則檔 params.band）
ROUNDS_HEADER = [
    "round", "words", "started_at", "finished_at", "duration_sec",
    "dispatch_A", "dispatch_B", "dispatch_C", "timeouts_A", "timeouts_B", "timeouts_C",
    "sec_A", "sec_B", "sec_C", "attempts_A", "attempts_B", "attempts_C", "pauses",
    "a_tries",
    "b_high", "b_medium", "b_low", "b_uncertain", "b_invalid", "b_conflict",
    "c_apply", "c_skip", "c_extra", "warn_fix", "warn_accept", "senses_replaced",
    "doubts_new", "pending_new", "error_words", "placeholders",
    "senses_avg", "meanings_avg", "a1_band_err", "b_band_issues",
    "model_A", "model_B", "model_C"]
FIELDS_HEADER = ["round", "field", "in_f", "changed", "rate"]
FILES_HEADER = ["round", "file", "sha256", "bytes", "at"]
SPECIAL_FIELDS = ("*senses_replaced", "*placeholder", "*rescued")   # 不逐欄比的字，各記一列（4-6）
PENDING_REASONS = ("truncated", "a_content", "a_error", "f_keep_a", "f_placeholder")


# ---------- 讀寫 ----------

def load_json(path):
    """讀 JSON（嚴格解析，同第 ①、② 段）。讀不到是 OSError；不是合法的 JSON 是 ValueError。"""
    with open(path, "rb") as f:
        text = f.read().decode("utf-8")
    if text.startswith("﻿"):
        text = text[1:]
    try:
        return D.loads(text.strip(" \t\r\n"))
    except RecursionError:
        raise ValueError("巢狀太深")


def jline(o):
    """jsonl 的一行：鍵的順序照傳入的物件，不留空白。"""
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def write_text(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", errors="backslashreplace", newline="\n") as f:
        f.write(text)


def append_lines(path, lines):
    """附加幾行文字；原檔最後一行沒有換行時先補上。回傳附加了幾行。"""
    if not lines:
        return 0
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    head = ""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as f:
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                head = "\n"
    with open(path, "a", encoding="utf-8", errors="backslashreplace", newline="\n") as f:
        f.write(head + "\n".join(lines) + "\n")
    return len(lines)


def csv_lines(rows):
    """幾列資料 → csv 的文字行（不含檔頭）。"""
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue().splitlines()


def append_csv(path, header, lines):
    """附加 csv 的文字行；檔案不存在或是空的就先寫檔頭。"""
    if not lines:
        return 0
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    return append_lines(path, (csv_lines([header]) if new else []) + list(lines))


def same(a, b):
    """型態敏感的 JSON 相等：true≠1；物件不看鍵的順序（同第 ② 段的 R03）。"""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def is_error_entry(e):
    """{word,error} 的字：A 自己回的，或總管換上的佔位。"""
    return isinstance(e, dict) and "error" in e


def word_signature(errors, word):
    """某個字的錯誤簽章（4-4）；沒有具名的錯誤回傳 None。"""
    mine = [e for e in errors or [] if isinstance(e, dict) and e.get("word") == word]
    return D.signature(mine) if mine else None


def _fmt(x):
    return "" if x is None else x


# ---------- 報告（給 AI 與人看的 md） ----------

def check_report_md(rid, stage, attempt, tries, errors, warns, notes=()):
    """失敗時給 AI 的報告（3-2）：各命令的結果合成一份，分「必修」與「參考」。"""
    def line(x):
        s = f"- [{x.get('src', '?')}] {x.get('rule', '')} {x.get('word', '')} {x.get('path', '')}：{x.get('msg', '')}"
        return re.sub(r" {2,}", " ", s)
    L = [f"# 檢查報告 {rid}-{stage}（ATTEMPT {attempt}，第 {tries} 次嘗試）", ""]
    L += [f"- {n}" for n in notes] + ([""] if notes else [])
    L += ["## 必修（ERROR）", ""] + ([line(e) for e in errors] or ["（無）"])
    L += ["", "## 參考（WARN）", ""] + ([line(w) for w in warns] or ["（無）"])
    return "\n".join(L) + "\n"


def a_check_md(rid, attempt, tries, check, norm, report, a_entries):
    """word_log/W####A_check.md（4-8）：B 讀這一份。check 是正規化 A 的檢查結果，norm、report 是各自的報告。"""
    c, st = check["counts"], check["stats"]
    cut = list(norm.get("pending") or [])
    swapped = list(norm.get("placeholders") or [])
    own = [e["word"] for e in a_entries if is_error_entry(e) and e["word"] not in cut and e["word"] not in swapped]
    L = [f"# A 檢查：{rid}（ATTEMPT {attempt}，第 {tries} 次嘗試）", "",
         f"- 結果：通過。輪次檔 {check['expected']} 字；ERROR {c['ERROR']}、WARN {c['WARN']}（其中要回應 {c['respond']}）",
         f"- 每字平均義項 {_fmt(st.get('senses_avg'))}、平均中文 {_fmt(st.get('meanings_avg'))}",
         "", "## 沒有內容的字（已列待補，B 不用提 issue）", "",
         f"- 截斷補的佔位：{'、'.join(cut) or '無'}",
         f"- 內容錯換成佔位：{'、'.join(swapped) or '無'}",
         f"- A 自己回 error：{'、'.join(own) or '無'}",
         "", "## A 沒把握的值（unsure，請 B 優先看）", ""]
    L += [f"- {u['word']} {u['path']}：{u['reason']}" for u in report.get("unsure") or []] or ["- 無"]
    L += ["", "## WARN（A 檢查）", ""]
    L += [f"- {w['rule']}{'（要回應）' if w.get('respond') else ''} {w['word']} {w['path']}：{w['msg']}"
          for w in check.get("warns") or []] or ["- 無"]
    L += ["", "## hints_dropped（A 沒採用的提示）", ""]
    L += [f"- {h['word']} {h['hint']}：{h['reason']}" for h in report.get("hints_dropped") or []] or ["- 無"]
    L += ["", "## 回報檔的 WARN", ""]
    L += [f"- {w['rule']} {w['word']} {w['path']}：{w['msg']}" for w in report.get("warns") or []] or ["- 無"]
    return "\n".join(L) + "\n"


def f_check_md(rid, c_rep, f_check, rescue, replaced, doubt_lines):
    """word_log/W####F_check.md（4-8）：決定檔的統計、救援名單、F 剩下的 WARN、D 來源的疑義。"""
    s = c_rep.get("stats") or {}
    c = f_check["counts"]
    L = [f"# F 檢查：{rid}", "",
         f"- 決定檔：apply {s.get('apply', 0)}、skip {s.get('skip', 0)}、extra {s.get('extra', 0)}；"
         f"warn_views fix {s.get('warn_fix', 0)}、accept {s.get('warn_accept', 0)}",
         f"- 整個 senses 被取代的字：{'、'.join(replaced) or '無'}",
         f"- F：ERROR {c['ERROR']}、WARN {c['WARN']}；p_check_id {c_rep.get('p_check_id')}",
         "", "## 救援（已列待補）", "",
         f"- 退回 A 版：{'、'.join(rescue.get('keep_a') or []) or '無'}",
         f"- 換成佔位：{'、'.join(rescue.get('placeholder_f') or []) or '無'}",
         "", "## F 剩下的 WARN", ""]
    L += [f"- {w['rule']} {w['word']} {w['path']}：{w['msg']}" for w in f_check.get("warns") or []] or ["- 無"]
    L += ["", "## 疑義（來源含 D 的；全部在 word_log/de_doubts.jsonl）", ""]
    ds = [json.loads(x) for x in doubt_lines]
    L += [f"- {d['id']} {d['word']} {d['path']}：" + "；".join(f["reason"] for f in d["from"] if f["by"] == "D")
          for d in ds if any(f["by"] == "D" for f in d["from"])] or ["- 無"]
    return "\n".join(L) + "\n"


# ---------- B 的統計 ----------

def b_stats(p_rep, words):
    """從 de_apply p 的報告算 B 的數字（4-5）。
    b_high／b_medium／b_low：status 不是 invalid、uncertain 的 issue 依 severity；b_uncertain、b_invalid、b_conflict：依 status
    （conflict 的那一筆也算在它的 severity 那一格）。b_band_issues：status 不是 invalid 的 issue 依字的位置每 25 字一段。"""
    pos = {w: i for i, w in enumerate(words)}
    out = {k: 0 for k in ("b_high", "b_medium", "b_low", "b_uncertain", "b_invalid", "b_conflict")}
    bands = [0] * max(1, -(-len(words) // BAND))
    for r in p_rep.get("rows") or []:
        status, sev = r.get("status"), r.get("severity")
        if status == "invalid":
            out["b_invalid"] += 1
            continue
        if status == "uncertain":
            out["b_uncertain"] += 1
        elif sev in ("high", "medium", "low"):
            out["b_" + sev] += 1
        if status == "conflict":
            out["b_conflict"] += 1
        if r.get("word") in pos:
            bands[pos[r["word"]] // BAND] += 1
    out["b_band_issues"] = "/".join(str(n) for n in bands)
    out["senses_replaced_p"] = p_rep.get("senses_replaced", 0)
    return out


def band_errors(check):
    """A 檢查結果每 25 字一段的 ERROR 數，寫成 3/5（4-5 的 a1_band_err）。"""
    return "/".join(str(b.get("errors", 0)) for b in (check.get("stats") or {}).get("bands") or [])


# ---------- F 通過時要寫的內容 ----------

def doubt_lines(rid, recs, p_check, f_check, c_file):
    """de_doubts.jsonl 這一輪要加的行（4-3）。
    D 來源以 F 檢查為準：P_check 有、F 沒有的 D 來源丟掉（整筆只有 D 就整筆丟掉）；
    F 新出現的接在 P_check 最大編號後面發新號（依 seq、path）。A、B 來源照留。"""
    seq = {r["word"]: r.get("seq") or 0 for r in recs}
    f_d = {}
    for x in f_check.get("doubts") or []:
        reasons = [fr.get("reason", "") for fr in x.get("from") or [] if fr.get("by") == "D"]
        if reasons:
            f_d[(x["word"], x["path"])] = {"given": x.get("given"), "reasons": reasons}
    views = {}
    for v in (c_file.get("doubt_views") if isinstance(c_file, dict) else None) or []:
        if isinstance(v, dict) and isinstance(v.get("id"), str):
            views.setdefault(v["id"], v)
    out, seen, top = [], set(), 0
    for d in p_check.get("doubts") or []:
        m = re.fullmatch(r"d(\d+)", str(d.get("id")))
        top = max(top, int(m.group(1)) if m else 0)
        key = (d["word"], d["path"])
        seen.add(key)
        frm = [{"by": f["by"], "reason": f.get("reason", "")} for f in d.get("from") or [] if f.get("by") != "D"]
        frm += [{"by": "D", "reason": r} for r in f_d.get(key, {}).get("reasons", [])]
        if not frm:
            continue
        v = views.get(d["id"])
        out.append({"id": f"{rid}-{d['id']}", "round": rid, "word": d["word"], "path": d["path"], "given": d.get("given"),
                    "suggest": d.get("suggest"), "from": frm,
                    "views": [{"by": "C", "view": v.get("view"), "reason": v.get("reason")}] if v else [], "status": "open"})
    fresh = sorted((k for k in f_d if k not in seen), key=lambda k: (seq.get(k[0], 0), k[1]))
    for i, k in enumerate(fresh, 1):
        out.append({"id": f"{rid}-d{top + i:03d}", "round": rid, "word": k[0], "path": k[1], "given": f_d[k]["given"],
                    "suggest": None, "from": [{"by": "D", "reason": r} for r in f_d[k]["reasons"]], "views": [],
                    "status": "open"})
    return [jline(o) for o in out]


def pending_lines(rid, recs, a_entries, ctx):
    """de_pending.jsonl 這一輪要加的行（4-4）。一個字一輪只有一筆；F 階段的原因蓋過 A 階段的。
    ctx：a_cut（截斷補的字）、a_placeholders（{字: 簽章}）、keep_a、placeholder_f、rescue_sig（{字: 簽章}）。"""
    items = {}
    for w in ctx.get("a_cut") or []:
        items[w] = ("A", "truncated", None)
    for w, sig in (ctx.get("a_placeholders") or {}).items():
        items[w] = ("A", "a_content", sig)
    for e in a_entries:
        if is_error_entry(e) and e["word"] not in items:
            items[e["word"]] = ("A", "a_error", None)
    rs = ctx.get("rescue_sig") or {}
    for w in ctx.get("keep_a") or []:
        items[w] = ("F", "f_keep_a", rs.get(w))
    for w in ctx.get("placeholder_f") or []:
        items[w] = ("F", "f_placeholder", rs.get(w))
    out = []
    for r in recs:
        w = r["word"]
        if w in items:
            stage, reason, sig = items[w]
            out.append(jline({"word": w, "round": rid, "stage": stage, "reason": reason, "signature": sig,
                              "rerun": None, "result": None}))
    return out


def flatten(entry):
    """一個詞條 → {(義項序號或 None, 欄位名): 值}。
    欄位名：頂層照鍵名（topics、emoji、image_query）；義項是 senses.<鍵>；forms 再拆成 senses.forms.<鍵>。
    （英文版 vocab_schema.flatten 的做法，改成德語版的結構。）"""
    out = {}
    for k, v in entry.items():
        if k not in ("word", "senses"):
            out[(None, k)] = v
    ss = entry.get("senses")
    for i, s in enumerate(ss if isinstance(ss, list) else []):
        if not isinstance(s, dict):
            out[(i, "senses")] = s
            continue
        for k, v in s.items():
            if k == "forms" and isinstance(v, dict):
                for fk, fv in v.items():
                    out[(i, f"senses.forms.{fk}")] = fv
            else:
                out[(i, f"senses.{k}")] = v
    return out


def field_rows(rid, a_entries, f_entries, replaced, rescued):
    """de_fields.csv 這一輪的列（4-6）。逐字、逐義項（依序號）比正規化 A 與 F。
    in_f＝F 裡出現幾次；changed＝改了幾次（含新增與刪除）；rate＝changed／in_f。
    整個 senses 被取代的字、{word,error} 或佔位的字、救援的字不逐欄比，各記一列（in_f 與 changed 都是字數）。"""
    a_by = {e["word"]: e for e in a_entries if isinstance(e, dict)}
    stat, n = {}, dict.fromkeys(SPECIAL_FIELDS, 0)
    for f in f_entries:
        w = f.get("word")
        a = a_by.get(w)
        if w in rescued:
            n["*rescued"] += 1
        elif a is None or is_error_entry(a) or is_error_entry(f):
            n["*placeholder"] += 1
        elif w in replaced:
            n["*senses_replaced"] += 1
        else:
            fa, ff = flatten(a), flatten(f)
            for key in sorted(fa.keys() | ff.keys(), key=lambda k: (k[0] is not None, k[0] or 0, k[1])):
                s = stat.setdefault(key[1], [0, 0])
                if key in ff:
                    s[0] += 1
                if key not in fa or key not in ff or not same(fa[key], ff[key]):
                    s[1] += 1
    rows = []
    for name in sorted(stat, key=lambda k: (k.startswith("senses"), k)):
        in_f, ch = stat[name]
        rows.append([rid, name, in_f, ch, f"{ch / in_f:.4f}" if in_f else ""])
    rows += [[rid, k, n[k], n[k], ""] for k in SPECIAL_FIELDS]
    return rows


def replaced_words(c_rep, c_file, rescued):
    """F 裡整個 senses 被取代的字：apply 的 issue 或 extra 的 path 是 senses（救援的字不算）。照輪次的順序。"""
    out = []
    for r in c_rep.get("rows") or []:
        if r.get("f_status") == "applied" and r.get("path") == "senses":
            out.append(r["word"])
    for x in (c_file.get("extra") if isinstance(c_file, dict) else None) or []:
        if isinstance(x, dict) and x.get("path") == "senses" and isinstance(x.get("word"), str):
            out.append(x["word"])
    return [w for w in dict.fromkeys(out) if w not in rescued]


def emoji_additions(existing_text, f_entries):
    """de_used_emoji.txt 要加的行（4-2）：F 裡有 emoji、清單還沒有的。同一輪兩個字共用時只記第一個。
    比對時不看變體選擇符（U+FE0F），同 de_check_word 讀清單的做法。"""
    have = set()
    for ln in existing_text.splitlines():
        m = re.match(r"^(.+?)\((.*)\)\s*$", ln.strip())
        if m:
            have.add(m.group(1).replace("️", ""))
    add = []
    for e in f_entries:
        em = e.get("emoji") if isinstance(e, dict) else None
        if isinstance(em, str) and em.strip() and em.replace("️", "") not in have:
            have.add(em.replace("️", ""))
            add.append(f"{em}({e['word']})")
    return add


def f_outputs(rid, recs, a_entries, f_entries, c_file, c_rep, f_check, p_check, ctx):
    """F 通過時一次算完（4-1）。回傳 dict：doubts、pending（jsonl 的行）、fields（csv 的行）、f_check_md、stats。"""
    rescue = {"keep_a": list(ctx.get("keep_a") or []), "placeholder_f": list(ctx.get("placeholder_f") or [])}
    rescued = set(rescue["keep_a"]) | set(rescue["placeholder_f"])
    replaced = replaced_words(c_rep, c_file, rescued)
    doubts = doubt_lines(rid, recs, p_check, f_check, c_file)
    pending = pending_lines(rid, recs, a_entries, ctx)
    fields = csv_lines(field_rows(rid, a_entries, f_entries, set(replaced), rescued))
    s, fs = c_rep.get("stats") or {}, f_check.get("stats") or {}
    n_err = sum(1 for e in f_entries if is_error_entry(e))
    n_ph = len(ctx.get("a_cut") or []) + len(ctx.get("a_placeholders") or {}) + len(rescue["placeholder_f"])
    stats = {"c_apply": s.get("apply", 0), "c_skip": s.get("skip", 0), "c_extra": s.get("extra", 0),
             "warn_fix": s.get("warn_fix", 0), "warn_accept": s.get("warn_accept", 0), "senses_replaced": len(replaced),
             "doubts_new": len(doubts), "pending_new": len(pending), "error_words": n_err, "placeholders": n_ph,
             "senses_avg": fs.get("senses_avg"), "meanings_avg": fs.get("meanings_avg")}
    return {"doubts": doubts, "pending": pending, "fields": fields, "stats": stats,
            "f_check_md": f_check_md(rid, c_rep, f_check, rescue, replaced, doubts)}


A_ONLY_BLANK = [c for c in ROUNDS_HEADER if c.endswith(("_B", "_C")) or c.startswith(("b_", "c_", "warn_"))
                or c in ("senses_replaced", "doubts_new", "pending_new", "error_words", "placeholders",
                         "senses_avg", "meanings_avg")]
"""只跑 A 的輪次（D0067 3-1）沒有的欄位：B、C 的派工、逾時、秒數、次數、模型，B 的問題數，C 與 F 的統計。"""


def rounds_row(rid, rs, finished_at, duration_sec, a_only=False):
    """metrics/de_rounds.csv 的一列（4-5）。rs 是 state.json 的 round_stats（過程中累積的數字）。
    a_only：只跑 A 的輪次，B、C 的欄位寫空白。"""
    def per(key):
        d = rs.get(key) or {}
        return [_fmt(d.get(s)) for s in "ABC"]
    b, c, m = rs.get("b") or {}, rs.get("c") or {}, rs.get("models") or {}
    row = [rid, _fmt(rs.get("words")), _fmt(rs.get("started_at")), finished_at, duration_sec]
    row += per("dispatch") + per("timeouts") + per("sec") + per("attempts") + [rs.get("pauses", 0)]
    row += [";".join(rs.get("a_tries") or [])]
    row += [_fmt(b.get(k)) for k in ("b_high", "b_medium", "b_low", "b_uncertain", "b_invalid", "b_conflict")]
    row += [_fmt(c.get(k)) for k in ("c_apply", "c_skip", "c_extra", "warn_fix", "warn_accept", "senses_replaced",
                                     "doubts_new", "pending_new", "error_words", "placeholders",
                                     "senses_avg", "meanings_avg")]
    row += [_fmt(rs.get("a1_band_err")), _fmt(b.get("b_band_issues"))]
    row += [_fmt(m.get(s)) for s in "ABC"]
    assert len(row) == len(ROUNDS_HEADER)
    if a_only:
        row = ["" if h in A_ONLY_BLANK else v for h, v in zip(ROUNDS_HEADER, row)]
    return row
