#!/usr/bin/env python3
"""de_example_src.py — 例句管線（輪次前綴 E）的來源版本、義項指紋、輪次檔與槽位清冊的共用定義。不用 AI、不寫檔。

切輪程式（de_example_chunk.py）用它產生，檢查程式（de_check_example.py round）用它核對，之後的總管與定稿程式也用它。

規格：D0206 第二節＋D0208 第三節 R05（來源版本與指紋）、R07（槽位清冊）、R12（試跑）＋D0211 第二節（第 2 步的介面）。

- 來源：final/de_final.json（成品）＋ de_word_index.json（級別）；記兩個檔的 sha256 與 git blob id
  （和 `git hash-object` 相同，不靠 git 就算得出來，淺層 clone 也一樣），提交 id 有給才記。
  只有本機預覽可以不給提交（null）；進批（第 3 步的切批入口）一律要給，核對時給了預期的提交就不收 null（D0213 R02）。
- 輪次身分（D0213 R01）：標準檔名 E####.json 要和檔內的 round 相同；總管另外明傳預期的批次與輪次（expect_*），
  檔名、檔內、清冊、派工四者要一致。
- 義項指紋 fp（第 1 版）：sha256(canon({"fp_version":1, "word", "level", "sense"}))，sense 是成品裡的整個義項物件
  （含 note、parts 等所有欄位；zh 保留順序；缺欄位和 null 不同）。canon＝鍵排序、不轉義非 ASCII、無空白的 JSON。
  義項用 (word, i) 對應（i＝在成品 senses 裡的位置，0 起算），再比指紋；程式不猜位置（R05）。
- 輪次檔的義項：i、n、fp，再照成品的鍵順序抄義項的欄位（不抄 parts、parts_form：D0206 2-1）。
- 槽位清冊（manifest）：每個 (word, i) 一筆：級別、seq、輪次、句數 n、fp、adopted（一律 null，見下一條）。
  輪次檔記 slots_sha256＝canon(清冊的 slots) 的 sha256；清冊記每個輪次檔的 sha256，所以兩邊不互相引用。
- 正式批的清冊（mode formal，一個級別一批；D0232）另外有：level、prior（換批時已經收下的每一份 F：輪次、批次、sha256）、
  failed（試跑明確記為失敗、沒有 F 的輪；prior 加 failed 剛好是試跑的全部輪，D0234 M2、M3）、
  adopted（這個級別採用試跑句子的槽：字、義項、級別、seq、n、fp、來源輪次）。slots 是這一批要生的，adopted 是不用生的，
  兩邊不重疊、合起來剛好是這個級別的全部義項（R07：每個槽恰好一個有效來源）。試跑的清冊不改（sha256 已固定）。
"""
import hashlib
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import de_app_export as X      # noqa: E402  讀成品與索引、檢查結構（和匯出 App 的檔同一套）
import de_check_word as W      # noqa: E402

SCHEMA_VERSION = 1
FP_VERSION = 1
CHUNKER = {"name": "de_example_chunk", "version": 2}     # 2：先替每一輪挑風險類、再補滿；大小寫組照同輪成組算（D0213 R06）
SUPPORTED_CHUNKER = (2,)          # 讀得懂的切輪程式版本；其他版本（含舊的 1）一律結束碼 2，要重切或明示遷移（D0213 R05）
CEFR = ("A1", "A2", "B1")
LEN_NAMES = ("短", "中", "長")
# 長度表（D0205 第三節第 5 點）：字數＝依空白切開、不含字母或數字的塊不算（D0208 R09）。改了要升 CHUNKER 的 version。
LENGTHS = {"A1": {"短": [3, 6], "中": [7, 9], "長": [10, 12]},
           "A2": {"短": [3, 7], "中": [8, 10], "長": [11, 14]},
           "B1": {"短": [3, 8], "中": [9, 12], "長": [13, 16]}}
SKIP_SENSE_KEYS = ("parts", "parts_form")     # 不給 A（D0206 2-1）；指紋照算
FINAL_REL = "final/de_final.json"
INDEX_REL = "de_word_index.json"
REPORT_REL = "final/de_final_report.md"
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")
BATCH_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")
ROUND_NAME = re.compile(r"E[0-9]{4}")
TRIAL_ROUND = re.compile(r"E9[0-9]{3}")     # 試跑的輪號（E9001～）；正式輪從 E0001 起，試跑不能用（D0213 R04）
ROUND_FILE = re.compile(r"(E[0-9]{4})\.json")
SELECTION_KEYS = ("sizes", "quotas", "coverage", "classes", "pool", "order", "quota_rule")
ORDER_RULE = "級別 A1→A2→B1，同級別照成品的順序"                 # selection.order（切輪程式寫的固定說明）
QUOTA_RULE = "字數的三分之一，餘數照 A1、A2、B1 的順序補"         # selection.quota_rule
CLASS_SCOPES = ("round", "total")
GENDERS = ("m", "f", "n")
MODES = ("full",)                  # 輪次檔的模式：目前只有完整輪（每個字的全部義項）；補句輪之後另加（D0211 第二節）
BATCH_MODES = ("trial", "formal")   # 清冊的模式：試跑、正式批（一個級別一批；D0232）
FORMAL_ROUND = re.compile(r"E[0-8][0-9]{3}")     # 正式的輪號（E0001～，三批連號）；E9xxx 留給試跑
FORMAL_BATCH = {f"formal-{lv}": lv for lv in CEFR}     # 正式批的批次名固定，順序就是開跑的順序
FORMAL_MAX_WORDS = 100              # 正式批每輪最多幾字（使用者 2026-12-18）；平均分，不留小尾巴
SPLIT_RULE = "每輪最多 max_words 字，輪數取最少，字數平均分（多的放前面的輪）"     # selection.split（固定說明）

