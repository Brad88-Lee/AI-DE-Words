"""de_issue.py — 第 ② 段的共用核心（沒有命令列）。規格：D0028（含「D0029 的處理」與 D0030 的補定）。

- path 定位與單筆套用（2-1、2-3）
- 單筆 issue 分類的唯一實作（2-2、R03）：B 檔檢查、P 的套用報告、C 的 extra 都用這一支
- B 檔的檔案層級檢查（4-1、R05、R06）與 P 的衝突取捨（3-2）
- 輸出格式（3-4）、型態敏感的相等（R03）、P_CHECK_ID（R08）
- 讀寫的保護（R15）

引用順序（單向）：de_schema ← de_check_word ← de_issue ← de_apply ← de_validate ← de_pcheck
（de_validate c 要重建 P_check，在函式內延後 import de_pcheck，避免循環。）
"""
import copy
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_word as D      # noqa: E402
import de_schema as S          # noqa: E402

LINK_RULES = frozenset(("S6a", "S6b", "S6c", "S6d", "S13a", "S13b"))   # 跨欄位連動：單筆不判（2-2）
PLACEHOLDER_A = "待補：A 檢查未通過"
PLACEHOLDER_CUT = "待補：截斷"
PLACEHOLDER_F = "待補：F 檢查未通過"
MISSING = object()


class Fatal(D.Fatal):
    """用法或環境錯誤（結束碼 2）。"""


class Reject(Exception):
    """上游的資料不合格（D0032 B02、B06）：照樣產出報告，結束碼 1。fail_class 預設 upstream（上一個階段不該放行）。"""

    def __init__(self, rule, msg, fail_class="upstream", word="(整體)", path=""):
        super().__init__(msg)
        self.rule, self.msg, self.fail_class, self.word, self.path = rule, msg, fail_class, word, path


# ---------- JSON：讀、寫、相等 ----------

def read_text(path, what):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise Fatal(f"{what}讀不到：{path}（{e}）")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(f"{what}不是 UTF-8：{e.reason}（第 {e.start} 個位元組）")
    return text[1:] if text.startswith("﻿") else text


def read_bytes(path, what):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as e:
        raise Fatal(f"{what}讀不到：{path}（{e}）")


def strict_load(text):
    """嚴格解析（D0027 第 4 條）。巢狀太深、重複的鍵、NaN、孤立代理字元都當成語法錯誤（ValueError）。"""
    try:
        data = D.loads(text.strip(D.JSON_WS))
    except RecursionError:
        raise ValueError(D.TOO_DEEP)
    try:
        bad = D._unencodable(data)
    except RecursionError:
        raise ValueError(D.TOO_DEEP)
    if bad:
        raise ValueError(D.UNENCODABLE)
    return data


def load_json_file(path, what):
    """讀檔＋嚴格解析。回傳 (資料, 錯誤訊息)；讀不到檔是 Fatal。"""
    try:
        return strict_load(read_text(path, what)), None
    except ValueError as e:
        return None, f"{what}不是合法的 JSON：{D.safe(str(e))[:160]}"


def same(a, b):
    """型態敏感的 JSON 相等：true≠1、1≠1.0；物件不看鍵的順序（R03）。"""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def ok_text(o):
    """所有字串都能編碼成 UTF-8（沒有孤立代理字元），而且巢狀不太深。"""
    try:
        return not D._unencodable(o)
    except RecursionError:
        return False


def write_text(path, text):
    """寫檔一律 UTF-8；遇到無法編碼的字元改用跳脫寫出（R15，保險用）。"""
    with open(path, "w", encoding="utf-8", errors="backslashreplace", newline="\n") as f:
        f.write(text)


def dump(res):
    return D.dump_report(res)


# ---------- 輸出格式（3-4） ----------

def _ordered(d, order):
    out = {k: d[k] for k in order if k in d}
    for k, v in d.items():
        if k not in out:
            out[k] = v
    return out


def order_entry(e):
    if not isinstance(e, dict):
        return e
    if "error" in e and "senses" not in e:
        return _ordered(e, ("word", "error"))
    e = _ordered(e, S.TOP_KEYS)
    if isinstance(e.get("senses"), list):
        ss = []
        for s in e["senses"]:
            if isinstance(s, dict):
                s = _ordered(s, S.sense_key_order(s.get("pos")))
                if isinstance(s.get("forms"), dict):
                    s["forms"] = _ordered(s["forms"], S.FORM_KEYS)
            ss.append(s)
        e["senses"] = ss
    return e


