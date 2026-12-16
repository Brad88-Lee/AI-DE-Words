#!/usr/bin/env python3
"""de_check_example.py — 德語版例句管線（輪次前綴 E）的 D 檢查（不用 AI）。A、P、F 三個階段共用。

用法：
  python3 -I de_check_example.py check <輸出.json> <輪次檔.json> --stage A|P|F [--attempt N]
          [--rules de_check_rules_example.json] [--accepted-dir word/] [--lexicon final/de_final.json]
          [--json 結果.json] [--out 報告.md]
  python3 -I de_check_example.py round <輪次檔.json>        只驗輪次檔的格式，印摘要
  python3 -I de_check_example.py norm <句子> [更多句子…]      印正規化結果與 sha256（和私有端的比對程式核對向量用）

check：照 de_check_rules_example.json 的等級檢查。--accepted-dir 給了才做跨輪重複（E6c）：讀資料夾裡
       全部 E####F.json，略過目前這一輪；--lexicon 給了才統計 lemmas 的 w 不在字表的筆數（只統計，不報）。
結束碼：check — 0＝通過（P 階段一律 0）、1＝有 ERROR；round — 0＝格式對；三個指令都是 2＝用法或環境錯誤
        （缺檔、輪次檔格式錯、已收的 F 讀不了）。

規格：D0206（草稿）＋ D0208 第三節（衝突以 D0208 為準）：
  R03 交不出、截斷＝這一次 A 失敗（不收前段、沒有佔位）；R04 目標字定位；R07 不重複；
  R09 長度與正規化；R10 確定的格式擋、可疑的只警告；R11 lemmas。
和單字管線的關係：只 import de_check_word 的通用工具（嚴格 JSON、讀 AI 輸出與截斷判斷、簡體字、簽章、寫檔），
不用單字的規則檔、詞形索引、paradigm、emoji、疑義、待補。單字的 de_check_rules.json 不動。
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
import de_check_word as W      # noqa: E402  通用工具
import de_taiwan_terms         # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STAGES = ("A", "P", "F")
LEVELS = ("ERROR", "WARN", "INFO", "OFF")
LEN_NAMES = ("短", "中", "長")
CEFR = ("A1", "A2", "B1")
EXAMPLE_KEYS = ("de", "zh", "m", "form", "len", "lemmas")
ROUND_NAME = re.compile(r"^E\d{4}$")
ACCEPTED_F = re.compile(r"^(E\d{4})F\.json$")
SUBCLAUSE = ("weil", "dass", "wenn", "ob", "obwohl", "damit", "bevor", "nachdem", "falls")
SUBCLAUSE_SOFT = ("als", "während")
REFL = {"mich", "dich", "sich", "uns", "euch", "mir", "dir"}
CONTENT_POS = {"n.", "v.", "adj.", "num."}
ELLIPSIS = ("…", "...")
QUOTE_BRACKET = set('"„“”‚‘«»‹›()[]{}（）「」『』〈〉《》')
APOSTROPHES = {"'", "’"}
CJK = re.compile("[一-鿿㐀-䶿]")
ZH_END = ("。", "？", "！")
HYPHENS = "-‐‑"
UMLAUT = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "s"})

Fatal = W.Fatal


# ---------- 正規化、字數、字界（版本化；改了要升 norm_version） ----------

NORM_VERSION = 1


def normalize(text):
    """重複比對用的正規化，第 1 版（和私有端比對程式的 normalize 相同；兩邊用 tests/fixtures/example/norm_vectors.json 核對）：
    NFC → lower()（ß 保持 ß）→ Unicode 類別 P*、S* 的字元換成空白 → 合併空白、去頭尾。"""
    t = unicodedata.normalize("NFC", text).lower()
    t = "".join(" " if unicodedata.category(ch)[0] in ("P", "S") else ch for ch in t)
    return " ".join(t.split())


def norm_sha(text):
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


def count_words(text):
    """字數：依 Unicode 空白切開；不含任何字母或數字的塊（獨立的標點、符號，例如 – 或 €）不算。
    字內的連字號、3,50、12:30 都在同一塊裡，各算一個；分開寫的可分前綴自成一塊，算一個。"""
    return sum(1 for tok in text.split() if any(unicodedata.category(c)[0] in "LN" for c in tok))


def is_wc(ch):
    """字的一部分：字母、組合符號、數字、連字號（E-Mail、E-Mail-Adresse 都是一整個字）。"""
    return unicodedata.category(ch)[0] in "LMN" or ch in HYPHENS


def edges_ok(seg):
    return bool(seg) and is_wc(seg[0]) and is_wc(seg[-1])


def candidates(de, seg, mode, strict=True):
    """seg 在 de 裡可以成立的位置 [(起, 迄)]（迄不含）。
    mode：word＝前後都是字界；prefix＝前面是字界（某個字的開頭）；suffix＝後面是字界（某個字的結尾）。
    affix（prefix／suffix）在 strict 時，所在的字要比片段長（不能單獨成字）。"""
    out, n, p = [], len(seg), de.find(seg)
    while p != -1:
        e = p + n
        before = p > 0 and is_wc(de[p - 1])
        after = e < len(de) and is_wc(de[e])
        if mode == "word":
            ok = not before and not after
        elif mode == "prefix":
            ok = not before and (after or not strict)
        else:
            ok = not after and (before or not strict)
        if ok:
            out.append((p, e))
        p = de.find(seg, p + 1)
    return out


def solve(de, groups, fixed=(), order_from=None, limit=20000):
    """在 de 裡替每一組片段找位置。groups＝[[(片段, mode, strict), …], …]。
    同一組的片段依序、不重疊；所有位置彼此不重疊，也不碰 fixed。
    order_from＝k：第 k 組之後各組第一段的起點要嚴格遞增（lemmas 的排序）。
    回傳 [[(起, 迄), …], …]；找不到回傳 None；超過 limit 步回傳 "limit"。"""
    cands = [[candidates(de, s, m, st) for s, m, st in g] for g in groups]
    used = list(fixed)
    out = [[None] * len(g) for g in groups]
    steps = [0]

    def free(sp):
        return all(sp[1] <= a or sp[0] >= b for a, b in used)

    def rec(gi, si, prev_end, last_first):
        steps[0] += 1
        if steps[0] > limit:
            raise OverflowError
        if gi == len(groups):
            return True
        if si == len(groups[gi]):
            return rec(gi + 1, 0, 0, last_first)
        for sp in cands[gi][si]:
            if sp[0] < prev_end or not free(sp):
                continue
            if si == 0 and order_from is not None and gi >= order_from and last_first is not None and sp[0] <= last_first:
                continue
            used.append(sp)
            out[gi][si] = sp
            nxt_first = sp[0] if (si == 0 and order_from is not None and gi >= order_from) else last_first
            if rec(gi, si + 1, sp[1], nxt_first):
                return True
            used.pop()
        return False

    try:
        return [list(g) for g in out] if rec(0, 0, 0, None) else None
    except OverflowError:
        return "limit"


# ---------- 詞條類型與目標字定位（D0208 R04） ----------

def entry_kind(word):
    if len(word) > 1 and word.startswith("-"):
        return "suffix"
    if len(word) > 1 and word.endswith("-"):
        return "prefix"
    if " " in word:
        return "multi"
    return "single"


def entry_tokens(word):
    return [t for t in word.split() if t not in ELLIPSIS]


def fold(s):
    return s.casefold().translate(UMLAUT)


def _share(a, b):
    """兩個字的前 4 個字母相同（不足 4 個字母就比整個字；變音折疊、不分大小寫）。"""
    a, b = fold(a), fold(b)
    k = min(4, len(a))
    return b[:k] == a[:k]


def target_spec(word, sense, form):
    """檢查 form 合不合詞條類型，回傳 (片段清單 [(片段, mode, strict)], 錯誤 [(規則, 訊息)], 警告 [(規則, 訊息)])。"""
    kind, errs, warns = entry_kind(word), [], []
    pos, sep = sense.get("pos"), sense.get("sep")
    if kind in ("prefix", "suffix"):
        stem = word[:-1] if kind == "prefix" else word[1:]
        if len(form) != 1:
            errs.append(("E9e", f"affix 的 form 只能有一段，寫了 {len(form)} 段"))
        elif form[0].casefold() != stem.casefold():
            errs.append(("E9e", f"affix 的 form 要等於「{stem}」（不含連字號、不分大小寫），寫的是「{form[0]}」"))
        return [(s, kind, True) for s in form], errs, warns
    if kind == "single":
        if isinstance(sep, str) and sep:
            if len(form) > 2:
                errs.append(("E9e", f"可分動詞的 form 最多兩段，寫了 {len(form)} 段"))
            elif len(form) == 1 and not form[0].casefold().startswith(sep.casefold()):
                errs.append(("E9c", f"可分動詞只寫一段時要以前綴「{sep}」開頭（合寫），寫的是「{form[0]}」；前綴分開時要寫兩段"))
            elif len(form) == 2 and form[1] != sep:
                errs.append(("E9c", f"可分動詞的第二段要是前綴「{sep}」，寫的是「{form[1]}」"))
            if any(" " in s for s in form):
                errs.append(("E9e", "可分動詞的每一段只能是一個字"))
        else:
            if len(form) != 1:
                errs.append(("E9e", f"一般字的 form 只能有一段，寫了 {len(form)} 段"))
            else:
                toks = form[0].split(" ")
                sup = pos in ("adj.", "adv.") and len(toks) == 2 and toks[0] in ("am", "Am")
                if len(toks) > 1 and not sup:
                    errs.append(("E9e", f"一般字的 form 只能是一個字，寫的是「{form[0]}」"))
        if sense.get("refl"):
            bad = [t for s in form for t in s.split(" ") if t.casefold() in REFL]
            if bad:
                errs.append(("E9e", f"反身代名詞不算進 form：{bad[0]}"))
        return [(s, "word", True) for s in form], errs, warns
    # 多字詞條
    need = entry_tokens(word)
    got = [t for s in form for t in s.split(" ")]
    if len(got) < len(need):
        errs.append(("E9c", f"多字詞條有 {len(need)} 個字，form 只有 {len(got)} 個字"))
    if not any(_share(n, t) for n in need for t in got):
        warns.append(("E9m", "form 裡沒有任何一個字和詞條的字前 4 個字母相同"))
    return [(s, "word", True) for s in form], errs, warns


def locate(de, word, sense, form, limit=20000):
    """目標字定位（給檢查與之後的定稿、題型共用）。回傳 (spans 或 None, 錯誤, 警告)。spans＝[(起, 迄), …]，照 form 的順序。"""
    segs, errs, warns = target_spec(word, sense, form)
    if errs:
        return None, errs, warns
    for s, mode, _ in segs:
        if not edges_ok(s):
            return None, [("E9a", f"form 片段「{s}」的頭尾不是字母或數字")], warns
        if not candidates(de, s, mode, strict=False):
            what = {"word": "句中的完整字", "prefix": "句中某個字的開頭", "suffix": "句中某個字的結尾"}[mode]
            return None, [("E9a", f"form 片段「{s}」不是{what}")], warns
    sol = solve(de, [segs], limit=limit)
    if sol is None and segs[0][1] in ("prefix", "suffix"):
        loose = [(s, m, False) for s, m, _ in segs]
        sol = solve(de, [loose], limit=limit)
        if sol not in (None, "limit"):
            warns.append(("E9s", f"affix「{form[0]}」單獨成字，可能不是詞綴用法"))
            return sol[0], errs, warns
    if sol is None:
        return None, [("E9b", "form 的各段在句中找不到依序、不重疊的位置")], warns
    if sol == "limit":
        return None, [("E9b", "form 的位置組合太多，程式無法判定（超過步數上限）")], warns
    return sol[0], errs, warns


def target_findings(de, word, sense, form, pos_set, limit=20000):
    """一句的目標字檢查：定位（locate）、第二次用法、大小寫。pos_set＝這個詞條所有義項的詞性。
    回傳 (spans 或 None, [(規則, 訊息)])。"""
    spans, errs, warns = locate(de, word, sense, form, limit)
    found = errs + warns
    if not spans:
        return None, found
    kind = entry_kind(word)
    segs = target_spec(word, sense, form)[0]
    strict = not any(r == "E9s" for r, _ in warns)
    again = solve(de, [[(s, m, strict) for s, m, _ in segs]], fixed=spans, limit=limit)
    if again not in (None, "limit"):
        certain = (kind in ("prefix", "suffix") and strict) or (kind in ("single", "multi") and pos_set <= CONTENT_POS)
        if certain:
            found.append(("E9d", "整個 form 在句中還能再對到一次：目標字用了兩次"))
        else:
            found.append(("E9w", "整個 form 在句中還能再對到一次：可能用了兩次（或另一次是同形的功能詞），交 B 判斷"))
    first = next((i for i, ch in enumerate(de) if is_wc(ch)), 0)
    if kind == "single" and sense.get("pos") == "n.":
        cl = W.case_letter(form[0])
        if cl and cl.islower():
            found.append(("E9k", f"名詞的 form「{form[0]}」是小寫開頭"))
    if kind == "single" and sense.get("pos") == "v." and word[:1].islower() and spans[0][0] != first and form[0][:1].isupper():
        found.append(("E9k", f"動詞的 form「{form[0]}」不在句首卻是大寫開頭"))
    return spans, found


# ---------- 規則、讀檔 ----------

class Rules:
    def __init__(self, path):
        d = W.read_json(path, "規則檔")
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
        if self.param("norm_version", NORM_VERSION) != NORM_VERSION:
            raise Fatal(f"規則檔的 norm_version 是 {self.param('norm_version', None)}，程式是 {NORM_VERSION}")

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


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def validate_round(rnd):
    """輪次檔是程式產生的；格式不對就是環境錯誤（Fatal）。回傳 rnd。"""
    def bad(msg):
        raise Fatal(f"輪次檔格式不對：{msg}")
    if not isinstance(rnd, dict):
        bad("最外層不是物件")
    for k in ("round", "kind", "count", "lengths", "words"):
        if k not in rnd:
            bad(f"缺 {k}")
    if not isinstance(rnd["round"], str) or not ROUND_NAME.match(rnd["round"]):
        bad(f"round 不是 E####：{rnd['round']!r}")
    if rnd["kind"] != "example":
        bad(f"kind 不是 example：{rnd['kind']!r}（前綴 E 與 kind 不一致就停下，D0208 R02）")
    lengths = rnd["lengths"]
    if not isinstance(lengths, dict) or not lengths:
        bad("lengths 不是非空物件")
    for lv, tab in lengths.items():
        if lv not in CEFR or not isinstance(tab, dict) or set(tab) != set(LEN_NAMES):
            bad(f"lengths.{lv} 要有短、中、長三格")
        for name in LEN_NAMES:
            r = tab[name]
            if not (isinstance(r, list) and len(r) == 2 and all(_is_int(x) for x in r) and 1 <= r[0] <= r[1]):
                bad(f"lengths.{lv}.{name} 要是 [下限, 上限] 兩個正整數")
        if not (tab["短"][1] < tab["中"][0] and tab["中"][1] < tab["長"][0]):
            bad(f"lengths.{lv} 的短、中、長區間要由小到大、不重疊")
    words = rnd["words"]
    if not isinstance(words, list) or not words or not _is_int(rnd["count"]) or rnd["count"] != len(words):
        bad("words 要是非空陣列，count 要等於 words 的筆數")
    seen = set()
    for j, r in enumerate(words):
        if not isinstance(r, dict) or not isinstance(r.get("word"), str) or not r["word"]:
            bad(f"words[{j}] 不是物件或沒有 word")
        if r["word"] in seen:
            bad(f"word 重複：{r['word']}")
        seen.add(r["word"])
        if r.get("level") not in lengths:
            bad(f"{r['word']} 的 level {r.get('level')!r} 不在 lengths 裡")
        ss = r.get("senses")
        if not isinstance(ss, list) or not ss:
            bad(f"{r['word']} 的 senses 不是非空陣列")
        idx = []
        for s in ss:
            if not isinstance(s, dict) or not _is_int(s.get("i")) or not _is_int(s.get("n")):
                bad(f"{r['word']} 的義項要有整數 i、n")
            zh = s.get("zh")
            if not isinstance(zh, list) or not zh or not all(isinstance(z, str) and z for z in zh):
                bad(f"{r['word']} 義項 {s['i']} 的 zh 不是非空字串陣列")
            if s["n"] != max(4, len(zh)):
                bad(f"{r['word']} 義項 {s['i']} 的 n＝{s['n']}，應為 max(4, 意思數)＝{max(4, len(zh))}")
            if not isinstance(s.get("pos"), str):
                bad(f"{r['word']} 義項 {s['i']} 沒有 pos")
            idx.append(s["i"])
        if len(set(idx)) != len(idx) or idx != sorted(idx) or any(i < 0 for i in idx):
            bad(f"{r['word']} 的義項 i 要不重複、由小到大、≥0")
    return rnd


def load_accepted(folder, current):
    """資料夾裡其他輪已收的 E####F.json：{正規化句: "輪次 字 path"}。"""
    out = {}
    for f in sorted(glob.glob(os.path.join(folder, "*.json"))):
        m = ACCEPTED_F.match(os.path.basename(f))
        if not m or m.group(1) == current:
            continue
        data = W.read_json(f, "已收的 F")
        data, err = W._words_of(data)
        if data is None:
            raise Fatal(f"已收的 F 格式不對：{f}（{err}）")
        for e in data:
            try:
                for k, s in enumerate(e["senses"]):
                    for j, x in enumerate(s["examples"]):
                        out.setdefault(normalize(x["de"]), f"{m.group(1)} {e['word']} senses[{k}].examples[{j}]")
            except (KeyError, TypeError) as ex:
                raise Fatal(f"已收的 F 格式不對：{f}（{type(ex).__name__}）")
    return out


