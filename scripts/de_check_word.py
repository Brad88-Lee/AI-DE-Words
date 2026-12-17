#!/usr/bin/env python3
"""de_check_word.py — 德語版單字管線的 D 檢查（不用 AI）。A、P、F 三個階段共用。

用法：
  python3 -I de_check_word.py check <輸出.json> <輪次檔.json> --stage A|P|F [--attempt N]
          [--rules de_check_rules.json] [--paradigm de_paradigm.json] [--index de_word_index.json]
          [--rounds-dir word/] [--used-emoji de_used_emoji.txt] [--json 結果.json] [--out 報告.md]
  python3 -I de_check_word.py answers <輸出.json> <答案檔.json> [--round 輪次檔.json]
          [--json 結果.json] [--out 報告.md]

check   ：照 de_check_rules.json 的等級檢查（S1～S15、L、F1、F2、W1～W9）。S12（回報檔）在第 ② 段。
answers ：對答案模式。答案檔的每個值要出現在至少一個對應詞性的義項（與鎖定規則 L 同一支函式）。
          結果只寫到這個子命令自己的輸出，不會出現在 check 的報告裡（B、C 讀得到 check 的報告）。
結束碼：check — 0＝通過（P 階段一律 0）、1＝有 ERROR；answers — 0＝可以進排名、1＝不符合排名資格
        （語法錯誤、重複的字、有字沒輸出）；兩者 2＝用法或環境錯誤（缺檔、缺 emoji 套件）。
沒給 --paradigm／--index／--rounds-dir／--used-emoji 時，對應的檢查略過，並寫在結果的 skipped。

規格：架構討論 5-5 第 1、5、6 點；A3a 更新第 6、10 項。以英文版 check_batch.py、check_extra.py 為底。
需要：python3 -m pip install emoji
"""
import argparse
import glob
import hashlib
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_schema as S          # noqa: E402
import de_taiwan_terms         # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STAGES = ("A", "P", "F")
LEVELS = ("ERROR", "WARN", "INFO", "OFF")

ARTICLE = re.compile(r"^(der|die|das|des|dem|den|ein|eine|einen|einem|einer|eines)\s", re.I)
SICH = re.compile(r"(?<!\w)sich(?!\w)")
BAD_FORM = re.compile(r"[()\[\]/,;（）［］／，；]")
PERF = re.compile(r"^(hat|ist) \S")
GOV = re.compile(r"^(?:([A-Za-zÄÖÜäöüß]+(?: [A-Za-zÄÖÜäöüß]+)?) )?\+ (Akk|Dat|Gen)$")
IMAGE_QUERY = re.compile(r"^[A-Za-z][A-Za-z'-]*( [A-Za-z][A-Za-z'-]*){0,2}$")
LATIN = re.compile(r"[A-Za-zÄÖÜäöüß]")
ABBR = re.compile(r"(?<![A-Za-zÄÖÜäöüß])[A-Z]{1,4}(?![A-Za-zÄÖÜäöüß])")
CJK = "一-鿿"
HALF_PUNCT = re.compile(rf"[{CJK}][,;:?!().]|[,;:?!()][{CJK}]")
HINT_DE = re.compile(r"（[^（）]*[A-Za-zÄÖÜäöüß][^（）]*）")
# 單字管線的輪次檔只認 W（正式）與 T（測試）：例句管線的 E####.json 也放在 word/，不能混進單字的 given 索引與 P_CHECK_ID
# （避免 E 獨有的字混入、壞的 E 檔擋住 W；D0208 R02、D0214 第七節）
ROUND_FILE = re.compile(r"^[WT]\d{4}\.json$")
EXTRA_SIMP = "晒怀"   # 在 Big5 內但屬簡體寫法的字（沿用英文版）
EXTRA_TRAD = "祢"      # 不在 Big5、但台灣實際在用的正體字（遇到誤判再補）
VOWELS = "aeiouäöüy"
AUX = {"haben": "hat", "sein": "ist"}


class Fatal(Exception):
    """用法或環境錯誤（結束碼 2）。"""


# ---------- 小工具 ----------

def nfc(s):
    return unicodedata.normalize("NFC", s)


def _in_big5(ch):
    try:
        ch.encode("big5")
        return True
    except UnicodeEncodeError:
        return False


def simp(text):
    """含有不在 Big5（台灣標準字集）內的漢字，視為簡體字（沿用英文版 check_batch.simp）。"""
    return [ch for ch in text if ch in EXTRA_SIMP or ("一" <= ch <= "鿿" and ch not in EXTRA_TRAD and not _in_big5(ch))]


def case_letter(s):
    """判斷大小寫用的那個字母：第一個不含數字的連字號段的第一個字母。
    2-Zimmer-Wohnung → Z；1980er-Jahre → J；E-Mail → E；-mal → m。找不到回傳 None。"""
    for seg in s.split("-"):
        if seg and not any(c.isdigit() for c in seg):
            for c in seg:
                if c.isalpha():
                    return c
    return None


def is_multi(word):
    return " " in word


def is_flag(em):
    return len(em) == 2 and all("\U0001F1E6" <= c <= "\U0001F1FF" for c in em)


def emoji_key(em):
    return em.replace("️", "")


def nonempty_str(v):
    """非空字串；只有空白也算空（" ".split() 會是空的，後面的形態檢查不能拿來用）。"""
    return isinstance(v, str) and v.strip() != ""


def safe(s):
    """把無法編碼成 UTF-8 的字元（孤立的代理字元）換成 \\udXXX 的寫法，寫檔、算簽章才不會出錯。"""
    return s.encode("utf-8", "backslashreplace").decode("utf-8") if isinstance(s, str) else s


def _unencodable(o):
    if isinstance(o, str):
        try:
            o.encode("utf-8")
            return False
        except UnicodeEncodeError:
            return True
    if isinstance(o, dict):
        return any(_unencodable(k) or _unencodable(v) for k, v in o.items())
    if isinstance(o, list):
        return any(_unencodable(v) for v in o)
    return False


def same_concept(a, b):
    """可以共用 emoji 的一對：只差大小寫，而且小寫的那個像動詞原形（essen／Essen）。Arm／arm 不算。"""
    if a == b or a.casefold() != b.casefold():
        return False
    low = a if a[:1].islower() else b
    return low[:1].islower() and low.endswith("n")


def _no_dup_keys(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f"重複的鍵：{k}")
        d[k] = v
    return d


def _no_constant(name):
    raise ValueError(f"不是合法的 JSON 值：{name}")


def _finite_float(text):
    f = float(text)
    if f != f or f in (float("inf"), float("-inf")):
        raise ValueError(f"數字超出範圍：{text[:20]}")     # 1e400 會變成無限大，寫回 JSON 就不合法
    return f


# 嚴格的解析：擋重複的鍵，也擋 Python 預設會收的 NaN、Infinity、-Infinity，以及溢位成無限大的數字
_STRICT = json.JSONDecoder(object_pairs_hook=_no_dup_keys, parse_constant=_no_constant, parse_float=_finite_float)
JSON_WS = " \t\r\n"                                         # JSON 允許的空白只有這四種；不換行空白之類的不算


def loads(text):
    return _STRICT.decode(text)


def _finite(o):
    """把不是有限數的浮點數換成字串，讓報告一定寫得出合法的 JSON（保險用；嚴格解析之後正常不會出現）。"""
    if isinstance(o, float) and (o != o or o in (float("inf"), float("-inf"))):
        return repr(o)
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite(v) for v in o]
    return o


def dump_report(res):
    try:
        return json.dumps(res, ensure_ascii=False, indent=1, allow_nan=False) + "\n"
    except ValueError:
        return json.dumps(_finite(res), ensure_ascii=False, indent=1, allow_nan=False) + "\n"


def _words_of(data):
    """整份解析的結果 → 詞條陣列。{"words":[…]} 的包裝先驗外層（不能有無法編碼的字元），再取出 words。
    回傳 (陣列或 None, 錯誤訊息)。"""
    if isinstance(data, dict) and isinstance(data.get("words"), list):
        if _unencodable({k: v for k, v in data.items() if k != "words"}):
            return None, "外層" + UNENCODABLE
        data = data["words"]
    if not isinstance(data, list):
        return None, "最外層不是陣列"
    return data, None


def read_json(path, what):
    try:
        with open(path, encoding="utf-8") as f:
            return loads(f.read())
    except (OSError, ValueError) as e:
        raise Fatal(f"{what} 讀不到或不是合法的 JSON：{path}（{e}）")


# ---------- 規則與環境 ----------