def render_entries(entries):
    """[ 一行、每字一行、] 一行；同輸入逐位元相同。"""
    lines = [json.dumps(order_entry(e), ensure_ascii=False, separators=(",", ":"), allow_nan=False) for e in entries]
    return "[\n" + ",\n".join(lines) + "\n]\n"


def placeholder(word, why):
    return {"word": word, "error": why}


def is_placeholder(e):
    return isinstance(e, dict) and "error" in e


# ---------- 輪次與檢查環境（R02） ----------

class Env:
    """一輪共用的資料：輪次檔、規則、paradigm、索引、各輪 given、emoji 清單，以及原始位元組（算 P_CHECK_ID）。
    第 ② 段的每支命令都要給齊，缺了是用法錯誤。"""

    def __init__(self, round_path, rules_path, paradigm, index, rounds_dir, used_emoji):
        for name, v in (("輪次檔", round_path), ("--paradigm", paradigm), ("--index", index),
                        ("--rounds-dir", rounds_dir), ("--used-emoji", used_emoji)):
            if not v:
                raise Fatal(f"缺 {name}（第 ② 段的命令都要給齊資料檔，R02）")
        self.round_path, self.rules_path = round_path, rules_path
        self.rnd = D.read_json(round_path, "輪次檔")
        if not isinstance(self.rnd, dict) or not isinstance(self.rnd.get("words"), list):
            raise Fatal(f"輪次檔格式不對：{round_path}")
        self.recs = self.rnd["words"]
        self.words = [r["word"] for r in self.recs]
        self.rec = {r["word"]: r for r in self.recs}
        self.seq = {r["word"]: r.get("seq") for r in self.recs}
        self.round_id = self.rnd.get("round")
        self.rules = D.Rules(rules_path)
        self.paradigm = D.load_paradigm(paradigm)
        self.index = D.load_index(index)
        self.given_index = D.load_given_index(rounds_dir)
        self.used_emoji = D.load_used_emoji(used_emoji)
        self._ctx = {}
        self.digest_parts = [("round", read_bytes(round_path, "輪次檔")), ("rules", read_bytes(rules_path, "規則檔")),
                             ("paradigm", read_bytes(paradigm, "paradigm 檔")), ("index", read_bytes(index, "索引檔"))]
        for f in sorted(os.listdir(rounds_dir)):
            if D.ROUND_FILE.match(f):
                self.digest_parts.append(("rounds/" + f, read_bytes(os.path.join(rounds_dir, f), "輪次檔")))
        self.digest_parts.append(("used_emoji", read_bytes(used_emoji, "emoji 清單")))

    def ctx(self, stage, attempt=1):
        key = (stage, attempt)
        if key not in self._ctx:
            self._ctx[key] = D.Ctx(self.rules, stage, attempt, paradigm=self.paradigm, index=self.index,
                                   given_index=self.given_index, used_emoji=self.used_emoji)
        return self._ctx[key]

    def check(self, entries, stage, attempt=1, meta=None):
        return D.check_file(entries, [], self.rnd, self.ctx(stage, attempt),
                            meta or {"whole_ok": True, "error": None, "cut_tail": False, "closable": False})


def p_check_id(env, a_bytes, b_bytes, report_bytes):
    """R08：輪次檔、正規化 A、B 檔、A 回報檔、規則檔、paradigm、索引、各輪輪次檔、emoji 清單的 sha256，再合算一次。"""
    parts = [("round", env.digest_parts[0][1]), ("a", a_bytes), ("b", b_bytes), ("a_report", report_bytes)]
    parts += env.digest_parts[1:]
    h = hashlib.sha256()
    for name, data in parts:
        h.update(f"{name}:{hashlib.sha256(data).hexdigest()}\n".encode("utf-8"))
    return h.hexdigest()[:16]


def load_norm_a(path, env):
    """讀正規化的 A（de_apply norm 的輸出）：要是合法的 JSON 陣列、字與順序和輪次檔相同，
    而且整份再跑一次 A 階段的檢查要 PASS（D0032 B02：norm 拒絕的內容不能從 p、b、c 的入口進來）。不合格丟 Reject。"""
    data, err = load_json_file(path, "正規化的 A ")
    if err:
        raise Reject("U1", err)
    if not isinstance(data, list) or [e.get("word") if isinstance(e, dict) else None for e in data] != env.words:
        raise Reject("U1", "正規化的 A 字與順序和輪次檔不同（要先跑 de_apply norm）")
    res = env.check(data, "A")
    if res["gate"] != "PASS":
        e = res["errors"][0]
        raise Reject("U1", f"正規化的 A 沒有通過 A 檢查（{e['rule']} {e['word']} {e['path']}；共 {len(res['errors'])} 個 ERROR）",
                     word=e["word"], path=e["path"])
    return data


