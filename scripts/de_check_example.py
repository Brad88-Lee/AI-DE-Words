#!/usr/bin/env python3
"""de_check_example.py — 德語版例句管線（輪次前綴 E）的 D 檢查（不用 AI）。A、P、F 三個階段共用。

用法：
  python3 -I de_check_example.py check <輸出.json> <輪次檔.json> --stage A|P|F [--attempt N]
          [--rules de_check_rules_example.json] [--accepted-dir word/] [--lexicon final/de_final.json]
          [--json 結果.json] [--out 報告.md] [輪次核對參數]
  python3 -I de_check_example.py round <輪次檔.json> [輪次核對參數] [--accepted-dir word/]
          驗輪次檔的格式與身分；給了來源與清冊再重算核對（順序、zh、指紋、涵蓋、輪次身分），印摘要；
          給了 --accepted-dir 再照 check 的規則讀已收的 F（總管扣次數之前的上游核對，D0218 S01）
  輪次核對參數（check、round 共用；D0213 R01、R02）：[--final final/de_final.json --index de_word_index.json]
          [--manifest 清冊.json] [--source-commit 40碼] [--expect-round E####] [--expect-batch 批次]
          輪次檔的位元組只讀一次；檔名是 E####.json 時要和檔內的 round 相同。參數給了空字串是結束碼 2。
          總管收件時一律給全部參數（單機診斷可以省略）。
  python3 -I de_check_example.py norm <句子> [更多句子…]      印正規化結果與 sha256（和私有端的比對程式核對向量用）

check：照 de_check_rules_example.json 的等級檢查。--accepted-dir 給了才做跨輪重複（E6c）：讀資料夾裡
       全部 E####F.json，略過目前這一輪；--lexicon 給了才統計 lemmas 的 w 不在字表的筆數（只統計，不報）。
結束碼：check — 0＝通過（P 階段檢查成功完成就是 0、gate 是 REPORT；P 的讀檔、輪次檔、環境錯誤仍是 2）、1＝有 ERROR、2＝輪次檔的身分或來源對不上（不是 A 的錯：停批，不算 A 的次數）；
        round — 0＝格式對（給了來源、清冊時也都對得上）、1＝身分、來源或清冊對不上（逐處列出）；
        三個指令都是 2＝用法或環境錯誤（缺檔、空字串路徑、輪次檔或清冊格式錯、輪次檔記的規則版本或切輪程式版本
        讀不懂、已收的 F 讀不了或是空陣列）。

規格：D0206（草稿）＋ D0208 第三節（衝突以 D0208 為準）：
  R03 交不出、截斷＝這一次 A 失敗（不收前段、沒有佔位）；R04 目標字定位；R07 不重複；
  R09 長度與正規化；R10 確定的格式擋、可疑的只警告；R11 lemmas。
和單字管線的關係：只 import de_check_word 的通用工具（嚴格 JSON、讀 AI 輸出與截斷判斷、簡體字、簽章、寫檔），
不用單字的規則檔、詞形索引、paradigm、emoji、疑義、待補。單字的 de_check_rules.json 不動。
"""
import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_check_word as W      # noqa: E402  通用工具
import de_example_src as S     # noqa: E402  輪次檔的外層欄位、來源與清冊的核對（第 2 步）
import de_taiwan_terms         # noqa: E402
from de_schema import POS      # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STAGES = ("A", "P", "F")
LEVELS = ("ERROR", "WARN", "INFO", "OFF")
LEN_NAMES = ("短", "中", "長")
CEFR = ("A1", "A2", "B1")
EXAMPLE_KEYS = ("de", "zh", "m", "form", "len", "lemmas")
ROUND_NAME = re.compile(r"E[0-9]{4}")
ACCEPTED_F = re.compile(r"(E[0-9]{4})F\.json")
SUBCLAUSE = ("weil", "dass", "wenn", "ob", "obwohl", "damit", "bevor", "nachdem", "falls")
SUBCLAUSE_SOFT = ("als", "während")
REFL = {"mich", "dich", "sich", "uns", "euch", "mir", "dir"}
OPTIONAL = {"der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer", "eines"}
AUX = {"hat", "ist", "wird", "haben", "sein", "werden"}
AFFIX_REST = 3
# 前綴寫在動詞前面、分開寫也合法的可分動詞（前綴的小寫）。只收查得到出處的：kennen lernen（Duden 允許分寫，D0210 R02）。
# 不從「-en 結尾」推論（zusammen、entgegen、zufrieden 都會被誤收；D0215 N06）。
SPLIT_FRONT_OK = {"kennen"}
ELLIPSIS = ("…", "...")
QUOTE_BRACKET = set('"„“”‚‘«»‹›()[]{}（）「」『』〈〉《》')
APOSTROPHES = {"'", "’"}
SOFT_SPACES = {"\u00a0", "\u202f", "\u2007"}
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


def _letters(s):
    return sum(1 for ch in s if unicodedata.category(ch)[0] == "L")


def candidates(de, seg, mode, strict=True):
    """seg 在 de 裡可以成立的位置 [(起, 迄)]（迄不含）。
    mode：word＝前後都是字界；prefix＝前面是字界（某個字的開頭）；suffix＝後面是字界（某個字的結尾）。
    affix（prefix／suffix）在 strict 時，所在的字要比片段長，而且去掉詞綴之後還有 3 個以上字母
    （und 的 un、Mal 的 mal 都不算；D0210 R01）。不 strict 時這些也收，由呼叫端報 E9s。"""
    out, n, p = [], len(seg), de.find(seg)
    while p != -1:
        e = p + n
        before = p > 0 and is_wc(de[p - 1])
        after = e < len(de) and is_wc(de[e])
        if mode == "word":
            ok = not before and not after
        elif mode == "prefix":
            q = e
            while q < len(de) and is_wc(de[q]):
                q += 1
            ok = not before and (not strict or _letters(de[e:q]) >= AFFIX_REST)
        else:
            q = p
            while q > 0 and is_wc(de[q - 1]):
                q -= 1
            ok = not after and (not strict or _letters(de[q:p]) >= AFFIX_REST)
        if ok:
            out.append((p, e))
        p = de.find(seg, p + 1)
    return out