class Rules:
    def __init__(self, path):
        d = read_json(path, "規則檔")
        self.version = d.get("version")
        self.params = d.get("params", {})
        self.rules = {}
        for r in d.get("rules", []):
            lv = r.get("level")
            for x in (lv.values() if isinstance(lv, dict) else [lv]):
                if x not in LEVELS:
                    raise Fatal(f"規則檔：{r.get('id')} 的 level 不合法：{x}")
            if isinstance(lv, dict) and set(lv) != set(STAGES):
                raise Fatal(f"規則檔：{r.get('id')} 依階段寫 level 時要 A、P、F 三個都有")
            self.rules[r["id"]] = r

    def level(self, rid, stage):
        r = self.rules.get(rid)
        if r is None:
            raise Fatal(f"程式用到規則檔沒有登記的規則：{rid}")
        lv = r["level"]
        return lv[stage] if isinstance(lv, dict) else lv

    def respond(self, rid):
        return bool(self.rules[rid].get("respond"))

    def param(self, name, default):
        return self.params.get(name, default)


class Ctx:
    """一次檢查用到的外部資料。沒給的是 None，對應的檢查略過。"""

    def __init__(self, rules, stage="A", attempt=1, paradigm=None, index=None, given_index=None, used_emoji=None):
        self.rules, self.stage, self.attempt = rules, stage, attempt
        self.paradigm, self.index, self.given_index, self.used_emoji = paradigm, index, given_index, used_emoji
        try:
            import emoji
            self.emoji_data = emoji.EMOJI_DATA
        except ImportError:
            raise Fatal("缺 emoji 套件：python3 -m pip install emoji")


def load_paradigm(path):
    d = read_json(path, "paradigm 檔")
    return {v["word"]: v for v in d["verbs"]}


def load_index(path):
    return read_json(path, "索引檔")["words"]


def load_given_index(folder):
    """讀資料夾裡全部單字輪次檔（W####.json、T####.json，不含 A／B／C／P／F 與例句的 E####.json）的 given：{詞條: given}。只讀不寫。"""
    files = sorted(f for f in glob.glob(os.path.join(folder, "*.json")) if ROUND_FILE.match(os.path.basename(f)))
    if not files:
        raise Fatal(f"--rounds-dir 裡沒有輪次檔：{folder}")
    out = {}
    for f in files:
        for r in read_json(f, "輪次檔")["words"]:
            out[r["word"]] = r.get("given", {})
    return out


def load_used_emoji(path):
    """de_used_emoji.txt：每行 emoji(詞條)。回傳 {emoji: 詞條}。"""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^(.+?)\((.*)\)\s*$", line.strip())
                if m:
                    out.setdefault(emoji_key(m.group(1)), m.group(2))
    except OSError as e:
        raise Fatal(f"emoji 清單讀不到：{path}（{e}）")
    return out


# ---------- 檢查結果 ----------

class Report:
    def __init__(self, ctx):
        self.ctx = ctx
        self.findings = []
        self.doubts = []
        self.pending = []
        self.skipped = []
        self.stats = {"w3_nodata": 0}

    def add(self, rid, idx, word, path, msg, involved=None, given=None):
        """登記一筆。involved＝[(given 的欄位, 值)]：這次檢查牽涉的值若全部來自 given，
        ERROR 降為 WARN（不需回應），並寫一筆來源是 D 的疑義。"""
        level = self.ctx.rules.level(rid, self.ctx.stage)
        if level == "OFF":
            return
        f = {"rule": rid, "level": level, "word": word, "idx": idx, "path": path, "msg": msg}
        if level == "WARN" and self.ctx.rules.respond(rid):
            f["respond"] = True
        if level == "ERROR" and involved and given and all(_given_has(given, k, v) for k, v in involved):
            f["level"] = "WARN"
            f["from_given"] = True
            for k, v in involved:
                why = {"by": "D", "reason": f"{rid}：{msg}"}
                old = next((d for d in self.doubts if d["word"] == word and d["path"] == f"given.{k}"), None)
                if old:
                    old["from"].append(why)
                else:
                    self.doubts.append({"word": word, "path": f"given.{k}", "given": v, "suggest": None, "from": [why]})
        self.findings.append(f)

    def of(self, level):
        return [f for f in self.findings if f["level"] == level]


def _given_has(given, field, value):
    """這個值是不是 given 給的（given 沒有這一格就不算）。"""
    if field.startswith("forms."):
        forms = given.get("forms") or {}
        return field[6:] in forms and forms[field[6:]] == value
    return field in given and given[field] == value


def signature(errors):
    """錯誤簽章：規則編號＋詞條＋path 的排序集合（5-5 第 5 點第 10 項）。沒有錯誤回傳 none。"""
    items = sorted({safe(f"{e['rule']}|{e['word']}|{e['path']}") for e in errors})
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()[:16] if items else "none"


# ---------- 讀 AI 的輸出 ----------

CLOSERS = ("]", "]}")
UNENCODABLE = "含有無法編碼成 UTF-8 的字元（孤立的代理字元）"
TOO_DEEP = "巢狀太深，超過程式能解析的層數"


def load_output(path):
    """回傳 (entries, syntax_bad, meta)。
    syntax_bad＝[(word 或 None, 行號, 訊息)]：單行（單一詞條）層級的錯。
    meta＝{"whole_ok": 整份是合法的 JSON 陣列, "error": 整份解析失敗的原因, "cut_tail": 失敗的樣子符合「檔尾被截斷」,
          "closable": 只少收尾——補上 ] 或 ]} 之後整份能嚴格解析，而且內容和逐行解析的結果相同}
    整份解析失敗時改成逐行解析（每個字一行），只是為了指出哪個字壞掉；整份不合法這件事照樣要報。
    cut_tail 要全部成立：至少有一筆完整的；開頭有 [；最後沒有收尾的 ]；除了最後一行，每一行都能解析且行尾有逗號；
    最後一行若壞掉，必須是 JSON 語法錯誤（寫到一半、或接了一行不是 JSON 的文字），不是重複的鍵這類內容錯誤；
    陣列的邊界只能在頭尾：開頭的 [ 只能在第一行，收尾的 ] 只能在最後一行，出現在中間就不算；行尾只去掉一個逗號。
    第一行不是用樣式比對，是補上收尾真的解析一次（_opening）：外層的重複鍵、語法錯誤、NaN 都不算開頭。
    最後一行壞掉時，要嘛是真的寫到一半的一筆，要嘛是一行說明文字，才算檔尾中斷。不算的：
    行首讀得出一個完整的 JSON 值（完整的一筆後面又接了東西：多的逗號、] 、說明）；行首是 ] } , [ : 這些符號。
    closable 不看逐行的結果，是真的補上收尾再整份解析一次（外層的重複鍵、語法錯誤都會被擋）；檔尾的字元被切掉一半時一律不成立。
    巢狀太深（解析時 RecursionError）：整份當成不合法、一筆都不收，照樣能產出報告。"""
    try:
        return _load_output(path)
    except RecursionError:
        return [], [], {"whole_ok": False, "error": TOO_DEEP, "cut_tail": False, "closable": False}


def _closed(raw):
    """補上收尾再整份嚴格解析。先去掉最多一個尾逗號。回傳詞條陣列；補不起來回傳 None。"""
    body = raw[:-1].rstrip() if raw.endswith(",") else raw
    for closer in ("]", "]}"):
        try:
            data = loads(body + closer)
        except ValueError:
            continue
        data, _ = _words_of(data)
        if data is not None:
            return data
    return None


def _opening(t):
    """第一行是不是陣列的開頭：[ ，或 {…"words":[ 。後者補上 ]} 之後要能嚴格解析成 words 是空陣列的物件。"""
    if t == "[":
        return True
    if not t.endswith("["):
        return False
    try:
        data = loads(t + "]}")
    except ValueError:
        return False
    # 最後開著的那個陣列要真的是頂層的 words：它是最後一個鍵，而且是空的。{"words":[],"meta":[ 不算
    return isinstance(data, dict) and list(data)[-1:] == ["words"] and data["words"] == [] and _words_of(data)[0] is not None