def load_lexicon(path):
    d = W.read_json(path, "字表")
    d, err = W._words_of(d)
    if d is None:
        raise Fatal(f"字表格式不對：{path}（{err}）")
    return {e["word"] for e in d if isinstance(e, dict) and isinstance(e.get("word"), str)}


# ---------- 檢查 ----------

class Report:
    def __init__(self, rules, stage):
        self.rules, self.stage = rules, stage
        self.findings = []

    def add(self, rid, idx, word, path, msg):
        level = self.rules.level(rid, self.stage)
        if level == "OFF":
            return
        f = {"rule": rid, "level": level, "word": word, "idx": idx, "path": path, "msg": msg}
        if level == "WARN" and self.rules.respond(rid):
            f["respond"] = True
        self.findings.append(f)

    def of(self, level):
        return [f for f in self.findings if f["level"] == level]


def _str_ok(s):
    return isinstance(s, str) and s != "" and s == s.strip() and unicodedata.is_normalized("NFC", s)


def _strlist(v):
    return isinstance(v, list) and len(v) > 0 and all(isinstance(x, str) for x in v)


def example_shape(x):
    """例句物件的鍵與型別。回傳 (E2c 的訊息清單, E2d 的訊息清單)。"""
    c, d = [], []
    if not isinstance(x, dict):
        return ["不是物件"], d
    keys = set(x)
    if keys != set(EXAMPLE_KEYS):
        miss, extra = sorted(set(EXAMPLE_KEYS) - keys), sorted(keys - set(EXAMPLE_KEYS))
        c.append("鍵不對" + (f"：缺 {','.join(miss)}" if miss else "") + (f"；多了 {','.join(extra)}" if extra else ""))
        return c, d
    if not isinstance(x["de"], str) or not isinstance(x["zh"], str):
        c.append("de、zh 要是字串")
    if not _is_int(x["m"]):
        c.append("m 要是整數（true／false 不算）")
    if not _strlist(x["form"]):
        c.append("form 要是字串的非空陣列")
    if x["len"] not in LEN_NAMES:
        c.append(f"len 要是短、中、長之一，寫的是 {x['len']!r}")
    lem = x["lemmas"]
    if not isinstance(lem, list):
        c.append("lemmas 要是陣列")
    else:
        for k, it in enumerate(lem):
            if not isinstance(it, dict) or set(it) != {"w", "f"} or not isinstance(it.get("w"), str) or not _strlist(it.get("f")):
                c.append(f"lemmas[{k}] 要是 {{w: 字串, f: 字串的非空陣列}}")
    if c:
        return c, d
    strings = [("de", x["de"]), ("zh", x["zh"])] + [(f"form[{k}]", s) for k, s in enumerate(x["form"])]
    for k, it in enumerate(lem):
        strings.append((f"lemmas[{k}].w", it["w"]))
        strings += [(f"lemmas[{k}].f[{j}]", s) for j, s in enumerate(it["f"])]
    for name, s in strings:
        if W._unencodable(s):
            d.append(f"{name} 有無法編碼的字元")
        elif not _str_ok(s):
            d.append(f"{name} 是空字串、頭尾有空白，或不是 NFC")
    return c, d


