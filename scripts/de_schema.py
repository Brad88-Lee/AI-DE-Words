"""德語版單字資料的共用常數（19 類 topics、13 種詞性、各詞性的鍵）。

對應英文版 scripts/vocab_schema.py。規格：架構討論 2.1、2.2、5-5 第 2、5 點。
issue 類型與 path 的解析在第 ② 段（de_apply）加進來。
"""

# 沿用英文版 19 類（逐字相同）
TOPICS = ("日常生活、飲食、家庭與人際、學校與學習、工作與商業、金融與會計、健康與身體、情緒與性格、動物、植物與自然、"
          "天氣與環境、科技與網路、交通與旅行、運動與休閒、藝術與文化、社會與法律、科學、歷史與地理、抽象概念與其他").split("、")
TOPIC_ALONE = "抽象概念與其他"

POS = ("n.", "v.", "adj.", "adv.", "prep.", "conj.", "pron.", "det.", "num.", "part.", "interj.", "phr.", "affix")

# 頂層：A 的輸出每個字只能有這些鍵；或 {"word","error"}
TOP_KEYS = ("word", "senses", "topics", "emoji", "image_query")

# 每個義項都有
SENSE_COMMON = ("pos", "zh")
# 各詞性必有的鍵（5-5 第 5 點第 2 項）
SENSE_REQUIRED = {
    "n.": ("gender", "plural"),
    "v.": ("forms",),
    "adj.": ("comp", "sup"),
    "prep.": ("case",),
}
# 各詞性可有的鍵；沒列到的詞性只能有 note
SENSE_OPTIONAL = {
    "n.": ("plural_only", "weak", "gen", "fem", "fem_plural", "gov", "parts", "parts_form", "note"),
    "v.": ("sep", "refl", "refl_optional", "gov", "parts", "parts_form", "note"),
    "adj.": ("attr", "indecl", "gov", "parts", "parts_form", "note"),
    "adv.": ("comp", "sup", "parts", "parts_form", "note"),
    "prep.": ("note",),
}
SENSE_OPTIONAL_DEFAULT = ("note",)

FORM_KEYS = ("pres3", "pret", "perf")
GENDERS = ("m", "f", "n")
REFL_VALUES = ("akk", "dat")
CASES = ("Akk", "Dat", "Gen")
BOOL_KEYS = ("plural_only", "weak", "refl_optional", "indecl")          # 只能 true；不適用就省略
STR_KEYS = ("fem", "fem_plural", "gen", "sep", "gov", "attr", "note")   # 有寫就要是非空字串
LIST_KEYS = ("parts", "parts_form")

# 形態字串（S7 檢查的範圍）；forms 三格與 parts_form 的每一段另外處理
FORM_STRING_KEYS = ("plural", "fem", "fem_plural", "gen", "sep", "comp", "sup", "attr")

# 不可分前綴（W2a：去掉 sep 後以這些開頭的動詞，分詞不要求有 ge）。
# 文件的清單還有 ge-，這裡不列：ge- 開頭的動詞分詞本來就以 ge 開頭（angehört），列了反而漏掉 aufgabt 這種錯。
INSEP_PREFIXES = ("be", "er", "ver", "zer", "ent", "emp", "miss")
# 不以 -er 結尾的正確比較級（W4a 不報）
COMP_IRREGULAR = frozenset(["mehr"])

# gov 可用的介系詞（W9a）。來源：字表裡詞性是 prep. 的單字詞條，加上 als、wie（gov 會用到，但不是介系詞）
PREPOSITIONS = frozenset(
    "ab an auf aus außer außerhalb bei bis durch entgegen entlang für gegen gegenüber hinter in innerhalb "
    "jenseits laut mit nach neben ohne per pro seit statt trotz um unter von vor wegen während zu zwischen über "
    "als wie".split())


def allowed_sense_keys(pos):
    """回傳 (必有鍵, 全部允許的鍵)。"""
    req = SENSE_COMMON + SENSE_REQUIRED.get(pos, ())
    return req, req + SENSE_OPTIONAL.get(pos, SENSE_OPTIONAL_DEFAULT)


# ---------- 第 ② 段：B 的 issue、path、輸出鍵順序（D0028） ----------

# 26 種 issue 類型（架構討論 5-5 第 3 點）
ISSUE_TYPES = (
    "pos_wrong", "pos_missing", "zh_wrong", "zh_missing", "zh_unclear", "mainland_term", "simplified_char",
    "topics_bad", "emoji_bad", "image_query_bad", "format_bad",
    "gender_wrong", "plural_wrong", "forms_wrong", "sep_wrong", "refl_wrong", "gov_wrong", "case_wrong",
    "comp_wrong", "fem_wrong", "noun_extra_wrong", "parts_wrong", "note_bad", "sense_structure",
    "hints_missed", "given_doubt")
SEVERITIES = ("high", "medium", "low", "uncertain")
SEV_RANK = {"high": 3, "medium": 2, "low": 1, "uncertain": 0}
# 只有這三類可以用 path: "senses"，而且 path: "senses" 只能是這三類（2-4，雙向）
SENSES_TYPES = frozenset(("sense_structure", "pos_wrong", "pos_missing"))
GIVEN_TYPE = "given_doubt"
TOP_EDITABLE = ("topics", "emoji", "image_query")

# path 的語法（2-1）：嚴格比對，不容許空白與前導零
_IDX = r"(0|[1-9][0-9]{0,2})"
PATH_PATTERNS = (
    ("top", r"(topics|emoji|image_query)"),
    ("senses", r"senses"),
    ("form", r"senses\[" + _IDX + r"\]\.forms\.(pres3|pret|perf)"),
    ("sense", r"senses\[" + _IDX + r"\]\.([a-z_]+)"),
    ("given_form", r"given\.forms\.(pres3|pret|perf)"),
    ("given", r"given\.([a-z_]+)"),
)


def parse_path(path):
    """path 字串 → (種類, 參數…)；不合語法回傳 None。種類：top、senses、sense、form、given、given_form。"""
    import re
    if not isinstance(path, str):
        return None
    for kind, pat in PATH_PATTERNS:
        m = re.fullmatch(pat, path)
        if m:
            g = m.groups()
            if kind in ("sense", "form"):
                return (kind, int(g[0]), g[1])
            return (kind,) + g
    return None


def sense_key_order(pos):
    """義項輸出時的鍵順序：pos、zh、該詞性必有鍵、選填鍵；沒列到的鍵排在最後（照原順序）。"""
    return allowed_sense_keys(pos)[1]