Fatal = W.Fatal


class Mismatch(Exception):
    """輪次檔和來源、清冊對不上（結束碼 1）：來源改過、檔被手改、或不是同一批。msgs 列出位置。"""

    def __init__(self, msgs):
        super().__init__("；".join(msgs[:5]))
        self.msgs = msgs


# ---------- 雜湊 ----------

def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    """和 `git hash-object` 相同的 blob id（SHA-1）。"""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def file_info(rel, data):
    return {"path": rel, "bytes": len(data), "sha256": sha256(data), "git_blob": git_blob(data)}


def fingerprint(word, level, sense):
    return sha256(canon({"fp_version": FP_VERSION, "word": word, "level": level, "sense": sense}))


def slots_sha(slots):
    return sha256(canon(slots))


def check_encodable(obj, where):
    """所有字串（含鍵）都要能編成 UTF-8：JSON 的 \\ud800 這種孤立代理碼讀得進來、卻算不了雜湊（D0215 N04）。
    不合就 Fatal（結束碼 2），不要等到算 sha256 才丟 UnicodeEncodeError（結束碼 1，會被當成 A 的錯）。"""
    stack = [(obj, where)]
    while stack:
        o, at = stack.pop()
        if isinstance(o, str):
            if W._unencodable(o):
                raise Fatal(f"{at} 有無法編成 UTF-8 的字元（孤立的代理碼）")
        elif isinstance(o, dict):
            for k, v in o.items():
                if W._unencodable(k):
                    raise Fatal(f"{at} 的鍵有無法編成 UTF-8 的字元")
                stack.append((v, f"{at}.{k}"))
        elif isinstance(o, list):
            stack.extend((v, f"{at}[{n}]") for n, v in enumerate(o))


# ---------- 來源 ----------

class Source:
    """讀進來、檢查過的來源。entries＝成品的詞條（順序同成品），level＝{詞條: 級別}，info＝來源版本。"""

    def __init__(self, final_bytes, index_bytes, report_bytes=None, commit=None):
        try:
            final = X.jparse(final_bytes, "成品")
            index = X.jparse(index_bytes, "索引檔")
            levels = X.check_index(index)
            seen = X.check_final(final)
            if report_bytes is not None:
                X.check_final_report(final_bytes, report_bytes)
        except (X.Fatal, X.Mismatch) as e:
            raise Fatal(str(e))
        check_encodable(final, "成品")
        check_encodable(index, "索引檔")
        if seen != set(levels):
            raise Fatal(f"成品和索引檔的詞條不同（只在成品 {len(seen - set(levels))} 個、只在索引 {len(set(levels) - seen)} 個）")
        for e in final:
            for k, s in enumerate(e["senses"]):
                if not isinstance(s, dict) or not isinstance(s.get("pos"), str) or not isinstance(s.get("zh"), list) or not s["zh"] \
                        or not all(isinstance(z, str) and z.strip() for z in s["zh"]):
                    raise Fatal(f"成品 {e['word']} 義項 {k} 要有 pos 字串與非空的 zh 字串陣列")
                for key in ("i", "n", "fp"):
                    if key in s:
                        raise Fatal(f"成品 {e['word']} 義項 {k} 有保留給輪次檔的鍵 {key}")
                g = s.get("gender")
                if "gender" in s and not (isinstance(g, list) and all(isinstance(x, str) and x in GENDERS for x in g)
                                          and len(set(g)) == len(g)):
                    raise Fatal(f"成品 {e['word']} 義項 {k} 的 gender 要是 m、f、n 組成、不重複的陣列（D0215 N04）")
                for key in ("sep", "refl"):
                    if key in s and not (isinstance(s[key], str) and s[key].strip()):
                        raise Fatal(f"成品 {e['word']} 義項 {k} 的 {key} 要是非空字串")
                fm = s.get("forms")
                if "forms" in s and not (isinstance(fm, dict) and set(fm) == {"pres3", "pret", "perf"}
                                         and all(v is None or (isinstance(v, str) and v.strip()) for v in fm.values())):
                    raise Fatal(f"成品 {e['word']} 義項 {k} 的 forms 要剛好有 pres3、pret、perf，值是非空字串或 null（D0213 R09）")
        if commit is not None and not HEX40.fullmatch(commit):
            raise Fatal(f"提交 id 要是 40 個小寫十六進位字元：{commit!r}")
        self.entries = final
        self.level = levels
        self.pos = {e["word"]: n for n, e in enumerate(final)}
        self.info = {"final": file_info(FINAL_REL, final_bytes), "index": file_info(INDEX_REL, index_bytes), "commit": commit}

    @classmethod
    def from_paths(cls, final_path, index_path, report_path=None, commit=None):
        try:
            fb = X.read_bytes(final_path, "成品")
            ib = X.read_bytes(index_path, "索引檔")
            rb = X.read_bytes(report_path, "成品報告") if report_path else None
        except X.Fatal as e:
            raise Fatal(str(e))
        return cls(fb, ib, rb, commit)

    def entry(self, word):
        return self.entries[self.pos[word]]

    def sense_payload(self, word, i):
        """輪次檔裡這個義項的樣子：i、n、fp，再照成品的鍵順序抄（不抄 parts、parts_form）。"""
        s = self.entry(word)["senses"][i]
        out = {"i": i, "n": max(4, len(s["zh"])), "fp": fingerprint(word, self.level[word], s)}
        out.update((k, v) for k, v in s.items() if k not in SKIP_SENSE_KEYS)
        return out

    def word_record(self, word):
        return {"seq": self.pos[word] + 1, "word": word, "level": self.level[word],
                "senses": [self.sense_payload(word, i) for i in range(len(self.entry(word)["senses"]))]}