def check_de_format(rep, idx, word, path, de):
    if de[-1] not in ".?!" or de.endswith("..") or "…" in de[-2:]:
        rep.add("E5a", idx, word, path, "句尾要是 . ? ! 其中之一，不用省略號")
    for i, ch in enumerate(de):
        if ch in QUOTE_BRACKET:
            rep.add("E5b", idx, word, path, f"有引號或括號：{ch}")
            break
        if ch in APOSTROPHES and not (0 < i < len(de) - 1 and de[i - 1].isalpha() and de[i + 1].isalpha()):
            rep.add("E5b", idx, word, path, f"有引號：{ch}（字中間的撇號才可以）")
            break
    if any(ch.isspace() and ch != " " for ch in de) or "  " in de:
        rep.add("E5c", idx, word, path, "有一般空格以外的空白，或連續空白")
    if CJK.search(de):
        rep.add("E5d", idx, word, path, "de 含中文字")
    if re.search(r"[.?!]\s", de[:-1]):
        rep.add("E5w", idx, word, path, "句子中間有 . ? ! 後接空白：可能寫成兩句，或用了縮寫")


def check_zh(rep, idx, word, path, zh):
    s = W.simp(zh)
    if s:
        rep.add("E7a", idx, word, path, f"簡體字：{''.join(sorted(set(s)))}")
    for term, memo in de_taiwan_terms.hits([zh]):
        rep.add("E7b", idx, word, path, f"可能是大陸用語：{term}" + (f"（{memo}）" if memo else ""))
    if W.HALF_PUNCT.search(zh):
        rep.add("E7c", idx, word, path, "中文旁邊用了半形標點")
    if not zh.endswith(ZH_END):
        rep.add("E7w", idx, word, path, "結尾不是 。？！")