# ---------- path 定位與單筆套用 ----------

def locate(entry, parsed, rec):
    """這個 path 在這個字上能不能用。回傳 None（可以）或原因字串（單筆 invalid）。"""
    kind = parsed[0]
    if kind in ("given", "given_form"):
        given = rec.get("given") or {}
        if kind == "given":
            return None if parsed[1] in given else f"given 沒有 {parsed[1]} 這一格"
        forms = given.get("forms") or {}
        return None if isinstance(forms, dict) and parsed[1] in forms else f"given.forms 沒有 {parsed[1]} 這一格"
    if is_placeholder(entry):
        return "這個字是 {word,error}（佔位或 A 無法處理），不能有修改"
    if kind in ("top", "senses"):
        return None
    senses = entry.get("senses")
    i, key = parsed[1], parsed[2]
    if not isinstance(senses, list) or i >= len(senses) or not isinstance(senses[i], dict):
        return f"senses[{i}] 不存在（新增義項要用 path: senses）"
    s = senses[i]
    pos = s.get("pos")
    if pos not in S.POS:
        return f"senses[{i}] 的詞性不合法，只能用 path: senses 整個修"
    allowed = S.allowed_sense_keys(pos)[1]
    if kind == "sense":
        if key == "pos":
            return "改詞性要用 path: senses"
        if key == "forms":
            return "forms 要一格一格改（senses[i].forms.pret），不能整個物件改"
        if key not in allowed:
            return f"{key} 不是 {pos} 允許的鍵"
        return None
    # form
    if "forms" not in allowed:
        return f"{pos} 義項沒有 forms"
    if not isinstance(s.get("forms"), dict):
        return f"senses[{i}].forms 不是物件，只能用 path: senses 整個修"
    return None


def set_value(entry, parsed, value):
    """把值套到 entry（原地修改）。null 的意思照 2-3。回傳原因字串（不能套）或 None。"""
    kind = parsed[0]
    if kind == "top":
        entry[parsed[1]] = value
        return None
    if kind == "senses":
        if value is None:
            return "senses 不能設成 null"
        entry["senses"] = copy.deepcopy(value)
        return None
    s = entry["senses"][parsed[1]]
    if kind == "form":
        s["forms"][parsed[2]] = value
        return None
    key = parsed[2]
    required = S.allowed_sense_keys(s.get("pos"))[0]
    if value is None or (value is False and key in S.BOOL_KEYS):
        if key in required:
            s[key] = None                 # 必有鍵設成 null；不能為 null 的（zh、gender、case…）由試套用的檢查擋下
        else:
            s.pop(key, None)              # 選填鍵：刪除
        return None
    s[key] = copy.deepcopy(value)
    return None


def _in_scope(fpath, parsed):
    """一筆發現的 path 是不是落在被改的這一格（含它底下的診斷 path）。"""
    kind = parsed[0]
    if kind == "top":
        target = parsed[1]
    elif kind == "senses":
        target = "senses"
    elif kind == "sense":
        target = f"senses[{parsed[1]}].{parsed[2]}"
    else:
        target = f"senses[{parsed[1]}].forms.{parsed[2]}"
    return fpath == target or fpath.startswith(target + ".") or fpath.startswith(target + "[")


def _findings(env, entry, rec, idx):
    """在 F 階段的等級下檢查一個詞條；回傳 (findings, x0)。"""
    rep = D.Report(env.ctx("F"))
    try:
        D.check_entry(rep, idx, copy.deepcopy(entry), rec)
    except Exception as ex:                                     # noqa: BLE001
        return [], f"X0：檢查程式內部錯誤 {type(ex).__name__}（{D.safe(str(ex))[:60]}）"
    return rep.findings, None


