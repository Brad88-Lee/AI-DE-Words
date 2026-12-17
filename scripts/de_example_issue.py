#!/usr/bin/env python3
"""de_example_issue.py — 例句管線（輪次前綴 E）的 B、C 收件：B 檔驗證、P 與 P_check、C 的決定檔驗證與 F（例句管線第 3b 步）。

用法（總管在收件時呼叫；AI 交付前自檢也可以照抄）：
  python3 -I de_example_issue.py b <A.json> <B.json> <輪次檔.json> [--json 結果.json] [--out 報告.md]
  python3 -I de_example_issue.py p <A.json> <B.json> <輪次檔.json> --report-a <A 回報檔> --a-attempt N
          --accepted-dir word/ --out-p <P.json> [輪次核對參數] [--json P_check.json] [--out P_check.md]
  python3 -I de_example_issue.py pverify <A.json> <B.json> <輪次檔.json> --report-a <A 回報檔> --a-attempt N
          --accepted-dir word/ --p <P.json> --p-check <P_check.json> --p-check-md <P_check.md> [輪次核對參數]
  python3 -I de_example_issue.py c <A.json> <B.json> <C.json> <輪次檔.json> --report-a <A 回報檔> --a-attempt N
          --p <P.json> --p-check <P_check.json> --accepted-dir word/ --out-f <F.json> [輪次核對參數] [--json 結果.json] [--out 報告.md]
  輪次核對參數同 de_check_example.py（--final、--index、--manifest、--source-commit、--expect-round、--expect-batch）：
  p、pverify、c 一律照 check 的規則重讀輪次檔（位元組只讀一次）；總管一律給齊。
  pverify（D0221 BC01）：用同一套程式從 A、B、A 回報檔、輪次檔、已收的 F 重算 P、P_check（JSON 與 Markdown），和 main 上的
  逐位元組比對。總管在 C 的派工前與收件時、任何會扣次數的判斷之前呼叫；不同 → 結束碼 1（上游被改過，停批、不扣次數）。

規格：D0206 第五、六節（B、C）＋D0208 第三節 R07、R08、R12＋D0218 第二節第 1 題。和單字管線的關係：只用 de_check_word 的
通用工具（嚴格 JSON、簽章、寫檔）與 de_check_example 的輪次檔、規則、D 檢查；不碰單字的詞形、鎖定值、疑義、emoji。

座標（R08）：B、C 的 path 一律以「原 A」的座標解讀——senses[k] 的 k 是 A 裡 senses 陣列的位置，examples[j] 是那個義項的第 j 句。
  path 只有兩種：senses[k].examples[j]（整句：fix 是一個完整的例句物件）、senses[k].examples（整個陣列：fix 是完整的新陣列）。
  不能只改一句的單一欄位（de、form、lemmas 互相牽動）。同一個義項的整陣列補丁和單句補丁不能同時套。

B 檔（word/<輪次>B.json，只有一個 JSON 物件）：
  {"round":"E####","a_sha256":"…","checked":句數,"reviewed":[[字,k,j],…],"gate":{"pass":true|false,"reason":"…"},"issues":[…]}
  - a_sha256：B 審的那一份 word/<輪次>A.json 原始位元組的 sha256（64 碼小寫；D0221 BC02：同座標、不同內容不算審過）。
  - reviewed：A 的每一句恰好一筆、照 A 的順序（逐句覆蓋可驗，R12）；字是字串、k、j 是整數（true／false、1.0 不算，BC10）；
    checked＝A 的總句數。
  - issue：{"word","path","type","severity","fix","reason"}，type 是 zh_wrong 時可以多一個 "sub"（meaning、person、term、fluency）。
    type：de_grammar、de_unnatural、zh_wrong、sense_mismatch、m_wrong、form_wrong、lemma_wrong、too_hard、content、other（D0208）。
    severity：high、medium、low、uncertain；uncertain 的 fix 是 null，其他的 fix 不能是 null。word＋path＋type 不重複。
  - 檔案層級的錯（鍵、型別、覆蓋、path 寫法與範圍、重複）→ fail_class file（B 失敗）。fix 的內容不合例句的格式 → 那一筆 invalid（不套用）。
    整陣列的 fix 只用在牽動多句的修改（D0206 第五節、D0221 BC09）：和 A 相比只改了一句（或沒改）的整陣列 → invalid（單句請用單句 path）。
  - 錯誤的 path 欄位標出是哪一處（checked、reviewed、gate、issues[n]…），簽章才分得出不同的錯（BC08）。
p、pverify、c 都核對 A 回報檔的 ROUND、STAGE、BATCH、ATTEMPT 和這一輪、--a-attempt 相同（BC02）；不同是環境錯誤（上游）。
P（word/<輪次>P.json）＝A＋B 全部有效、非 uncertain、和 A 不同的建議。同一句只套最嚴重、最先出現的一筆；同一個義項的整陣列與單句
  互斥：整陣列那一筆比這個義項所有的單句都嚴重（同等時先出現）才套整陣列，否則套單句。其餘標 conflict。
P_check（word_log/<輪次>P_check.json／.md）：issue 的狀態（applied、conflict、invalid、uncertain、noop）、P 的 D 檢查（stage P，
  帶已收的 F）的 ERROR（e###，F 會擋）與 WARN（w###；respond 的要 C 回應）。P_CHECK_ID 綁 A、B、A 回報檔、輪次檔的位元組、
  規則與正規化版本、已收的 F（檔名與 sha256；R08）。
C 的決定檔（word/<輪次>C.json，只有一個 JSON 物件，頂層剛好五個鍵）：
  {"p_check_id":"…","decisions":[{"word","path","type","action":"apply|skip","reason"}],"extra":[{"word","path","value","reason"}],
   "doubt_views":[],"warn_views":[{"id":"w001","view":"fix|accept","reason"}]}
  - B 的每一筆 issue 恰好一筆決定（word＋path＋type 對應）；只有 applied、conflict 的能 apply。同一句最多一筆 apply；
    同一個義項不能同時 apply 整陣列與單句。
  - extra：path 寫法同 B；value 是完整的例句物件或陣列。不能和同一個字 apply 的 path 重疊，extra 彼此也不能重疊。
    C 要改 B 的修句：skip 那一筆、用一筆完整的 extra。
  - doubt_views：例句沒有鎖定值，保留這個鍵、一定是空陣列（R08）。
  - warn_views（D0221 BC03：依 F 的實際檢查驗處理結果；c 自己對 F 跑一次 D 檢查 stage F，帶已收的 F）：
    · {"id","view","reason"}：P_check 每一筆 respond 的 WARN 恰好一筆。同一個問題＝規則、字、path、訊息都相同。
      fix＝F 已經沒有這個問題；accept＝F 仍有這個問題、保留風險，reason 寫理由（句子可以因為別的決定改過）。
    · {"rule","word","path","view":"accept","reason"}：F 有、P 沒有的 respond WARN（C 的 apply、skip、extra 帶進來的，
      包括 skip 讓 A 的舊問題回來）每一組（規則＋字＋path）恰好一筆，只能 accept；不想接受就改決定，讓 F 沒有它。
    · 不必回應的統計類 WARN（如 E10w）不用寫。id 一定是字串（BC05）。
  F＝A＋apply 的 B 的 fix＋extra（R08：F 不是從 P 改的）。F 的 ERROR 由總管另外跑 de_check_example.py check --stage F 判。
  fail_class：stale（上游都對、p_check_id 卻不是這一份 P_check 的：重新喚醒、不計次數）、structure（決定檔本身錯）；
  main 上的 P、P_check 和重算的不同（BC01）→ p_mismatch（總管停止：上游被改過、不扣次數）。

結束碼：0＝通過（p 一律是 0：只產生報告）；1＝失敗（看 fail_class）；2＝用法或環境錯誤（讀不到檔、A 或輪次檔壞了、身分或來源對不上）。
"""
import argparse
import copy
import hashlib
import json
import os
import re
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_example as E   # noqa: E402
import de_check_word as W      # noqa: E402
from de_validate import parse_report   # noqa: E402  回報檔的檔頭解析（同 de_example_report）