def check_lemmas(rep, idx, word, path, de, lemmas, tspans, tseg, limit):
    for k, it in enumerate(lemmas):
        if it["w"] == word:
            rep.add("E10a", idx, word, path, f"lemmas[{k}] 的 w 等於目標字")
            return
        for s in it["f"]:
            if not edges_ok(s) or not candidates(de, s, "word"):
                rep.add("E10b", idx, word, path, f"lemmas[{k}] 的「{s}」不是句中的完整字")
                return
    if not lemmas:
        return
    # 目標字的位置可以重新選（同形片段），所以和 lemmas 一起解；目標字排第一組、不受排序限制
    groups = [tseg] + [[(s, "word", True) for s in it["f"]] for it in lemmas]
    sol = solve(de, groups, order_from=1, limit=limit)
    if sol == "limit":
        rep.add("E10c", idx, word, path, "lemmas 的位置組合太多，程式無法判定（超過步數上限）")
    elif sol is None:
        if solve(de, groups, order_from=None, limit=limit) not in (None, "limit"):
            rep.add("E10d", idx, word, path, "lemmas 沒有照各筆第一段在句中的位置排序")
        else:
            rep.add("E10c", idx, word, path, "lemmas 和目標字或彼此重疊，或同一筆的各段找不到依序的位置")