def trial(env, entry, parsed, value, word):
    """單筆試套用（2-2、R03）。回傳 dict：status＝valid／noop／invalid，reason，breaks_lock，new（套用後的詞條）。"""
    if not ok_text(value):
        return {"status": "invalid", "reason": "值含無法編碼的字元或巢狀太深"}
    new = copy.deepcopy(entry)
    why = set_value(new, parsed, value)
    if why:
        return {"status": "invalid", "reason": why}
    if same(new, entry):
        return {"status": "noop", "reason": "與現值相同（或要刪除的鍵本來就沒有）", "new": new}
    rec, idx = env.rec[word], env.words.index(word)
    after, x0 = _findings(env, new, rec, idx)
    if x0:
        return {"status": "invalid", "reason": x0}
    before, x0b = _findings(env, entry, rec, idx)
    whole = parsed[0] == "senses"
    bad = []
    for f in after:
        if f["level"] != "ERROR" or f["rule"] == "L":
            continue
        if whole:
            if f["path"].startswith("senses"):
                bad.append(f)
        elif f["rule"] not in LINK_RULES and _in_scope(f["path"], parsed):
            bad.append(f)
    if bad:
        f = bad[0]
        return {"status": "invalid", "reason": f"套用後 {f['rule']}（{f['path']}）：{D.safe(f['msg'])[:80]}"}
    lock_before = {f["path"] for f in before if f["rule"] == "L" and f["level"] == "ERROR"}
    lock_after = {f["path"] for f in after if f["rule"] == "L" and f["level"] == "ERROR"}
    return {"status": "valid", "reason": "", "breaks_lock": bool(lock_after - lock_before), "new": new}


def overlap(p, q):
    """兩個 path 相同或重疊（一個是 senses、另一個在 senses 底下）。"""
    return p == q or (p == "senses" and q.startswith("senses[")) or (q == "senses" and p.startswith("senses["))


# ---------- B 檔 ----------

def _str_ok(v):
    return isinstance(v, str) and ok_text(v)


def classify_row(env, a_by_word, n, row):
    """單筆 issue → 分類結果（不含衝突取捨）。key＝(word, path, type) 或 None（組不出識別鍵）。"""
    out = {"n": n, "key": None, "word": "(整體)", "path": "", "type": None, "severity": None,
           "status": "invalid", "reason": "", "breaks_lock": False}
    if not isinstance(row, dict):
        out["reason"] = "issue 不是物件"
        return out
    w, p, t = row.get("word"), row.get("path"), row.get("type")
    if _str_ok(w):
        out["word"] = w
    if _str_ok(p):
        out["path"] = p
    if not (_str_ok(w) and _str_ok(p) and _str_ok(t)):
        out["reason"] = "word、path、type 要是字串"
        return out
    out["key"] = (w, p, t)
    out["type"] = t
    sev = row.get("severity")
    out["severity"] = sev if _str_ok(sev) else None
    if not ok_text(row):
        out["reason"] = "含無法編碼的字元"
        return out
    if t not in S.ISSUE_TYPES:
        out["reason"] = f"type 不在 26 種：{D.safe(t)[:40]}"
        return out
    if sev not in S.SEVERITIES:
        out["reason"] = f"severity 不合法：{D.safe(str(sev))[:20]}"
        return out
    if "fix" not in row:
        out["reason"] = "缺 fix"
        return out
    if w not in env.rec:
        out["reason"] = "word 不在這一輪"
        return out
    parsed = S.parse_path(p)
    if parsed is None:
        out["reason"] = "path 不合語法（2-1）"
        return out
    is_given = parsed[0] in ("given", "given_form")
    if (t == S.GIVEN_TYPE) != is_given:
        out["reason"] = "given_doubt 只能配 given.*，given.* 也只能配 given_doubt（2-4）"
        return out
    if (p == "senses") != (t in S.SENSES_TYPES):
        out["reason"] = "path: senses 只能配 sense_structure、pos_wrong、pos_missing，這三類也只能用 path: senses（2-4）"
        return out
    why = locate(a_by_word[w], parsed, env.rec[w])
    if why:
        out["reason"] = why
        return out
    if is_given:
        out["status"] = "given"
        return out
    if sev == "uncertain":
        out["status"] = "uncertain"
        out["uncertain_fix"] = row["fix"] is not None
        return out
    r = trial(env, a_by_word[w], parsed, row["fix"], w)
    out["status"], out["reason"] = r["status"], r["reason"]
    out["breaks_lock"] = r.get("breaks_lock", False)
    return out


def _file_err(errs, rid, msg, word="(整體)", path=""):
    errs.append({"rule": rid, "word": word, "path": path, "msg": msg})