HERE = os.path.dirname(os.path.abspath(__file__))
Fatal = W.Fatal
TOOL = "de_example_issue"
PCHECK_VERSION = 1
HEX64 = re.compile(r"[0-9a-f]{64}")
TYPES = ("de_grammar", "de_unnatural", "zh_wrong", "sense_mismatch", "m_wrong", "form_wrong", "lemma_wrong", "too_hard",
         "content", "other")
ZH_SUB = ("meaning", "person", "term", "fluency")
SEVERITY = ("high", "medium", "low", "uncertain")
RANK = {"high": 3, "medium": 2, "low": 1}
B_KEYS = ("round", "a_sha256", "checked", "reviewed", "gate", "issues")
ISSUE_KEYS = {"word", "path", "type", "severity", "fix", "reason"}
C_KEYS = ("p_check_id", "decisions", "extra", "doubt_views", "warn_views")
DECISION_KEYS = {"word", "path", "type", "action", "reason"}
EXTRA_KEYS = {"word", "path", "value", "reason"}
VIEW_KEYS = {"id", "view", "reason"}
NEW_VIEW_KEYS = {"rule", "word", "path", "view", "reason"}       # F 有、P 沒有的 respond WARN（BC03）
PATH_RE = re.compile(r"senses\[(0|[1-9][0-9]{0,2})\]\.examples(?:\[(0|[1-9][0-9]{0,2})\])?")


# ---------- 讀檔 ----------

def read_object(path, what):
    """嚴格讀一個 JSON 物件。回傳 (資料或 None, 原始位元組, 錯誤訊息或 None)。讀不到檔是 Fatal。"""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as ex:
        raise Fatal(f"{what}讀不到：{path}（{ex.strerror}）")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, raw, "不是 UTF-8"
    if text.startswith("\ufeff"):
        return None, raw, "開頭有 BOM"
    try:
        data = W.loads(text)
    except Exception as ex:                                   # 嚴格解析器的各種錯誤
        return None, raw, f"不是嚴格的 JSON（{type(ex).__name__}：{W.safe(str(ex))[:60]}）"
    if not isinstance(data, dict):
        return None, raw, "最外層不是物件"
    if W._unencodable(data):
        return None, raw, "含無法編碼的字元"
    return data, raw, None


def read_bytes(path, what):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as ex:
        raise Fatal(f"{what}讀不到：{path}（{ex.strerror}）")


def load_a(path, rnd):
    """main 上的 A（已經通過 A 的檢查）。這裡只再確認形狀對得上輪次檔；不對是環境錯誤（上游被改過）。回傳 (entries, raw)。"""
    data, err = E.read_strict_array(path, "A")
    if err:
        raise Fatal(f"A 不是合法的陣列：{err}")
    raw = read_bytes(path, "A")
    words = [r["word"] for r in rnd["words"]]
    ok = len(data) == len(words)
    for e, r in zip(data, rnd["words"]) if ok else ():
        ok = (isinstance(e, dict) and set(e) == {"word", "senses"} and e["word"] == r["word"]
              and isinstance(e["senses"], list) and len(e["senses"]) == len(r["senses"])
              and all(isinstance(s, dict) and isinstance(s.get("examples"), list) and s["examples"] for s in e["senses"]))
        if not ok:
            break
    if not ok:
        raise Fatal("A 和輪次檔的字或義項對不上（main 上的 A 應該已經通過 A 檢查；上游被改過）")
    return data, raw


def load_round(args, rules):
    ns = SimpleNamespace(round=args.round, final=args.final, index=args.index, manifest=args.manifest,
                         source_commit=args.source_commit, expect_round=args.expect_round, expect_batch=args.expect_batch)
    try:
        rnd, _done = E.load_round(ns, rules)
    except E.S.Mismatch as e:
        raise Fatal(f"輪次檔的身分、來源或清冊對不上：{'；'.join(e.msgs)[:300]}")
    return rnd, read_bytes(args.round, "輪次檔")


def accepted_snapshot(folder, current):
    """已收的 F（略過這一輪）：[[檔名, sha256], …]，照檔名排序。P_CHECK_ID 要綁它（R08）。"""
    if not folder or not os.path.isdir(folder):
        raise Fatal(f"--accepted-dir 不是資料夾：{folder!r}")
    out = []
    for f in sorted(os.listdir(folder)):
        m = E.ACCEPTED_F.fullmatch(f)
        if m and m.group(1) != current:
            out.append([f, hashlib.sha256(read_bytes(os.path.join(folder, f), "已收的 F")).hexdigest()])
    return out