def solve(de, groups, fixed=(), order_from=None, limit=20000, want=1):
    """在 de 裡替每一組片段找位置。groups＝[[(片段, mode, strict), …], …]。
    同一組的片段依序、不重疊；所有位置彼此不重疊，也不碰 fixed。
    order_from＝k：第 k 組之後各組第一段的起點要嚴格遞增（lemmas 的排序）。
    回傳最多 want 個解的清單（每個解是 [[(起, 迄), …], …]；找不到是空清單）；超過 limit 步回傳 "limit"。"""
    cands = [[candidates(de, s, m, st) for s, m, st in g] for g in groups]
    used = list(fixed)
    cur = [[None] * len(g) for g in groups]
    sols = []
    steps = [0]

    def free(sp):
        return all(sp[1] <= a or sp[0] >= b for a, b in used)

    def rec(gi, si, prev_end, last_first):
        steps[0] += 1
        if steps[0] > limit:
            raise OverflowError
        if gi == len(groups):
            sols.append([list(g) for g in cur])
            return len(sols) >= want
        if si == len(groups[gi]):
            return rec(gi + 1, 0, 0, last_first)
        ordered = order_from is not None and gi >= order_from
        for sp in cands[gi][si]:
            if sp[0] < prev_end or not free(sp):
                continue
            if si == 0 and ordered and last_first is not None and sp[0] <= last_first:
                continue
            used.append(sp)
            cur[gi][si] = sp
            if rec(gi, si + 1, sp[1], sp[0] if (si == 0 and ordered) else last_first):
                return True
            used.pop()
        return False

    try:
        rec(0, 0, 0, None)
    except OverflowError:
        return "limit"
    return sols


# ---------- 詞條類型與目標字定位（D0208 R04、D0210 R01～R02） ----------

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
    """像不像：變音折疊、不分大小寫之後，前 4 個字母相同（任一個不足 4 個字母就比到較短的長度，且至少 2 個）。"""
    a, b = fold(a), fold(b)
    k = min(4, len(a), len(b))
    return k >= 2 and a[:k] == b[:k] and (len(a) > 3 or len(b) > 3 or a == b)


def _strip_ge_zu(s):
    out = [s]
    for p in ("ge", "zu"):
        if s.casefold().startswith(p) and len(s) > len(p) + 2:
            out.append(s[len(p):])
    return out


def _known_forms(sense, strip_aux=True):
    """義項裡已知的形態字（forms 三格、plural、comp、sup、gen、fem、fem_plural）；strip_aux 時去掉助動詞。"""
    toks = []
    forms = sense.get("forms")
    if isinstance(forms, dict):
        for v in forms.values():
            if isinstance(v, str):
                toks += v.split()
    for k in ("plural", "comp", "sup", "gen", "fem", "fem_plural"):
        v = sense.get(k)
        if isinstance(v, str):
            toks += v.split()
    return [t for t in toks if not (strip_aux and t in AUX) and t not in ("am", "…")]


def target_spec(word, sense, form):
    """檢查 form 合不合詞條類型。回傳 (片段清單 [(片段, mode, strict)], 錯誤 [(規則, 訊息)], 警告 [(規則, 訊息)])。
    錯誤只放確定的；可能是合法變體的只警告、交 B（D0210 R02）。"""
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
        known = _known_forms(sense)
        if isinstance(sep, str) and sep:
            sf = sep.casefold()
            base = word[len(sep):] if word.casefold().startswith(sf) else word
            alts = [base] + [t[len(sep):] if t.casefold().startswith(sf) else t for t in known if t.casefold() != sf]
            alts = [x for a in alts for x in _strip_ge_zu(a)]
            toks = [t for s in form for t in s.split(" ")]
            if len(form) > 2 or len(toks) > 2:
                errs.append(("E9e", f"可分動詞的 form 最多兩個字，寫的是 {form}"))
            elif len(toks) == 1:
                if not toks[0].casefold().startswith(sf):
                    errs.append(("E9c", f"可分動詞只寫一段時要以前綴「{sep}」開頭（合寫），寫的是「{toks[0]}」；前綴分開時要寫兩段"))
                else:
                    rest = toks[0][len(sep):]
                    if not any(_share(r, a) for r in _strip_ge_zu(rest) for a in alts):
                        warns.append(("E9f", f"「{toks[0]}」去掉前綴後和這個動詞的已知形態不像，可能是只剛好以 {sep} 開頭的別的字"))
            else:
                # 兩個字：前綴在後（mache … auf），或分寫的不定詞、分詞（kennen lernen，Duden 允許的寫法）
                if toks[1] == sep:
                    stem_tok = toks[0]
                elif toks[0].casefold() == sf and len(form) == 1 or (len(form) == 2 and form[0].casefold() == sf):
                    stem_tok = toks[1]
                    # 前綴在前的分寫只限明列的詞（SPLIT_FRONT_OK，Duden 允許分寫的 kennen lernen）；
                    # auf … stehen、entgegen nehmen 不在清單裡就報（D0213 R07、D0215 N06）。是否相鄰在 analyze 裡看。
                    if sf not in SPLIT_FRONT_OK:
                        warns.append(("E9f", f"前綴「{sep}」寫在動詞前面、分開寫（{' '.join(toks)}）：這個詞不在可分寫的清單裡，可能是介系詞＋別的動詞或寫錯"))
                else:
                    errs.append(("E9c", f"可分動詞寫兩段時，第二段要是前綴「{sep}」（或分寫時第一段是前綴），寫的是 {form}"))
                    stem_tok = None
                if stem_tok is not None and not any(_share(r, a) for r in _strip_ge_zu(stem_tok) for a in alts):
                    warns.append(("E9f", f"「{stem_tok}」和這個動詞的已知形態不像（例如 warte … auf 是 warten auf，不是 {word}）"))
        else:
            if len(form) != 1:
                errs.append(("E9e", f"一般字的 form 只能有一段，寫了 {len(form)} 段"))
            else:
                toks = form[0].split(" ")
                sup = pos in ("adj.", "adv.") and len(toks) == 2 and toks[0] in ("am", "Am")
                if len(toks) > 1 and not sup:
                    errs.append(("E9e", f"一般字的 form 只能是一個字（形容詞、副詞的 am … 最高級除外），寫的是「{form[0]}」"))
                elif sup:
                    # am … 要像這個義項的 sup（am liebsten），不是 am Montag、am guten（D0213 R07）
                    sv = sense.get("sup")
                    want = sv.split()[-1] if isinstance(sv, str) and sv.split() else None
                    # am … 最高級的寫法固定，整個字比（am schönen 不是 am schönsten；D0215 N06）
                    if want is None or toks[1].casefold() != want.casefold():
                        warns.append(("E9f", f"「{form[0]}」的 am … 和這個義項的最高級（{sv or '沒有'}）不像，可能是 am＋名詞或別的字"))
                elif pos in ("n.", "adj."):
                    t = toks[-1]
                    if not any(_share(t, a) for a in [word] + known):
                        warns.append(("E9f", f"「{form[0]}」和這個字的已知形態（原形、複數、比較級、最高級）不像"))
        if sense.get("refl"):
            bad = [t for s in form for t in s.split(" ") if t.casefold() in REFL]
            if bad:
                errs.append(("E9e", f"反身代名詞不算進 form：{bad[0]}"))
        return [(s, "word", True) for s in form], errs, warns
    # 多字詞條：冠詞與 ein 類可以省略或變格，不算進必要的字（was für Bücher）
    need = [t for t in entry_tokens(word) if t.casefold() not in OPTIONAL]
    got = [t for s in form for t in s.split(" ")]
    if len(got) < len(need):
        errs.append(("E9c", f"多字詞條至少要有 {len(need)} 個字（{' '.join(need)}），form 只有 {len(got)} 個字"))
        return [(s, "word", True) for s in form], errs, warns
    # 動詞片語（Ski fahren、Geld verdienen）的動詞成分：最後一個小寫、-n 結尾的必要字。
    # 固定成分（Ski、Geld）各自要對到一個相像的字；動詞成分只能用「這個動詞自己的」變體去對（D0215 N01）：
    # 原形，以及 forms 三格去掉固定成分、冠詞、完成式助動詞之後剩下的字（trocknet … ab 是兩個必要片段的變體）。
    verb = next((n for n in reversed(need) if pos == "v." and n[:1].islower() and n.endswith("n")), None)
    fixed = [n for n in need if n is not verb]
    if verb is None:
        lost = _unmatched(need, got, lambda g, n: _share(g, n))
        if lost:
            warns.append(("E9m", f"詞條的「{'、'.join(lost)}」在 form 裡找不到一對一相像的字（可能缺了固定部件，例如 so … wie 少了 genauso）"))
        return [(s, "word", True) for s in form], errs, warns
    variants = _verb_variants(word, sense, verb)
    particles = {p.casefold() for v in variants for p in v[1:]}

    def stem_fits(g, p):
        gf = g.casefold()
        if gf in particles or gf in OPTIONAL or len(gf) < 3:
            # 前綴、冠詞不能頂替動詞主幹；很短的字（aß）要和變體的主幹完全相同（ab 不能靠前兩個字母像 abtrocknen）
            return gf not in particles and gf not in OPTIONAL and gf == p.casefold()
        rs = _strip_ge_zu(g)
        rs += [g[:len(q)] + g[len(q) + 2:] for q in particles if gf.startswith(q + "zu") and len(g) > len(q) + 4]
        return any(_share(r, p) for r in rs)

    for v in variants:
        items = [(n, lambda g, n=n: _share(g, n)) for n in fixed]
        items += [(v[0], lambda g, p=v[0]: stem_fits(g, p))]
        items += [(p, lambda g, p=p: g.casefold() == p.casefold()) for p in v[1:]]
        if not _unmatched([x for x, _ in items], got, None, [f for _, f in items]):
            return [(s, "word", True) for s in form], errs, warns
    # 沒有一個變體配得起來：分「確定缺」（ERROR）與「可能是不規則形態」（WARN）
    lost_fixed = _unmatched(fixed, got, lambda g, n: _share(g, n))
    rest = [g for g in got if not any(_share(g, n) for n in fixed)]
    if not lost_fixed and all(g.casefold() in OPTIONAL or g.casefold() in AUX or g.casefold() in particles for g in rest):
        errs.append(("E9c", f"多字詞條缺了動詞「{verb}」：form {form} 除了固定成分只剩冠詞、助動詞或前綴（D0215 N01）"))
    elif not lost_fixed and any(stem_fits(g, v[0]) for g in rest for v in variants if len(v) > 1) \
            and not any(g.casefold() in particles for g in rest):
        errs.append(("E9c", f"多字詞條的動詞「{verb}」是可分的（{' … '.join(next(v for v in variants if len(v) > 1))}），"
                            f"form 有動詞卻缺了前綴（D0215 N01）"))
    else:
        lost = lost_fixed + [verb]
        warns.append(("E9m", f"詞條的「{'、'.join(lost)}」在 form 裡找不到一對一相像的字（可能缺了固定部件，例如 so … wie 少了 genauso，"
                              f"或用了別的字：Ski fahren 標成 fuhr … Rad；不規則的變化如 bin 對 sein 也會報，交 B）"))
    return [(s, "word", True) for s in form], errs, warns