def check_example(rep, ctx, idx, word, rec, sense, k, j, x, seen):
    """一句。x 的結構已經通過 example_shape。回傳字數（統計用）。"""
    path = f"senses[{k}].examples[{j}]"
    de, zh, form = x["de"], x["zh"], x["form"]
    lim = ctx["lengths"][rec["level"]]
    n_words = count_words(de)
    long_max = lim["長"][1]
    if n_words < 3 or n_words >= long_max + 2:
        rep.add("E4a", idx, word, path, f"字數 {n_words}（{rec['level']} 要 3～{long_max + 1}）")
    else:
        lo, hi = lim[x["len"]]
        if not lo <= n_words <= hi:
            rep.add("E4w", idx, word, path, f"字數 {n_words}，標「{x['len']}」（{rec['level']} 的{x['len']}句是 {lo}～{hi}）")
    check_de_format(rep, idx, word, path, de)
    nz = normalize(de)
    if not nz:
        rep.add("E6a", idx, word, path, "正規化之後是空字串")
    elif nz in seen:
        rep.add("E6b", idx, word, path, f"和同輪的 {seen[nz]} 重複")
    elif ctx["accepted"] is not None and nz in ctx["accepted"]:
        rep.add("E6c", idx, word, path, f"和已收的 {ctx['accepted'][nz]} 重複")
    else:
        seen[nz] = f"{word} {path}"
    k_zh = len(sense["zh"])
    if not 1 <= x["m"] <= k_zh:
        rep.add("E3b", idx, word, path, f"m＝{x['m']}，這個義項只有 {k_zh} 個意思")
    check_zh(rep, idx, word, path, zh)
    # 目標字
    spans, found = target_findings(de, word, sense, form, {s["pos"] for s in rec["senses"]}, ctx["limit"])
    for rid, msg in found:
        rep.add(rid, idx, word, path, msg)
    if spans:
        segs = target_spec(word, sense, form)[0]
        check_lemmas(rep, idx, word, path, de, x["lemmas"], spans, segs, ctx["limit"])
    if not x["lemmas"] and n_words >= ctx["empty_lemmas"]:
        rep.add("E10w", idx, word, path, f"lemmas 是空陣列，句子有 {n_words} 個字")
    if rec["level"] == "A1" and x["len"] == "長":
        toks = set(normalize(de).split())
        hard = [c for c in SUBCLAUSE if c in toks]
        soft = [c for c in SUBCLAUSE_SOFT if c in toks]
        if hard:
            rep.add("E11a", idx, word, path, f"A1 長句有子句連接詞：{'、'.join(hard)}")
        if soft:
            rep.add("E11b", idx, word, path, f"A1 長句有 {'、'.join(soft)}：比較的 als、介系詞 während 可以，連接詞不行")
    return n_words