def check_a_report(rep_raw, rnd, a_attempt):
    """A 回報檔的身分要和這一輪、--a-attempt 相同（D0221 BC02）：P_CHECK_ID 綁的是這一份回報檔，--a-attempt 不能和它說的不同。"""
    try:
        fields, dups, _ = parse_report(rep_raw.decode("utf-8"))
    except UnicodeDecodeError:
        raise Fatal("A 的回報檔不是 UTF-8（上游被改過）")
    want = {"ROUND": rnd["round"], "STAGE": "A", "BATCH": rnd["batch_id"], "ATTEMPT": str(a_attempt)}
    bad = [k for k, v in want.items() if k in dups or str(fields.get(k, "")).strip() != v]
    if bad:
        raise Fatal(f"A 的回報檔的 {'、'.join(bad)} 和這一輪（{rnd['round']}、A、{rnd['batch_id']}、attempt {a_attempt}）不同（上游被改過）")


def render_entries(entries):
    """A、P、F 共用的寫法：一個字一行。"""
    return "[\n" + ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in entries) + "\n]\n"


# ---------- path ----------

def parse_path(path):
    """回傳 (k, j)；j 是 None 表示整個陣列。不合寫法回傳 None。"""
    if not isinstance(path, str):
        return None
    m = PATH_RE.fullmatch(path)
    if not m:
        return None
    return int(m.group(1)), (int(m.group(2)) if m.group(2) is not None else None)


def overlap(p, q):
    """同一個字的兩個座標重疊：同一句，或同一個義項而其中一個是整陣列。"""
    return p[0] == q[0] and (p[1] is None or q[1] is None or p[1] == q[1])


def locate(entries):
    return {e["word"]: e for e in entries}


def get_at(entry, pos):
    k, j = pos
    exs = entry["senses"][k]["examples"]
    return exs if j is None else exs[j]


def set_at(entry, pos, value):
    k, j = pos
    if j is None:
        entry["senses"][k]["examples"] = copy.deepcopy(value)
    else:
        entry["senses"][k]["examples"][j] = copy.deepcopy(value)


def in_range(entry, pos):
    k, j = pos
    if k >= len(entry["senses"]):
        return False
    return j is None or j < len(entry["senses"][k]["examples"])


def value_problem(value, pos, sense_n):
    """fix 或 extra 的值合不合例句的格式（只驗形狀；內容由 F 的 D 檢查判）。回傳問題或 None。"""
    def one(x):
        c, d = E.example_shape(x)
        return (c + d)[0] if c or d else None
    if pos[1] is None:
        if not isinstance(value, list) or not value:
            return "整個陣列的值要是例句物件的非空陣列"
        if len(value) != sense_n:
            return f"整個陣列要剛好 {sense_n} 句（輪次檔的 n），寫了 {len(value)} 句"
        for j, x in enumerate(value):
            why = one(x)
            if why:
                return f"[{j}] {why}"
        return None
    if not isinstance(value, dict):
        return "整句的值要是一個例句物件"
    return one(value)


def _str_ok(s):
    return isinstance(s, str) and s.strip() != ""


def _e(lst, rule, msg, word="(整體)", path=""):
    lst.append({"rule": rule, "word": W.safe(word), "path": W.safe(path), "msg": W.safe(msg)})


# ---------- b：B 檔驗證 ----------

def _triple_ok(x):
    """reviewed 的一筆：[字串, 整數, 整數]（bool、浮點數不算；D0221 BC10）。"""
    return (isinstance(x, list) and len(x) == 3 and isinstance(x[0], str)
            and type(x[1]) is int and type(x[2]) is int and x[1] >= 0 and x[2] >= 0)