def _verb_variants(word, sense, verb):
    """多字動詞片語的動詞變體：[[主幹, 前綴…], …]。第一個是原形；之後是 forms 三格去掉詞條的其他字、冠詞、
    完成式的助動詞（perf 的第一個字）之後剩下的字（wiegt ein Paket → [wiegt]；trocknet Geschirr ab → [trocknet, ab]；
    ist Chef geworden → [geworden]）。haben／sein／werden 只收自己的變化，完成式助動詞 ist 不算 werden 的形態。"""
    others = {t.casefold() for t in entry_tokens(word)} - {verb.casefold()}
    out = [[verb]]
    forms = sense.get("forms")
    if isinstance(forms, dict):
        for key in ("pres3", "pret", "perf"):
            v = forms.get(key)
            if not isinstance(v, str):
                continue
            toks = v.split()
            if key == "perf" and toks and toks[0] in AUX:
                toks = toks[1:]
            toks = [t for t in toks if t.casefold() not in others and t.casefold() not in OPTIONAL and t != "…"]
            if toks and toks not in out:
                out.append(toks)
    return out


def _unmatched(need, got, fits, each=None):
    """need 的每個字配 got 裡一個不同的字（二分配對）；回傳配不到的 need。
    each 給了就是每個 need 各自的判斷函式 f(g)（取代 fits）。"""
    match = {}

    def ok(g, i):
        return each[i](g) if each is not None else fits(g, need[i])

    def aug(i, seen):
        for j, g in enumerate(got):
            if j in seen or not ok(g, i):
                continue
            seen.add(j)
            if j not in match or aug(match[j], seen):
                match[j] = i
                return True
        return False

    for i in range(len(need)):
        aug(i, set())
    ok = set(match.values())
    return [n for i, n in enumerate(need) if i not in ok]