def _load_output(path):
    meta = {"whole_ok": False, "error": None, "cut_tail": False, "closable": False}
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise Fatal(f"輸出檔讀不到：{path}（{e}）")
    cut_bytes = False
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError as e:
        # 只有「檔案最後一個字元被切掉一半」才可能是截斷；其他位置的壞位元組是編碼錯誤
        if e.reason == "unexpected end of data" and e.end == len(data) and len(data) - e.start <= 3:
            raw, cut_bytes = data[:e.start].decode("utf-8"), True
        else:
            meta["error"] = f"不是 UTF-8：{e.reason}（第 {e.start} 個位元組）"
            return [], [], meta
    # 頭尾只去 BOM、JSON 允許的空白、Markdown 圍欄。其他空白字元（不換行空白等）留著，讓解析器報錯
    raw = (raw[1:] if raw.startswith("\ufeff") else raw).strip(JSON_WS)
    raw = re.sub(r"^```(?:json)?[ \t\r\n]*|[ \t\r\n]*```$", "", raw)
    if not raw:
        meta["error"] = "檔案是空的"
        return [], [], meta
    if cut_bytes:
        meta["error"] = "檔尾的字元被切掉一半"
    else:
        try:
            data, err = _words_of(loads(raw))
            if data is None:
                meta["error"] = err
                return [], [], meta
            meta["whole_ok"] = True
            entries, bad = [], []
            for e in data:
                if _unencodable(e):
                    w = e.get("word") if isinstance(e, dict) else None
                    bad.append((safe(w) if isinstance(w, str) else None, 0, UNENCODABLE))
                else:
                    entries.append(e)
            return entries, bad, meta
        except ValueError as e:
            meta["error"] = str(e)
    lines = [(ln, line.strip(JSON_WS)) for ln, line in enumerate(raw.split("\n"), 1) if line.strip(JSON_WS)]
    closed = bool(lines) and lines[-1][1] in CLOSERS
    opened = bool(lines) and _opening(lines[0][1])
    # 陣列的邊界只認頭尾：第一行的開頭、最後一行的收尾。出現在中間的（兩個陣列接在一起、] 後面又接東西）不算截斷
    content, hard = [], False
    for i, (ln, t) in enumerate(lines):
        if i == 0 and opened:
            continue
        if t in CLOSERS or t == "[":
            if not (t in CLOSERS and i == len(lines) - 1):
                hard = True
            continue
        content.append((ln, t))
    entries, bad = [], []
    for i, (ln, t) in enumerate(content):
        last = i == len(content) - 1
        if not last and not t.endswith(","):
            hard = True                                   # 兩筆之間少了逗號
        try:
            e = loads(t[:-1] if t.endswith(",") else t)   # 只去掉一個逗號；連續兩個是語法錯誤
            if _unencodable(e):
                raise ValueError(UNENCODABLE)
            entries.append(e)
        except ValueError as ex:
            m = re.search(r'"word"\s*:\s*"((?:[^"\\]|\\.)*)"', t)
            word = None
            if m:
                try:
                    word = safe(json.loads('"' + m.group(1) + '"'))
                except ValueError:
                    word = safe(m.group(1))
            bad.append((word, ln, str(ex)))
            if not (last and isinstance(ex, json.JSONDecodeError)):
                hard = True                               # 中間的行壞掉，或最後一行是內容錯誤（重複的鍵）
            elif t[0] in "]},[:":
                hard = True                               # 行首是符號：收尾後面又接東西、只有分隔符的一行
            else:
                try:
                    _STRICT.raw_decode(t)
                    hard = True                           # 行首是完整的一個值：完整的一筆後面又接了東西，不是寫到一半
                except json.JSONDecodeError:
                    pass                                  # 讀不出完整的值：真的寫到一半，或一行說明文字
                except ValueError:
                    hard = True                           # 重複的鍵、NaN
    meta["cut_tail"] = bool(entries) and opened and not closed and not hard
    if meta["cut_tail"] and not bad and not cut_bytes:
        meta["closable"] = _closed(raw) == entries
    return entries, bad, meta


# ---------- 鎖定（L、W1、對答案共用） ----------

def _senses_of(senses, *pos):
    return [(i, s) for i, s in enumerate(senses) if isinstance(s, dict) and s.get("pos") in pos]


def _lock_tests(given):
    """把 given 展開成一條條測試：(欄位, 值, 詞性, 判斷函式, 說明)。"""
    t = []
    for g in given.get("gender") or []:
        t.append(("gender", g, ("n.",), lambda s, g=g: isinstance(s.get("gender"), list) and g in s["gender"], f"gender 含 {g}"))
    for k in ("plural", "fem", "fem_plural"):
        if k in given:
            t.append((k, given[k], ("n.",), lambda s, k=k: s.get(k) == given[k], f"{k}＝{given[k]}"))
    if given.get("plural_only"):
        t.append(("plural_only", True, ("n.",), lambda s: s.get("plural_only") is True, "plural_only"))
    if given.get("sg_only"):
        t.append(("sg_only", True, ("n.",), lambda s: "plural" in s and s["plural"] is None and s.get("plural_only") is not True,
                  "plural 為 null 且不是 plural_only"))
    if "sep" in given:
        t.append(("sep", given["sep"], ("v.",), lambda s: s.get("sep") == given["sep"], f"sep＝{given['sep']}"))
    for k, v in (given.get("forms") or {}).items():
        t.append((f"forms.{k}", v, ("v.",), lambda s, k=k, v=v: isinstance(s.get("forms"), dict) and s["forms"].get(k) == v, f"forms.{k}＝{v}"))
    if given.get("refl_use") == "only":
        t.append(("refl_use", "only", ("v.",), lambda s: "refl" in s and s.get("refl_optional") is not True, "有 refl 且沒有 refl_optional"))
    elif given.get("refl_use") == "some":
        t.append(("refl_use", "some", ("v.",), lambda s: "refl" in s, "有 refl"))
    for k in ("comp", "sup"):
        if k in given:
            t.append((k, given[k], ("adj.", "adv."), lambda s, k=k: s.get(k) == given[k], f"{k}＝{given[k]}"))
    return t


def _current(s, field):
    """義項裡對應 given 某個欄位的現值（寫報告用）。"""
    if field.startswith("forms."):
        return s["forms"].get(field[6:]) if isinstance(s.get("forms"), dict) else None
    return s.get({"refl_use": "refl", "sg_only": "plural"}.get(field, field))


def lock_check(given, senses):
    """given 的每個值要出現在至少一個對應詞性的義項。
    回傳 (violations, diffs)：
      violations＝[{field, value, pos, need, got, no_pos}]（L 與對答案用；got＝該詞性各義項的現值）
      diffs＝{義項序號: [欄位…]}（W1 用：有別的義項符合，但這個義項不符合；refl_use: some 不算）"""
    violations, diffs = [], {}
    for field, value, pos, ok, need in _lock_tests(given):
        group = _senses_of(senses, *pos)
        hits = [i for i, s in group if ok(s)]
        if not hits:
            violations.append({"field": field, "value": value, "pos": "／".join(pos), "need": need,
                               "got": [_current(s, field) for _, s in group], "no_pos": not group})
        elif field == "gender":
            pass                                  # 多值欄位：下面整個欄位一起比
        elif not (field == "refl_use" and value == "some"):
            for i, _ in group:
                if i not in hits:
                    diffs.setdefault(i, []).append(field)
    allowed = set(given.get("gender") or [])
    if allowed and not any(v["field"] == "gender" for v in violations):
        for i, s in _senses_of(senses, "n."):     # 性別不在 given 的範圍內才算不同（der／die See 兩個義項各一個不算）
            g = s.get("gender")
            if not isinstance(g, list) or not set(map(str, g)) <= allowed or not g:
                diffs.setdefault(i, []).insert(0, "gender")
    return violations, diffs


def first_sense_ok(given, senses):
    """較嚴格的對答案：只看該詞性的第一個義項。回傳 {欄位: bool}（gender 以整個欄位算）。"""
    out = {}
    for field, value, pos, ok, _ in _lock_tests(given):
        group = _senses_of(senses, *pos)
        good = bool(group) and ok(group[0][1])
        out[field] = out.get(field, True) and good
    return out


# ---------- 單一詞條的檢查 ----------