def check_b(rid, a_entries, a_sha, b, b_err):
    """回傳 (errors, issues)：errors 是檔案層級的錯；issues 是 [(n, issue)]（結構都過了的才有）。
    a_sha：main 上 A 原始位元組的 sha256（B 檔的 a_sha256 要相同，BC02）。
    每個錯的 path 標出是哪一處（BC08：簽章用規則＋字＋path，同一條規則的不同錯要分得出來）。"""
    errors = []
    if b_err:
        _e(errors, "B1", f"B 檔不是一個合法的 JSON 物件：{b_err}", path="(檔案)")
        return errors, []
    if set(b) != set(B_KEYS):
        miss, extra = sorted(set(B_KEYS) - set(b)), sorted(set(b) - set(B_KEYS))
        _e(errors, "B1", "頂層的鍵要剛好是 " + "、".join(B_KEYS) + (f"；缺 {miss}" if miss else "") + (f"；多了 {extra}" if extra else ""),
           path="(頂層)")
        return errors, []
    if b["round"] != rid:
        _e(errors, "B1", f"round 應為 {rid}，寫的是 {W.safe(str(b['round']))[:20]}", path="round")
    if not (isinstance(b["a_sha256"], str) and HEX64.fullmatch(b["a_sha256"])):
        _e(errors, "B1", "a_sha256 要是 64 碼小寫十六進位（B 審的那一份 A 的 sha256）", path="a_sha256")
    elif b["a_sha256"] != a_sha:
        _e(errors, "B1", f"a_sha256 不是 main 上這一份 A 的（B 審的不是這一版 A；應為 {a_sha}）", path="a_sha256")
    sent = [[e["word"], k, j] for e in a_entries for k, s in enumerate(e["senses"]) for j in range(len(s["examples"]))]
    if not E._is_int(b["checked"]) or b["checked"] != len(sent):
        _e(errors, "B2", f"checked 要是 A 的總句數 {len(sent)}，寫的是 {W.safe(str(b['checked']))[:20]}", path="checked")
    rv = b["reviewed"]
    if not isinstance(rv, list):
        _e(errors, "B2", "reviewed 要是陣列：A 的每一句恰好一筆 [字, k, j]、照 A 的順序（逐句覆蓋，R12）", path="reviewed")
    else:
        bad_type = next((n for n, x in enumerate(rv) if not _triple_ok(x)), None)
        if bad_type is not None:
            _e(errors, "B2", f"reviewed[{bad_type}] 要是 [字串, 整數, 整數]（true／false、1.0 不算）", path="reviewed(型別)")
        elif rv != sent:
            miss = [x for x in sent if x not in rv]
            if miss:
                _e(errors, "B2", f"reviewed 少了句子（{len(rv)} 筆；A 有 {len(sent)} 句），第一個沒列的是 {miss[0]}",
                   word=miss[0][0], path=f"reviewed(缺)senses[{miss[0][1]}].examples[{miss[0][2]}]")
            elif len(rv) != len(sent):
                _e(errors, "B2", f"reviewed 有重複或多出 A 沒有的句子（{len(rv)} 筆；A 有 {len(sent)} 句）", path="reviewed(多)")
            else:
                _e(errors, "B2", "reviewed 的順序要照 A 的順序", path="reviewed(順序)")
    g = b["gate"]
    if not (isinstance(g, dict) and set(g) == {"pass", "reason"} and isinstance(g["pass"], bool) and isinstance(g["reason"], str)):
        _e(errors, "B3", "gate 要是 {pass: true|false, reason: 字串}", path="gate")
    elif not g["pass"]:
        _e(errors, "B3", f"B 自報沒做完（gate.pass 是 false）：{W.safe(g['reason'])[:120]}", path="gate.pass")
    iss = b["issues"]
    if not isinstance(iss, list):
        _e(errors, "B4", "issues 要是陣列", path="issues")
        return errors, []
    by_word = locate(a_entries)
    good, seen = [], set()
    for n, x in enumerate(iss):
        where = f"issues[{n}]"
        if not isinstance(x, dict):
            _e(errors, "B4", f"{where} 不是物件", path=where)
            continue
        keys = set(x)
        allowed = ISSUE_KEYS | ({"sub"} if x.get("type") == "zh_wrong" else set())
        if not ISSUE_KEYS <= keys or not keys <= allowed:
            _e(errors, "B4", f"{where} 的鍵要是 {'、'.join(sorted(ISSUE_KEYS))}（zh_wrong 可以多一個 sub）：寫的是 {sorted(keys)}",
               path=where)
            continue
        w, path = x["word"], x["path"]
        if not isinstance(w, str) or w not in by_word:
            _e(errors, "B5", f"{where} 的 word 不在 A 裡：{W.safe(str(w))[:40]}", path=f"{where}.word")
            continue
        pos = parse_path(path)
        if pos is None:
            _e(errors, "B5", f"{where} 的 path 只能是 senses[k].examples[j] 或 senses[k].examples：{W.safe(str(path))[:40]}", w,
               f"{where}.path")
            continue
        if not in_range(by_word[w], pos):
            _e(errors, "B5", f"{where} 的 path 超出 A 的範圍（照原 A 的座標）", w, path)
            continue
        if x["type"] not in TYPES:
            _e(errors, "B6", f"{where} 的 type 要是 {'、'.join(TYPES)} 之一：{W.safe(str(x['type']))[:30]}", w, f"{path}#type")
            continue
        if "sub" in x and x["sub"] not in ZH_SUB:
            _e(errors, "B6", f"{where} 的 sub 要是 {'、'.join(ZH_SUB)} 之一", w, f"{path}#sub")
            continue
        if x["severity"] not in SEVERITY:
            _e(errors, "B6", f"{where} 的 severity 要是 {'、'.join(SEVERITY)} 之一", w, f"{path}#severity")
            continue
        if (x["severity"] == "uncertain") != (x["fix"] is None):
            _e(errors, "B6", f"{where}：severity 是 uncertain 時 fix 一定是 null；其他嚴重度的 fix 不能是 null", w, f"{path}#fix")
            continue
        if not _str_ok(x["reason"]):
            _e(errors, "B6", f"{where} 的 reason 要是非空字串", w, f"{path}#reason")
            continue
        key = (w, path, x["type"])
        if key in seen:
            _e(errors, "B7", f"{where}：word＋path＋type 重複", w, f"{path}#{x['type']}")
            continue
        seen.add(key)
        good.append((n, x))
    return errors, good


# ---------- p：P 與 P_check ----------

def classify(a_by_word, rnd_by_word, issues):
    """每筆 issue 的狀態與 P 要套的那幾筆。回傳 rows：[{n, word, path, type, severity, status, why, pos}]。"""
    rows = []
    for n, x in issues:
        w, pos = x["word"], parse_path(x["path"])
        row = {"n": n, "word": w, "path": x["path"], "type": x["type"], "severity": x["severity"], "status": None,
               "why": "", "pos": pos, "fix": x["fix"]}
        if x["severity"] == "uncertain":
            row["status"] = "uncertain"
        else:
            sense_n = rnd_by_word[w]["senses"][pos[0]]["n"]
            why = value_problem(x["fix"], pos, sense_n)
            if why:
                row.update(status="invalid", why=why)
            elif x["fix"] == get_at(a_by_word[w], pos):
                row["status"] = "noop"
            elif pos[1] is None and sum(1 for u, v in zip(x["fix"], get_at(a_by_word[w], pos)) if u != v) < 2:
                row.update(status="invalid", why="整陣列只改了一句：單句的修改請用 senses[k].examples[j]（D0206 第五節、D0221 BC09）")
            else:
                row["status"] = "candidate"
        rows.append(row)
    # 選要套的：同一個義項整陣列與單句互斥；同一句取最嚴重、最先出現
    groups = {}
    for r in rows:
        if r["status"] == "candidate":
            groups.setdefault((r["word"], r["pos"][0]), []).append(r)
    for grp in groups.values():
        arrays = [r for r in grp if r["pos"][1] is None]
        singles = [r for r in grp if r["pos"][1] is not None]
        best_arr = max(arrays, key=lambda r: (RANK[r["severity"]], -r["n"])) if arrays else None
        top_single = max((RANK[r["severity"]] for r in singles), default=0)
        first_single = min((r["n"] for r in singles if RANK[r["severity"]] == top_single), default=None)
        use_array = best_arr is not None and (RANK[best_arr["severity"]] > top_single or
                                              (RANK[best_arr["severity"]] == top_single and
                                               (first_single is None or best_arr["n"] < first_single)))
        for r in grp:
            r["status"] = "conflict"
        if use_array:
            best_arr["status"] = "applied"
            for r in grp:
                if r is not best_arr:
                    r["why"] = f"同一個義項套了整陣列（issues[{best_arr['n']}]）"
        else:
            by_j = {}
            for r in singles:
                by_j.setdefault(r["pos"][1], []).append(r)
            for lst in by_j.values():
                win = max(lst, key=lambda r: (RANK[r["severity"]], -r["n"]))
                win["status"] = "applied"
                for r in lst:
                    if r is not win:
                        r["why"] = f"同一句已套 issues[{win['n']}]"
            for r in arrays:
                r["why"] = "同一個義項有更嚴重（或更早）的單句建議，整陣列沒有套"
    return rows