def check_b(env, a_entries, b):
    """B 檔：回傳 {file_errors, rows, warns, self_fail}。file_errors 非空＝B 整份失敗（4-1、4-2、R05、R06）。"""
    errs, warns = [], []
    a_by_word = {e["word"]: e for e in a_entries}
    if not isinstance(b, dict):
        _file_err(errs, "B2", "B 檔不是 JSON 物件")
        return {"file_errors": errs, "rows": [], "warns": warns, "self_fail": False}
    for k in ("batch", "checked", "reviewed", "gate", "issues"):
        if k not in b:
            _file_err(errs, "B2", f"缺頂層欄位 {k}")
    self_fail = False
    if "batch" in b and not (isinstance(b["batch"], str) and b["batch"] == env.round_id):
        _file_err(errs, "B3", f"batch 應為 {env.round_id}")
    if "gate" in b:
        g = b["gate"]
        if not isinstance(g, dict) or not isinstance(g.get("pass"), bool):
            _file_err(errs, "B4", "gate 要是物件，gate.pass 要是 true 或 false")
        elif g["pass"] is False:
            self_fail = True
            _file_err(errs, "B5", "B 自報 gate.pass: false")
    if "checked" in b:
        c = b["checked"]
        if type(c) is not int or c != len(env.words):
            _file_err(errs, "B6", f"checked 要是整數 {len(env.words)}")
    if "reviewed" in b:
        r = b["reviewed"]
        if not (isinstance(r, list) and all(isinstance(x, str) for x in r)) or r != env.words:
            _file_err(errs, "B7", "reviewed 要是字串陣列，字與順序和輪次檔相同")
    rows = []
    if "issues" in b:
        if not isinstance(b["issues"], list):
            _file_err(errs, "B8", "issues 不是陣列")
        else:
            rows = [classify_row(env, a_by_word, n, row) for n, row in enumerate(b["issues"])]
    seen = {}
    for r in rows:
        if r["key"] is None:
            continue
        if r["key"] in seen:
            _file_err(errs, "B9", f"word＋path＋type 重複：第 {seen[r['key']]} 與第 {r['n']} 筆", r["word"], r["path"])
        else:
            seen[r["key"]] = r["n"]
    cand = [r for r in rows if r["status"] in ("valid", "noop")]
    for w in sorted({r["word"] for r in cand if r["path"] == "senses"}):
        if any(r["word"] == w and r["path"].startswith("senses[") for r in cand):
            _file_err(errs, "B10", "同一字同時有 senses 與 senses[…] 的修改（只算有效、非 uncertain）", w, "senses")
    for r in rows:
        if r["status"] == "noop":
            warns.append({"rule": "BW1", "word": r["word"], "path": r["path"], "msg": r["reason"]})
        if r.get("breaks_lock"):
            warns.append({"rule": "BW2", "word": r["word"], "path": r["path"], "msg": "單筆套用後會破壞鎖定（P 照套，F 才擋）"})
        if r.get("uncertain_fix"):
            warns.append({"rule": "BW4", "word": r["word"], "path": r["path"], "msg": "uncertain 但 fix 不是 null（不套用）"})
    if isinstance(b.get("issues"), list) and not b["issues"]:
        warns.append({"rule": "BW3", "word": "(整體)", "path": "", "msg": "整輪 0 筆 issue"})
    return {"file_errors": errs, "rows": rows, "warns": warns, "self_fail": self_fail}


def choose_p(rows):
    """3-2：候選＝valid 或 noop；同一字同一 path 取嚴重度高的、同級取先出現的，其餘 conflict。回傳被選的 n 集合。"""
    best = {}
    for r in rows:
        if r["status"] not in ("valid", "noop"):
            continue
        k = (r["word"], r["path"])
        if k not in best or S.SEV_RANK[r["severity"]] > S.SEV_RANK[best[k]["severity"]]:
            best[k] = r
    chosen = {r["n"] for r in best.values()}
    for r in rows:
        if r["status"] in ("valid", "noop") and r["n"] not in chosen:
            r["status"], r["reason"] = "conflict", "同一 path 有嚴重度較高或較早的建議"
    return chosen


def apply_rows(env, a_entries, b_issues, ns):
    """把指定的 issue（依 B 的順序）套到正規化 A 的複本。回傳 (entries, 失敗清單)。"""
    out = [copy.deepcopy(e) for e in a_entries]
    by_word = {e["word"]: e for e in out}
    failed = []
    for n in sorted(ns):
        row = b_issues[n]
        parsed = S.parse_path(row["path"])
        e = by_word[row["word"]]
        why = locate(e, parsed, env.rec[row["word"]]) or set_value(e, parsed, row["fix"])
        if why:
            failed.append((n, why))
    return out, failed