def analyze(de, word, sense, form, lemmas=(), pos_set=None, limit=20000):
    """一句的目標字與 lemmas 定位，檢查與之後的定稿、填空共用這一個結果（D0210 R01）。
    回傳 dict：target＝目標字各段的位置（和 lemmas 一起解出來的那一組）、lemmas＝各筆的位置、
    ambiguous＝目標字有別的合法位置、findings＝[(規則, 訊息)]。定位失敗時 target 是 None。"""
    pos_set = pos_set if pos_set is not None else {sense.get("pos")}
    res = {"target": None, "lemmas": None, "ambiguous": False, "findings": []}
    segs, errs, warns = target_spec(word, sense, form)
    found = res["findings"]
    found += errs + warns
    if errs:
        return _merged(res)
    kind = entry_kind(word)
    for s, mode, _ in segs:
        if not edges_ok(s):
            found.append(("E9a", f"form 片段「{s}」的頭尾不是字母或數字"))
            return _merged(res)
        if not candidates(de, s, mode, strict=False):
            what = {"word": "句中的完整字", "prefix": "句中某個字的開頭", "suffix": "句中某個字的結尾"}[mode]
            found.append(("E9a", f"form 片段「{s}」不是{what}"))
            return _merged(res)
    sols = solve(de, [segs], limit=limit, want=2)
    if sols == [] and kind in ("prefix", "suffix"):
        segs = [(s, m, False) for s, m, _ in segs]
        sols = solve(de, [segs], limit=limit, want=2)
        if sols not in ([], "limit"):
            found.append(("E9s", f"「{form[0]}」所在的字單獨成字，或去掉詞綴剩不到 {AFFIX_REST} 個字母，可能不是詞綴用法（例：und、mal）"))
    if sols == "limit":
        found.append(("E9b", "form 的位置組合太多，程式無法判定（超過步數上限）"))
        return _merged(res)
    if not sols:
        found.append(("E9b", "form 的各段在句中找不到依序、不重疊的位置"))
        return _merged(res)
    primary = sols[0][0]
    again = solve(de, [segs], fixed=primary, limit=limit)
    if again not in ([], "limit"):
        found.append(("E9w", "整個 form 在句中還能再對到一次不重疊的位置：可能用了兩次，或另一處是同形的別的字（地名、介系詞、別的構式），交 B 判斷"))
        res["ambiguous"] = True
    elif len(sols) > 1:
        alt = " ".join(de[a:b] for a, b in sols[1][0])
        found.append(("E9p", f"目標字的位置有兩種以上的對法（另一種：{alt}）；程式選第一種，填空前要確認"))
        res["ambiguous"] = True
    res["target"] = primary
    if lemmas:
        for k, it in enumerate(lemmas):
            if it["w"] == word:
                found.append(("E10a", f"lemmas[{k}] 的 w 等於目標字"))
                return _merged(res)
            for s in it["f"]:
                if not edges_ok(s) or not candidates(de, s, "word"):
                    found.append(("E10b", f"lemmas[{k}] 的「{s}」不是句中的完整字"))
                    return _merged(res)
        groups = [segs] + [[(s, "word", True) for s in it["f"]] for it in lemmas]
        joint = solve(de, groups, order_from=1, limit=limit)
        if joint == "limit":
            found.append(("E10c", "lemmas 的位置組合太多，程式無法判定（超過步數上限）"))
        elif not joint:
            if solve(de, groups, order_from=None, limit=limit) not in ([], "limit"):
                found.append(("E10d", "lemmas 沒有照各筆第一段在句中的位置排序"))
            else:
                found.append(("E10c", "lemmas 和目標字或彼此重疊，或同一筆的各段找不到依序的位置"))
        else:
            res["target"] = joint[0][0]
            res["lemmas"] = joint[0][1:]
    else:
        res["lemmas"] = []
    # 相鄰與大小寫看「最後選定的位置」（和 lemmas 一起解出來的那一組；D0215 N02）
    tgt = res["target"]
    sep = sense.get("sep")
    if kind == "single" and isinstance(sep, str) and len(tgt) == 2 and form[0].casefold() == sep.casefold():
        gap = de[tgt[0][1]:tgt[1][0]].split()
        if gap and gap != ["zu"]:
            found.append(("E9f", f"前綴「{form[0]}」在動詞前面卻沒有緊接著「{form[1]}」：分寫只限相鄰的兩個字（kennen lernen、kennen zu lernen）"))
    first = next((i for i, ch in enumerate(de) if is_wc(ch)), 0)
    if kind == "single" and sense.get("pos") == "n.":
        cl = W.case_letter(form[0])
        if cl and cl.islower():
            found.append(("E9k", f"名詞的 form「{form[0]}」是小寫開頭"))
    if kind == "single" and sense.get("pos") == "v." and word[:1].islower() and tgt[0][0] != first and form[0][:1].isupper():
        found.append(("E9k", f"動詞的 form「{form[0]}」不在句首卻是大寫開頭"))
    return _merged(res)


def _merged(res):
    """同一句、同一條規則的多個理由併成一筆（C 回應與每百句統計才不會重複算；D0215 N02）。順序照第一次出現。"""
    by, order = {}, []
    for rid, msg in res["findings"]:
        if rid not in by:
            by[rid] = []
            order.append(rid)
        if msg not in by[rid]:
            by[rid].append(msg)
    res["findings"] = [(rid, "；".join(by[rid])) for rid in order]
    return res


# ---------- 規則、讀檔 ----------

class Rules:
    """規則登記表。格式不對一律 Fatal（結束碼 2；D0210 R08）。"""
    PARAMS = ("norm_version", "band", "search_limit", "empty_lemmas_warn_words")

    def __init__(self, path):
        d = W.read_json(path, "規則檔")
        if not isinstance(d, dict) or not isinstance(d.get("rules"), list) or not d["rules"]:
            raise Fatal("規則檔：最外層要是物件、rules 要是非空陣列")
        if not _is_int(d.get("version")) or d["version"] < 1:
            raise Fatal("規則檔：version 要是正整數")
        self.version = d["version"]
        self.params = d.get("params", {})
        if not isinstance(self.params, dict):
            raise Fatal("規則檔：params 要是物件")
        for k in self.PARAMS:
            if k not in self.params or not _is_int(self.params[k]) or self.params[k] < 1:
                raise Fatal(f"規則檔：params.{k} 要是正整數")
        self.rules = {}
        for r in d["rules"]:
            if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not r["id"]:
                raise Fatal("規則檔：每條規則要是物件、有非空的 id")
            if r["id"] in self.rules:
                raise Fatal(f"規則檔：id 重複：{r['id']}")
            lv = r.get("level")
            if isinstance(lv, dict) and set(lv) != set(STAGES):
                raise Fatal(f"規則檔：{r['id']} 依階段寫 level 時要 A、P、F 三個都有")
            for x in (lv.values() if isinstance(lv, dict) else [lv]):
                if not isinstance(x, str) or x not in LEVELS:
                    raise Fatal(f"規則檔：{r['id']} 的 level 不合法：{x!r}")
            if "respond" in r and not isinstance(r["respond"], bool):
                raise Fatal(f"規則檔：{r['id']} 的 respond 要是 true／false")
            self.rules[r["id"]] = r
        if self.params["norm_version"] != NORM_VERSION:
            raise Fatal(f"規則檔的 norm_version 是 {self.params['norm_version']}，程式是 {NORM_VERSION}")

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


def _clean(s):
    return isinstance(s, str) and s != "" and s == s.strip() and unicodedata.is_normalized("NFC", s)


ROUND_KEYS = ("schema_version", "round", "kind", "mode", "batch_id", "chunker", "rules_version", "norm_version", "fp_version",
              "source", "slots_sha256", "count", "lengths", "words")