def build_p(a_entries, rows):
    p = copy.deepcopy(a_entries)
    by = locate(p)
    for r in rows:
        if r["status"] == "applied":
            set_at(by[r["word"]], r["pos"], r["fix"])
    return p


def p_check_id(a_raw, b_raw, rep_raw, round_raw, rules, snapshot):
    h = hashlib.sha256()
    for part in (f"example-pcheck-v{PCHECK_VERSION}".encode(), a_raw, b_raw, rep_raw, round_raw,
                 f"rules={rules.version};norm={E.NORM_VERSION}".encode(),
                 json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).encode("utf-8")):
        h.update(hashlib.sha256(part).digest())
    return h.hexdigest()[:16]


def d_check(entries, rnd, rules, stage, accepted, acc_info):
    """在程式裡跑 de_check_example 的 D 檢查（P、F）。"""
    text = render_entries(entries)
    meta = {"whole_ok": True, "error": None, "cut_tail": False}
    return E.check_file(entries, [], rnd, rules, stage, 1, meta, accepted, None, len(text.encode("utf-8")),
                        raw_error=None, accepted_info=acc_info)


def slots_of(entries, word, pos):
    """一個座標涵蓋的句子槽位：{(字, k, j)}。"""
    k, j = pos
    e = locate(entries)[word]
    return {(word, k, jj) for jj in ([j] if j is not None else range(len(e["senses"][k]["examples"])))}


def changed_slots(x_entries, y_entries):
    """兩份（同形狀）之間內容不同的句子槽位：{(字, k, j)}。"""
    return {(e["word"], k, j) for e, f in zip(x_entries, y_entries) for k, (s, t) in enumerate(zip(e["senses"], f["senses"]))
            for j, (u, v) in enumerate(zip(s["examples"], t["examples"])) if u != v}


def proposed_slots(a_entries, rows):
    """B 的有效提案（applied、conflict）實際想改的句子槽位：整陣列只算和 A 不同的那幾句（D0221 BC09）。"""
    by = locate(a_entries)
    out = set()
    for r in rows:
        if r["status"] not in ("applied", "conflict"):
            continue
        k, j = r["pos"]
        if j is not None:
            out.add((r["word"], k, j))
        else:
            out |= {(r["word"], k, jj) for jj, (u, v) in enumerate(zip(r["fix"], by[r["word"]]["senses"][k]["examples"])) if u != v}
    return out


def build_pcheck(args):
    rules = E.Rules(args.rules)
    rnd, round_raw = load_round(args, rules)
    a, a_raw = load_a(args.a, rnd)
    rep_raw = read_bytes(args.report_a, "A 的回報檔")
    check_a_report(rep_raw, rnd, args.a_attempt)
    b, b_raw, b_err = read_object(args.b, "B 檔")
    errors, issues = check_b(rnd["round"], a, hashlib.sha256(a_raw).hexdigest(), b, b_err)
    if errors:
        raise Fatal(f"B 檔沒有通過 b 的驗證（{len(errors)} 處）：p 只在 b 通過之後呼叫")
    rows = classify(locate(a), {r["word"]: r for r in rnd["words"]}, issues)
    p = build_p(a, rows)
    snap = accepted_snapshot(args.accepted_dir, rnd["round"])
    accepted, acc_info = E.load_accepted(args.accepted_dir, rnd["round"])
    rep = d_check(p, rnd, rules, "P", accepted, acc_info)
    pid = p_check_id(a_raw, b_raw, rep_raw, round_raw, rules, snap)
    errs = [dict(id=f"e{n + 1:03d}", **{k: f[k] for k in ("rule", "word", "path", "msg")}) for n, f in enumerate(rep["errors"])]
    warns = [dict(id=f"w{n + 1:03d}", respond=bool(f.get("respond")), **{k: f[k] for k in ("rule", "word", "path", "msg")})
             for n, f in enumerate(rep["warns"])]
    pub = [{k: r[k] for k in ("n", "word", "path", "type", "severity", "status", "why")} for r in rows]
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("applied", "conflict", "invalid", "uncertain", "noop")}
    res = {"tool": TOOL, "cmd": "p", "version": PCHECK_VERSION, "round": rnd["round"], "batch": rnd["batch_id"],
           "ok": True, "fail_class": None, "p_check_id": pid, "a_attempt": args.a_attempt,
           "inputs": {"a_sha256": hashlib.sha256(a_raw).hexdigest(), "b_sha256": hashlib.sha256(b_raw).hexdigest(),
                      "report_a_sha256": hashlib.sha256(rep_raw).hexdigest(),
                      "round_sha256": hashlib.sha256(round_raw).hexdigest(), "rules_version": rules.version,
                      "norm_version": E.NORM_VERSION, "accepted": snap},
           "issues": pub, "issue_counts": counts,
           "severity": {s: sum(1 for _, x in issues if x["severity"] == s) for s in SEVERITY},
           "types": {t: sum(1 for _, x in issues if x["type"] == t) for t in TYPES},
           # 句數各依槽位去重（BC09）：提案涵蓋＝applied、conflict 想改的句；P 實改＝P 和 A 逐句比不同的句
           "sentences_proposed": len(proposed_slots(a, rows)), "sentences_changed_p": len(changed_slots(a, p)),
           "errors": errs, "warns": warns, "d_counts": rep["counts"], "checked_sentences": rep["checked_sentences"],
           "signature": W.signature([])}
    cx = SimpleNamespace(rnd=rnd, rules=rules, a=a, a_raw=a_raw, rows=rows, accepted=accepted, acc_info=acc_info)
    return res, p, cx