def check_entry(rep, ctx, idx, e, rec, seen, stats):
    word = rec["word"]
    keys = set(e)
    if "error" in keys:
        if keys != {"word", "error"} or not isinstance(e["error"], str) or not e["error"].strip():
            rep.add("E2a", idx, word, "error", "{word, error} 不能帶別的鍵，error 要是非空字串")
        else:
            rep.add("E2e", idx, word, "error", f"A 交不出：{W.safe(e['error'])[:80]}")
        return
    if keys != {"word", "senses"}:
        rep.add("E2a", idx, word, "", f"鍵要是 word、senses，寫的是 {','.join(sorted(keys))}")
        return
    ss = e["senses"]
    want = [s["i"] for s in rec["senses"]]
    if not isinstance(ss, list) or not all(isinstance(s, dict) and set(s) == {"i", "examples"} for s in ss):
        rep.add("E2b", idx, word, "senses", "senses 要是 {i, examples} 物件的陣列")
        return
    got = [s["i"] for s in ss]
    if not all(_is_int(i) for i in got) or got != want:
        rep.add("E2b", idx, word, "senses", f"i 要依序是 {want}，寫的是 {got}")
        return
    for k, (s, sense) in enumerate(zip(ss, rec["senses"])):
        exs = s["examples"]
        if not isinstance(exs, list):
            rep.add("E2b", idx, word, f"senses[{k}].examples", "examples 不是陣列")
            continue
        if len(exs) != sense["n"]:
            rep.add("E3a", idx, word, f"senses[{k}].examples", f"要 {sense['n']} 句，寫了 {len(exs)} 句")
        good = []
        for j, x in enumerate(exs):
            path = f"senses[{k}].examples[{j}]"
            c, d = example_shape(x)
            for msg in c:
                rep.add("E2c", idx, word, path, msg)
            for msg in d:
                rep.add("E2d", idx, word, path, msg)
            if c or d:
                continue
            stats["sentences"] += 1
            stats["lemmas_bytes"] += len(json.dumps(x["lemmas"], ensure_ascii=False).encode("utf-8"))
            if ctx["lexicon"] is not None:
                stats["lemma_w_unknown"] += sum(1 for it in x["lemmas"] if it["w"] not in ctx["lexicon"])
            n = check_example(rep, ctx, idx, word, rec, sense, k, j, x, seen)
            dist = stats["len_dist"].setdefault(rec["level"], {}).setdefault(x["len"], [])
            dist.append(n)
            good.append(x)
        if len(good) == len(exs) == sense["n"]:
            ms = {x["m"] for x in good}
            lost = [m for m in range(1, len(sense["zh"]) + 1) if m not in ms]
            if lost:
                rep.add("E3c", idx, word, f"senses[{k}].examples", f"第 {'、'.join(map(str, lost))} 個意思沒有句子")
            cnt = {n: sum(1 for x in good if x["len"] == n) for n in LEN_NAMES}
            if cnt["短"] != 1 or cnt["長"] != 1 or cnt["中"] != sense["n"] - 2:
                rep.add("E3d", idx, word, f"senses[{k}].examples", f"要短 1、中 {sense['n'] - 2}、長 1，寫的是短 {cnt['短']}、中 {cnt['中']}、長 {cnt['長']}")
            heads = {}
            for j, x in enumerate(good):
                h = tuple(normalize(x["de"]).split()[:3])
                if len(h) == 3:
                    if h in heads:
                        rep.add("E12a", idx, word, f"senses[{k}].examples[{j}]", f"前三個字和 examples[{heads[h]}] 相同：{' '.join(h)}")
                    else:
                        heads[h] = j