WORD_KEYS = {"seq", "word", "level", "senses"}


def validate_round(rnd, rules_version=None):
    """輪次檔是程式產生的（de_example_chunk.py）；格式不對就是環境錯誤（Fatal，結束碼 2）。
    第 2 步加的外層欄位（D0211 第二節）：schema_version、mode（目前只收 full＝完整輪）、batch_id、chunker、rules_version、
    norm_version、fp_version、source（成品與索引的 sha256、git blob、提交）、slots_sha256；每個字的 seq；每個義項的 fp。
    這裡只驗格式；和來源、清冊的核對在 de_example_src.verify_round（round 指令給 --final／--manifest 時做）。
    rules_version 給了（check 指令）就要等於輪次檔記的版本（規則改過要重切，D0208 R05）。"""
    def bad(msg):
        raise Fatal(f"輪次檔格式不對：{msg}")
    try:
        if not isinstance(rnd, dict):
            bad("最外層不是物件")
        S.check_encodable(rnd, "輪次檔")
        for k in ROUND_KEYS:
            if k not in rnd:
                bad(f"缺 {k}")
        extra = sorted(set(rnd) - set(ROUND_KEYS))
        if extra:
            bad(f"多了不認得的鍵：{'、'.join(extra)}")
        if not isinstance(rnd["round"], str) or not ROUND_NAME.fullmatch(rnd["round"]):
            bad(f"round 不是 E 加 4 個 ASCII 數字：{rnd['round']!r}")
        if rnd["kind"] != "example":
            bad(f"kind 不是 example：{rnd['kind']!r}（前綴 E 與 kind 不一致就停下，D0208 R02）")
        if rnd["mode"] not in S.MODES:
            bad(f"mode 要是 {'、'.join(S.MODES)} 之一（補句輪還沒做）：{rnd['mode']!r}")
        S.check_versions(rnd, "輪次檔", NORM_VERSION, rules_version)
        if not isinstance(rnd["slots_sha256"], str) or not S.HEX64.fullmatch(rnd["slots_sha256"]):
            bad("slots_sha256 要是 64 個小寫十六進位字元")
        lengths = rnd["lengths"]
        if not isinstance(lengths, dict) or set(lengths) != set(CEFR):
            bad("lengths 要剛好有 A1、A2、B1 三個級別")
        for lv in CEFR:
            tab = lengths[lv]
            if not isinstance(tab, dict) or set(tab) != set(LEN_NAMES):
                bad(f"lengths.{lv} 要剛好有短、中、長三格")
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
            if not isinstance(r, dict) or not _clean(r.get("word")):
                bad(f"words[{j}] 不是物件，或 word 不是乾淨的字串（非空、NFC、頭尾無空白）")
            w = r["word"]
            if set(r) != WORD_KEYS:
                bad(f"{w} 的鍵要剛好是 seq、word、level、senses")
            if w in seen:
                bad(f"word 重複：{w}")
            seen.add(w)
            if not isinstance(r.get("level"), str) or r["level"] not in CEFR:
                bad(f"{w} 的 level 要是 A1、A2、B1 之一：{r.get('level')!r}")
            if not _is_int(r["seq"]) or r["seq"] < 1:
                bad(f"{w} 的 seq 要是正整數（成品裡的位置）")
            ss = r.get("senses")
            if not isinstance(ss, list) or not ss:
                bad(f"{w} 的 senses 不是非空陣列")
            for k, s in enumerate(ss):
                if not isinstance(s, dict) or not _is_int(s.get("i")) or not _is_int(s.get("n")):
                    bad(f"{w} 的義項要有整數 i、n")
                if not isinstance(s.get("fp"), str) or not S.HEX64.fullmatch(s["fp"]):
                    bad(f"{w} 義項 {k} 的 fp 要是 64 個小寫十六進位字元")
                if any(key in s for key in S.SKIP_SENSE_KEYS):
                    bad(f"{w} 義項 {k} 不帶 parts、parts_form（D0206 2-1）")
                if s["i"] != k:
                    bad(f"{w} 的義項 i 要從 0 連續編號（完整輪），第 {k} 個是 {s['i']}")
                zh = s.get("zh")
                if not isinstance(zh, list) or not zh or not all(_clean(z) for z in zh):
                    bad(f"{w} 義項 {k} 的 zh 要是乾淨字串的非空陣列")
                if s["n"] != max(4, len(zh)):
                    bad(f"{w} 義項 {k} 的 n＝{s['n']}，應為 max(4, 意思數)＝{max(4, len(zh))}")
                if not isinstance(s.get("pos"), str) or s["pos"] not in POS:
                    bad(f"{w} 義項 {k} 的 pos 不合法：{s.get('pos')!r}")
                if "sep" in s:
                    if not _clean(s["sep"]) or " " in s["sep"] or not w.casefold().startswith(s["sep"].casefold()):
                        bad(f"{w} 義項 {k} 的 sep 要是這個字開頭的一個字：{s['sep']!r}")
                if "refl" in s and s["refl"] not in ("akk", "dat"):
                    bad(f"{w} 義項 {k} 的 refl 要是 akk 或 dat：{s['refl']!r}")
                if "forms" in s and not (isinstance(s["forms"], dict) and set(s["forms"]) == {"pres3", "pret", "perf"}
                                         and all(v is None or isinstance(v, str) for v in s["forms"].values())):
                    bad(f"{w} 義項 {k} 的 forms 要剛好有 pres3、pret、perf，值是字串或 null（möchten 的 pret、perf 是 null）")
                for key in ("plural", "comp", "sup", "gen", "fem", "fem_plural"):
                    if key in s and s[key] is not None and not isinstance(s[key], str):
                        bad(f"{w} 義項 {k} 的 {key} 要是字串")
    except Fatal:
        raise
    except (TypeError, AttributeError, KeyError, ValueError) as ex:
        bad(f"讀到不對的型別（{type(ex).__name__}）")
    return rnd


def read_strict_array(path, what):
    """嚴格讀：原始位元組是 UTF-8、嚴格 JSON（重複的鍵、NaN 擋），最外層是陣列。不去程式碼圍欄、不解開物件包裝。
    回傳 (資料或 None, 錯誤訊息或 None)。讀不到檔是 Fatal。"""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as ex:
        raise Fatal(f"{what}讀不到：{path}（{ex.strerror}）")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, "不是 UTF-8"
    if text.startswith("\ufeff"):
        return None, "開頭有 BOM"
    try:
        data = W.loads(text)
    except Exception as ex:                                   # 嚴格解析器的各種錯誤
        return None, f"不是嚴格的 JSON（{type(ex).__name__}：{W.safe(str(ex))[:60]}）"
    if not isinstance(data, list):
        return None, "最外層不是陣列"
    return data, None