def render_pcheck(res):
    out = [f"P_CHECK_ID: {res['p_check_id']}", "",
           f"# P_check（例句）：{res['round']}（批次 {res['batch']}）", "",
           "P＝A＋B 全部有效、非 uncertain、和 A 不同的建議（同一句只套最嚴重、最先出現的一筆；同一個義項整陣列與單句互斥）。",
           "C 的決定檔要照抄上面第一行的 P_CHECK_ID。", "",
           "## B 的 issue", "",
           "- " + "、".join(f"{k} {v}" for k, v in res["issue_counts"].items()),
           f"- 嚴重度：{'、'.join(f'{k} {v}' for k, v in res['severity'].items())}",
           f"- 句數：B 提案涵蓋 {res['sentences_proposed']}、P 實改 {res['sentences_changed_p']}", ""]
    for r in res["issues"]:
        if r["status"] in ("conflict", "invalid", "uncertain", "noop"):
            out.append(f"- issues[{r['n']}] {r['status']} {r['word']} {r['path']} {r['type']}（{r['severity']}）"
                       + (f"：{r['why']}" if r["why"] else ""))
    out += ["", "## P 的 D 檢查", "", f"- 檢查 {res['checked_sentences']} 句；ERROR {len(res['errors'])}、WARN {len(res['warns'])}"
            f"（要回應 {sum(1 for w in res['warns'] if w['respond'])}）", ""]
    for x in res["errors"]:
        out.append(f"- {x['id']} {x['rule']}（F 會擋） {x['word']} {x['path']}：{x['msg']}")
    for x in res["warns"]:
        out.append(f"- {x['id']} {x['rule']}{'（要回應）' if x['respond'] else ''} {x['word']} {x['path']}：{x['msg']}")
    return "\n".join(out) + "\n"


# ---------- c：決定檔 → F ----------

def p_problems(args, res_p, p):
    """main 上的 P、P_check（JSON；有給的話 Markdown）和重算的逐位元組比對（D0221 BC01）。回傳不同的檔名清單。"""
    bad = []
    if read_bytes(args.p, "P") != render_entries(p).encode("utf-8"):
        bad.append("P.json")
    if read_bytes(args.p_check, "P_check") != W.dump_report(res_p).encode("utf-8"):
        bad.append("P_check.json")
    md = getattr(args, "p_check_md", None)
    if md is not None and read_bytes(md, "P_check.md") != render_pcheck(res_p).encode("utf-8"):
        bad.append("P_check.md")
    return bad


def _ident(w):
    """同一個 WARN 問題：規則、字、path、訊息都相同（D0221 BC03）。"""
    return (w.get("rule"), w.get("word"), w.get("path"), w.get("msg"))