def _strings(o, path=""):
    if isinstance(o, str):
        yield path, o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from _strings(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _strings(v, f"{path}[{i}]")


def check_entry(rep, idx, entry, rec):
    ctx, w, given, hints = rep.ctx, rec["word"], rec.get("given", {}), rec.get("hints", {})
    P = ctx.rules.param

    def add(rid, path, msg, involved=None):
        rep.add(rid, idx, w, path, msg, involved, given)

    # --- {word,error}：不算 ERROR ---
    if "error" in entry:
        if set(entry) != {"word", "error"} or not nonempty_str(entry["error"]) or not entry["error"].strip():
            add("S2a", "error", "error 物件只能有 word 與 error，error 要是非空字串")
        add("E1", "error", f"A 回報無法處理：{str(entry['error'])[:80]}")
        return "error"

    # --- S2 頂層 ---
    unknown = sorted(set(entry) - set(S.TOP_KEYS))
    if unknown:
        add("S2a", "", f"頂層有禁止或不認得的鍵：{unknown}")
    missing = [k for k in S.TOP_KEYS if k not in entry]
    if missing:
        add("S2b", "", f"頂層缺鍵：{missing}")
    for path, s in _strings(entry):
        if path == "word":
            continue
        if s != nfc(s):
            add("S2c", path, "字串不是 NFC")
        elif s != s.strip():
            add("S2c", path, "字串頭尾有空白")

    # --- S3a 義項數 ---
    senses = entry.get("senses")
    if not isinstance(senses, list) or not 1 <= len(senses) <= P("senses_max", 4) or not all(isinstance(s, dict) for s in senses):
        if "senses" in entry:
            add("S3a", "senses", f"senses 要是 1～{P('senses_max', 4)} 個物件")
        senses = [s for s in senses if isinstance(s, dict)] if isinstance(senses, list) else []
    for si, s in enumerate(senses):
        check_sense(rep, idx, rec, si, s, entry.get("topics"))

    # --- S9c 前後綴 ---
    edge = w.startswith("-") or w.endswith("-")
    for si, s in enumerate(senses):
        if edge and s.get("pos") in S.POS and s.get("pos") != "affix":
            add("S9c", f"senses[{si}].pos", "頭尾帶連字號的詞條只能有 affix 義項")
        if not edge and s.get("pos") == "affix":
            add("S9c", f"senses[{si}].pos", "affix 只能用在頭尾帶連字號的詞條")

    # --- S10、F2 ---
    if "topics" in entry:
        tp = entry["topics"]
        if not isinstance(tp, list) or not tp or not all(isinstance(t, str) for t in tp):
            add("S10a", "topics", "topics 要是非空的字串陣列")
        else:
            bad = [t for t in tp if t not in S.TOPICS]
            if bad:
                add("S10a", "topics", f"不在 19 類：{bad}")
            if len(set(tp)) != len(tp):
                add("S10a", "topics", "topics 重複")
            if S.TOPIC_ALONE in tp and len(tp) > 1:
                add("S10a", "topics", f"「{S.TOPIC_ALONE}」只能單獨用")
            if len(tp) > P("topics_warn_over", 3):
                add("F2", "topics", f"topics {len(tp)} 個，上限 {P('topics_warn_over', 3)}")
    em = entry.get("emoji")
    if em is not None:
        info = None
        if isinstance(em, str):
            info = ctx.emoji_data.get(em) or ctx.emoji_data.get(emoji_key(em))
        if not info:
            add("S10b", "emoji", f"不是單一個可辨識的 emoji：{em!r}")
        elif info["E"] >= 13:
            add("S10b", "emoji", f"Emoji {info['E']}（舊手機會顯示方框）：{em}")
        else:
            if is_flag(em) and not hints.get("country"):
                add("W8b", "emoji", f"國旗 {em} 用在不是國名的字")
    iq = entry.get("image_query")
    if iq is not None and not (isinstance(iq, str) and IMAGE_QUERY.match(iq)):
        add("S10c", "image_query", f"要是 1～3 個英文字或 null：{iq!r}")

    # --- L、W1 ---
    if given and senses:
        violations, diffs = lock_check(given, senses)
        for v in violations:
            why = f"沒有 {v['pos']} 義項" if v["no_pos"] else f"沒有義項符合（{v['pos']} 義項現值：{v['got']}）"
            add("L", f"given.{v['field']}", f"鎖定值 {v['need']}：{why}")
        for si, fields in sorted(diffs.items()):
            add("W1", f"senses[{si}]", f"與 given 不同的欄位：{'、'.join(fields)}（別的義項符合；確認是不是該拆的義項）")

    # --- W6 ---
    poses = [s.get("pos") for s in senses]
    for j in range(len(senses)):
        for i in range(j):
            if poses[i] == poses[j] and _morph(senses[i]) == _morph(senses[j]):
                add("W6a", f"senses[{j}]", f"與 senses[{i}] 的詞性、形態完全相同（意思相關就該合併）")
                break
    if "det." in poses and "pron." in poses:
        add("W6b", "senses", "同時有 det. 與 pron. 義項（意思相同只立 det.，代名詞用法寫 note）")
    if not is_multi(w):
        for si, p in enumerate(poses):
            if p == "phr.":
                add("W6c", f"senses[{si}].pos", "單字詞條標 phr.")
    hint_pos = hints.get("pos") or []
    for p in hint_pos:
        if p in poses:
            continue
        if p == "pron." and "det." in hint_pos and "det." in poses:
            continue                     # 冠詞類字只立 det. 是規定
        add("W6d", "senses", f"hints.pos 的 {p} 沒有出現在任何義項")

    # --- W8a ---
    if isinstance(em, str) and ctx.used_emoji is not None:
        other = ctx.used_emoji.get(emoji_key(em))
        if other is not None and other != w and not same_concept(other, w):
            add("W8a", "emoji", f"{em} 已被「{other}」用過（de_used_emoji.txt）")

    # --- W9b ---
    govs = [s["gov"] for s in senses if isinstance(s.get("gov"), str)]
    for p in hints.get("gov") or []:
        if not any(g == p or g.startswith(p + " ") for g in govs):
            add("W9b", "senses", f"hints.gov 的 {p} 沒有出現在任何義項的 gov")

    # --- I2 ---
    zh_all = [z for s in senses for z in (s.get("zh") if isinstance(s.get("zh"), list) else []) if isinstance(z, str)]
    for hi, hint in enumerate(hints.get("zh_hints") or []):
        for piece in hint.split("；"):
            piece = HINT_DE.sub("", piece).strip()       # 「（das Licht anhaben）開著燈」只比「開著燈」
            if piece and not any(piece in z for z in zh_all):
                add("I2", "senses", f"zh_hints[{hi}] 的「{piece}」沒有逐字出現在任何 zh")
    return "ok"


def _morph(s):
    return {k: v for k, v in s.items() if k not in ("zh", "note")}


def check_sense(rep, idx, rec, si, s, topics=None):
    ctx, w, given = rep.ctx, rec["word"], rec.get("given", {})
    P = ctx.rules.param
    pre = f"senses[{si}]"
    multi = is_multi(w)

    def add(rid, key, msg, involved=None):
        rep.add(rid, idx, w, f"{pre}.{key}" if key else pre, msg, involved, given)

    # --- S3b、S3c ---
    pos = s.get("pos")
    pos_ok = pos in S.POS
    if not pos_ok:
        add("S3b", "pos", f"pos 不在 13 類：{pos!r}")
    zh = s.get("zh")
    if "zh" in s:
        if not isinstance(zh, list) or not 1 <= len(zh) <= P("zh_max", 4) or not all(nonempty_str(z) and z.strip() for z in zh):
            add("S3c", "zh", f"zh 要是 1～{P('zh_max', 4)} 個非空字串的陣列")
            zh = [z for z in zh if isinstance(z, str)] if isinstance(zh, list) else []
        else:
            if len(set(zh)) != len(zh):
                add("S3c", "zh", "同一義項的意思重複")
            if any("；" in z for z in zh):
                add("S3c", "zh", "意思裡不能有「；」（一個意思一個元素）")
    else:
        zh = []

    # --- S4 ---
    if pos_ok:
        req, allowed = S.allowed_sense_keys(pos)
        for k in req:
            if k not in s:
                add("S4a", k, f"{pos} 義項缺少必有的鍵 {k}")
        for k in s:
            if k not in allowed:
                add("S4b", k, f"{pos} 義項不允許或不認得的鍵 {k}")
    else:
        req = allowed = ()

    defective = bool(ctx.paradigm and ctx.paradigm.get(w, {}).get("defective"))

    # --- S5 值域與型態（只看該詞性允許的鍵） ---
    def has(k):
        return k in s and k in allowed

    if has("gender"):
        g = s["gender"]
        if not isinstance(g, list) or any(x not in S.GENDERS for x in g) or len(set(map(str, g))) != len(g):
            add("S5a", "gender", f"gender 要是 m／f／n 的陣列且不重複：{g!r}")
    if has("refl") and s["refl"] not in S.REFL_VALUES:
        add("S5a", "refl", f"refl 只能 akk／dat：{s['refl']!r}")
    if has("case"):
        c = s["case"]
        if not isinstance(c, list) or not c or any(x not in S.CASES for x in c) or len(set(map(str, c))) != len(c):
            add("S5a", "case", f"case 要是 Akk／Dat／Gen 的非空陣列且不重複：{c!r}")
    for k in S.BOOL_KEYS:
        if has(k) and s[k] is not True:
            add("S5b", k, f"{k} 只能 true，不適用就省略：{s[k]!r}")
    forms = s.get("forms") if has("forms") else None
    if has("forms"):
        if not isinstance(forms, dict) or set(forms) != set(S.FORM_KEYS):
            add("S5c", "forms", "forms 要剛好有 pres3、pret、perf 三格")
            forms = forms if isinstance(forms, dict) else None
        if forms:
            for k in S.FORM_KEYS:
                if k not in forms:
                    continue
                v = forms[k]
                if v is None and defective and k in ("pret", "perf"):
                    continue
                if not nonempty_str(v):
                    add("S5c", f"forms.{k}", f"forms.{k} 要是非空字串：{v!r}")
    for k in ("plural", "comp", "sup"):
        if not has(k):
            continue
        v = s[k]
        if v is None:
            if k not in req:
                add("S5d", k, f"{k} 在 {pos} 是選填鍵，不適用就省略，不寫 null")
        elif not nonempty_str(v):
            add("S5d", k, f"{k} 要是非空字串或 null：{v!r}")
    for k in S.STR_KEYS:
        if has(k) and not nonempty_str(s[k]):
            add("S5d", k, f"{k} 要是非空字串（不適用就省略）：{s[k]!r}")
    for k in S.LIST_KEYS:
        if has(k) and not (isinstance(s[k], list) and all(nonempty_str(x) for x in s[k])):
            add("S5d", k, f"{k} 要是非空字串的陣列：{s[k]!r}")

    def val(k):                       # 型態正確才拿來做後面的檢查
        return s[k] if has(k) and nonempty_str(s[k]) else None

    def form(k):
        return forms[k] if forms and nonempty_str(forms.get(k)) else None

    # --- S6 連動 ---
    if pos == "n.":
        po = s.get("plural_only") is True
        if po and (s.get("gender") != [] or s.get("plural") is not None):
            add("S6a", "plural_only", "plural_only 時 gender 要是 []、plural 要是 null")
        if not po and s.get("gender") == []:
            add("S6a", "gender", "gender 是 [] 時要有 plural_only: true")
    if has("refl_optional") and "refl" not in s:
        add("S6b", "refl_optional", "refl_optional 要有 refl")
    if has("fem_plural") and "fem" not in s:
        add("S6c", "fem_plural", "fem_plural 要有 fem")
    parts = s.get("parts") if has("parts") and isinstance(s.get("parts"), list) else None
    pform = s.get("parts_form") if has("parts_form") and isinstance(s.get("parts_form"), list) else None
    if has("parts") != has("parts_form"):
        add("S6d", "parts", "parts 與 parts_form 要同有同無")
    elif parts is not None and pform is not None and (len(parts) != len(pform) or len(parts) < 2):
        add("S6d", "parts", "parts 與 parts_form 長度要相同且至少 2")

    # --- S7 形態字串 ---
    targets = [(k, val(k)) for k in S.FORM_STRING_KEYS] + [(f"forms.{k}", form(k)) for k in S.FORM_KEYS]
    targets += [(f"parts_form[{i}]", x) for i, x in enumerate(pform or []) if nonempty_str(x)]
    for k, v in targets:
        if v is None:
            continue
        why = []
        if ARTICLE.match(v):
            why.append("以冠詞開頭")
        if SICH.search(v):
            why.append("含 sich")
        if BAD_FORM.search(v):
            why.append("含括號、斜線、逗號或分號")
        if why:
            add("S7", k, f"{'、'.join(why)}：{v}", [(k, v)])

    # --- S8 格式 ---
    perf = form("perf")
    if perf and not PERF.match(perf):
        add("S8a", "forms.perf", f"perf 要以「hat 」或「ist 」開頭：{perf}", [("forms.perf", perf)])
    sup, comp = val("sup"), val("comp")
    if sup and not sup.startswith("am "):
        add("S8b", "sup", f"sup 要以「am 」開頭：{sup}", [("sup", sup)])
    gov = val("gov")
    gm = GOV.match(gov) if gov else None
    if gov and not gm:
        add("S8c", "gov", f"gov 要是「+ 格」或「介系詞 + 格」，格只能 Akk／Dat／Gen：{gov}")

    # --- S9a、S9b ---
    if pform and all(nonempty_str(x) for x in pform) and "".join(pform).lower() != w.lower():   # 用 lower：ß 與 ss 不算相同
        add("S9a", "parts_form", f"parts_form 串起來是「{''.join(pform)}」，不等於詞條")
    sep = val("sep")
    if sep and not multi and (not w.startswith(sep) or len(sep) >= len(w)):
        add("S9b", "sep", f"sep「{sep}」不是詞條的開頭", [("sep", sep)])

    # --- S13、W2 可分動詞 ---
    if pos == "v." and sep and not multi:
        for k in ("pres3", "pret"):
            v = form(k)
            if v and v.split()[-1] != sep:
                add("S13a", f"forms.{k}", f"可分動詞的 {k} 最後一個字要是「{sep}」：{v}", [("sep", sep), (f"forms.{k}", v)])
        if perf and len(perf.split()) >= 2:
            part = perf.split()[-1]
            if not part.startswith(sep):
                add("S13b", "forms.perf", f"分詞要以「{sep}」開頭：{perf}", [("sep", sep), ("forms.perf", perf)])
            elif w.startswith(sep):
                base = w[len(sep):]
                # ge- 開頭的不用列例外：分詞去掉 sep 後本來就以 ge 開頭（angehört、aufgegeben）。
                # -ieren 只算前面還有母音的（probieren）；frieren、schmieren 是一般動詞，要有 ge。
                exempt = base.startswith(S.INSEP_PREFIXES) or (base.endswith("ieren") and any(c in VOWELS for c in base[:-5].lower()))
                if not exempt and not part[len(sep):].startswith("ge"):
                    add("W2a", "forms.perf", f"分詞應含「{sep}ge」：{perf}")
    if pos == "v." and multi and "sep" in s:
        add("W2b", "sep", "多字動詞不寫 sep")

    # --- S14 大小寫 ---
    if not multi:
        cl = case_letter(w)
        if cl is not None and pos == "n." and cl.islower():
            add("S14b", "pos", "小寫的單字詞條不得有 n. 義項")
        if cl is not None and pos in ("v.", "adj.", "adv.") and cl.isupper():
            add("S14c", "pos", f"大寫的單字詞條不得有 {pos} 義項")
        plural = s.get("plural") if pos == "n." and nonempty_str(s.get("plural")) else None
        if plural:
            pl = case_letter(plural)
            if pl is None or not pl.isupper():
                add("S14a", "plural", f"名詞複數的第一個字母要大寫：{plural}", [("plural", plural)])

    # --- S15 paradigm ---
    pd = ctx.paradigm.get(w) if ctx.paradigm else None
    if pd and pos == "v." and forms:
        want = {"pres3": (pd.get("praesens") or {}).get("3sg"),
                "pret": (pd.get("praeteritum") or {}).get("3sg"),
                "perf": f"{AUX[pd['aux']]} {pd['partizip2']}" if pd.get("aux") in AUX and pd.get("partizip2") else None}
        for k in S.FORM_KEYS:
            if k in forms and forms[k] != want[k]:
                add("S15", f"forms.{k}", f"paradigm 的 {k} 是 {want[k]!r}，這裡是 {forms[k]!r}", [(f"forms.{k}", forms[k])])

    # --- W3 複合字 ---
    if pos == "n." and parts and len(parts) >= 2 and all(nonempty_str(x) for x in parts) and ctx.given_index is not None:
        last = ctx.given_index.get(parts[-1])
        if not last or not (last.get("gender") or last.get("plural")):
            rep.stats["w3_nodata"] += 1
        else:
            g = s.get("gender")
            if last.get("gender") and isinstance(g, list) and g and not set(map(str, g)) <= set(last["gender"]):
                add("W3a", "gender", f"複合字的性別應同末成分 {parts[-1]}（{last['gender']}）：{g}")
            pl = s.get("plural")
            if last.get("plural") and nonempty_str(pl) and not pl.casefold().endswith(last["plural"].casefold()):
                add("W3b", "plural", f"複合字的複數應以末成分 {parts[-1]} 的複數「{last['plural']}」結尾：{pl}")

    # --- W4 比較級 ---
    if pos in ("adj.", "adv."):
        if comp and not comp.endswith("er") and comp not in S.COMP_IRREGULAR:
            add("W4a", "comp", f"comp 應以 -er 結尾：{comp}")
        if sup and sup.startswith("am ") and not sup.endswith("ten"):
            add("W4a", "sup", f"sup 應以 -ten 結尾：{sup}")
        if bool(comp) != bool(sup):
            add("W4b", "comp", "comp 與 sup 一有一無")
        if s.get("indecl") is True and (comp or sup):
            add("W4c", "indecl", "indecl 卻有比較級或最高級")

    # --- W5 ---
    if pos == "n." and ("fem" in s or s.get("weak") is True) and isinstance(s.get("gender"), list) and "m" not in s["gender"]:
        add("W5", "gender", "有 fem 或 weak，但性別沒有 m")

    # --- W9a ---
    if gm and gm.group(1) and gm.group(1) not in S.PREPOSITIONS:
        add("W9a", "gov", f"gov 的介系詞不在清單：{gm.group(1)}")

    # --- F1 ---
    note = s.get("note") if isinstance(s.get("note"), str) else None
    if note is not None and "note" in allowed and len(note) > P("note_max", 60):
        add("F1", "note", f"note {len(note)} 字，上限 {P('note_max', 60)}")

    # --- S11、W7 中文 ---
    for i, z in enumerate(zh):
        bad = simp(z)
        if bad:
            add("S11", f"zh[{i}]", f"疑似簡體字：{''.join(dict.fromkeys(bad))}")
        if LATIN.search(ABBR.sub("", z)):
            add("W7b", f"zh[{i}]", f"zh 含拉丁字母（德文搭配寫進 note）：{z}")
        if HALF_PUNCT.search(z):
            add("W7c", f"zh[{i}]", f"中文旁邊用了半形標點：{z}")
    if note is not None:
        bad = simp(note)
        if bad:
            add("S11", "note", f"疑似簡體字：{''.join(dict.fromkeys(bad))}")
        if HALF_PUNCT.search(note):
            add("W7c", "note", f"中文旁邊用了半形標點：{note}")
    for term, memo in de_taiwan_terms.hits(zh + ([note] if note else []), topics if isinstance(topics, list) else ()):
        add("W7a", "", f"可能是大陸用語：{term}" + (f"（{memo}）" if memo else ""))

    # --- I1 ---
    if parts and ctx.index is not None:
        for i, x in enumerate(parts):
            if nonempty_str(x) and x not in ctx.index:
                add("I1", f"parts[{i}]", f"組成字「{x}」不在字表")


# ---------- 整份檔案的檢查 ----------

def check_file(entries, syntax_bad, rnd, ctx, meta=None):
    """entries、syntax_bad、meta 來自 load_output；rnd 是輪次檔的內容。回傳結果 dict。
    直接呼叫（不經 load_output）時 meta 可省略：沒有語法錯誤就當成整份合法。"""
    meta = meta or {"whole_ok": not syntax_bad, "error": None, "cut_tail": False}
    rep = Report(ctx)
    recs = rnd["words"]
    exp = [r["word"] for r in recs]
    pos_of = {w: i for i, w in enumerate(exp)}
    near = {nfc(w).casefold(): w for w in exp}

    words = []
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or not isinstance(e.get("word"), str):
            rep.add("S1f", i, "(整體)", f"[{i}]", "陣列元素不是物件，或 word 不是字串")
            words.append(None)
        else:
            words.append(e["word"])
    got = [w for w in words if w is not None]
    got_set = set(got)

    extras = [w for w in got if w not in pos_of]
    dups = sorted({w for w in got if got.count(w) > 1}, key=lambda w: pos_of.get(w, 0))
    missing = [w for w in exp if w not in got_set]
    bad_words = {w for w, _, _ in syntax_bad if w in pos_of}
    in_order = [w for w in got if w in pos_of]
    order_ok = in_order == sorted(set(in_order), key=pos_of.get) or bool(dups)

    # 截斷＝收到的是輪次檔「合法且非空的前段」：至少一筆、沒有多的或重複的、順序相同，
    # 而且檔案本身要嘛整份合法（只是後面沒寫），要嘛只有最後一行壞掉、前面每一行都完整（meta.cut_tail）。
    # 空檔、壞編碼、整份純文字、少逗號、重複的鍵、巢狀太深都不算截斷，照一般語法錯誤擋關。
    # 這裡只看「收下的每一筆都完整、而且是連續前段」，不看缺多少：缺漏比例（missing_ratio）由總管判斷。
    prefix = bool(got) and bool(missing) and not extras and not dups and None not in words and got == exp[:len(got)]
    clean = (meta["whole_ok"] and not syntax_bad) or meta["cut_tail"]
    truncated = prefix and clean
    late = ctx.stage == "A" and ctx.attempt >= ctx.rules.param("truncate_accept_attempt", 3)
    accept_tail = truncated and late
    # 字全部到齊、每一行都完整，只少最後收尾的 ]：到了會收前段的那一次，沒有理由反而不收完整的。
    # 條件比截斷更窄：補上收尾後整份能嚴格解析（meta.closable），沒有任何一行壞掉，字與順序和輪次檔完全相同。
    accept_unclosed = late and meta.get("closable", False) and not syntax_bad and None not in words and got == exp

    if accept_unclosed:
        rep.add("S1t", 0, "(整體)", "", "只少最後收尾的 ]：字全部到齊、每一行都完整，照收")
    elif not meta["whole_ok"] and not accept_tail:
        rep.add("S1a", 0, "(整體)", "", f"整份不是合法的 JSON：{meta['error']}" + ("（已改成逐行解析，只為了指出壞在哪一個字）" if entries else ""))
    for word, ln, msg in syntax_bad:
        if accept_tail:
            continue
        rep.add("S1a", pos_of.get(word, 0), word if word in pos_of else "(整體)", f"第{ln}行" if ln else "word", f"JSON 語法錯誤：{msg}")
    for w in extras:
        hint = near.get(nfc(w).casefold())
        rep.add("S1c", 0, w, "word", "不在輪次檔裡的字" + (f"（輪次檔是「{hint}」：大小寫或編碼不同）" if hint else ""))
    for w in dups:
        rep.add("S1d", pos_of.get(w, 0), w, "word", f"重複 {got.count(w)} 次")
    for w in missing:
        if accept_tail:
            rep.add("S1t", pos_of[w], w, "word", "截斷：缺的字在尾端，列入待補")
            rep.pending.append({"word": w, "round": rnd.get("round"), "stage": ctx.stage, "reason": "truncated"})
        elif w not in bad_words:                      # 語法壞掉的字已經報 S1a，不重複報漏字
            rep.add("S1b", pos_of[w], w, "word", "輪次檔裡的字沒有出現（漏字）")
    if not order_ok:
        rep.add("S1e", 0, "(整體)", "", "順序與輪次檔不同")

    seen, n_ok, n_err, n_senses, n_zh = set(), 0, 0, 0, 0
    for e, w in zip(entries, words):
        if w is None or w not in pos_of or w in seen:
            continue
        seen.add(w)
        try:
            kind = check_entry(rep, pos_of[w], e, recs[pos_of[w]])
        except Exception as ex:                       # 最後一道保險：單一詞條讓檢查程式出錯時，照樣產出報告並擋關
            rep.add("X0", pos_of[w], w, "", f"檢查程式內部錯誤：{type(ex).__name__}（{safe(str(ex))[:80]}）")
            kind = "ok"
        if kind == "error":
            n_err += 1
        else:
            n_ok += 1
            ss = [s for s in e.get("senses", []) if isinstance(s, dict)] if isinstance(e.get("senses"), list) else []
            n_senses += len(ss)
            n_zh += sum(len(s["zh"]) for s in ss if isinstance(s.get("zh"), list))

    # W8a：同輪重複（只差大小寫的同概念字不算）
    by_emoji = {}
    for e, w in zip(entries, words):
        if w in pos_of and isinstance(e.get("emoji"), str):
            by_emoji.setdefault(emoji_key(e["emoji"]), []).append(w)
    for em, ws in by_emoji.items():
        for w in ws[1:]:
            others = [x for x in ws if x != w and not same_concept(x, w)]
            if others:
                rep.add("W8a", pos_of[w], w, "emoji", f"{em} 與同輪的「{others[0]}」重複")

    for name, v, why in (("S15、S5c 的 defective 例外", ctx.paradigm, "--paradigm"), ("I1", ctx.index, "--index"),
                         ("W3", ctx.given_index, "--rounds-dir"), ("W8a 的歷史比對", ctx.used_emoji, "--used-emoji")):
        if v is None:
            rep.skipped.append(f"{name}（沒有 {why}）")
    rep.skipped.append("S12、I3（回報檔，第 ② 段）")

    rep.findings.sort(key=lambda f: (f["idx"], f["rule"], f["path"]))
    errors, warns, info = rep.of("ERROR"), rep.of("WARN"), rep.of("INFO")
    band = ctx.rules.param("band", 25)
    bands = []
    for b in range(0, len(exp), band):
        rng = range(b, min(b + band, len(exp)))
        bands.append({"from": b + 1, "to": rng[-1] + 1, "got": sum(1 for w in exp[b:b + band] if w in got_set),
                      "errors": sum(1 for f in errors if f["idx"] in rng), "warns": sum(1 for f in warns if f["idx"] in rng)})
    by_rule = {}
    for f in rep.findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1

    def pub(f):
        o = {"rule": f["rule"], "word": safe(f["word"]), "seq": recs[f["idx"]]["seq"] if f["word"] in pos_of else None,
             "path": safe(f["path"]), "msg": safe(f["msg"])}
        for k in ("respond", "from_given"):
            if f.get(k):
                o[k] = True
        return o

    return {
        "tool": "de_check_word", "rules_version": ctx.rules.version, "round": rnd.get("round"),
        "stage": ctx.stage, "attempt": ctx.attempt, "expected": len(exp), "got": len(got_set & set(exp)),
        "gate": "REPORT" if ctx.stage == "P" else ("FAIL" if errors else "PASS"),
        "counts": {"ERROR": len(errors), "WARN": len(warns), "INFO": len(info),
                   "respond": sum(1 for f in warns if f.get("respond"))},
        "signature": signature(errors),
        "truncated": truncated, "missing_ratio": round(len(missing) / len(exp), 4) if exp else 0,
        "parse": {"whole_ok": meta["whole_ok"], "cut_tail": meta["cut_tail"], "syntax_errors": len(syntax_bad)},
        "errors": [pub(f) for f in errors], "warns": [pub(f) for f in warns], "info": [pub(f) for f in info],
        "doubts": rep.doubts, "pending": rep.pending, "skipped": rep.skipped,
        "stats": {"entries": n_ok, "error_entries": n_err,
                  "senses_avg": round(n_senses / n_ok, 3) if n_ok else None,
                  "meanings_avg": round(n_zh / n_ok, 3) if n_ok else None,
                  "w3_nodata": rep.stats["w3_nodata"], "bands": bands, "by_rule": dict(sorted(by_rule.items()))},
    }


def render_check(res, name):
    c = res["counts"]
    out = [f"# 檢查報告：{name}", "",
           f"- 輪次 {res['round']}，階段 {res['stage']}，第 {res['attempt']} 次；輪次檔 {res['expected']} 字，收到 {res['got']} 字",
           f"- 結果：**{res['gate']}**；ERROR {c['ERROR']}、WARN {c['WARN']}（其中 C 要回應 {c['respond']}）、列出 {c['INFO']}",
           f"- 錯誤簽章：{res['signature']}；規則檔版本 {res['rules_version']}"]
    if res["truncated"]:
        out.append(f"- 截斷：缺的字全在尾端（缺 {res['expected'] - res['got']} 字，{res['missing_ratio']:.0%}）")
    st = res["stats"]
    out += [f"- 平均義項數 {st['senses_avg']}、平均意思數 {st['meanings_avg']}；A 回報無法處理 {st['error_entries']} 字；W3 末成分無資料 {st['w3_nodata']} 筆",
            "", "| 範圍 | 收到 | ERROR | WARN |", "|---|---|---|---|"]
    out += [f"| {b['from']}–{b['to']} | {b['got']} | {b['errors']} | {b['warns']} |" for b in st["bands"]]

    def lines(items):
        return [f"- #{f['seq'] if f['seq'] is not None else '-'} {f['word']}｜{f['rule']}｜{f['path'] or '(整個字)'}｜{f['msg']}" for f in items] or ["- 無"]

    out += ["", "## ERROR", ""] + lines(res["errors"])
    out += ["", "## WARN（C 要逐筆回應）", ""] + lines([f for f in res["warns"] if f.get("respond")])
    out += ["", "## WARN（不需回應）", ""] + lines([f for f in res["warns"] if not f.get("respond")])
    out += ["", "## 只列出", ""] + lines(res["info"])
    if res["doubts"]:
        out += ["", "## D 寫入的疑義（鎖定值本身沒通過檢查）", ""] + [f"- {d['word']}｜{d['path']}＝{d['given']!r}｜{d['from'][0]['reason']}" for d in res["doubts"]]
    out += ["", "## 略過的檢查", ""] + [f"- {x}" for x in res["skipped"]]
    return "\n".join(out) + "\n"


# ---------- 對答案模式 ----------

MAIN_FIELDS = ("gender", "plural", "forms.pres3", "forms.pret", "forms.perf")
VALUE_FIELDS = ("plural", "fem", "fem_plural", "sep", "comp", "sup", "forms.pres3", "forms.pret", "forms.perf")


def _has_extra(ans, senses, field, value, pos):
    """這一格答對了，但同詞性的義項裡還有答案以外的值（多報）。只看有具體值的欄位。
    null（或沒有這個鍵）是「這個義項不適用」，不算；其他不等於答案的值都算，型態不對的（陣列、物件）也算。
    用逐一比較、不放進 set：義項裡的值可能是陣列或物件，不能雜湊。
    forms 的三格：同詞性的義項把整個 forms 寫成物件以外的東西（陣列、字串），也算多報。
    refl_use＝only（只能反身）：同詞性的義項沒有 refl、或標了 refl_optional，就是矛盾的義項，算多報。
    已知限制：sg_only、plural_only、refl_use＝some 沒有具體值可比，多報算不到。"""
    group = [s for _, s in _senses_of(senses, *pos)]
    if field == "refl_use":
        return value == "only" and any("refl" not in s or s.get("refl_optional") is True for s in group)
    if field.startswith("forms.") and any(s.get("forms") is not None and not isinstance(s["forms"], dict) for s in group):
        return True
    if field == "gender":
        allowed = set(ans["gender"])
        for s in group:
            g = s.get("gender")
            if isinstance(g, list):
                if any(str(x) not in allowed for x in g):
                    return True
            elif g is not None:
                return True
        return False
    if field in VALUE_FIELDS:
        return any(v is not None and v != value for v in (_current(s, field) for s in group))
    return False


def check_answers(entries, answers, order=None, band=25, syntax_bad=(), meta=None):
    """answers＝{詞條: 與 given 同格式的答案}。每個（詞條, 欄位）算一格，gender 整個欄位算一格。
    三個數字：
      wrong       照鎖定規則 L（答案的值出現在至少一個對應詞性的義項）算的錯
      extra       答對了但同詞性還有別的值（多報；A 多寫義項湊答案會落在這裡）
      wrong_first 只看該詞性第一個義項（診斷用；多性別分在不同義項的字也會被算進來）
    沒評到（unscored）的格子：該字沒有輸出、重複出現、是 {word,error}、或 senses 不是陣列。
    rate＝錯／有評到的格數；rate_all＝（錯＋沒評到）／全部格數；
    rate_rank＝（錯＋多報＋沒評到）／全部格數，排名用這個（wrong 與 extra 互斥：多報只在沒錯的格子算）。
    eligible（可不可以進排名）：沒有語法錯誤、沒有重複的字、輪次檔的字全部都有輸出。"""
    if not isinstance(band, int) or band < 1:
        raise Fatal(f"分段字數要是正整數：{band!r}")
    meta = meta or {"whole_ok": not syntax_bad, "error": None, "cut_tail": False}
    words = [e["word"] for e in entries if isinstance(e, dict) and isinstance(e.get("word"), str)]
    dup = sorted({w for w in words if words.count(w) > 1})
    by_word = {}
    for e in entries:
        if isinstance(e, dict) and isinstance(e.get("word"), str) and e["word"] not in dup:
            by_word[e["word"]] = e
    full = list(order) if order else list(answers)      # 分段照輪次檔的位置切（每段裡只算有答案的字）
    order = [w for w in full if w in answers]
    pos_of = {w: i for i, w in enumerate(order)}
    fields, wrong_list, unscored, per_word, extra_of = {}, [], {}, {}, {}
    zero = {"total": 0, "unscored": 0, "wrong": 0, "extra": 0, "wrong_first": 0}

    def cell(field):
        return fields.setdefault(field, dict(zero))

    for w in order:
        ans = answers[w]
        tests = _lock_tests(ans)
        names = list(dict.fromkeys(t[0] for t in tests))
        e = by_word.get(w)
        why = ("duplicate" if w in dup else "missing" if e is None else "error" if "error" in e
               else "bad" if not isinstance(e.get("senses"), list) else None)
        if why:
            unscored[w] = why
            for field in names:
                c = cell(field)
                c["total"] += 1
                c["unscored"] += 1
            continue
        senses = [s for s in e["senses"] if isinstance(s, dict)]
        violations, _ = lock_check(ans, senses)
        bad = {}
        for v in violations:
            bad.setdefault(v["field"], v)
        first = first_sense_ok(ans, senses)
        per_word[w] = set(bad)
        extra_of[w] = 0
        for field in names:
            c = cell(field)
            c["total"] += 1
            if field in bad:
                c["wrong"] += 1
                v = bad[field]
                wrong_list.append({"word": w, "field": field, "answer": ans["gender"] if field == "gender" else v["value"],
                                   "got": v["got"], "no_pos": v["no_pos"]})
            elif any(_has_extra(ans, senses, f, val, pos) for f, val, pos, _, _ in tests if f == field):
                c["extra"] += 1
                extra_of[w] += 1
            if not first.get(field, True):
                c["wrong_first"] += 1

    def finish(c):
        n = c["total"] - c["unscored"]
        c["rate"] = round(c["wrong"] / n, 4) if n else None
        c["rate_all"] = round((c["wrong"] + c["unscored"]) / c["total"], 4) if c["total"] else None
        c["rate_rank"] = round((c["wrong"] + c["extra"] + c["unscored"]) / c["total"], 4) if c["total"] else None
        c["rate_first"] = round(c["wrong_first"] / n, 4) if n else None
        return c

    def merge(names):
        c = dict(zero)
        for n in names:
            for k in zero:
                c[k] += fields.get(n, {}).get(k, 0)
        return finish(c)

    for c in fields.values():
        finish(c)
    groups = {"冠詞（gender）": merge(["gender"]), "複數（plural）": merge(["plural"]),
              "三態（forms 三格）": merge(["forms.pres3", "forms.pret", "forms.perf"]),
              "主指標合計": merge(MAIN_FIELDS), "全部欄位": merge(list(fields))}
    verbs_all = [w for w in order if "forms" in answers[w]]
    verbs = [w for w in verbs_all if w in per_word]
    verbs_bad = [w for w in verbs if any(f.startswith("forms.") for f in per_word[w])]
    bands = []
    for b in range(0, len(full), band):
        ws = [w for w in full[b:b + band] if w in answers]
        cells = sum(len({t[0] for t in _lock_tests(answers[w])}) for w in ws)
        scored = sum(len({t[0] for t in _lock_tests(answers[w])}) for w in ws if w in per_word)
        bad = sum(len(per_word[w]) for w in ws if w in per_word)
        more = sum(extra_of.get(w, 0) for w in ws)
        bands.append({"from": b + 1, "to": min(b + band, len(full)), "words": len(ws), "cells": cells, "scored": scored, "wrong": bad,
                      "extra": more,
                      "rate": round(bad / scored, 4) if scored else None,
                      "rate_all": round((bad + cells - scored) / cells, 4) if cells else None,
                      "rate_rank": round((bad + more + cells - scored) / cells, 4) if cells else None})
    absent = [w for w in full if w not in by_word and w not in dup] if order is not None else []
    reasons = []
    if not meta["whole_ok"]:
        reasons.append(f"整份不是合法的 JSON：{meta['error']}")
    if syntax_bad:
        reasons.append(f"語法錯誤 {len(syntax_bad)} 筆")
    if dup:
        reasons.append(f"重複的字 {len(dup)} 個")
    if absent:
        reasons.append(f"沒有輸出的字 {len(absent)} 個")
    total = groups["全部欄位"]
    return {"tool": "de_check_word", "mode": "answers",
            "eligible": not reasons, "ineligible_reasons": reasons,
            "words": len(order), "words_scored": len(per_word),
            "coverage": round((total["total"] - total["unscored"]) / total["total"], 4) if total["total"] else None,
            "syntax_errors": len(syntax_bad), "duplicate_words": [safe(w) for w in dup],
            "absent_words": [safe(w) for w in absent], "unscored_words": {safe(w): r for w, r in unscored.items()},
            "groups": groups, "fields": dict(sorted(fields.items())),
            "verbs": {"total": len(verbs_all), "scored": len(verbs), "any_wrong": len(verbs_bad),
                      "rate": round(len(verbs_bad) / len(verbs), 4) if verbs else None,
                      "rate_all": round((len(verbs_bad) + len(verbs_all) - len(verbs)) / len(verbs_all), 4) if verbs_all else None},
            "bands": bands, "wrong": sorted(wrong_list, key=lambda x: (pos_of[x["word"]], x["field"]))}


def render_answers(res, name):
    """回傳 (統計, 明細)。統計沒有答案的值，可以印到畫面；明細含答案，只能寫進有權讀答案的地方。"""
    def pct(x):
        return "—" if x is None else f"{x:.1%}"
    why = {"missing": "沒有輸出", "duplicate": "重複出現", "error": "A 回報無法處理", "bad": "senses 不是陣列"}
    out = [f"# 對答案報告：{name}", "",
           "- 排名資格：" + ("**符合**" if res["eligible"] else "**不符合**（" + "；".join(res["ineligible_reasons"]) + "）"),
           f"- 有答案的字 {res['words']}，評到 {res['words_scored']}；格子覆蓋率 {pct(res['coverage'])}",
           f"- 動詞（以字計）：{res['verbs']['any_wrong']}／{res['verbs']['scored']} 個至少錯一格（{pct(res['verbs']['rate'])}；沒評到算錯 {pct(res['verbs']['rate_all'])}）",
           "- 錯誤率＝錯／有評到的格數；「沒評到算錯」＝（錯＋沒評到）／全部格數",
           "- 多報＝答對了但同詞性的義項還有別的值；「排名用」＝（錯＋多報＋沒評到）／全部格數，**排名看這一欄**",
           "- 「只看第一個義項」是診斷用",
           "", "| 項目 | 格數 | 沒評到 | 錯 | 錯誤率 | 沒評到算錯 | 多報 | 排名用 | 只看第一個義項 |", "|---|---|---|---|---|---|---|---|---|"]
    for k, c in list(res["groups"].items()) + list(res["fields"].items()):
        out.append(f"| {k} | {c['total']} | {c['unscored']} | {c['wrong']} | {pct(c['rate'])} | {pct(c['rate_all'])} | {c['extra']} | {pct(c['rate_rank'])} | {pct(c['rate_first'])} |")
    out += ["", "| 範圍（輪次檔的位置） | 有答案的字 | 格數 | 評到 | 錯 | 錯誤率 | 沒評到算錯 | 多報 | 排名用 |", "|---|---|---|---|---|---|---|---|---|"]
    out += [f"| {b['from']}–{b['to']} | {b['words']} | {b['cells']} | {b['scored']} | {b['wrong']} | {pct(b['rate'])} | {pct(b['rate_all'])} | {b['extra']} | {pct(b['rate_rank'])} |" for b in res["bands"]]
    detail = ["", "> 以下含標準答案，不能放進 A、B、C 讀得到的地方。", "", "## 錯的格子", ""]
    detail += [f"- {safe(x['word'])}｜{x['field']}｜答案 {x['answer']!r}｜" + ("沒有這個詞性的義項" if x["no_pos"] else f"輸出 {safe(repr(x['got']))}") for x in res["wrong"]] or ["- 無"]
    if res["unscored_words"]:
        detail += ["", "## 沒評到的字", ""] + [f"- {w}：{why[r]}" for w, r in res["unscored_words"].items()]
    return "\n".join(out) + "\n", "\n".join(detail) + "\n"


# ---------- 命令列 ----------

def _write(path, text):
    with open(path, "w", encoding="utf-8", errors="backslashreplace", newline="\n") as f:
        f.write(text)


def _positive(v):
    n = int(v)
    if n < 1:
        raise argparse.ArgumentTypeError("要是正整數")
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description="德語版單字管線的 D 檢查")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="照規則檔檢查 A／P／F 的輸出")
    c.add_argument("output")
    c.add_argument("round")
    c.add_argument("--stage", choices=STAGES, required=True)
    c.add_argument("--attempt", type=_positive, default=1)
    c.add_argument("--rules", default=os.path.join(HERE, "de_check_rules.json"))
    c.add_argument("--paradigm")
    c.add_argument("--index")
    c.add_argument("--rounds-dir")
    c.add_argument("--used-emoji")
    c.add_argument("--json", dest="jsonout")
    c.add_argument("--out")
    a = sub.add_parser("answers", help="對答案模式（--json、--out、--print 的內容含標準答案）")
    a.add_argument("output")
    a.add_argument("answers")
    a.add_argument("--round")
    a.add_argument("--rules", default=os.path.join(HERE, "de_check_rules.json"))
    a.add_argument("--band", type=_positive, help="分段字數；沒給就用規則檔 params.band")
    a.add_argument("--json", dest="jsonout")
    a.add_argument("--out")
    a.add_argument("--print", dest="show", action="store_true", help="把含答案的明細也印到畫面（預設只印統計，避免進公開的執行紀錄）")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        entries, bad, meta = load_output(args.output)
        name = os.path.basename(args.output)
        if args.cmd == "check":
            ctx = Ctx(Rules(args.rules), args.stage, args.attempt,
                      paradigm=load_paradigm(args.paradigm) if args.paradigm else None,
                      index=load_index(args.index) if args.index else None,
                      given_index=load_given_index(args.rounds_dir) if args.rounds_dir else None,
                      used_emoji=load_used_emoji(args.used_emoji) if args.used_emoji else None)
            res = check_file(entries, bad, read_json(args.round, "輪次檔"), ctx, meta)
            text = shown = render_check(res, name)
            code = 1 if res["gate"] == "FAIL" else 0
        else:
            ans = read_json(args.answers, "答案檔")["answers"]
            order = [r["word"] for r in read_json(args.round, "輪次檔")["words"]] if args.round else None
            band = args.band or Rules(args.rules).param("band", 25)
            res = check_answers(entries, ans, order, band, bad, meta)
            summary, detail = render_answers(res, name)
            text = summary + detail
            shown = text if args.show else summary        # 明細含答案：預設只寫檔，畫面只留統計
            code = 0 if res["eligible"] else 1
    except Fatal as e:
        print(f"[de_check_word] {e}", file=sys.stderr)
        return 2
    if args.jsonout:
        _write(args.jsonout, dump_report(res))
    if args.out:
        _write(args.out, text)
    print(shown if len(shown) < 6000 else shown[:6000] + "\n…（完整內容見 --out）")
    return code


if __name__ == "__main__":
    sys.exit(main())