def load_accepted(folder, current):
    """其他輪已收的 E####F.json（D0208 R07、D0210 R03）。有給參數就要是讀得到的資料夾；
    每份 F 都照 F 的契約嚴格讀（最外層陣列、每字有非空的 senses、每義項有非空的 examples、每句有字串 de），
    不合就 Fatal。回傳 ({正規化句: "輪次 字 path"}, {"rounds": [...], "sentences": n})。空資料夾是合法的首輪狀態。"""
    if not folder or not os.path.isdir(folder):
        raise Fatal(f"--accepted-dir 不是資料夾：{folder!r}（空字串也不行，D0213 R03）")
    out, rounds, n = {}, [], 0
    for f in sorted(os.listdir(folder)):
        m = ACCEPTED_F.fullmatch(f)
        if not m or m.group(1) == current:
            continue
        path = os.path.join(folder, f)
        data, err = read_strict_array(path, "已收的 F")
        if err:
            raise Fatal(f"已收的 F 格式不對：{f}（{err}）")
        for e in data:
            ok = isinstance(e, dict) and _clean(e.get("word")) and isinstance(e.get("senses"), list) and e["senses"]
            if ok:
                for k, s in enumerate(e["senses"]):
                    if not (isinstance(s, dict) and isinstance(s.get("examples"), list) and s["examples"]):
                        ok = False
                        break
                    for j, x in enumerate(s["examples"]):
                        if not (isinstance(x, dict) and isinstance(x.get("de"), str) and x["de"].strip()):
                            ok = False
                            break
                        out.setdefault(normalize(x["de"]), f"{m.group(1)} {e['word']} senses[{k}].examples[{j}]")
                        n += 1
                    if not ok:
                        break
            if not ok:
                raise Fatal(f"已收的 F 格式不對：{f}（詞條 {W.safe(str(e.get('word') if isinstance(e, dict) else e))[:40]} 不是 {{word, senses:[{{examples:[{{de}}]}}]}}）")
        if not data:
            raise Fatal(f"已收的 F 是空陣列：{f}（已收的 F 不會是零句；查重的來源壞了，D0213 R03）")
        rounds.append(m.group(1))
    return out, {"rounds": rounds, "sentences": n}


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
    """德文的格式（D0208 R10、D0210 R07）。"""
    if de[-1] not in ".?!" or (len(de) > 1 and de[-2] in ".?!"):
        rep.add("E5a", idx, word, path, "句尾要剛好一個 . ? ! （不用 ?! 這類連用）")
    if "…" in de or "..." in de:
        rep.add("E5a", idx, word, path, "不用省略號（句中、句尾都不行）")
    for i, ch in enumerate(de):
        if ch in QUOTE_BRACKET:
            rep.add("E5b", idx, word, path, f"有引號或括號：{ch}")
            break
        if ch in APOSTROPHES and not (i > 0 and de[i - 1].isalpha()):
            rep.add("E5b", idx, word, path, f"有引號：{ch}（撇號要緊接在字母後面，例 geht's、Max’）")
            break
    if any(ch.isspace() and ch != " " and ch not in SOFT_SPACES for ch in de) or re.search(r"\s{2,}", de):
        rep.add("E5c", idx, word, path, "有換行、tab 等一般空格以外的空白，或連續空白")
    if any(ch in SOFT_SPACES for ch in de):
        rep.add("E5n", idx, word, path, "有不換行空白（U+00A0、U+202F、U+2007）：請改成一般空格")
    if CJK.search(de):
        rep.add("E5d", idx, word, path, "de 含漢字")
    if re.search(r"[.?!]\s", de[:-1]):
        rep.add("E5w", idx, word, path, "句子中間有 . ? ! 後接空白：可能寫成兩句，或用了縮寫")


def clue_tokens(de):
    """子句線索用的字：依空白切開、去掉頭尾標點、保留字內連字號（dass-Satz 不會變成 dass）。"""
    return {re.sub(r"^[^\w-]+|[^\w-]+$", "", t).casefold() for t in de.split()}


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
    else:
        if nz in seen:                                      # 同輪與跨輪分開記帳，兩種都撞就兩條都報（D0210 R03）
            rep.add("E6b", idx, word, path, f"和同輪的 {seen[nz]} 重複")
        else:
            seen[nz] = f"{word} {path}"
        if ctx["accepted"] is not None and nz in ctx["accepted"]:
            rep.add("E6c", idx, word, path, f"和已收的 {ctx['accepted'][nz]} 重複")
    k_zh = len(sense["zh"])
    if not 1 <= x["m"] <= k_zh:
        rep.add("E3b", idx, word, path, f"m＝{x['m']}，這個義項只有 {k_zh} 個意思")
    check_zh(rep, idx, word, path, zh)
    # 目標字與 lemmas：同一個定位結果（analyze）
    an = analyze(de, word, sense, form, x["lemmas"], {s["pos"] for s in rec["senses"]}, ctx["limit"])
    for rid, msg in an["findings"]:
        rep.add(rid, idx, word, path, msg)
    if not x["lemmas"] and n_words >= ctx["empty_lemmas"]:
        rep.add("E10w", idx, word, path, f"lemmas 是空陣列，句子有 {n_words} 個字")
    if rec["level"] == "A1" and x["len"] == "長":
        toks = clue_tokens(de)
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
        stats["received"] += len(exs)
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
            stats["by_idx"][idx] = stats["by_idx"].get(idx, 0) + 1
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