def senses_source(rows, ns):
    """{字: 套用的 senses issue 的 n}（3-3、R09 用）。"""
    return {r["word"]: r["n"] for r in rows if r["n"] in ns and r["path"] == "senses"}


def build_p(env, a_entries, b):
    """B 檔通過時產生 P。回傳 (P entries, 檢查結果 dict)。B 檔有檔案層級錯誤時 P 是 None。"""
    res = check_b(env, a_entries, b)
    if res["file_errors"]:
        return None, res
    chosen = choose_p(res["rows"])
    p, failed = apply_rows(env, a_entries, b["issues"], chosen)
    for n, why in failed:                                  # 理論上不會發生（每筆都試套用過）；保險
        res["rows"][n]["status"], res["rows"][n]["reason"] = "invalid", f"套用時失敗：{why}"
    for r in res["rows"]:
        if r["n"] in chosen and r["status"] == "valid":
            r["status"] = "applied"
    res["chosen"] = sorted(chosen)
    return p, res


def row_public(r):
    o = {k: r[k] for k in ("n", "word", "path", "type", "severity", "status", "reason")}
    o["word"], o["path"], o["reason"] = D.safe(o["word"]), D.safe(o["path"]), D.safe(o["reason"])
    if r.get("breaks_lock"):
        o["breaks_lock"] = True
    return o


def counts(rows):
    c = {}
    for r in rows:
        c[r["status"]] = c.get(r["status"], 0) + 1
    return dict(sorted(c.items()))


# ---------- 命令列共用 ----------

def add_env_args(ap):
    ap.add_argument("--rules", default=os.path.join(D.HERE, "de_check_rules.json"))
    ap.add_argument("--paradigm")
    ap.add_argument("--index")
    ap.add_argument("--rounds-dir")
    ap.add_argument("--used-emoji")
    ap.add_argument("--json", dest="jsonout")
    ap.add_argument("--out")


def env_from(args):
    return Env(args.round, args.rules, args.paradigm, args.index, args.rounds_dir, args.used_emoji)


def run_main(fn, argv, tool):
    """命令列的外框（R15）：用法錯誤、環境錯誤、程式內部錯誤都不出現 traceback；結束碼 2。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        return fn(argv)
    except SystemExit as e:                                    # argparse 的用法錯誤
        return 2 if e.code not in (0, None) else 0
    except D.Fatal as e:
        print(f"[{tool}] {D.safe(str(e))}", file=sys.stderr)
        return 2
    except Exception as e:                                     # noqa: BLE001
        print(f"[{tool}] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{D.safe(str(e))[:200]}", file=sys.stderr)
        return 2


def guard(args, env, tool, cmd, fn):
    """執行 fn()（回傳結束碼）；上游資料不合格（Reject）時照樣產出報告、結束碼 1（D0032 B06）。"""
    try:
        return fn()
    except Reject as e:
        res = {"tool": tool, "cmd": cmd, "round": env.round_id if env else None, "ok": False, "fail_class": e.fail_class,
               "errors": [{"rule": e.rule, "word": D.safe(e.word), "path": D.safe(e.path), "msg": D.safe(e.msg)}],
               "warns": []}
        res["signature"] = D.signature(res["errors"])
        md = f"# {tool} {cmd}：拒絕（{e.fail_class}）\n\n- ERROR {e.rule} {D.safe(e.word)} {D.safe(e.path)}：{D.safe(e.msg)}\n"
        return finish(res, args, md, 1, tool)


def finish(res, args, md, code, tool):
    """寫 --json 與 --out、印摘要。報告寫不出來：stderr 最小診斷、結束碼 2。"""
    res.setdefault("signature", D.signature(res.get("errors") or []))
    try:
        if getattr(args, "jsonout", None):
            write_text(args.jsonout, dump(res))
        if getattr(args, "out", None):
            write_text(args.out, md)
    except OSError as e:
        print(f"[{tool}] 報告寫不出來：{D.safe(str(e))}；結果 ok={res.get('ok')} fail_class={res.get('fail_class')}",
              file=sys.stderr)
        return 2
    print(md if len(md) < 6000 else md[:6000] + "\n…（完整內容見 --out）")
    return code