def check_c(args):
    """回傳 (res, F 或 None)。順序：重算 P、P_check 比對 main（不同＝p_mismatch，上游）→ 決定檔的鍵 → p_check_id（stale）
    → 決定、extra → F → F 的 D 檢查（stage F，帶已收的 F）→ warn_views 照 F 的實際檢查驗（BC03）。"""
    res_p, p, cx = build_pcheck(args)
    rnd, a, rows = cx.rnd, cx.a, cx.rows
    rid = rnd["round"]
    res = {"tool": TOOL, "cmd": "c", "round": rid, "batch": rnd["batch_id"], "ok": False, "fail_class": None,
           "errors": [], "warns": [], "stats": {}}
    errors = res["errors"]
    bad = p_problems(args, res_p, p)
    if bad:
        _e(errors, "C0", f"main 上的 {'、'.join(bad)} 和從 A、B、A 回報檔、輪次檔、規則、已收的 F 重算的不同（上游被改過）",
           path="(上游)")
        res["fail_class"] = "p_mismatch"
        return res, None
    pid = res_p["p_check_id"]
    c, _c_raw, c_err = read_object(args.c, "決定檔")
    if c_err:
        _e(errors, "C1", f"決定檔不是一個合法的 JSON 物件：{c_err}", path="(檔案)")
        res["fail_class"] = "structure"
        return res, None
    if set(c) != set(C_KEYS):
        _e(errors, "C1", "頂層的鍵要剛好是 " + "、".join(C_KEYS) + f"：寫的是 {sorted(c)}", path="(頂層)")
        res["fail_class"] = "structure"
        return res, None
    if c["p_check_id"] != pid:
        _e(errors, "C2", f"p_check_id 不是這一份 P_check 的（{W.safe(str(c['p_check_id']))[:20]}，應為 {pid}）", path="p_check_id")
        res["fail_class"] = "stale"
        return res, None
    for k in ("decisions", "extra", "doubt_views", "warn_views"):
        if not isinstance(c[k], list):
            _e(errors, "C1", f"{k} 要是陣列", path=k)
    if c["doubt_views"] != [] and isinstance(c["doubt_views"], list):
        _e(errors, "C1", "doubt_views 一定是空陣列（例句沒有鎖定值，R08）", path="doubt_views")
    if errors:
        res["fail_class"] = "structure"
        return res, None
    by_word = locate(a)
    rnd_by = {r["word"]: r for r in rnd["words"]}
    row_of = {(r["word"], r["path"], r["type"]): r for r in rows}
    # 決定
    applied, decided = [], set()
    for n, d in enumerate(c["decisions"]):
        where = f"decisions[{n}]"
        if not isinstance(d, dict) or set(d) != DECISION_KEYS:
            _e(errors, "C3", f"{where} 的鍵要剛好是 {'、'.join(sorted(DECISION_KEYS))}", path=where)
            continue
        key = (d["word"], d["path"], d["type"])
        r = row_of.get(key) if all(isinstance(x, str) for x in key) else None
        if r is None:
            _e(errors, "C3", f"{where} 對不到 B 的任何一筆 issue（word＋path＋type 照抄 B）", W.safe(str(d["word"]))[:40], where)
            continue
        if key in decided:
            _e(errors, "C3", f"{where}：同一筆 issue 有兩筆決定", d["word"], f"{d['path']}#{d['type']}#重複")
            continue
        decided.add(key)
        if d["action"] not in ("apply", "skip"):
            _e(errors, "C3", f"{where} 的 action 要是 apply 或 skip", d["word"], f"{d['path']}#{d['type']}#action")
            continue
        if not _str_ok(d["reason"]):
            _e(errors, "C3", f"{where} 的 reason 要是非空字串", d["word"], f"{d['path']}#{d['type']}#reason")
            continue
        if d["action"] == "apply":
            if r["status"] not in ("applied", "conflict"):
                _e(errors, "C4", f"{where}：這一筆是 {r['status']}，只能 skip", d["word"], f"{d['path']}#{d['type']}")
                continue
            applied.append(r)
    for r in rows:
        if (r["word"], r["path"], r["type"]) not in decided:
            _e(errors, "C3", f"B 的 issues[{r['n']}]（{r['type']}）沒有決定：每一筆都要恰好一筆", r["word"],
               f"{r['path']}#{r['type']}#缺決定")
    for i, r in enumerate(applied):
        for q in applied[:i]:
            if q["word"] == r["word"] and overlap(q["pos"], r["pos"]):
                _e(errors, "C4", f"apply 的 issues[{q['n']}] 和 issues[{r['n']}] 位置重疊（同一句最多一筆；整陣列與單句不能同時套）",
                   r["word"], f"{r['path']}#重疊")
    # extra
    extras = []
    for n, x in enumerate(c["extra"]):
        where = f"extra[{n}]"
        if not isinstance(x, dict) or set(x) != EXTRA_KEYS:
            _e(errors, "C5", f"{where} 的鍵要剛好是 {'、'.join(sorted(EXTRA_KEYS))}", path=where)
            continue
        w, pos = x["word"], parse_path(x["path"])
        if not isinstance(w, str) or w not in by_word:
            _e(errors, "C5", f"{where} 的 word 不在 A 裡", W.safe(str(w))[:40], where)
            continue
        if pos is None or not in_range(by_word[w], pos):
            _e(errors, "C5", f"{where} 的 path 寫法不對或超出 A 的範圍（照原 A 的座標）", w, where)
            continue
        if not _str_ok(x["reason"]):
            _e(errors, "C5", f"{where} 的 reason 要是非空字串", w, f"{x['path']}#extra#reason")
            continue
        why = value_problem(x["value"], pos, rnd_by[w]["senses"][pos[0]]["n"])
        if why:
            _e(errors, "C5", f"{where} 的 value 不合例句的格式：{why}", w, f"{x['path']}#extra#value")
            continue
        hit = [r for r in applied if r["word"] == w and overlap(r["pos"], pos)]
        if hit:
            _e(errors, "C6", f"{where} 和 apply 的 issues[{hit[0]['n']}] 位置重疊：要改 B 的修句，skip 那一筆、用一筆完整的 extra",
               w, f"{x['path']}#extra")
            continue
        prev = [q for q in extras if q[0] == w and overlap(q[1], pos)]
        if prev:
            _e(errors, "C6", f"{where} 和另一筆 extra 位置重疊", w, f"{x['path']}#extra#重疊")
            continue
        extras.append((w, pos, x["value"], n))
    # F
    f = copy.deepcopy(a)
    fb = locate(f)
    for r in applied:
        set_at(fb[r["word"]], r["pos"], r["fix"])
    for w, pos, value, _n in extras:
        set_at(fb[w], pos, value)
    # warn_views：照 F 的實際檢查（BC03）
    rep_f = d_check(f, rnd, cx.rules, "F", cx.accepted, cx.acc_info)
    p_req = {w["id"]: w for w in res_p["warns"] if w["respond"]}
    f_ids = {_ident(w) for w in rep_f["warns"]}
    p_all = {_ident(w) for w in res_p["warns"]}
    f_new = [w for w in rep_f["warns"] if w.get("respond") and _ident(w) not in p_all]
    new_groups = {(w.get("rule"), w.get("word"), w.get("path")) for w in f_new}
    got, got_new = set(), set()
    for n, v in enumerate(c["warn_views"]):
        where = f"warn_views[{n}]"
        keys = set(v) if isinstance(v, dict) else None
        if keys == VIEW_KEYS:
            vid = v["id"]
            if not isinstance(vid, str) or not vid:
                _e(errors, "C7", f"{where} 的 id 要是非空字串（P_check 裡要回應的 WARN 的 id）", path=f"{where}.id")
                continue
            if vid not in p_req:
                _e(errors, "C7", f"{where} 的 id 不是 P_check 裡要回應的 WARN：{W.safe(vid)[:10]}", path=f"{where}.id")
                continue
            if vid in got:
                _e(errors, "C7", f"{where}：{vid} 回應了兩次", path=f"{vid}#重複")
                continue
            got.add(vid)
            w = p_req[vid]
            if v["view"] not in ("fix", "accept") or not _str_ok(v["reason"]):
                _e(errors, "C7", f"{where}：view 要是 fix 或 accept、reason 要是非空字串", w["word"], f"{vid}#view")
                continue
            still = _ident(w) in f_ids
            if v["view"] == "fix" and still:
                _e(errors, "C7", f"{where}：{vid} 回 fix，但 F 仍有同一個問題（{w['rule']} {w['path']}）：改掉它，或回 accept 寫理由",
                   w["word"], f"{vid}#fix")
            elif v["view"] == "accept" and not still:
                _e(errors, "C7", f"{where}：{vid} 回 accept，但 F 已經沒有這個問題：要回 fix", w["word"], f"{vid}#accept")
        elif keys == NEW_VIEW_KEYS:
            key = (v["rule"], v["word"], v["path"])
            if not all(isinstance(x, str) for x in key):
                _e(errors, "C7", f"{where} 的 rule、word、path 要是字串", path=f"{where}.rule")
                continue
            if key not in new_groups:
                _e(errors, "C7", f"{where} 不是 F 有、P 沒有的要回應的 WARN：{W.safe(' '.join(key))[:60]}", path=f"{where}.rule")
                continue
            if key in got_new:
                _e(errors, "C7", f"{where}：{key[0]} {key[2]} 回應了兩次", key[1], f"{key[2]}#{key[0]}#重複")
                continue
            got_new.add(key)
            if v["view"] != "accept" or not _str_ok(v["reason"]):
                _e(errors, "C7", f"{where}：F 新出現的 WARN 只能 accept、reason 要是非空字串（不想接受就改決定，讓 F 沒有它）",
                   key[1], f"{key[2]}#{key[0]}#view")
        else:
            _e(errors, "C7", f"{where} 的鍵要剛好是 id、view、reason（P_check 的 WARN），或 rule、word、path、view、reason"
                             "（F 新出現的 WARN）", path=where)
    for wid in sorted(set(p_req) - got):
        _e(errors, "C7", f"P_check 的 {wid}（要回應）沒有 warn_views", p_req[wid]["word"], f"{wid}#缺")
    for key in sorted(new_groups - got_new) if not rep_f["errors"] else ():   # F 有 ERROR 時由 F 的檢查擋（f_check），不另要回應
        _e(errors, "C7", f"F 新出現要回應的 WARN 沒有 warn_views：{key[0]} {key[2]}（F 有、P 沒有；先跑 c 與 F 的 D 檢查自檢）",
           key[1], f"{key[2]}#{key[0]}#缺")
    views = [v for v in c["warn_views"] if isinstance(v, dict)]
    res["stats"] = {"decisions": len(c["decisions"]), "apply": len(applied),
                    "skip": len(c["decisions"]) - len(applied), "extra": len(extras), "warn_views": len(c["warn_views"]),
                    "fix_views": sum(1 for v in views if v.get("view") == "fix"),
                    "accept_views": sum(1 for v in views if v.get("view") == "accept"),
                    "p_respond": len(p_req), "f_respond_new": len(new_groups), "f_warns": len(rep_f["warns"]),
                    "f_new_warns": sum(1 for w in rep_f["warns"] if _ident(w) not in p_all),
                    "sentences_changed_from_a": len(changed_slots(a, f)), "sentences_changed_from_p": len(changed_slots(p, f))}
    if errors:
        res["fail_class"] = "structure"
        return res, None
    res["ok"] = True
    return res, f