def check_file(entries, syntax_bad, rnd, rules, stage="A", attempt=1, meta=None, accepted=None, lexicon=None, out_bytes=None,
               raw_error=None, accepted_info=None):
    """entries、syntax_bad、meta 來自 W.load_output（診斷用的寬鬆讀法）；raw_error 是 read_strict_array 的結果
    （原文不是純 JSON 陣列時的訊息，None＝原文合格）；rnd 是驗過的輪次檔。回傳結果 dict。"""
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
    tail_missing = prefix and ((meta["whole_ok"] and not syntax_bad) or meta["cut_tail"])   # 收到的是合法前段、缺尾端的字
    truncated = tail_missing or meta["cut_tail"]                                           # 含「字都在、只缺結尾」（D0210 R06）

    if not meta["whole_ok"]:
        rep.add("E1a", 0, "(整體)", "", f"整份不是合法的 JSON：{meta['error']}" + ("（已改成逐行解析，只為了指出壞在哪一個字）" if entries else ""))
    for w, ln, msg in syntax_bad:
        rep.add("E1a", pos_of.get(w, 0), w if w in pos_of else "(整體)", f"第{ln}行" if ln else "word", f"JSON 語法錯誤：{msg}")
    if raw_error and meta["whole_ok"] and not syntax_bad:
        rep.add("E1g", 0, "(整體)", "", f"原文不是純 JSON 陣列（{raw_error}）：寬鬆讀法讀得出來，但例句管線只收原文就是陣列的檔")
    if tail_missing:
        rep.add("E1t", pos_of[missing[0]], missing[0], "word", f"截斷：從這個字起缺 {len(missing)} 字（例句管線不收前段，這一次 A 失敗）")
    elif truncated:
        rep.add("E1t", 0, "(整體)", "", "截斷：檔案在結尾前斷掉" + ("（字都在，只缺結尾）" if not missing else f"（另缺 {len(missing)} 字）"))
    for w in extras:
        hint = near.get(W.nfc(w).casefold())
        rep.add("E1c", 0, w, "word", "不在輪次檔裡的字" + (f"（輪次檔是「{hint}」：大小寫或編碼不同）" if hint else ""))
    for w in dups:
        rep.add("E1d", pos_of.get(w, 0), w, "word", f"重複 {got.count(w)} 次")
    if not tail_missing:
        for w in missing:
            if w not in bad_words:
                rep.add("E1b", pos_of[w], w, "word", "輪次檔裡的字沒有出現（漏字）")
    if not order_ok:
        rep.add("E1e", 0, "(整體)", "", "順序與輪次檔不同")

    stats = {"sentences": 0, "received": 0, "by_idx": {}, "lemmas_bytes": 0, "lemma_w_unknown": 0, "len_dist": {}}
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
        skipped.append("E6c 跨輪重複：沒有給 --accepted-dir，沒有查")
    if lexicon is None:
        skipped.append("lemmas 的 w 不在字表的統計（沒有 --lexicon）")
    skipped.append("私有端的比對（D0208 R06：匯入 App 前做，不在公開端）")

    rep.findings.sort(key=lambda f: (f["idx"], f["path"], f["rule"]))
    errors, warns, info = rep.of("ERROR"), rep.of("WARN"), rep.of("INFO")
    exp_sent = sum(s["n"] for r in recs for s in r["senses"])
    band = rules.param("band", 25)
    filewide = lambda f: f["word"] not in pos_of                     # 整份的錯（格式、多出的字）不算進任何一段
    bands = []
    for b in range(0, len(exp), band):
        rng = range(b, min(b + band, len(exp)))
        bands.append({"from": b + 1, "to": rng[-1] + 1, "words_got": sum(1 for w in exp[b:b + band] if w in got_set),
                      "sentences_expected": sum(s["n"] for r in recs[b:b + band] for s in r["senses"]),
                      "sentences_checked": sum(stats["by_idx"].get(i, 0) for i in rng),
                      "errors": sum(1 for f in errors if f["idx"] in rng and not filewide(f)),
                      "warns": sum(1 for f in warns if f["idx"] in rng and not filewide(f))})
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
        "expected_sentences": exp_sent, "received_sentences": stats["received"], "checked_sentences": stats["sentences"],
        "gate": "REPORT" if stage == "P" else ("FAIL" if errors else "PASS"),
        "counts": {"ERROR": len(errors), "WARN": len(warns), "INFO": len(info),
                   "respond": sum(1 for f in warns if f.get("respond"))},
        "signature": W.signature(errors),
        "truncated": truncated, "missing_ratio": round(len(missing) / len(exp), 4) if exp else 0,
        "diagnosis": {"cut_tail": bool(meta["cut_tail"]), "tail_missing_words": len(missing) if tail_missing else 0,
                      "error_entries": sum(1 for f in errors if f["rule"] == "E2e"), "raw_not_array": raw_error},
        "parse": {"whole_ok": meta["whole_ok"], "cut_tail": meta["cut_tail"], "syntax_errors": len(syntax_bad)},
        "accepted": accepted_info,
        "errors": [pub(f) for f in errors], "warns": [pub(f) for f in warns], "info": [pub(f) for f in info],
        "skipped": skipped,
        "stats": {"per_100_base": "checked_sentences", "errors_per_100": per100(len(errors)), "warns_per_100": per100(len(warns)),
                  "filewide_errors": sum(1 for f in errors if filewide(f)),
                  "lemmas_bytes": stats["lemmas_bytes"], "output_bytes": out_bytes,
                  "lemma_w_unknown": stats["lemma_w_unknown"] if lexicon is not None else None,
                  "len_dist": len_dist, "bands": bands, "by_rule": dict(sorted(by_rule.items()))},
    }


def render_check(res, name):
    c, st = res["counts"], res["stats"]
    out = [f"# 例句檢查報告：{name}", "",
           f"- 輪次 {res['round']}，階段 {res['stage']}，第 {res['attempt']} 次；輪次檔 {res['expected']} 字 {res['expected_sentences']} 句；收到 {res['got']} 字 {res['received_sentences']} 句，其中 {res['checked_sentences']} 句格式對、做了內容檢查",
           f"- 結果：**{res['gate']}**；ERROR {c['ERROR']}、WARN {c['WARN']}（其中 C 要回應 {c['respond']}）",
           f"- 錯誤簽章：{res['signature']}；規則檔版本 {res['rules_version']}；正規化第 {res['norm_version']} 版",
           f"- 每 100 句（分母是做了內容檢查的句數）：ERROR {st['errors_per_100']}、WARN {st['warns_per_100']}；整份的錯 {st['filewide_errors']}；lemmas {st['lemmas_bytes']} 位元組；輸出檔 {st['output_bytes']} 位元組"]
    if res.get("round_verified") is not None:
        out.append(f"- 輪次檔核對：{'、'.join(res['round_verified']) or '只驗了格式'}")
    if res["accepted"] is not None:
        out.append(f"- 跨輪重複：查了 {len(res['accepted']['rounds'])} 輪已收的 F、{res['accepted']['sentences']} 句")
    dg = res["diagnosis"]
    if res["truncated"]:
        out.append(f"- 截斷：" + (f"缺尾端 {dg['tail_missing_words']} 字（{res['missing_ratio']:.0%}）" if dg["tail_missing_words"] else "檔案在結尾前斷掉") + "；例句管線不收前段")
    if dg["error_entries"]:
        out.append(f"- 交不出的字：{dg['error_entries']} 個")
    if res["stage"] == "A" and res["gate"] == "FAIL":
        out.append("- A 的 gate 是 FAIL：不派 B（D0208 R03）")
    out += ["", "| 級別 | 長度 | 句數 | 最少 | 最多 | 平均 |", "|---|---|---|---|---|---|"]
    out += [f"| {lv} | {ln} | {d['count']} | {d['min']} | {d['max']} | {d['avg']} |" for lv, t in st["len_dist"].items() for ln, d in t.items()]
    out += ["", "| 範圍 | 收到字 | 應有句 | 檢查句 | ERROR | WARN |", "|---|---|---|---|---|---|"]
    out += [f"| {b['from']}–{b['to']} | {b['words_got']} | {b['sentences_expected']} | {b['sentences_checked']} | {b['errors']} | {b['warns']} |" for b in st["bands"]]

    def lines(items):
        return [f"- #{f['seq'] if f['seq'] is not None else '-'} {f['word']}｜{f['rule']}｜{f['path'] or '(整個字)'}｜{f['msg']}" for f in items] or ["- 無"]

    out += ["", "## ERROR", ""] + lines(res["errors"])
    out += ["", "## WARN（C 要逐筆回應）", ""] + lines([f for f in res["warns"] if f.get("respond")])
    out += ["", "## WARN（不需回應）", ""] + lines([f for f in res["warns"] if not f.get("respond")])
    out += ["", "## 略過的檢查", ""] + [f"- {x}" for x in res["skipped"]]
    return "\n".join(out) + "\n"