def check_file(entries, syntax_bad, rnd, rules, stage="A", attempt=1, meta=None, accepted=None, lexicon=None, out_bytes=None):
    """entries、syntax_bad、meta 來自 W.load_output；rnd 是驗過的輪次檔。回傳結果 dict。"""
    meta = meta or {"whole_ok": not syntax_bad, "error": None, "cut_tail": False}
    rep = Report(rules, stage)
    recs = rnd["words"]
    exp = [r["word"] for r in recs]
    pos_of = {w: i for i, w in enumerate(exp)}
    near = {W.nfc(w).casefold(): w for w in exp}
    ctx = {"lengths": rnd["lengths"], "accepted": accepted, "lexicon": lexicon,
           "limit": rules.param("search_limit", 20000), "empty_lemmas": rules.param("empty_lemmas_warn_words", 5)}

    words = []
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or not isinstance(e.get("word"), str):
            rep.add("E1f", i, "(整體)", f"[{i}]", "陣列元素不是物件，或 word 不是字串")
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
    prefix = bool(got) and bool(missing) and not extras and not dups and None not in words and got == exp[:len(got)]
    truncated = prefix and ((meta["whole_ok"] and not syntax_bad) or meta["cut_tail"])

    if not meta["whole_ok"]:
        rep.add("E1a", 0, "(整體)", "", f"整份不是合法的 JSON：{meta['error']}" + ("（已改成逐行解析，只為了指出壞在哪一個字）" if entries else ""))
    for w, ln, msg in syntax_bad:
        rep.add("E1a", pos_of.get(w, 0), w if w in pos_of else "(整體)", f"第{ln}行" if ln else "word", f"JSON 語法錯誤：{msg}")
    if truncated:
        rep.add("E1t", pos_of[missing[0]], missing[0], "word", f"截斷：從這個字起缺 {len(missing)} 字（例句管線不收前段，這一次 A 失敗）")
    for w in extras:
        hint = near.get(W.nfc(w).casefold())
        rep.add("E1c", 0, w, "word", "不在輪次檔裡的字" + (f"（輪次檔是「{hint}」：大小寫或編碼不同）" if hint else ""))
    for w in dups:
        rep.add("E1d", pos_of.get(w, 0), w, "word", f"重複 {got.count(w)} 次")
    if not truncated:
        for w in missing:
            if w not in bad_words:
                rep.add("E1b", pos_of[w], w, "word", "輪次檔裡的字沒有出現（漏字）")
    if not order_ok:
        rep.add("E1e", 0, "(整體)", "", "順序與輪次檔不同")

    stats = {"sentences": 0, "lemmas_bytes": 0, "lemma_w_unknown": 0, "len_dist": {}}
    seen, done = {}, set()
    for e, w in zip(entries, words):
        if w is None or w not in pos_of or w in done:
            continue
        done.add(w)
        try:
            check_entry(rep, ctx, pos_of[w], e, recs[pos_of[w]], seen, stats)
        except Fatal:
            raise
        except Exception as ex:                       # 保險絲：單一詞條讓程式出錯時，照樣產出報告並擋關
            rep.add("X0", pos_of[w], w, "", f"檢查程式內部錯誤：{type(ex).__name__}（{W.safe(str(ex))[:80]}）")

    skipped = []
    if accepted is None:
        skipped.append("E6c 跨輪重複（沒有 --accepted-dir）")
    if lexicon is None:
        skipped.append("lemmas 的 w 不在字表的統計（沒有 --lexicon）")
    skipped.append("私有端的比對（D0208 R06：匯入 App 前做，不在公開端）")

    rep.findings.sort(key=lambda f: (f["idx"], f["path"], f["rule"]))
    errors, warns, info = rep.of("ERROR"), rep.of("WARN"), rep.of("INFO")
    exp_sent = sum(s["n"] for r in recs for s in r["senses"])
    band = rules.param("band", 25)
    bands = []
    for b in range(0, len(exp), band):
        rng = range(b, min(b + band, len(exp)))
        bands.append({"from": b + 1, "to": rng[-1] + 1, "got": sum(1 for w in exp[b:b + band] if w in got_set),
                      "errors": sum(1 for f in errors if f["idx"] in rng), "warns": sum(1 for f in warns if f["idx"] in rng)})
    by_rule = {}
    for f in rep.findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    per100 = (lambda n: round(n * 100 / stats["sentences"], 2) if stats["sentences"] else None)
    len_dist = {lv: {ln: {"count": len(v), "min": min(v), "max": max(v), "avg": round(sum(v) / len(v), 2)}
                     for ln, v in sorted(t.items(), key=lambda kv: LEN_NAMES.index(kv[0]))}
                for lv, t in sorted(stats["len_dist"].items())}

    def pub(f):
        o = {"rule": f["rule"], "word": W.safe(f["word"]),
             "seq": recs[f["idx"]].get("seq") if f["word"] in pos_of else None,
             "path": W.safe(f["path"]), "msg": W.safe(f["msg"])}
        if f.get("respond"):
            o["respond"] = True
        return o

    return {
        "tool": "de_check_example", "rules_version": rules.version, "norm_version": NORM_VERSION,
        "round": rnd["round"], "kind": "example", "stage": stage, "attempt": attempt,
        "expected": len(exp), "got": len(got_set & set(exp)),
        "expected_sentences": exp_sent, "got_sentences": stats["sentences"],
        "gate": "REPORT" if stage == "P" else ("FAIL" if errors else "PASS"),
        "counts": {"ERROR": len(errors), "WARN": len(warns), "INFO": len(info),
                   "respond": sum(1 for f in warns if f.get("respond"))},
        "signature": W.signature(errors),
        "truncated": truncated, "missing_ratio": round(len(missing) / len(exp), 4) if exp else 0,
        "a_failed": truncated or any(f["rule"] in ("E2e", "E1t") for f in errors),
        "parse": {"whole_ok": meta["whole_ok"], "cut_tail": meta["cut_tail"], "syntax_errors": len(syntax_bad)},
        "errors": [pub(f) for f in errors], "warns": [pub(f) for f in warns], "info": [pub(f) for f in info],
        "skipped": skipped,
        "stats": {"sentences": stats["sentences"], "errors_per_100": per100(len(errors)), "warns_per_100": per100(len(warns)),
                  "lemmas_bytes": stats["lemmas_bytes"], "output_bytes": out_bytes,
                  "lemma_w_unknown": stats["lemma_w_unknown"] if lexicon is not None else None,
                  "len_dist": len_dist, "bands": bands, "by_rule": dict(sorted(by_rule.items()))},
    }