# ---------- 寫法（一個詞條或一個槽位一行，方便看 diff；位元組固定，sha256 才能核對） ----------

def jline(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def dump_lines(head, key, items):
    """head 的欄位照順序寫在第一行，key 的陣列每個元素一行，最後換行。"""
    h = jline(head)[:-1]
    sep = "," if head else ""
    body = ",\n".join(jline(x) for x in items)
    return (f"{h}{sep}\"{key}\":[\n{body}]}}\n").encode("utf-8")


# ---------- 清冊的格式 ----------

def _hex(v, pat):
    return isinstance(v, str) and pat.fullmatch(v) is not None


def check_source_info(info, where):
    def bad(msg):
        raise Fatal(f"{where}的 source 格式不對：{msg}")
    if not isinstance(info, dict) or set(info) != {"final", "index", "commit"}:
        bad("要剛好有 final、index、commit")
    for k, rel in (("final", FINAL_REL), ("index", INDEX_REL)):
        f = info[k]
        if not isinstance(f, dict) or set(f) != {"path", "bytes", "sha256", "git_blob"}:
            bad(f"{k} 要剛好有 path、bytes、sha256、git_blob")
        if f["path"] != rel or not isinstance(f["bytes"], int) or isinstance(f["bytes"], bool) or f["bytes"] < 1:
            bad(f"{k} 的 path 要是 {rel}、bytes 要是正整數")
        if not _hex(f["sha256"], HEX64) or not _hex(f["git_blob"], HEX40):
            bad(f"{k} 的 sha256 要是 64 個、git_blob 要是 40 個小寫十六進位字元")
    if info["commit"] is not None and not _hex(info["commit"], HEX40):
        bad("commit 要是 40 個小寫十六進位字元或 null")


def _int(v):
    """嚴格的整數：type 是 int（bool、1.0 都不算；D0213 R05）。"""
    return type(v) is int


def check_versions(obj, where, norm_version, rules_version=None):
    def bad(msg):
        raise Fatal(f"{where}格式不對：{msg}")
    if not _int(obj.get("schema_version")) or obj["schema_version"] != SCHEMA_VERSION:
        bad(f"schema_version 要是整數 {SCHEMA_VERSION}")
    if not isinstance(obj.get("batch_id"), str) or not BATCH_ID.fullmatch(obj["batch_id"]):
        bad(f"batch_id 要是 1～40 個英數字、底線、點、連字號（英數字開頭）：{obj.get('batch_id')!r}")
    ch = obj.get("chunker")
    if not isinstance(ch, dict) or set(ch) != {"name", "version"} or ch["name"] != CHUNKER["name"] or not _int(ch["version"]):
        bad("chunker 要是 {name: de_example_chunk, version: 整數}")
    if ch["version"] not in SUPPORTED_CHUNKER:
        bad(f"chunker.version 是 {ch['version']}，這支程式只讀得懂 {'、'.join(map(str, SUPPORTED_CHUNKER))}：要重切或明示遷移（D0213 R05）")
    for k, want in (("norm_version", norm_version), ("fp_version", FP_VERSION)):
        if not _int(obj.get(k)) or obj[k] != want:
            bad(f"{k} 要是整數 {want}（程式的版本），寫的是 {obj.get(k)!r}")
    rv = obj.get("rules_version")
    if not _int(rv) or rv < 1:
        bad("rules_version 要是正整數")
    if rules_version is not None and rv != rules_version:
        bad(f"rules_version 是 {rv}，現在的規則檔是 {rules_version}：規則改過，這一批要重切或明示遷移（D0208 R05）")
    check_source_info(obj.get("source"), where)


SLOT_KEYS = ("word", "i", "level", "seq", "round", "n", "fp", "adopted")
ADOPTED_KEYS = ("word", "i", "level", "seq", "round", "n", "fp")
PRIOR_KEYS = ("round", "batch_id", "f_sha256")
FAILED_KEYS = ("round", "batch_id")
F_FILE = r"[EWT][0-9]{4}F\.json"     # word/ 裡 F 的檔名；結尾是 F.json 卻不合這個樣子的是錯名，換批與派工都擋（D0234 L1）
MANIFEST_KEYS = {
    "trial": ("schema_version", "kind", "batch_id", "mode", "chunker", "rules_version", "norm_version", "fp_version",
              "source", "seed", "selection", "rounds", "slots_sha256", "slots"),
    "formal": ("schema_version", "kind", "batch_id", "mode", "chunker", "rules_version", "norm_version", "fp_version",
               "source", "level", "selection", "prior", "failed", "rounds", "slots_sha256", "adopted", "slots")}
FORMAL_SELECTION_KEYS = ("max_words", "split", "order", "sizes", "total")


def even_sizes(n, limit):
    """n 個字平均分成最少的輪數，每輪不超過 limit：回傳每輪的字數（多的放前面）。"""
    k = -(-n // limit)
    base, rest = divmod(n, k) if k else (0, 0)
    return [base + (1 if j < rest else 0) for j in range(k)]


def check_manifest(m, norm_version, rules_version=None, require_commit=False):
    """清冊的格式（不比來源）。回傳 m。
    正式批（mode formal）多出來的 level、prior、adopted 與每輪字數在 _check_formal 驗；涵蓋（合起來是這個級別的全部義項）
    要有成品才算得出來，在 check_coverage 驗。
    試跑批（mode trial）的輪號要是 E9xxx；selection 的 sizes、quotas 要和 slots 重算的一致；slots 要照 rounds 的順序、
    同一輪裡照「級別 A1→A2→B1、同級別照 seq」排（D0213 R04）。風險類的涵蓋要有成品才算得出來，由 trial --verify 重切核對，
    切批時再固定整份清冊的 sha256（第 3 步）。require_commit：進批用，source.commit 不能是 null（D0213 R02）。"""
    def bad(msg):
        raise Fatal(f"清冊格式不對：{msg}")
    if not isinstance(m, dict):
        bad("最外層不是物件")
    check_encodable(m, "清冊")
    if not isinstance(m.get("mode"), str) or m["mode"] not in BATCH_MODES:
        bad(f"mode 要是 {'、'.join(BATCH_MODES)} 之一")
    formal = m["mode"] == "formal"
    keys = MANIFEST_KEYS[m["mode"]]
    if set(m) != set(keys):
        bad("鍵要剛好是 " + "、".join(keys))
    if m["kind"] != "example_manifest":
        bad("kind 要是 example_manifest")
    check_versions(m, "清冊", norm_version, rules_version)
    if require_commit and m["source"]["commit"] is None:
        bad("source.commit 是 null：這份是本機預覽，不能進批（切批時要給 --source-commit，D0213 R02）")
    if formal != (m["batch_id"] in FORMAL_BATCH):
        bad(f"批次名和 mode 不合：正式批剛好是 {'、'.join(FORMAL_BATCH)}，試跑批不能用這些名字（{m['batch_id']}、{m['mode']}）")
    if not formal and not _int(m["seed"]):
        bad("seed 要是整數")
    sel = m["selection"]
    sel_keys = FORMAL_SELECTION_KEYS if formal else SELECTION_KEYS
    if not isinstance(sel, dict) or set(sel) != set(sel_keys):
        bad("selection 的鍵要剛好是 " + "、".join(sel_keys))
    rounds = m["rounds"]
    if not isinstance(rounds, list) or not rounds:
        bad("rounds 要是非空陣列")
    names = []
    for r in rounds:
        if not isinstance(r, dict) or set(r) != {"round", "file_sha256", "words", "senses", "sentences"}:
            bad("rounds 的每筆要剛好有 round、file_sha256、words、senses、sentences")
        if not isinstance(r["round"], str) or not ROUND_NAME.fullmatch(r["round"]) or not _hex(r["file_sha256"], HEX64):
            bad(f"rounds 的 round 或 file_sha256 不對：{r.get('round')!r}")
        if m["mode"] == "trial" and not TRIAL_ROUND.fullmatch(r["round"]):
            bad(f"試跑批的輪號要是 E9 開頭（E9001～）：{r['round']}（正式輪號不能掛在試跑批，D0213 R04）")
        if formal and not FORMAL_ROUND.fullmatch(r["round"]):
            bad(f"正式批的輪號要是 E0001～E8999：{r['round']}")
        if not all(_int(r[k]) and r[k] >= 1 for k in ("words", "senses", "sentences")):
            bad(f"{r['round']} 的 words、senses、sentences 要是正整數")
        names.append(r["round"])
    if len(set(names)) != len(names):
        bad("rounds 的輪次重複")
    slots = m["slots"]
    if not isinstance(slots, list) or not slots:
        bad("slots 要是非空陣列")
    seen = set()
    for s in slots:
        if not isinstance(s, dict) or tuple(s) != SLOT_KEYS:
            bad("slots 的每筆鍵要依序是 " + "、".join(SLOT_KEYS))
        if not isinstance(s["word"], str) or not s["word"] or not unicodedata.is_normalized("NFC", s["word"]):
            bad("slots 的 word 要是非空 NFC 字串")
        if not all(_int(s[k]) for k in ("i", "seq", "n")) or s["i"] < 0 or s["n"] < 4:
            bad(f"slots 的 i、seq、n 要是整數（i ≥ 0、n ≥ 4）：{s['word']}")
        if s["level"] not in CEFR or s["round"] not in names or not _hex(s["fp"], HEX64):
            bad(f"slots 的 level、round 或 fp 不對：{s['word']}")
        if s["adopted"] is not None:
            bad(f"slots 的 adopted 只能是 null（採用的槽另外列在正式批清冊的 adopted）：{s['word']}")
        if (s["word"], s["i"]) in seen:
            bad(f"slots 的 (word, i) 重複：{s['word']} {s['i']}（每個槽恰好一個來源，R07）")
        seen.add((s["word"], s["i"]))
    if not _hex(m["slots_sha256"], HEX64) or m["slots_sha256"] != slots_sha(slots):
        bad("slots_sha256 和 slots 的內容不符")
    for r in rounds:
        mine = [s for s in slots if s["round"] == r["round"]]
        if len({s["word"] for s in mine}) != r["words"] or len(mine) != r["senses"] or sum(s["n"] for s in mine) != r["sentences"]:
            bad(f"{r['round']} 的 words、senses、sentences 和 slots 算的不同")
    # slots 的順序：照 rounds 的順序分段；同一輪裡照 (級別, seq, i)；同一個字的義項連在一起
    want = sorted(slots, key=lambda s: (names.index(s["round"]), CEFR.index(s["level"]), s["seq"], s["i"]))
    if want != slots:
        bad("slots 的順序要照 rounds 的順序、同一輪照「級別 A1→A2→B1、同級別照 seq、同字照 i」")
    if formal:
        _check_formal(m, names, bad)
        return m
    # selection 的 sizes、quotas 和 slots 重算的要一致（seed、coverage 靠重切核對）
    if not isinstance(sel["sizes"], dict) or list(sel["sizes"]) != names or not isinstance(sel["quotas"], dict) \
            or list(sel["quotas"]) != names or not isinstance(sel["coverage"], dict) or list(sel["coverage"]) != names:
        bad("selection 的 sizes、quotas、coverage 要剛好照 rounds 的順序列每一輪")
    _check_selection(sel, names, bad)
    for r in rounds:
        rid = r["round"]
        if sel["sizes"][rid] != r["words"]:
            bad(f"selection.sizes.{rid} 是 {sel['sizes'][rid]!r}，slots 算出 {r['words']} 字")
        lv = {x: 0 for x in CEFR}
        for w, level in {(s["word"], s["level"]) for s in slots if s["round"] == rid}:
            lv[level] += 1
        if sel["quotas"][rid] != lv:
            bad(f"selection.quotas.{rid} 是 {sel['quotas'][rid]!r}，slots 算出 {lv}")
    return m


def _check_formal(m, names, bad):
    """正式批清冊多出來的部分（不比來源）：級別、連號、每輪字數、已收的 F（prior）、採用的槽（adopted）。"""
    lv, sel, slots = m["level"], m["selection"], m["slots"]
    if lv != FORMAL_BATCH[m["batch_id"]]:
        bad(f"level 是 {lv!r}，批次 {m['batch_id']} 應該是 {FORMAL_BATCH[m['batch_id']]}")
    nums = [int(r[1:]) for r in names]
    if nums[0] < 1 or nums != list(range(nums[0], nums[0] + len(nums))):
        bad("正式批的輪號要從 E0001 以後連號")
    if any(s["level"] != lv for s in slots):
        bad(f"slots 有不是 {lv} 的字")
    prior = m["prior"]
    failed = m["failed"]
    if not isinstance(prior, list) or not isinstance(failed, list) or not (prior or failed):
        bad("prior、failed 要是陣列，不能兩個都空（試跑的每一輪不是有 F 就是明確失敗，D0234 M2、M3）")
    for p in failed:
        if not isinstance(p, dict) or tuple(p) != FAILED_KEYS or not isinstance(p["round"], str) or not TRIAL_ROUND.fullmatch(p["round"]) \
                or not isinstance(p["batch_id"], str) or not BATCH_ID.fullmatch(p["batch_id"]) or p["batch_id"] in FORMAL_BATCH:
            bad("failed 的每筆鍵要依序是 " + "、".join(FAILED_KEYS) + "，而且只能是試跑輪（正式批沒有失敗的輪）")
    gone = [p["round"] for p in failed]
    if gone != sorted(set(gone)):
        bad("failed 要照輪號排、不重複")
    seen = []
    for p in prior:
        if not isinstance(p, dict) or tuple(p) != PRIOR_KEYS:
            bad("prior 的每筆鍵要依序是 " + "、".join(PRIOR_KEYS))
        if not isinstance(p["round"], str) or not ROUND_NAME.fullmatch(p["round"]) or not _hex(p["f_sha256"], HEX64) \
                or not isinstance(p["batch_id"], str) or not BATCH_ID.fullmatch(p["batch_id"]):
            bad(f"prior 的 round、batch_id 或 f_sha256 不對：{p.get('round')!r}")
        if (TRIAL_ROUND.fullmatch(p["round"]) is None) != (p["batch_id"] in FORMAL_BATCH):
            bad(f"prior 的輪號和批次不合：{p['round']}、{p['batch_id']}")
        seen.append(p["round"])
    if seen != sorted(set(seen)) or set(seen) & (set(names) | set(gone)):
        bad("prior 要照輪號排、不重複，也不能是這一批或 failed 的輪次")
    done = [FORMAL_BATCH[p["batch_id"]] for p in prior if p["batch_id"] in FORMAL_BATCH]
    if set(done) != set(CEFR[:CEFR.index(lv)]):
        bad(f"prior 的正式批要剛好是 {lv} 之前的級別（照 {'→'.join(CEFR)} 的順序做）")
    last = max([int(r[1:]) for r in seen if not TRIAL_ROUND.fullmatch(r)], default=0)
    if nums[0] != last + 1:
        bad(f"第一輪要接在已收的正式輪之後（E{last + 1:04d}），寫的是 {names[0]}")
    ad = m["adopted"]
    if not isinstance(ad, list):
        bad("adopted 要是陣列")
    trial = {r for r in seen if TRIAL_ROUND.fullmatch(r)}
    mine, idx = {s["word"] for s in slots}, {}
    for a in ad:
        if not isinstance(a, dict) or tuple(a) != ADOPTED_KEYS:
            bad("adopted 的每筆鍵要依序是 " + "、".join(ADOPTED_KEYS))
        if not isinstance(a["word"], str) or not a["word"] or not all(_int(a[k]) for k in ("i", "seq", "n")) or a["seq"] < 1 \
                or a["n"] < 4 or a["level"] != lv or not _hex(a["fp"], HEX64) or not isinstance(a["round"], str):
            bad(f"adopted 的值不對：{a.get('word')!r}")
        if a["round"] not in trial:
            bad(f"adopted 的來源輪次 {a['round']} 不在 prior 的試跑輪裡：{a['word']}")
        if a["word"] in mine:
            bad(f"{a['word']} 同時在 slots 與 adopted（每個槽恰好一個來源，R07）")
        if a["i"] != idx.get((a["word"], a["seq"], a["round"]), 0):
            bad(f"adopted 的義項要從 0 連續編號、同一個字只有一個來源：{a['word']} {a['i']}")
        idx[(a["word"], a["seq"], a["round"])] = a["i"] + 1
    if len({w for w, _, _ in idx}) != len(idx) or ad != sorted(ad, key=lambda a: (a["seq"], a["i"])):
        bad("adopted 要照 seq、i 排，一個字只有一個來源")
    if not _int(sel["max_words"]) or not 1 <= sel["max_words"] <= FORMAL_MAX_WORDS:
        bad(f"selection.max_words 要是 1～{FORMAL_MAX_WORDS} 的整數")
    sizes = [r["words"] for r in m["rounds"]]
    if not isinstance(sel["sizes"], dict) or list(sel["sizes"]) != names or not all(_int(v) for v in sel["sizes"].values()) \
            or list(sel["sizes"].values()) != sizes or sizes != even_sizes(sum(sizes), sel["max_words"]):
        bad("selection.sizes 要照 rounds 的順序、和 slots 算的字數相同，而且是平均分的結果")
    if sel["order"] != ORDER_RULE or sel["split"] != SPLIT_RULE:
        bad("selection.order、split 要是切輪程式寫的固定說明")
    want = {"words": len(mine) + len(idx), "senses": len(slots) + len(ad),
            "sentences": sum(s["n"] for s in slots) + sum(a["n"] for a in ad)}
    if not isinstance(sel["total"], dict) or sel["total"] != want or not all(_int(v) for v in sel["total"].values()):
        bad(f"selection.total 要是 {want}（slots 加 adopted）")


def check_coverage(m, source, seq=True):
    """正式批：slots 加 adopted 剛好是成品裡這個級別的全部義項，n、seq、指紋都相同（R05、R07）。回傳對不上的清單。
    seq=False：已經做完的批次換批時重驗用（D0234 H1）。別的詞條增刪會讓 seq 移位，句子仍對得上，所以不比 seq。"""
    want = {(e["word"], k): (source.pos[e["word"]] + 1, max(4, len(s["zh"])), fingerprint(e["word"], m["level"], s))
            for e in source.entries if source.level[e["word"]] == m["level"] for k, s in enumerate(e["senses"])}
    have = {(s["word"], s["i"]): (s["seq"], s["n"], s["fp"]) for s in (*m["slots"], *m["adopted"])}
    errs = [f"清冊沒有涵蓋：{w} {i}" for w, i in want if (w, i) not in have]
    errs += [f"成品的 {m['level']} 沒有這個義項：{w} {i}" for w, i in have if (w, i) not in want]
    k = 0 if seq else 1
    errs += [f"和成品不同（{'seq、' if seq else ''}句數或指紋）：{w} {i}" for (w, i), v in have.items() if want.get((w, i), v)[k:] != v[k:]]
    return errs


def _check_selection(sel, names, bad):
    """selection 的結構與型別（D0215 N03）：數字一律嚴格整數；類別表、母體、說明照切輪程式寫的樣子。
    實際挑到哪些字、涵蓋數對不對，要有成品與挑字程式才算得出來，由 trial --verify 重切核對（D0214 第二節 R04）。"""
    for rid in names:
        if not _int(sel["sizes"][rid]) or sel["sizes"][rid] < 1:
            bad(f"selection.sizes.{rid} 要是正整數")
        q = sel["quotas"][rid]
        if not isinstance(q, dict) or list(q) != list(CEFR) or not all(_int(v) and v >= 0 for v in q.values()):
            bad(f"selection.quotas.{rid} 要剛好依序有 A1、A2、B1，值是非負整數")
    cl = sel["classes"]
    if not isinstance(cl, list) or not cl:
        bad("selection.classes 要是非空陣列")
    ids = []
    for c in cl:
        if not isinstance(c, dict) or not isinstance(c.get("id"), str) or not c["id"] or not isinstance(c.get("label"), str) \
                or not c["label"].strip() or c.get("scope") not in CLASS_SCOPES:
            bad("selection.classes 的每筆要有非空的 id、label 字串，scope 是 round 或 total")
        want = {"id", "label", "scope", "home"} if c["scope"] == "total" else {"id", "label", "scope"}
        if set(c) != want or (c["scope"] == "total" and c["home"] not in names):
            bad(f"selection.classes 的 {c['id']}：scope 是 total 才有 home，而且 home 要是這一批的輪次")
        ids.append(c["id"])
    if len(set(ids)) != len(ids) or "casepair_words" in ids:
        bad("selection.classes 的 id 重複或用了保留字 casepair_words")
    for rid in names:
        cov = sel["coverage"][rid]
        if not isinstance(cov, dict) or list(cov) != ids + ["casepair_words"] or not all(_int(v) and v >= 0 for v in cov.values()):
            bad(f"selection.coverage.{rid} 的鍵要照 classes 的順序再加 casepair_words，值是非負整數")
    pool = sel["pool"]
    if not isinstance(pool, dict) or set(pool) != {"words", "classes"} or not isinstance(pool["words"], dict) \
            or list(pool["words"]) != list(CEFR) or not all(_int(v) and v >= 1 for v in pool["words"].values()) \
            or not isinstance(pool["classes"], dict) or list(pool["classes"]) != ids \
            or not all(_int(v) and v >= 1 for v in pool["classes"].values()):
        bad("selection.pool 要是 {words: {A1, A2, B1: 正整數}, classes: {各類（照 classes 的順序）: 正整數}}")
    if sel["order"] != ORDER_RULE or sel["quota_rule"] != QUOTA_RULE:
        bad("selection.order、quota_rule 要是切輪程式寫的固定說明")


# ---------- 核對（有來源、有清冊時） ----------

def check_identity(rnd, path=None, expect_round=None, expect_batch=None):
    """輪次身分（D0213 R01）：標準檔名 E####.json 要和檔內的 round 相同；給了預期的輪次、批次就要相同。
    回傳核對過的項目；對不上丟 Mismatch。"""
    errs, done = [], []
    if path is not None:
        m = ROUND_FILE.fullmatch(os.path.basename(path))
        if m:
            done.append("檔名")
            if m.group(1) != rnd["round"]:
                errs.append(f"檔名是 {os.path.basename(path)}，檔內的 round 是 {rnd['round']}（別輪的檔放錯路徑）")
    if expect_round is not None:
        done.append("預期輪次")
        if rnd["round"] != expect_round:
            errs.append(f"預期的輪次是 {expect_round}，檔內的 round 是 {rnd['round']}")
    if expect_batch is not None:
        done.append("預期批次")
        if rnd["batch_id"] != expect_batch:
            errs.append(f"預期的批次是 {expect_batch}，檔內的 batch_id 是 {rnd['batch_id']}")
    if errs:
        raise Mismatch(errs)
    return done


def verify_round(rnd, raw=None, source=None, manifest=None):
    """rnd 是 de_check_example.validate_round 驗過格式的輪次檔，raw 是它的原始位元組（給了 manifest 就一定要給）。
    給了 source：重算每個字的 level、seq、義項（含 zh 的順序、全部欄位、指紋）並比對；給了 manifest：比對批次、版本、
    來源、slots_sha256、這一輪的槽位（字、義項、順序、句數、指紋）與檔案的 sha256。
    回傳核對過的項目清單；對不上就丟 Mismatch（列出全部位置，不猜）。"""
    errs, done = [], []
    if manifest is not None and raw is None:
        raise Fatal("核對清冊時要給輪次檔的原始位元組（才驗得了檔案的 sha256，D0213 R01）")
    if source is not None:
        done.append("來源")
        if rnd["source"]["final"] != source.info["final"] or rnd["source"]["index"] != source.info["index"]:
            errs.append("輪次檔記的來源版本（sha256／git blob）和現在的成品或索引檔不同")
        if source.info["commit"] is not None and rnd["source"]["commit"] != source.info["commit"]:
            errs.append(f"輪次檔記的提交是 {rnd['source']['commit']}，預期的是 {source.info['commit']}（給了預期的提交就不收 null，D0213 R02）")
        if rnd["lengths"] != LENGTHS:
            errs.append("lengths 和程式的長度表不同")
        for r in rnd["words"]:
            w = r["word"]
            if w not in source.pos:
                errs.append(f"{w}：成品裡沒有這個詞條")
                continue
            want = source.word_record(w)
            if r.get("seq") != want["seq"]:
                errs.append(f"{w}：seq 是 {r.get('seq')!r}，成品的位置是 {want['seq']}")
            if r["level"] != want["level"]:
                errs.append(f"{w}：level 是 {r['level']}，索引檔是 {want['level']}")
            if len(r["senses"]) != len(want["senses"]):
                errs.append(f"{w}：輪次檔有 {len(r['senses'])} 個義項，成品有 {len(want['senses'])} 個（完整輪要全部義項）")
            for got, exp in zip(r["senses"], want["senses"]):
                if got != exp:
                    diff = sorted(k for k in set(got) | set(exp) if got.get(k, KeyError) != exp.get(k, KeyError))
                    errs.append(f"{w} 義項 {exp['i']}：和成品不同（{'、'.join(diff)}）")
        order = [source.pos.get(r["word"], -1) for r in rnd["words"]]
        lv = [CEFR.index(r["level"]) for r in rnd["words"]]
        if list(zip(lv, order)) != sorted(zip(lv, order)):
            errs.append("詞條的順序不是「級別 A1→A2→B1，同級別照成品的順序」")
    if source is not None and manifest is not None and manifest["mode"] == "formal":
        done.append("級別涵蓋")
        errs += check_coverage(manifest, source)
    if manifest is not None:
        done.append("清冊")
        for k in ("batch_id", "chunker", "rules_version", "norm_version", "fp_version", "source"):
            if rnd[k] != manifest[k]:
                errs.append(f"{k} 和清冊不同")
        if rnd["slots_sha256"] != manifest["slots_sha256"]:
            errs.append("slots_sha256 和清冊不同（不是同一份清冊）")
        entry = next((r for r in manifest["rounds"] if r["round"] == rnd["round"]), None)
        if entry is None:
            errs.append(f"清冊裡沒有 {rnd['round']}")
        else:
            if sha256(raw) != entry["file_sha256"]:
                errs.append(f"{rnd['round']} 的檔案 sha256 和清冊記的不同（檔被改過或重切過）")
            mine = [(s["word"], s["i"], s["level"], s["seq"], s["n"], s["fp"]) for s in manifest["slots"] if s["round"] == rnd["round"]]
            have = [(r["word"], s["i"], r["level"], r.get("seq"), s["n"], s["fp"]) for r in rnd["words"] for s in r["senses"]]
            if mine != have:
                miss = [f"{w} {i}" for w, i, *_ in mine if (w, i) not in {(x[0], x[1]) for x in have}]
                extra = [f"{w} {i}" for w, i, *_ in have if (w, i) not in {(x[0], x[1]) for x in mine}]
                errs.append(f"{rnd['round']} 的槽位和清冊不同" + (f"；清冊有、輪次檔沒有：{'、'.join(miss[:5])}" if miss else "")
                            + (f"；輪次檔有、清冊沒有：{'、'.join(extra[:5])}" if extra else "")
                            + ("" if miss or extra else "（順序、級別、seq、句數或指紋不同）"))
    if errs:
        raise Mismatch(errs)
    return done