def load_round(args, rules):
    """讀輪次檔（位元組只讀一次，解析與 sha256 用同一份）、驗格式與身分；給了來源、清冊就核對（D0213 R01、R02）。
    回傳 (輪次檔, 核對過的項目)。身分或來源對不上丟 S.Mismatch；路徑是空字串、只給 --final 或 --index 是 Fatal。"""
    for k in ("final", "index", "manifest", "source_commit", "expect_round", "expect_batch"):
        if getattr(args, k, None) == "":
            raise Fatal(f"--{k.replace('_', '-')} 是空字串（沒有要核對就不要給這個參數，D0213 R01）")
    if not args.round:
        raise Fatal("輪次檔的路徑是空字串")
    if (args.final is None) != (args.index is None):
        raise Fatal("--final 與 --index 要一起給")
    if args.source_commit is not None and args.final is None:
        raise Fatal("--source-commit 要和 --final、--index 一起給")
    try:
        with open(args.round, "rb") as f:
            raw = f.read()
    except OSError as ex:
        raise Fatal(f"輪次檔讀不到：{args.round}（{ex.strerror}）")
    try:
        data = W.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as ex:
        raise Fatal(f"輪次檔不是合法的 JSON：{args.round}（{W.safe(str(ex))[:80]}）")
    rnd = validate_round(data, rules.version)
    src = S.Source.from_paths(args.final, args.index, commit=args.source_commit) if args.final is not None else None
    man = None
    if args.manifest is not None:
        man = S.check_manifest(W.read_json(args.manifest, "清冊"), NORM_VERSION, rules.version,
                               require_commit=args.source_commit is not None)
    done = S.check_identity(rnd, args.round, args.expect_round, args.expect_batch)
    done += S.verify_round(rnd, raw, src, man)
    return rnd, done


def _add_round_args(p):
    p.add_argument("--final", help="成品 final/de_final.json（要和 --index 一起給）")
    p.add_argument("--index", help="索引檔 de_word_index.json")
    p.add_argument("--manifest", help="這一批的槽位清冊")
    p.add_argument("--source-commit", help="預期的來源提交（40 碼）；給了就不收輪次檔記 null（D0213 R02）")
    p.add_argument("--expect-round", help="預期的輪次（總管派工的那一輪）")
    p.add_argument("--expect-batch", help="預期的批次（state.json 記的那一批）")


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
    _add_round_args(c)
    r = sub.add_parser("round", help="驗輪次檔的格式與身分；給了 --final／--manifest 再和來源、清冊核對")
    r.add_argument("round")
    _add_round_args(r)
    r.add_argument("--accepted-dir", help="給了就照 check 的規則讀已收的 F（略過這一輪；讀不了是 2）：總管扣 A 的次數之前的上游核對（D0218 S01）")
    r.add_argument("--rules", default=os.path.join(HERE, "de_check_rules_example.json"))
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
        rules = Rules(args.rules)
        try:
            rnd, done = load_round(args, rules)
        except S.Mismatch as e:
            # round：1＝對不上。check：輪次檔的身分或來源對不上不是 A 的錯，結束碼 2，總管停下這一批、不算 A 的次數（D0213 第二節第 10 點）
            print(f"[de_check_example] 輪次檔 {args.round} 的身分、來源或清冊對不上（{len(e.msgs)} 處）：", file=sys.stderr)
            for m in e.msgs:
                print(f"- {m}", file=sys.stderr)
            return 1 if args.cmd == "round" else 2
        if args.cmd == "round":
            acc_note = ""
            if args.accepted_dir is not None:
                _acc, info = load_accepted(args.accepted_dir, rnd["round"])
                acc_note = f"；已收的 F {len(info['rounds'])} 輪、{info['sentences']} 句"
            ss = [s for w in rnd["words"] for s in w["senses"]]
            lv = {}
            for w in rnd["words"]:
                lv[w["level"]] = lv.get(w["level"], 0) + 1
            print(f"{rnd['round']}（批次 {rnd['batch_id']}）：{len(rnd['words'])} 字、{len(ss)} 義項、{sum(s['n'] for s in ss)} 句；級別 {lv}"
                  + (f"；已核對：{'、'.join(done)}" if done else "；只驗了格式（沒給 --final／--manifest，檔名也不是 E####.json）")
                  + acc_note)
            return 0
        for k, flag in (("lexicon", "--lexicon"), ("jsonout", "--json"), ("out", "--out"), ("output", "輸出檔的路徑")):
            if getattr(args, k) == "":
                raise Fatal(f"{flag} 是空字串（不要的話就不要給這個參數；D0215 N07）")
        raw_data, raw_error = read_strict_array(args.output, "輸出檔")
        entries, bad, meta = W.load_output(args.output)
        accepted, acc_info = load_accepted(args.accepted_dir, rnd["round"]) if args.accepted_dir is not None else (None, None)
        lexicon = load_lexicon(args.lexicon) if args.lexicon is not None else None
        size = os.path.getsize(args.output)
        res = check_file(entries, bad, rnd, rules, args.stage, args.attempt, meta, accepted, lexicon, size,
                         raw_error=raw_error, accepted_info=acc_info)
        res["round_verified"] = done
        text = render_check(res, os.path.basename(args.output))
        code = 1 if res["gate"] == "FAIL" else 0
        if args.jsonout is not None:
            W._write(args.jsonout, W.dump_report(res))
        if args.out is not None:
            W._write(args.out, text)
    except Fatal as e:
        print(f"[de_check_example] {e}", file=sys.stderr)
        return 2
    except OSError as e:                                     # 寫不出報告、讀檔的系統錯誤：環境問題（D0210 R08）
        print(f"[de_check_example] 讀寫檔案失敗：{e.strerror or e}（{getattr(e, 'filename', '')}）", file=sys.stderr)
        return 2
    print(text if len(text) < 6000 else text[:6000] + "\n…（完整內容見 --out）")
    return code


if __name__ == "__main__":
    sys.exit(main())