def render_simple(res, title):
    out = [f"# {title}：{res['round']}", "", f"- 結果：{'通過' if res['ok'] else res['fail_class']}"]
    out += [f"- ERROR {x['rule']} {x['word']} {x['path']}：{x['msg']}" for x in res["errors"]]
    if res.get("stats"):
        out.append(f"- 統計：{json.dumps(res['stats'], ensure_ascii=False)}")
    return "\n".join(out) + "\n"


# ---------- 命令列 ----------

def _round_args(p):
    E._add_round_args(p)
    p.add_argument("--rules", default=os.path.join(HERE, "de_check_rules_example.json"))


def main(argv=None):
    ap = argparse.ArgumentParser(description="例句管線的 B、C 收件")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("b")
    for x in ("a", "b", "round"):
        b.add_argument(x)
    p = sub.add_parser("p")
    for x in ("a", "b", "round"):
        p.add_argument(x)
    c = sub.add_parser("c")
    for x in ("a", "b", "c", "round"):
        c.add_argument(x)
    v = sub.add_parser("pverify")
    for x in ("a", "b", "round"):
        v.add_argument(x)
    for q in (p, c, v):
        q.add_argument("--report-a", required=True)
        q.add_argument("--a-attempt", required=True, type=int)
        q.add_argument("--accepted-dir", required=True)
        _round_args(q)
    p.add_argument("--out-p", required=True)
    for q in (c, v):
        q.add_argument("--p", required=True)
        q.add_argument("--p-check", required=True)
    v.add_argument("--p-check-md", required=True)
    c.add_argument("--out-f", required=True)
    b.add_argument("--rules", default=os.path.join(HERE, "de_check_rules_example.json"))
    for q in (b, p, c, v):
        q.add_argument("--json", dest="jsonout")
        q.add_argument("--out")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        for k in ("jsonout", "out", "out_p", "out_f", "p", "p_check", "p_check_md", "accepted_dir", "report_a"):
            if getattr(args, k, None) == "":
                raise Fatal(f"--{k.replace('_', '-')} 是空字串")
        if getattr(args, "a_attempt", 1) < 1:
            raise Fatal("--a-attempt 要是正整數")
        if args.cmd == "b":
            rules = E.Rules(args.rules)
            try:
                data = W.loads(read_bytes(args.round, "輪次檔").decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as ex:
                raise Fatal(f"輪次檔不是合法的 JSON：{W.safe(str(ex))[:80]}")
            rnd = E.validate_round(data, rules.version)
            a, a_raw = load_a(args.a, rnd)
            bb, _raw, b_err = read_object(args.b, "B 檔")
            errors, issues = check_b(rnd["round"], a, hashlib.sha256(a_raw).hexdigest(), bb, b_err)
            res = {"tool": TOOL, "cmd": "b", "round": rnd["round"], "ok": not errors, "fail_class": "file" if errors else None,
                   "errors": errors, "warns": [], "issues": len(issues), "signature": W.signature(errors)}
            text, code = render_simple(res, "B 檔驗證（例句）"), 0 if not errors else 1
        elif args.cmd == "p":
            res, pp, _cx = build_pcheck(args)
            W._write(args.out_p, render_entries(pp))
            text, code = render_pcheck(res), 0
        elif args.cmd == "pverify":
            res_p, pp, _cx = build_pcheck(args)
            bad = p_problems(args, res_p, pp)
            res = {"tool": TOOL, "cmd": "pverify", "round": res_p["round"], "ok": not bad,
                   "fail_class": "p_mismatch" if bad else None, "p_check_id": res_p["p_check_id"], "mismatch": bad,
                   "errors": [{"rule": "C0", "word": "(整體)", "path": "(上游)",
                               "msg": f"main 上的 {'、'.join(bad)} 和重算的不同（上游被改過）"}] if bad else [],
                   "warns": []}
            text, code = render_simple(res, "P、P_check 重算比對（例句）"), 0 if not bad else 1
        else:
            res, f = check_c(args)
            res["signature"] = W.signature(res["errors"])
            if res["fail_class"] == "p_mismatch":
                res["ok"] = False
            if f is not None:
                W._write(args.out_f, render_entries(f))
            text, code = render_simple(res, "決定檔驗證（例句）"), 0 if res["ok"] else 1
        if args.jsonout is not None:
            W._write(args.jsonout, W.dump_report(res))
        if args.out is not None:
            W._write(args.out, text)
    except Fatal as ex:
        print(f"[{TOOL}] {ex}", file=sys.stderr)
        return 2
    except OSError as ex:
        print(f"[{TOOL}] 讀寫檔案失敗：{ex.strerror or ex}（{getattr(ex, 'filename', '')}）", file=sys.stderr)
        return 2
    print(text if len(text) < 6000 else text[:6000] + "\n…（完整內容見 --out）")
    return code


if __name__ == "__main__":
    sys.exit(main())