def render_check(res, name):
    c, st = res["counts"], res["stats"]
    out = [f"# 例句檢查報告：{name}", "",
           f"- 輪次 {res['round']}，階段 {res['stage']}，第 {res['attempt']} 次；輪次檔 {res['expected']} 字 {res['expected_sentences']} 句，收到 {res['got']} 字 {res['got_sentences']} 句",
           f"- 結果：**{res['gate']}**；ERROR {c['ERROR']}、WARN {c['WARN']}（其中 C 要回應 {c['respond']}）",
           f"- 錯誤簽章：{res['signature']}；規則檔版本 {res['rules_version']}；正規化第 {res['norm_version']} 版",
           f"- 每 100 句：ERROR {st['errors_per_100']}、WARN {st['warns_per_100']}；lemmas {st['lemmas_bytes']} 位元組；輸出檔 {st['output_bytes']} 位元組"]
    if res["truncated"]:
        out.append(f"- 截斷：缺的字全在尾端（缺 {res['expected'] - res['got']} 字，{res['missing_ratio']:.0%}）；例句管線不收前段")
    if res["a_failed"]:
        out.append("- **這一次 A 失敗**（截斷或有字交不出）：不派 B（D0208 R03）")
    out += ["", "| 級別 | 長度 | 句數 | 最少 | 最多 | 平均 |", "|---|---|---|---|---|---|"]
    out += [f"| {lv} | {ln} | {d['count']} | {d['min']} | {d['max']} | {d['avg']} |" for lv, t in st["len_dist"].items() for ln, d in t.items()]
    out += ["", "| 範圍 | 收到 | ERROR | WARN |", "|---|---|---|---|"]
    out += [f"| {b['from']}–{b['to']} | {b['got']} | {b['errors']} | {b['warns']} |" for b in st["bands"]]

    def lines(items):
        return [f"- #{f['seq'] if f['seq'] is not None else '-'} {f['word']}｜{f['rule']}｜{f['path'] or '(整個字)'}｜{f['msg']}" for f in items] or ["- 無"]

    out += ["", "## ERROR", ""] + lines(res["errors"])
    out += ["", "## WARN（C 要逐筆回應）", ""] + lines([f for f in res["warns"] if f.get("respond")])
    out += ["", "## WARN（不需回應）", ""] + lines([f for f in res["warns"] if not f.get("respond")])
    out += ["", "## 略過的檢查", ""] + [f"- {x}" for x in res["skipped"]]
    return "\n".join(out) + "\n"


def _positive(v):
    n = int(v)
    if n < 1:
        raise argparse.ArgumentTypeError("要是正整數")
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description="德語版例句管線的 D 檢查")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="照規則檔檢查 A／P／F 的輸出")
    c.add_argument("output")
    c.add_argument("round")
    c.add_argument("--stage", choices=STAGES, required=True)
    c.add_argument("--attempt", type=_positive, default=1)
    c.add_argument("--rules", default=os.path.join(HERE, "de_check_rules_example.json"))
    c.add_argument("--accepted-dir")
    c.add_argument("--lexicon")
    c.add_argument("--json", dest="jsonout")
    c.add_argument("--out")
    r = sub.add_parser("round", help="只驗輪次檔的格式")
    r.add_argument("round")
    n = sub.add_parser("norm", help="印正規化結果與 sha256")
    n.add_argument("text", nargs="+")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        if args.cmd == "norm":
            for t in args.text:
                print(json.dumps({"text": t, "norm": normalize(t), "sha256": norm_sha(t), "words": count_words(t)}, ensure_ascii=False))
            return 0
        rnd = validate_round(W.read_json(args.round, "輪次檔"))
        if args.cmd == "round":
            ss = [s for w in rnd["words"] for s in w["senses"]]
            lv = {}
            for w in rnd["words"]:
                lv[w["level"]] = lv.get(w["level"], 0) + 1
            print(f"{rnd['round']}：{len(rnd['words'])} 字、{len(ss)} 義項、{sum(s['n'] for s in ss)} 句；級別 {lv}")
            return 0
        rules = Rules(args.rules)
        entries, bad, meta = W.load_output(args.output)
        accepted = load_accepted(args.accepted_dir, rnd["round"]) if args.accepted_dir else None
        lexicon = load_lexicon(args.lexicon) if args.lexicon else None
        size = os.path.getsize(args.output)
        res = check_file(entries, bad, rnd, rules, args.stage, args.attempt, meta, accepted, lexicon, size)
        text = render_check(res, os.path.basename(args.output))
        code = 1 if res["gate"] == "FAIL" else 0
    except Fatal as e:
        print(f"[de_check_example] {e}", file=sys.stderr)
        return 2
    if args.jsonout:
        W._write(args.jsonout, W.dump_report(res))
    if args.out:
        W._write(args.out, text)
    print(text if len(text) < 6000 else text[:6000] + "\n…（完整內容見 --out）")
    return code


if __name__ == "__main__":
    sys.exit(main())
