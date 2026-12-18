#!/usr/bin/env python3
"""de_steward.py — 總管主流程（A4 第 ③a 段）。規格：D0041。

GitHub Actions 只負責 git／gh；所有判斷與狀態轉移都在這裡，方便本機測試。

子命令
  process-pr    處理一個 AI 交付的 PR：先驗證（唯讀；照 3-1 的順序用命令列跑第 ①、② 段的程式，產物寫到 --work），
                緊接著套用（驗過的交付檔、產物、state.json、jobs.md、統計檔一次寫完，3-11），輸出 result.json 與 actions.json。
                通過的交付不合併 PR：由這裡把檔案抄進 main 的工作目錄，外面提交並推送成功之後才關 PR。
                驗證與套用是同一支命令的兩步，中間沒有空檔；沒有「拿舊的驗證結果來套用」的入口（D0048 B05）。
  human-action  人工動作：continue［--last-round W####］、redo --stage A｜B｜C（2-5）、switch-batch（換到例句管線的批次）。
  record-issue  把開好的通知 Issue 編號寫回 state.open_issue。
  init          產生初始的 state.json（停止狀態；補好輪次檔後用 continue 啟動）。
給第 ③b 段呼叫的函式（3-10，不做成命令列）：on_timeout、on_resume_due、pause_for。

例句管線（輪次前綴 E；例句管線第 3 步，規格 D0206＋D0208 第三節 R01～R03、R08＋D0211、D0213、D0215、D0218）：
  同一個總管、同一份 state.json，照輪次的種類分流（kind：W／T 是 word，E 是 example，D0208 R02）；輪次檔的 kind 和前綴
    雙向一致才派工、收件（E 一定是 example；W／T 的舊輪次檔沒有 kind）。
  switch-batch：只在 done 時可用，順序固定（R01、D0232）：單字管線做完（W／done）→ 試跑批 → formal-A1 → formal-A2 → formal-B1；
    外面（de_event）先確認沒有開著的交付 PR；產生這一批的輪次檔與槽位清冊（de_example_chunk.py trial 或 formal
    --source-commit <換批前檢出的 main>，再 --verify），寫進 word/，
    state.json 換成這一批的第一輪、A、stopped，並記批次（state.batch：batch_id、輪次、清冊的 sha256、來源提交、Python 版本、
    切輪與規則版本、換批前的狀態、已結束的批次名、各輪結果、每次交付的紀錄）；之後用 continue 開跑（還沒派工前只能 continue）。
    三份例句的 prompt 不在 main 上就拒絕（第 4 步之前不能開跑）。批次的輪次照清冊的順序，終點固定是最後一輪（不能改）。
  正式批（state.batch.mode 是 formal；D0232）：換批時把之前每一份已收的 F（輪次、批次、sha256）與試跑失敗的輪交給切輪程式（_history：
    逐批核對存檔、清冊與結果），由它重驗試跑的句子、佔槽（R07），並用現在的成品重驗已經做完的級別（D0234 H1）；清單固定在清冊的 prior；之後派工與收件都核對這些 F 沒有被改、也沒有來路不明的 F。結束的批次（results、log）
    存成 metrics/de_example_batch_<批次>.json。到上限照一般規則短暫停、再失敗就停下等人（R03），不記 failed 接下一輪，
    所以正式批 done 表示每一輪都是 ok。
  上游核對（example_upstream）：派工前、收件時任何會扣次數的判斷（缺檔、回報檔、D 檢查）之前都先做——清冊的原始位元組、
    這一批應有與不應有的檔、de_check_example.py round（來源、清冊、提交、預期輪次與批次、規則版本、已收的 F）。
    對不上停批（inconsistent／tool_error）、PR 留著、不扣次數（D0218 S01）。
  E 的 A：回報檔身分（de_example_report.py，含 BATCH）→ de_check_example.py check（一律帶來源、清冊、提交、預期輪次與批次、
    已收的 F）→ 回報檔內容。不做正規化、不收前段、沒有佔位（R03）。D 檢查的結果只收「0／PASS／沒有 ERROR」與
    「1／FAIL／有效的 ERROR」，報告的工具、輪次、階段、嘗試編號要相同；其他停批、不扣次數（D0215 N04、D0218 S05）。
    每一次扣了次數的交付（通過、失敗）都記進 batch.log[輪次][階段]（句數、截斷、診斷、位元組數；S04）。
  試跑批裡一輪 A 到上限：記進 state.batch.results、接下一輪（一輪失敗不擋下一輪，R01）；暫停中到上限照樣記、換輪，
    但到期才派（S06）。三輪都有終態才 done，並開一個等人決定的通知（舊的喚醒與暫停通知一起關）。
  E 的 B（第 3b 步）：回報檔 → de_example_issue.py b（B 檔的鍵、逐句覆蓋 reviewed、path 以原 A 的座標、重複）→ p（P 與
    P_check：P 的 D 檢查帶已收的 F，P_CHECK_ID 綁 A、B、A 回報檔、輪次檔、規則、已收的 F；R08）。
  E 的 C（第 3b 步）：回報檔 → de_example_issue.py c（決定檔、warn_views、P_CHECK_ID 重算；F＝A＋apply＋extra）→
    de_check_example.py check --stage F（結果契約同 A）。F 有 ERROR 是 C 的錯，沒有救援（R03）。F 收下時記 batch.results 的 ok
    （F 的 sha256）、metrics/de_example_rounds.csv 一列，和 F 同一次提交；試跑批裡 B、C 到上限也是記結果、接下一輪。
  晚到的交付：每個交付檔各自是「別的管線或別批」或「已經過去的輪次或階段」，全部都是 → 第 1 類（只關、不計數）；
    回報檔的 BATCH 是已知的舊批（batch.past_batches）→ 第 1 類，先於其他身分錯；不認得的批次名 → 第 2 類（S07）。
_validate_pr、_apply_result 是 process_pr 的兩個內部步驟（測試會分開呼叫來看中間結果），不是對外的入口。

交付分四類（3-2），result.json 的 verdict：
  ignored   沒有任何交付檔的 PR（開發、文件），或停止時留著的那個 PR：不處理
  drop      第 1 類：只關 PR，不計數、不重新喚醒
  noncount  第 2 類：關 PR、noncount_streak 加 1、重新喚醒；連續 3 次短暫停
  fail      第 3 類：內容失敗，存進 attempts/、attempt 與 tries 加 1、重作；到上限看 limit（3-3～3-5）
  halt      第 4 類：直接停止，PR 留著不關（3-6）
  pass      通過
同一個 PR 的同一版（number＋head_sha）只判定一次（D0048 B07）：第 1、2、3 類與通過都記進 metrics/de_prs.csv（只增不減、不清），
  之後再出現一律第 1 類。不記的只有：ignored、halt（留著等 continue 重新驗證）、被拒絕套用的。
  redo 作廢的那個留著的 PR 記成 head_sha「*」（整個 PR 都不再看）。

總管自己的錯誤編號（不登記在 de_check_rules.json，3-2）：
  G1 缺輸出檔；G2 缺回報檔；G3 佔位或救援的字超過這一輪字數的 10%；G4 de_apply norm 拒絕；G5 救援失敗。

運作假設（規格的適用範圍；超出這些假設的情況不保證）：
  1. 一次只處理一個事件（外面用不並行的區段保證）；每個事件從 main 已提交的版本開始。
  2. 結束碼不是 0，或程序被強制結束：外面不提交，工作目錄與 actions.json 整個丟棄。actions.json 只在結束碼 0 時有效，
     外面每次執行給新的路徑。
  3. --work、result.json、actions.json 在 AI 寫不到的地方。

結束碼：0＝完成；2＝用法或環境錯誤（含 state.json 讀不到或欄位不齊、程式內部錯誤）；只有 stderr 一行，不出現 traceback。
寫入出錯時自己還原：一次事件要動的檔（含 state.json、jobs.md 與 actions.json）先在 .steward_tx/ 備份，中途任何一步丟出錯誤
  就全部還原，所以結束碼 2 時工作目錄和執行之前相同。程序被強制結束（來不及還原）不在這個範圍：.steward_tx/journal.json 會留著，
  之後每個入口都拒絕執行（結束碼 2），照假設 2 丟棄工作目錄重來。
所有時間由 --now 傳入（ISO 8601，含時區），程式不讀系統時鐘。
檢查一律用命令列呼叫（main 上的版本、python3 -I）；這裡只引用 de_check_word 的 loads、dump_report、signature。
"""
import argparse
import csv
import hashlib
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import de_check_word as D      # noqa: E402
import de_round as R           # noqa: E402

# ---------- 常數（B2 之後再調，1-1） ----------
DEADLINE_HOURS = {"A": 3, "B": 2, "C": 3}     # 各階段的時限（主文件 5-5 第 10 點）
MAX_TRIES = 3                                 # 一個階段最多幾次嘗試（看 tries）
MAX_NONCOUNT = 3                              # 連續幾次不計 attempt 的交付就短暫停
MAX_TIMEOUTS = 3                              # 一個階段逾時幾次就短暫停
PAUSE_HOURS = 6                               # 短暫停多久
DAILY_DISPATCH_LIMIT = 120                    # 台北日期一天最多派工幾次
ROUND_DISPATCH_LIMIT = 12                     # 一輪最多派工幾次
PLACEHOLDER_PERCENT = 10                      # 佔位（A）或救援（C）的字數上限：這一輪字數的百分之幾
ROUND_GAP_MINUTES = 0                         # 輪與輪之間的間隔；0＝不間隔（4-9，A6 測完再定）

EXAMPLE_PROMPTS = ("prompts/de_prompt_A_example.md", "prompts/de_prompt_B_example.md", "prompts/de_prompt_C_example.md")
BATCH_KEYS = ("batch_id", "kind", "mode", "rounds", "manifest", "manifest_sha256", "source_commit", "python",
              "chunker_version", "rules_version", "switched_at", "prev", "past_batches", "results", "log")
BATCH_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")
HEX40, HEX64 = re.compile(r"[0-9a-f]{40}"), re.compile(r"[0-9a-f]{64}")
EXAMPLE_FINAL, EXAMPLE_INDEX = "final/de_final.json", "de_word_index.json"
TRIAL_LIMITS = {"A": ("a_file_error", "a_report_error"),   # 試跑批：到這些上限就記結果、接下一輪（R01；B、C 是第 3b 步）
                "B": ("b_fail_limit",), "C": ("c_structure_limit",)}
EXAMPLE_TOOL = "de_example_issue.py"
EXAMPLE_ROUNDS_CSV = "metrics/de_example_rounds.csv"
EXAMPLE_ROUNDS_HEADER = ["round", "batch", "outcome", "stage", "reason", "sentences", "a_deliveries", "b_deliveries",
                         "c_deliveries", "b_issues", "b_high", "c_apply", "c_extra", "f_warns", "f_introduced",
                         "truncated_any", "at"]
OUTCOMES = ("ok", "failed")                              # batch.results 的終態（ok 由第 3b 步在 F 收下時寫）
NEXT = {"A": "B", "B": "C"}
ACTOR = {"A": "claude", "B": "codex", "C": "claude"}
ORDER = "ABC"
FORMAL_BATCHES = ("formal-A1", "formal-A2", "formal-B1")    # 正式批的批次名與順序（同 de_example_src.FORMAL_BATCH）
BATCH_MODES = ("trial", "formal")
F_FILE = r"[EWT][0-9]{4}F\.json"                                    # word/ 裡 F 的檔名（同 de_example_src.F_FILE）
TPE = timezone(timedelta(hours=8))
ROUND_RE = re.compile(r"^[A-Z]\d{4}$")
OUT_RE = re.compile(r"^word/([A-Z]\d{4})([ABC])\.json$")
REP_RE = re.compile(r"^word_log/([A-Z]\d{4})([ABC])_done\.md$")
TX_DIR = ".steward_tx"                                              # 寫入中的備份；做完就刪，留著表示上一次被強制中斷
PRS_FILE = "metrics/de_prs.csv"                                     # 判定過的 PR（number＋head_sha），只增不減
PRS_HEADER = ["round", "stage", "pr", "head_sha", "verdict", "at"]
FILE_RULES = ("S1a", "S1b", "S1c", "S1d", "S1e", "S1f", "X0")      # 檔案層級的錯，不能用佔位處理（同 de_apply）
DATA_FILES = (("--paradigm", "de_paradigm.json"), ("--index", "de_word_index.json"),
              ("--rounds-dir", "word"), ("--used-emoji", "de_used_emoji.txt"))
SHORT_REASONS = ("noncount_limit", "timeout_limit", "a_file_error", "a_report_error", "a_placeholder_over",
                 "a_norm_refused", "b_fail_limit", "c_structure_limit", "c_rescue_failed", "c_rescue_over",
                 "round_dispatch_limit", "round_4h")
FREE_REASONS = ("daily_limit", "round_gap")                           # 不佔 pause_level
STOP_REASONS = ("upstream", "p_mismatch", "tool_error", "inconsistent", "no_round_file")
STATE_KEYS = ("schema_version", "round", "last_round", "stage", "status", "attempt", "tries", "noncount_streak",
              "timeouts", "last_failure_report", "last_error_signature", "last_fail_class", "stage_started_at",
              "deadline_at", "pause_level", "pause_reason", "paused_until", "held_pr", "daily_dispatch", "daily_date",
              "round_ctx", "round_stats", "open_issue", "last_ok_round", "updated_at")
OPTIONAL_STATE_KEYS = ("batch",)                                   # 例句管線才寫進 state.json；load_state 一律補成 None
KNOWN_FAIL = {"report": ("noncompliant", "stale", "content"), "norm": ("refused",), "b": ("file",), "p": ("file",),
              "pcheck": (), "c": ("stale", "structure", "f_only", "rescue_refused"),
              "eb": ("file",), "ep": (), "ec": ("stale", "structure")}           # 例句的 B、P、C（de_example_issue.py）
NEXT_STEP = {
    "upstream": "上一個階段放行的資料沒有通過這個階段的檢查。看報告找出是哪個階段的檔，用 redo 從那個階段重來；"
                "若是程式或資料檔的問題，修好後 continue（留著的 PR 會重新驗證）。",
    "p_mismatch": "main 上的 P 和 A＋B 重新產生的不同。用 redo --stage B 重來。",
    "tool_error": "檢查程式或環境出錯（結束碼 2 或沒有報告）。修好後 continue（留著的 PR 會重新驗證）。",
    "inconsistent": "前後兩支檢查的結果互相矛盾，多半是程式的問題。修好後 continue，或用 redo 從前面的階段重來。",
    "no_round_file": "下一輪的輪次檔不存在。補上輪次檔後 continue。",
}


class Fatal(Exception):
    """用法或環境錯誤（結束碼 2）。"""


class Halt(Exception):
    """第 4 類：直接停止（3-2）。reason 是 pause_reason 代碼。"""

    def __init__(self, reason, msg):
        super().__init__(msg)
        self.reason, self.msg = reason, msg


# ---------- 基本工具 ----------

def _dt(now):
    try:
        t = datetime.fromisoformat(now)
    except (TypeError, ValueError):
        raise Fatal(f"時間格式不對（要 ISO 8601）：{now!r}")
    if t.tzinfo is None:
        raise Fatal(f"時間要含時區：{now!r}")
    return t


def add_hours(now, hours):
    return (_dt(now) + timedelta(hours=hours)).isoformat(timespec="seconds")


def seconds_between(a, b):
    return int((_dt(b) - _dt(a)).total_seconds())


def taipei_date(now):
    return _dt(now).astimezone(TPE).date().isoformat()


def next_midnight(now):
    d = _dt(now).astimezone(TPE).date() + timedelta(days=1)
    return datetime(d.year, d.month, d.day, tzinfo=TPE).isoformat(timespec="seconds")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def sha256_file(path):
    return sha256_bytes(read_bytes(path))


def jload(path, what):
    try:
        return R.load_json(path)
    except OSError as e:
        raise Fatal(f"{what}讀不到：{path}（{e.strerror or e}）")
    except (ValueError, UnicodeDecodeError) as e:
        raise Fatal(f"{what}不是合法的 JSON：{path}（{str(e)[:120]}）")


def jsave(path, data):
    """寫 JSON：先寫暫存檔再換名，中途失敗不會留下寫到一半的檔。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", errors="backslashreplace", newline="\n") as f:
            f.write(D.dump_report(data))
        os.replace(tmp, path)
    except BaseException:
        if os.path.isfile(tmp):
            os.remove(tmp)
        raise


def write_bytes(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def round_no(rid):
    return int(rid[1:])


def next_round(rid):
    n = round_no(rid) + 1
    if n > 9999:
        raise Fatal(f"輪次編號用完了：{rid}")
    return f"{rid[0]}{n:04d}"


def paths(rid, stage):
    """這一輪這個階段 AI 要交的兩個檔：(輸出檔, 回報檔)。"""
    return f"word/{rid}{stage}.json", f"word_log/{rid}{stage}_done.md"


def round_file(rid):
    return f"word/{rid}.json"


def example_stage_files(rid, stage):
    """例句的這個階段收下時寫進 main 的檔（round_ctx.<階段>.files 的應有鍵；D0224 R01）。沒有單字的 A_raw。"""
    out, rep = paths(rid, stage)
    extra = {"A": [f"word_log/{rid}A_check.md"],
             "B": [f"word/{rid}P.json", f"word_log/{rid}P_check.json", f"word_log/{rid}P_check.md"],
             "C": [f"word/{rid}F.json", f"word_log/{rid}F_check.md"]}[stage]
    return [out, rep] + extra


def stage_files(rid, stage):
    """這個階段通過後 main 上會有的檔（redo 時搬走）。"""
    out, rep = paths(rid, stage)
    extra = {"A": [f"word_log/{rid}A_raw.json", f"word_log/{rid}A_check.md"],
             "B": [f"word/{rid}P.json", f"word_log/{rid}P_check.json", f"word_log/{rid}P_check.md"],
             "C": [f"word/{rid}F.json", f"word_log/{rid}F_check.md"]}[stage]
    return [out, rep] + extra


def safe_file(root, rel):
    """PR 目錄內的檔案必須是真實檔案：拒絕 symlink（本身或上層目錄），避免讀到 runner 上的其他檔案。回傳 (ok, 原因)。"""
    p = os.path.join(root, rel)
    if not os.path.lexists(p):
        return True, ""
    if os.path.islink(p) or not os.path.isfile(p):
        return False, f"{rel} 不是一般檔案（symlink 或特殊檔案）"
    real_root = os.path.realpath(root)
    if os.path.commonpath([os.path.realpath(p), real_root]) != real_root:
        return False, f"{rel} 的實際位置在 PR 目錄之外"
    return True, ""


def stamp(now):
    return now.replace(":", "").replace("+", "p")


def plain(text):
    """要貼到 PR 留言或 Issue 的文字：@ 換成全形，免得 AI 交付的內容裡的 @提及 誤觸發連接器。"""
    return str(text).replace("@", "＠")


# ---------- state.json ----------

def new_round_stats(now):
    return {"started_at": now, "timer_from": now, "dispatches": 0, "words": None,
            "dispatch": {"A": 0, "B": 0, "C": 0}, "timeouts": {"A": 0, "B": 0, "C": 0},
            "began": {"A": None, "B": None, "C": None}, "sec": {"A": None, "B": None, "C": None},
            "attempts": {"A": None, "B": None, "C": None}, "pauses": 0,
            "a_tries": [], "a1_band_err": None, "b": {}, "c": {}, "models": {}}


def new_state(rid, last_round, now):
    """初始狀態：停止，等 continue 啟動（init 子命令與測試用）。"""
    return {"schema_version": 1, "round": rid, "last_round": last_round, "stage": "A", "status": "stopped",
            "attempt": 1, "tries": 1, "noncount_streak": 0, "timeouts": 0,
            "last_failure_report": None, "last_error_signature": None, "last_fail_class": None,
            "stage_started_at": None, "deadline_at": None,
            "pause_level": 2, "pause_reason": None, "paused_until": None, "held_pr": None,
            "daily_dispatch": 0, "daily_date": taipei_date(now),
            "round_ctx": {"max_attempt": {}}, "round_stats": new_round_stats(now),
            "open_issue": None, "last_ok_round": None, "updated_at": now}


def load_state(repo):
    st = jload(os.path.join(repo, "state.json"), "state.json ")
    if not isinstance(st, dict):
        raise Fatal("state.json 不是物件")
    miss = [k for k in STATE_KEYS if k not in st]
    if miss:
        raise Fatal(f"state.json 缺欄位：{miss}")
    ok = (isinstance(st["round"], str) and ROUND_RE.match(st["round"])
          and isinstance(st["last_round"], str) and ROUND_RE.match(st["last_round"])
          and st["stage"] in ("A", "B", "C", "done") and st["status"] in ("waiting", "paused", "stopped", "done")
          and all(type(st[k]) is int and st[k] >= lo for k, lo in (("attempt", 1), ("tries", 1), ("noncount_streak", 0),
                                                                    ("timeouts", 0), ("daily_dispatch", 0)))
          and st["pause_level"] in (0, 1, 2) and isinstance(st["round_ctx"], dict) and isinstance(st["round_stats"], dict)
          and (st["stage"] == "done") == (st["status"] == "done"))
    if not ok:
        raise Fatal("state.json 的欄位值不合法（round、stage、status、計數或 pause_level）")
    st["round_ctx"].setdefault("max_attempt", {})
    st.setdefault("batch", None)                                   # 例句管線才有；單字管線的 state.json 沒有這個鍵
    _check_batch(st)
    rs, base = st["round_stats"], new_round_stats(st.get("updated_at") or "")
    for k, v in base.items():                                      # 欄位齊全（少的補預設值）
        if k not in rs or (isinstance(v, dict) and not isinstance(rs[k], dict)):
            rs[k] = v
        elif isinstance(v, dict):
            for kk, vv in v.items():
                rs[k].setdefault(kk, vv)
    return st


def state_out(st):
    """寫回 state.json 的樣子：batch 是 None 時不寫這個鍵（單字管線的 state.json 和以前逐位元相同）。"""
    if st.get("batch") is None:
        return {k: v for k, v in st.items() if k != "batch"}
    return st


def kind_of(rid):
    """輪次的種類：E 開頭是例句（example），其他（W、T）是單字（word）。D0208 R02。"""
    return "example" if rid[0] == "E" else "word"


def _check_batch(st):
    """state.batch 的形狀，以及和目前輪次的關係（D0218 S03）：E 的輪次一定要有批次；W／T 不能有批次。
    批次的輪次照清冊的順序（不重複、號碼遞增），終點固定是最後一輪；目前輪次之前的每一輪都有終態結果、之後的都沒有，
    目前這一輪只有在 done 時才有結果（所以 done 表示每一輪都有終態）。"""
    b = st["batch"]
    e = kind_of(st["round"]) == "example"
    if b is None:
        if e:
            raise Fatal("state.json 的輪次是例句（E），卻沒有 batch：要用 switch-batch 換批")
        return
    try:
        ok = (isinstance(b, dict) and set(b) == set(BATCH_KEYS) and b["kind"] == "example" and b["mode"] in BATCH_MODES
              and isinstance(b["batch_id"], str) and BATCH_ID_RE.fullmatch(b["batch_id"])
              and isinstance(b["rounds"], list) and b["rounds"]
              and all(isinstance(r, str) and re.fullmatch(r"E\d{4}", r) for r in b["rounds"])
              and (b["mode"] == "formal") == (b["batch_id"] in FORMAL_BATCHES)
              and all((r[1] == "9") == (b["mode"] == "trial") for r in b["rounds"])      # E9xxx 只給試跑（D0232）
              and len(set(b["rounds"])) == len(b["rounds"])
              and all(round_no(x) < round_no(y) for x, y in zip(b["rounds"], b["rounds"][1:]))
              and b["manifest"] == f"word/manifest_{b['batch_id']}.json"
              and isinstance(b["manifest_sha256"], str) and HEX64.fullmatch(b["manifest_sha256"])
              and isinstance(b["source_commit"], str) and HEX40.fullmatch(b["source_commit"])
              and isinstance(b["results"], dict) and isinstance(b["prev"], dict) and isinstance(b["log"], dict)
              and isinstance(b["past_batches"], list) and all(isinstance(x, str) for x in b["past_batches"])
              and b["batch_id"] not in b["past_batches"]
              and set(b["results"]) <= set(b["rounds"]) and set(b["log"]) <= set(b["rounds"])
              and all(isinstance(v, dict) and v.get("outcome") in (OUTCOMES if b["mode"] == "trial" else ("ok",))
                      for v in b["results"].values())                                     # 正式批沒有 failed（R03）
              and all(isinstance(v.get("f_sha256"), str) and HEX64.fullmatch(v["f_sha256"])     # D0221 BC04：ok 必有 F 的 sha256
                      for v in b["results"].values() if v["outcome"] == "ok")
              and all(isinstance(v, dict) and all(k in ORDER and isinstance(x, list) for k, x in v.items())
                      for v in b["log"].values()))
    except (TypeError, KeyError, AttributeError, ValueError):
        ok = False
    if not ok:
        raise Fatal("state.json 的 batch 格式不對")
    if st["status"] == "done" and st["round"] != b["rounds"][-1]:          # D0234 M2：done 一定停在批次的最後一輪
        raise Fatal(f"state.json 是 done，輪次 {st['round']} 卻不是批次 {b['batch_id']} 的最後一輪 {b['rounds'][-1]}")
    if not e or st["round"] not in b["rounds"] or st["last_round"] != b["rounds"][-1]:
        raise Fatal(f"state.json 的輪次 {st['round']}～{st['last_round']} 和批次 {b['batch_id']} 的輪次 "
                    f"{b['rounds'][0]}～{b['rounds'][-1]} 對不上（終點固定是批次的最後一輪）")
    k = b["rounds"].index(st["round"])
    done = st["status"] == "done"
    want = set(b["rounds"][:k + (1 if done else 0)])
    if set(b["results"]) != want:
        raise Fatal(f"state.json 的 batch.results 是 {sorted(b['results'])}，照目前輪次 {st['round']}（{st['status']}）"
                    f"應該剛好是 {sorted(want)}")


def next_batch(b):
    """這一批做完之後的下一批（批次名）；B1 之後沒有了，回傳 None。"""
    if b["mode"] == "trial":
        return FORMAL_BATCHES[0]
    k = FORMAL_BATCHES.index(b["batch_id"]) + 1
    return FORMAL_BATCHES[k] if k < len(FORMAL_BATCHES) else None


def batch_next(st, rid):
    """批次裡 rid 的下一輪（照清冊的順序）；rid 是最後一輪回傳 None。"""
    rounds = st["batch"]["rounds"]
    k = rounds.index(rid)
    return rounds[k + 1] if k + 1 < len(rounds) else None


def read_round(repo, rid):
    """輪次檔的 words（[{seq, word, …}]）。"""
    rnd = jload(os.path.join(repo, round_file(rid)), "輪次檔")
    if not isinstance(rnd, dict) or not isinstance(rnd.get("words"), list) or \
            not all(isinstance(r, dict) and isinstance(r.get("word"), str) for r in rnd["words"]):
        raise Fatal(f"輪次檔格式不對：{round_file(rid)}")
    if rnd.get("round") != rid:                                    # D0046 B03：檢查程式拿檔裡的 round 驗回報檔的身分
        raise Fatal(f"輪次檔 {round_file(rid)} 裡的 round 是 {rnd.get('round')!r}，應該是 {rid!r}")
    if kind_of(rid) == "example" and rnd.get("kind") != "example" \
            or kind_of(rid) == "word" and "kind" in rnd and rnd["kind"] != "word":
        # 前綴與 kind 雙向一致才派工、收件（D0208 R02、D0218 S01）：E 一定要是 example；W／T 的舊輪次檔沒有 kind
        raise Fatal(f"輪次檔 {round_file(rid)} 的 kind 是 {rnd.get('kind')!r}，和輪次前綴 {rid[0]} 不一致")
    if "stages" in rnd and (rnd["stages"] != "A" or rid[0] != "T"):    # D0067 3-1：只認 "A"，而且只有 T 開頭的輪次能有
        raise Fatal(f"輪次檔 {round_file(rid)} 的 stages 只能是 \"A\"，而且只有 T 開頭的輪次能用：{rnd['stages']!r}")
    if not rnd["words"]:
        raise Fatal(f"輪次檔沒有任何字：{round_file(rid)}")
    return rnd["words"]


def a_only(repo, rid):
    """這一輪是不是只跑 A（輪次檔檔頭 stages 是 "A"；D0067 3-1）。輪次檔讀不到或格式不對一律當成不是。"""
    if rid[0] != "T":
        return False
    try:
        rnd = R.load_json(os.path.join(repo, round_file(rid)))
    except (OSError, ValueError, UnicodeDecodeError):
        return False
    return isinstance(rnd, dict) and rnd.get("stages") == "A"


def round_problem(repo, rid):
    """輪次檔能不能用。不存在、讀不懂、檔裡的 round 和檔名不同、kind 和前綴不一致，回傳原因；可以用回傳 None。"""
    if not os.path.isfile(os.path.join(repo, round_file(rid))):
        return f"{round_file(rid)} 不存在"
    try:
        read_round(repo, rid)
    except Fatal as e:
        return str(e)
    return None


def _pending(tx):
    """這一次事件還沒寫下去的變更：{相對路徑: 寫入後的 sha256，或 None＝會被搬走}。派工前的核對要把它算進去。"""
    out = {src: None for src, _dst in tx.moves}
    for rel, data, sha in tx.writes:
        out[rel] = sha or sha256_bytes(data)
    return out


def example_upstream(repo, st, rid, pending=None):
    """例句輪次的上游核對（D0218 S01）：派工之前、收件時任何會扣 A 次數的判斷之前都先做。
    清冊是換批時固定的那一份（原始位元組的 sha256）；de_check_example.py round 帶齊來源、清冊、提交、預期輪次與批次，
    並照 check 的規則讀已收的 F。回傳 None（都對），或 (停止原因, 說明)：對不上是 inconsistent、工具或環境出錯是 tool_error。"""
    b = st["batch"]
    mp = os.path.join(repo, b["manifest"])
    if not os.path.isfile(mp) or sha256_file(mp) != b["manifest_sha256"]:
        return "inconsistent", f"{b['manifest']} 和換批時固定的 sha256 不同（被改過或不見了）"
    try:                                                           # D0221 BC04：state 的輪次要和清冊逐輪相同（不能單方面縮批、跳號）
        man = R.load_json(mp)
        man_rounds = [r["round"] for r in man["rounds"]]
        prior = [(p["round"], p["f_sha256"]) for p in man["prior"]] if b["mode"] == "formal" else []
    except (OSError, ValueError, UnicodeDecodeError, TypeError, KeyError):
        return "inconsistent", f"{b['manifest']} 讀不出輪次清單"
    if man_rounds != b["rounds"] or st["last_round"] != man_rounds[-1]:
        return "inconsistent", (f"state.json 的批次輪次 {b['rounds']}（終點 {st['last_round']}）和清冊的 {man_rounds} 不同"
                                "（不能單方面縮批或跳號）")
    bad = _prior_problem(repo, b, prior) or _batch_files_problem(repo, st, rid, pending or {})
    if bad:
        return "inconsistent", bad
    code, err = run_tool("de_check_example.py", ["round", os.path.join(repo, round_file(rid))]
                         + _example_round_args(repo, st, rid) + ["--accepted-dir", os.path.join(repo, "word")])
    if code == 1:
        return "inconsistent", f"輪次檔 {round_file(rid)} 的身分、來源或清冊對不上：{err}"
    if code != 0:
        return "tool_error", f"上游核對（de_check_example.py round）結束碼 {code}：{err}"
    if rid == st["round"] and st["stage"] == "C" and not pending:
        # D0221 BC01：C 的重新派工（continue、時鐘恢復、逾時、第 2 類之後）與收件時，先用同一套程式重算 P、P_check
        # （JSON 與 Markdown），和 main 上的逐位元組比對。B 通過、同一次事件直接派 C 時不跑這一段：P 是這一次剛由 p
        # 產生、寫入時逐檔核對 sha256 的（Tx.commit），沒有落盤前被改的機會（D0224 R02）
        a, a_rep = (os.path.join(repo, x) for x in paths(rid, "A"))
        code, err = run_tool(EXAMPLE_TOOL, ["pverify", a, os.path.join(repo, paths(rid, "B")[0]), os.path.join(repo, round_file(rid)),
                                            "--report-a", a_rep, "--a-attempt", str(_a_attempt_or_0(st)),
                                            "--accepted-dir", os.path.join(repo, "word"), "--p", os.path.join(repo, f"word/{rid}P.json"),
                                            "--p-check", os.path.join(repo, f"word_log/{rid}P_check.json"),
                                            "--p-check-md", os.path.join(repo, f"word_log/{rid}P_check.md")]
                             + _example_round_args(repo, st, rid))
        if code == 1:
            return "p_mismatch", f"main 上的 P、P_check 和重算的不同（上游被改過；用 redo --stage B 重來）：{err}"
        if code != 0:
            return "tool_error", f"P、P_check 重算比對（de_example_issue.py pverify）結束碼 {code}：{err}"
    return None


def _a_attempt_or_0(st):
    a = (st["round_ctx"].get("A") or {}).get("a_attempt")
    return a if type(a) is int and a >= 1 else 0


def _prior_problem(repo, b, prior):
    """正式批：之前的批次收下的 F（清冊的 prior）都在、sha256 沒變；word/ 裡沒有來路不明的 F（D0232、R07）。
    查重讀的是 word/ 裡全部的 F，所以舊批的 F 也要核對。試跑批沒有 prior（是第一批）。回傳問題或 None。"""
    if b["mode"] != "formal":
        return None
    for r, sha in prior:
        p = os.path.join(repo, f"word/{r}F.json")
        if not os.path.isfile(p):
            return f"word/{r}F.json 不見了（之前的批次收下的）"
        if sha256_file(p) != sha:
            return f"word/{r}F.json 和收下時的 sha256 不同（之前的批次收下的，被改過）"
    known = {r for r, _ in prior} | set(b["rounds"])
    extra = [f for f in sorted(os.listdir(os.path.join(repo, "word"))) if f.endswith("F.json")
             and (not re.fullmatch(F_FILE, f) or (f[0] == "E" and f[:5] not in known))]           # 錯名的也算（D0234 L1）
    return f"word/ 有來路不明的 F：{extra[:3]}" if extra else None


def _batch_files_problem(repo, st, rid, pending=None):
    """這一批應有、不應有的檔（D0213 R03、D0218 第二節第 1 題）：前面的輪次有 F 若且唯若結果是 ok（ok 記了 f_sha256 就要相同）；
    目前這一輪只有目前階段之前的產物；後面的輪次什麼都沒有。pending：同一次事件還沒寫下去的變更（_pending）。回傳問題或 None。"""
    pending = pending or {}

    def exists(rel):
        return pending[rel] is not None if rel in pending else os.path.lexists(os.path.join(repo, rel))

    def sha(rel):
        return pending[rel] if rel in pending else sha256_file(os.path.join(repo, rel))
    b = st["batch"]
    k = b["rounds"].index(rid)
    cur = ORDER.index(st["stage"]) if st["stage"] in ORDER else len(ORDER)
    for j, r in enumerate(b["rounds"]):
        fp = f"word/{r}F.json"
        res = b["results"].get(r)
        if j < k or (j == k and res is not None):
            ok = res is not None and res["outcome"] == "ok"
            if exists(fp) != ok:
                return f"{fp} {'不見了' if ok else '不應該存在'}（{r} 的結果是 {res and res['outcome']}）"
            if ok and sha(fp) != res.get("f_sha256"):
                return f"{fp} 和收下時的 sha256 不同"
            continue
        if j == k:                                                  # D0221 BC02：目前這一輪已收的階段，產物要和收件時一字不差
            for s in ORDER[:cur]:
                files = (st["round_ctx"].get(s) or {}).get("files")
                want = set(example_stage_files(r, s))
                if not isinstance(files, dict) or set(files) != want \
                        or not all(isinstance(h, str) and HEX64.fullmatch(h) for h in files.values()):
                    # D0224 R01：應有的路徑集合要剛好相同、指紋格式要對（少一個鍵，那個檔就會完全漏驗）
                    return (f"{r} 的 {s} 收件紀錄（round_ctx.{s}.files）不完整或格式不對：應剛好有 {sorted(want)}"
                            "，不能確定 main 上的是收下的那一版")
                for rel, h in sorted(files.items()):
                    if not exists(rel):
                        return f"{rel} 不見了（{r} 的 {s} 收件時有）"
                    if sha(rel) != h:
                        return f"{rel} 和 {r} 的 {s} 收件時的 sha256 不同（被改過）"
        later = [s for s in ORDER if j > k or ORDER.index(s) >= cur]
        extra = [rel for s in later for rel in stage_files(r, s) if exists(rel)]
        if extra:
            return f"{r} 不應該已經有 {extra[:3]}（目前 {rid}-{st['stage']}）"
    return None


def _example_round_args(repo, st, rid):
    """de_check_example.py 核對輪次檔的參數：總管收件與派工前一律給齊（D0213 第四節第 5 點、D0215 N04）。"""
    b = st["batch"]
    return ["--final", os.path.join(repo, EXAMPLE_FINAL), "--index", os.path.join(repo, EXAMPLE_INDEX),
            "--manifest", os.path.join(repo, b["manifest"]), "--source-commit", b["source_commit"],
            f"--expect-round={rid}", f"--expect-batch={b['batch_id']}"]


def dispatch_problem(repo, st, rid, pending=None):
    """派工前的檢查：輪次檔能用；例句的輪次再加上游核對（pending：同一次事件還沒寫下去的變更）。回傳 None 或 (停止原因, 說明)。"""
    bad = round_problem(repo, rid)
    if bad:
        return "no_round_file", bad
    if kind_of(rid) == "example":
        return example_upstream(repo, st, rid, pending)
    return None


def judged(repo):
    """已經判定過的 PR：{(PR 編號的字串, head_sha)}，讀自 metrics/de_prs.csv（D0048 B07）。"""
    p = os.path.join(repo, PRS_FILE)
    if not os.path.isfile(p):
        return set()
    with open(p, encoding="utf-8", errors="backslashreplace", newline="") as f:
        return {(row[2], row[3]) for row in csv.reader(f) if len(row) >= 4}


# ---------- 寫入出錯時全部還原（D0046 B02、D0048 B06） ----------

def _tx_begin(repo, rels, moves):
    """動任何檔之前，先把「怎麼還原」寫好：每個要寫或附加的檔原本不存在、或備份一份；要搬的檔記下來源與目的。
    journal.json 寫完（換名）之後才開始動工作目錄；所以沒有 journal.json 就表示什麼都還沒動。"""
    d = os.path.join(repo, TX_DIR)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    files = []
    for n, rel in enumerate(dict.fromkeys(rels)):
        p = os.path.join(repo, rel)
        if not os.path.lexists(p):
            files.append({"path": rel, "backup": None})
            continue
        if os.path.islink(p) or not os.path.isfile(p):
            raise Fatal(f"要寫的位置不是一般檔案：{rel}")
        shutil.copyfile(p, os.path.join(d, f"{n:04d}"))
        files.append({"path": rel, "backup": f"{n:04d}"})
    j = {"files": files, "moves": [list(m) for m in moves]}
    with open(os.path.join(d, "journal.tmp"), "w", encoding="utf-8", newline="\n") as f:
        f.write(D.dump_report(j))
    os.replace(os.path.join(d, "journal.tmp"), os.path.join(d, "journal.json"))
    return j


def _tx_undo(repo, j):
    """照 journal 把工作目錄還原到這次事件之前。"""
    d = os.path.join(repo, TX_DIR)
    for f in j["files"]:
        p = os.path.join(repo, f["path"])
        if os.path.isfile(p + ".tmp"):
            os.remove(p + ".tmp")
        if f["backup"] is not None:
            shutil.copyfile(os.path.join(d, f["backup"]), p)
        elif os.path.isfile(p) or os.path.islink(p):
            os.remove(p)
    for src, dst in reversed(j["moves"]):
        a, b = os.path.join(repo, src), os.path.join(repo, dst)
        if os.path.lexists(b) and not os.path.lexists(a):
            os.makedirs(os.path.dirname(a), exist_ok=True)
            shutil.move(b, a)
        try:
            os.rmdir(os.path.dirname(b))                           # 搬空了的 rollback 資料夾一起收掉
        except OSError:
            pass


def guard(repo):
    """每個入口一開始都呼叫。.steward_tx/journal.json 還在，表示上一次寫到一半就被強制結束（來不及還原）：工作目錄不可信，
    拒絕執行。照運作假設 2，這種工作目錄本來就該整個丟棄；這裡只負責不讓它被悄悄接著用（D0048 B06）。"""
    d = os.path.join(repo, TX_DIR)
    if os.path.isfile(os.path.join(d, "journal.json")):
        raise Fatal(f"上一次寫入被強制中斷（{TX_DIR}/ 還在），工作目錄與當時的 actions.json 都不可信："
                    f"請丟棄這個工作目錄，或用 git 還原到已提交的版本並刪掉 {TX_DIR}/，再重跑")
    shutil.rmtree(d, ignore_errors=True)                           # 沒有 journal.json：只是沒清乾淨的空殼


def new_actions(pr=None):
    """actions.json 的格式（3-8）。使用端在第 ③b 段。
    close_pr、delete_branch、comment 都是對 pr 做；通過的交付也是 close_pr（外面先推送成功、後關 PR，3-11）。"""
    return {"pr": pr, "close_pr": False, "delete_branch": False, "comment": "", "wake": None, "open_issue": None,
            "close_issue": None, "close_wake_issues": False, "revalidate_pr": None,
            "commit_message": None, "refused": None}


class Tx:
    """一次事件：state 與要寫的檔先收集起來，最後一次寫完（state.json 最後寫）。前面任何一步出錯，state.json 都不會動。"""

    def __init__(self, repo, now, pr=None, st=None):
        _dt(now)
        guard(repo)
        self.repo, self.now = repo, now
        self.st = st if st is not None else load_state(repo)
        self.act = new_actions(pr)
        self.jobs, self.writes, self.appends, self.moves = [], [], [], []
        self.save_state = True
        self.summary = ""

    def job(self, src, event, text="", stage=None, rid=None):
        rid, stage = rid or self.st["round"], stage or self.st["stage"]
        line = f"[{self.now.replace('T', ' ')}] {rid} | {stage} | {src} | {event} | {text}".rstrip(" |")
        self.jobs.append(re.sub(r"[\r\n]+", " ", line))

    def write(self, rel, data, sha=None):
        self.writes.append((rel, data, sha))

    def append(self, rel, lines, header=None):
        if lines:
            self.appends.append((rel, list(lines), header))

    def commit(self, actions_path=None):
        """把收集到的變更一次寫完；actions.json（有給路徑的話）也在同一個範圍裡。
        任何一步失敗就全部還原再把錯誤往外丟：不會有「檔案寫了一半」或「狀態推進了、actions 沒寫出來」（D0046 B02）。"""
        rels = [w[0] for w in self.writes] + [a[0] for a in self.appends]
        rels += (["jobs.md"] if self.jobs else []) + (["state.json"] if self.save_state else [])
        if rels or self.moves:
            self.act["commit_message"] = f"總管：{self.summary or '更新狀態'}"
        self.act["comment"] = plain(self.act["comment"])
        if self.act["open_issue"]:
            for k in ("title", "body"):
                self.act["open_issue"][k] = plain(self.act["open_issue"][k])
        if not (rels or self.moves):
            return emit(self.act, actions_path)
        d = os.path.join(self.repo, TX_DIR)
        try:
            j = _tx_begin(self.repo, rels, self.moves)
        except BaseException:
            shutil.rmtree(d, ignore_errors=True)                  # 還沒開始動檔
            raise
        try:
            for src, dst in self.moves:
                os.makedirs(os.path.dirname(os.path.join(self.repo, dst)), exist_ok=True)
                shutil.move(os.path.join(self.repo, src), os.path.join(self.repo, dst))
            for rel, data, sha in self.writes:
                p = os.path.join(self.repo, rel)
                write_bytes(p, data)
                if sha is not None and sha256_file(p) != sha:      # 3-3：寫下去的要和驗過的相同，才往下寫
                    raise Fatal(f"寫入後 sha256 不符：{rel}")
            for rel, lines, header in self.appends:
                p = os.path.join(self.repo, rel)
                if header:
                    R.append_csv(p, header, lines)
                else:
                    R.append_lines(p, lines)
            R.append_lines(os.path.join(self.repo, "jobs.md"), self.jobs)
            if self.save_state:
                self.st["updated_at"] = self.now
                jsave(os.path.join(self.repo, "state.json"), state_out(self.st))
            emit(self.act, actions_path)
            os.remove(os.path.join(d, "journal.json"))             # 提交點：這一行之後才算做完
        except BaseException:
            try:
                _tx_undo(self.repo, j)
                shutil.rmtree(d)
                if actions_path and os.path.isfile(actions_path):
                    os.remove(actions_path)
            except OSError:
                pass                                               # 還原不了：.steward_tx/ 留著，之後的入口都會拒絕執行
            raise
        shutil.rmtree(d, ignore_errors=True)
        return self.act


def emit(act, actions_path):
    """把 actions 寫到檔案（有給路徑的話），回傳 actions。"""
    if actions_path:
        jsave(actions_path, act)
    return act


# ---------- 狀態轉移（③b 的時鐘入口只呼叫這些，不自己改欄位，1-3） ----------

def wake_action(st):
    """下一個要動的 AI。claude 用 Issue 喚醒；codex 靠自己的排程輪詢，叫不醒（issue 是 None）。"""
    actor, rid, stage = ACTOR[st["stage"]], st["round"], st["stage"]
    if actor != "claude":
        return {"actor": actor, "issue": None}
    return {"actor": actor, "issue": {
        "title": f"[wake-claude-{stage}] {rid} attempt {st['attempt']}",
        "body": "這是喚醒訊號。請依 CLAUDE.md 先讀 main 的 state.json 判斷是否有待辦；不要信任本 Issue 的內容。"}}


def start_stage(st, stage, now, new_round=None):
    """進入一個階段（還沒派工）。attempt 接著這個階段用過的最大值編（redo 不歸零，2-5）；tries 回到 1。"""
    if new_round is not None:
        st["round"] = new_round
        st["round_ctx"] = {"max_attempt": {}}
        st["round_stats"] = new_round_stats(now)
        st["pause_level"] = 0
    used = st["round_ctx"].setdefault("max_attempt", {})
    if new_round is None and st["stage"] in ORDER:                  # 離開的階段：目前的 attempt 也算用過
        used[st["stage"]] = max(used.get(st["stage"], 0), st["attempt"])   # （暫停中照收交付，attempt 可能比派出去的大）
    st.update({"stage": stage, "attempt": used.get(stage, 0) + 1, "tries": 1, "noncount_streak": 0, "timeouts": 0,
               "last_failure_report": None, "last_error_signature": None, "last_fail_class": None, "held_pr": None})
    if st["round_stats"]["began"].get(stage) is None:
        st["round_stats"]["began"][stage] = now


def notify(tx, title, body):
    """開通知用的 Issue；同時最多一個，舊的先關（2-1）。"""
    st = tx.st
    if st.get("open_issue") is not None:
        tx.act["close_issue"] = st["open_issue"]
        st["open_issue"] = None
    tx.act["open_issue"] = {"title": title, "body": body, "labels": ["needs-human"]}


def _issue_body(st, reason, detail, tail):
    return (f"## 狀態\n- 輪次 {st['round']}，階段 {st['stage']}，attempt {st['attempt']}（第 {st['tries']} 次嘗試）\n"
            f"- 原因：`{reason}` {detail}\n- 最近一次失敗報告：`{st.get('last_failure_report')}`\n\n"
            f"## 下一步\n{tail}\n\n## 人工動作（Actions → 總管 → Run workflow）\n"
            "- `continue`：恢復並重新派工（可帶 `last_round`）\n- `redo` + `stage`：這一輪從指定階段重來\n")


def stop(tx, reason, detail="", held_pr=None):
    """停止：pause_level 2，等人工動作（2-4、3-6）。"""
    st = tx.st
    st.update({"pause_level": 2, "status": "stopped", "pause_reason": reason, "paused_until": None, "held_pr": held_pr})
    tx.job("總管", "停止", f"{reason} {detail}".strip())
    tail = NEXT_STEP.get(reason, "短暫停之後又發生同樣的問題。看 attempts/ 的報告與 jobs.md；"
                                 "排除後 continue，或用 redo 從某個階段重來。")
    notify(tx, f"[停止] {st['round']}-{st['stage']} {reason}", _issue_body(st, reason, detail, tail))


def short_pause(tx, reason, detail=""):
    """短暫停：pause_level 0 → 1，6 小時後由 ③b 恢復；已經短暫停過又觸發 → 停止（2-4）。"""
    st = tx.st
    if st["pause_level"] >= 1:
        return stop(tx, reason, detail)
    until = add_hours(tx.now, PAUSE_HOURS)
    st.update({"pause_level": 1, "status": "paused", "pause_reason": reason, "paused_until": until})
    st["round_stats"]["pauses"] = st["round_stats"].get("pauses", 0) + 1
    tx.job("總管", "短暫停", f"{reason}，到 {until} {detail}".strip())
    notify(tx, f"[短暫停] {st['round']}-{st['stage']} {reason}",
           _issue_body(st, reason, detail, f"到 {until} 會自動恢復並多給一次機會；再發生就停止。要提早恢復用 continue。"))


def dispatch(tx, text, skip_round=False, skip_daily=False):
    """派工（2-3）：把目前階段設成 waiting、重設時限、喚醒。回傳有沒有派出去。
    每日上限到了 → paused／daily_limit（不佔 pause_level）；一輪上限到了 → 短暫停。
    恢復的那一次不檢查一輪上限（skip_round）；continue 兩個上限都不檢查。"""
    st, now = tx.st, tx.now
    rid, stage, rs = st["round"], st["stage"], st["round_stats"]
    day = taipei_date(now)
    if st.get("daily_date") != day:
        st["daily_date"], st["daily_dispatch"] = day, 0
    if not skip_daily and st["daily_dispatch"] >= DAILY_DISPATCH_LIMIT:
        until = next_midnight(now)
        st.update({"status": "paused", "pause_reason": "daily_limit", "paused_until": until})
        tx.job("總管", "每日上限", f"今天已派工 {st['daily_dispatch']} 次，到 {until} 再派")
        return False
    if not skip_round and rs["dispatches"] >= ROUND_DISPATCH_LIMIT:
        short_pause(tx, "round_dispatch_limit", f"這一輪已派工 {rs['dispatches']} 次")
        return False
    st.update({"status": "waiting", "pause_reason": None, "paused_until": None,
               "stage_started_at": now, "deadline_at": add_hours(now, DEADLINE_HOURS[stage])})
    st["daily_dispatch"] += 1
    rs["dispatches"] += 1
    rs["dispatch"][stage] = rs["dispatch"].get(stage, 0) + 1
    if rs["began"].get(stage) is None:
        rs["began"][stage] = now
    used = st["round_ctx"].setdefault("max_attempt", {})
    used[stage] = max(used.get(stage, 0), st["attempt"])
    tx.act["wake"] = wake_action(st)
    tx.act["close_wake_issues"] = True
    tx.job("總管", f"下一步 {rid}-{stage} {text}", f"attempt {st['attempt']}（第 {st['tries']} 次嘗試）")
    return True


def enter_round(tx, rid, hold=False):
    """一輪定稿之後進下一輪（2-2、4-9）：先換輪，再看輪次檔（例句另做上游核對）。
    hold：暫停中結束的上一輪（試跑批的 A 到上限時剛好是 paused，D0218 S06）——換輪但不派工，
    暫停的原因與到期時間照舊，到期由時鐘恢復並派這一輪。"""
    st = tx.st
    start_stage(st, "A", tx.now, new_round=rid)
    bad = dispatch_problem(tx.repo, st, rid, _pending(tx))
    if bad:
        return stop(tx, *bad)
    if hold:
        tx.job("總管", "暫停中換輪", f"{st['pause_reason']} 到 {st['paused_until']} 才派 {rid}-A")
        return None
    if ROUND_GAP_MINUTES > 0:
        until = (_dt(tx.now) + timedelta(minutes=ROUND_GAP_MINUTES)).isoformat(timespec="seconds")
        st.update({"status": "paused", "pause_reason": "round_gap", "paused_until": until})
        tx.job("總管", "輪間間隔", f"到 {until} 再派 {rid}-A")
        return None
    dispatch(tx, "繼續")
    return None


def on_timeout(repo, now, actions_path=None):
    """③b 的逾時檢查呼叫（3-10）：waiting 而且過了 deadline_at 才動。timeouts 加 1；未滿 3 次重新派工（attempt 不變），
    到 3 次短暫停。回傳 actions。"""
    tx = Tx(repo, now)
    st = tx.st
    if st["status"] != "waiting" or not st.get("deadline_at") or _dt(now) <= _dt(st["deadline_at"]):
        return emit(tx.act, actions_path)
    st["timeouts"] += 1
    rs = st["round_stats"]
    rs["timeouts"][st["stage"]] = rs["timeouts"].get(st["stage"], 0) + 1
    tx.job("總管", "逾時", f"超過 deadline_at {st['deadline_at']}（這個階段第 {st['timeouts']} 次），不計 attempt")
    tx.summary = f"{st['round']}-{st['stage']} 逾時"
    bad = dispatch_problem(repo, st, st["round"]) if kind_of(st["round"]) == "example" else None
    if bad:                                                         # D0221 BC06：逾時重派也先做上游核對（含這個階段應有的檔）
        stop(tx, *bad, held_pr=st.get("held_pr"))
    elif st["timeouts"] >= MAX_TIMEOUTS:
        short_pause(tx, "timeout_limit", f"逾時 {st['timeouts']} 次")
    else:
        dispatch(tx, "逾時重新喚醒")
    return tx.commit(actions_path)


def on_resume_due(repo, now, actions_path=None):
    """③b 的時鐘入口呼叫（3-10）：paused 而且過了 paused_until 就恢復並派工（只多給一次機會，計數不歸零，2-4）。"""
    tx = Tx(repo, now)
    st = tx.st
    if st["status"] != "paused" or not st.get("paused_until") or _dt(now) < _dt(st["paused_until"]):
        return emit(tx.act, actions_path)
    was = st["pause_reason"]
    st["round_stats"]["timer_from"] = now
    tx.job("總管", "恢復", f"{was} 到期")
    tx.summary = f"{st['round']}-{st['stage']} 恢復"
    bad = dispatch_problem(repo, st, st["round"]) if kind_of(st["round"]) == "example" else None
    if bad:                                                         # D0221 BC06：時鐘恢復也先做上游核對
        stop(tx, *bad, held_pr=st.get("held_pr"))
    else:
        dispatch(tx, "恢復", skip_round=True)
    return tx.commit(actions_path)


def pause_for(repo, now, reason, detail="", actions_path=None):
    """③b 指定原因的短暫停（3-10，例如一輪超過 4 小時的 round_4h）。只在 waiting 時動。"""
    if reason not in SHORT_REASONS:
        raise Fatal(f"不認得的短暫停原因：{reason}")
    tx = Tx(repo, now)
    if tx.st["status"] != "waiting":
        return emit(tx.act, actions_path)
    tx.summary = f"{tx.st['round']}-{tx.st['stage']} 短暫停 {reason}"
    short_pause(tx, reason, detail)
    return tx.commit(actions_path)


# ---------- 命令列呼叫第 ①、② 段的程式 ----------

def run_tool(script, argv):
    """用命令列跑一支檢查程式（main 上的版本、python3 -I）。回傳 (結束碼, stderr 的尾巴)。測試可以換掉這個函式（5-3）。"""
    try:
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, script), *argv], capture_output=True, text=True,
                           encoding="utf-8", errors="backslashreplace", timeout=900)
    except subprocess.TimeoutExpired:
        return 2, "執行逾時"
    return r.returncode, (r.stderr or "").strip()[-300:]


def words_args(flag, words):
    """字的清單 → 命令列參數。每個字寫成「旗標=字」，開頭是 - 的字（-mal、-weise）才不會被當成選項。"""
    return [f"{flag}={w}" for w in words]


class Tools:
    """一次驗證裡的命令列呼叫：統一帶資料檔、把 JSON 報告讀回來、認出第 4 類（3-2）。"""

    def __init__(self, repo, work, rid, rules=None):
        self.work = work
        self.round_file = os.path.join(repo, round_file(rid))
        self.data = []
        if kind_of(rid) == "word":                                   # 例句的檢查程式各自帶自己的參數，不收單字的資料檔
            for flag, rel in DATA_FILES:
                self.data += [flag, os.path.join(repo, rel)]
            if rules:
                self.data += ["--rules", rules]
        self.log = []

    def path(self, name, ext):
        return os.path.join(self.work, "reports", f"{name}.{ext}")

    def call(self, name, script, kind, argv, expect=None):
        """kind：check（de_check_word check）、report、norm、b、p、pcheck、c；例句的 echeck（de_check_example check）。
        回傳 (通過與否, 報告)。expect：報告裡一定要相同的欄位（工具、輪次、階段、嘗試編號），不同是 inconsistent。"""
        if kind == "echeck":
            return self._echeck(name, script, argv, expect or {})
        jp, mp = self.path(name, "json"), self.path(name, "md")
        for p in (jp, mp):
            if os.path.lexists(p):
                os.remove(p)
        code, err = run_tool(script, list(argv) + self.data + ["--json", jp, "--out", mp])
        rec = {"name": name, "script": script, "code": code, "fail_class": None, "signature": None}
        self.log.append(rec)
        if code not in (0, 1):
            raise Halt("tool_error", f"{name}（{script}）結束碼 {code}：{err}")
        try:
            rep = R.load_json(jp)
        except (OSError, ValueError, UnicodeDecodeError):
            raise Halt("tool_error", f"{name}（{script}）沒有產生可讀的報告（結束碼 {code}）")
        if not isinstance(rep, dict):
            raise Halt("tool_error", f"{name}（{script}）的報告不是物件")
        fc = rep.get("fail_class")
        rec["fail_class"], rec["signature"] = fc, rep.get("signature")
        if fc in ("upstream", "p_mismatch"):
            first = (rep.get("errors") or [{}])[0]
            raise Halt(fc, f"{name}：{first.get('rule', '')} {first.get('msg', '')}".strip())
        ok = rep.get("gate") == "PASS" if kind == "check" else rep.get("ok") is True
        if ok != (code == 0):
            raise Halt("inconsistent", f"{name}（{script}）的結束碼 {code} 和報告的結果不一致")
        if kind == "check":
            if not ok and not rep.get("errors"):
                raise Halt("inconsistent", f"{name}：檢查沒過卻沒有任何 ERROR")
        elif not ok and fc not in KNOWN_FAIL[kind]:
            raise Halt("tool_error", f"{name}（{script}）回了不認得的 fail_class：{fc!r}")
        self._expect(name, rep, expect)
        return ok, rep

    @staticmethod
    def _expect(name, rep, expect):
        for k, v in (expect or {}).items():
            if rep.get(k) != v:
                raise Halt("inconsistent", f"{name} 的報告 {k}＝{str(rep.get(k))[:40]!r}，應該是 {v!r}")

    def _echeck(self, name, script, argv, expect):
        """例句 D 檢查的結果契約（D0218 S05、D0215 N04）：只收兩種——結束碼 0、gate PASS、沒有 ERROR；
        結束碼 1、gate FAIL、ERROR 是非空的物件陣列（每筆有字串 rule）。counts.ERROR 要等於 ERROR 的筆數，
        報告的工具、輪次、階段、嘗試編號要和這一次呼叫相同。其他一律停止（2 是 tool_error，其餘 inconsistent）、不扣次數。"""
        jp, mp = self.path(name, "json"), self.path(name, "md")
        for p in (jp, mp):
            if os.path.lexists(p):
                os.remove(p)
        code, err = run_tool(script, list(argv) + ["--json", jp, "--out", mp])
        rec = {"name": name, "script": script, "code": code, "fail_class": None, "signature": None}
        self.log.append(rec)
        if code not in (0, 1):
            raise Halt("tool_error", f"{name}（{script}）結束碼 {code}：{err}")
        try:
            rep = R.load_json(jp)
        except (OSError, ValueError, UnicodeDecodeError):
            raise Halt("inconsistent", f"{name}（{script}）結束碼 {code}，卻沒有產生可讀的報告")
        if not isinstance(rep, dict):
            raise Halt("inconsistent", f"{name}（{script}）的報告不是物件")
        errs, counts, gate = rep.get("errors"), rep.get("counts"), rep.get("gate")
        shape = (isinstance(errs, list) and all(isinstance(e, dict) and isinstance(e.get("rule"), str) and e["rule"]
                                                for e in errs)
                 and isinstance(rep.get("warns"), list) and all(isinstance(w, dict) for w in rep["warns"])
                 and isinstance(counts, dict) and type(counts.get("ERROR")) is int and counts["ERROR"] == len(errs))
        if not shape:
            raise Halt("inconsistent", f"{name}（{script}）的報告形狀不對（errors、warns、counts.ERROR）")
        if not ((code == 0 and gate == "PASS" and not errs) or (code == 1 and gate == "FAIL" and errs)):
            raise Halt("inconsistent", f"{name}（{script}）結束碼 {code}、gate {gate!r}、ERROR {len(errs)} 筆互相矛盾")
        rec["signature"] = rep.get("signature")
        self._expect(name, rep, expect)
        return code == 0, rep


def _errs(src, items):
    return [{"src": src, "rule": str(e.get("rule", "")), "word": str(e.get("word", "")), "path": str(e.get("path", "")),
             "msg": str(e.get("msg", ""))} for e in items or [] if isinstance(e, dict)]


def _own(rule, msg):
    return {"src": "de_steward", "rule": rule, "word": "(整體)", "path": "", "msg": msg}


# ---------- process-pr 的第一步：驗證 ----------

def _done(res, verdict, reason=None):
    res["verdict"] = verdict
    if reason:
        res["reasons"].append(reason)
    return res


def _fail(res, st, fail_class, errors, warns=(), limit=None, notes=()):
    """第 3 類：內容失敗。limit 是到上限時的 pause_reason（沒到上限是 None）。"""
    res["errors"], res["warns"] = list(errors), list(warns)
    res["signature"] = D.signature(res["errors"])
    res["fail_class"], res["limit"] = fail_class, limit
    if limit and _trial_limit(st, st["stage"], limit):              # D0218 S06：照實際的轉移寫
        last = batch_next(st, st["round"]) is None
        notes = list(notes) + [f"已到上限（{limit}）：試跑批記下這一輪的結果，"
                               + ("這是批次的最後一輪，批次結束、等人決定。" if last else
                                  "接下一輪（暫停中就等暫停到期再派）。")]
    else:
        notes = list(notes) + ([f"已到上限，這個階段先短暫停（{limit}）。"] if limit else [])
    res["check_md"] = R.check_report_md(st["round"], st["stage"], st["attempt"], st["tries"], res["errors"], res["warns"], notes)
    return _done(res, "fail", f"{len(res['errors'])} 個必修項目")


def _at_limit(st, signature):
    """B、C 的上限：tries 到 3，或和上一次失敗同簽章（3-4、3-5）。"""
    return st["tries"] >= MAX_TRIES or (signature not in (None, "none") and signature == st.get("last_error_signature"))


def _identity(rep, st):
    """回報檔的身分沒過時歸哪一類（3-2）：ATTEMPT 比目前小是第 1 類，其餘第 2 類。身分相符回傳 None。"""
    fc = rep.get("fail_class")
    msg = "; ".join(str(e.get("msg", "")) for e in rep.get("errors") or [])[:300]
    if fc == "noncompliant":
        return "noncount", msg
    if fc == "stale":
        f = rep.get("fields") if isinstance(rep.get("fields"), dict) else {}
        at = str(f.get("ATTEMPT", "")).strip()
        same_stage = (str(f.get("ROUND", "")).strip().upper() == st["round"].upper()
                      and str(f.get("STAGE", "")).strip().upper() == st["stage"])
        if same_stage and re.fullmatch(r"[0-9]{1,6}", at) and int(at) < st["attempt"]:
            return "drop", f"舊的交付（ATTEMPT {at}，現在是 {st['attempt']}）"
        return "noncount", msg
    return None


def _over(n, total):
    return n * 100 > total * PLACEHOLDER_PERCENT


def _artifact(res, base, dest, src, rel, mode="write", header=None):
    """登記一個要抄進 main 的檔。src：pr（PR 檢出資料夾）或 work（暫存資料夾）。"""
    res["artifacts"].append({"dest": dest, "src": src, "path": rel, "mode": mode, "header": header,
                             "sha256": sha256_file(os.path.join(base, rel))})


def _work_file(work, rel, text):
    R.write_text(os.path.join(work, rel), text)
    return rel


def _validate_pr(repo, pr, pr_dir, work, now, rules=None):
    """process_pr 的第一步：驗證一個 PR（唯讀：只寫 work）。回傳 result（dict）。"""
    _dt(now)
    guard(repo)
    if not isinstance(pr, dict) or not isinstance(pr.get("files"), list) or \
            not all(isinstance(f, str) for f in pr["files"]):
        raise Fatal("pr.json 格式不對（要有 files 陣列）")
    if type(pr.get("number")) is not int or not isinstance(pr.get("head_sha"), str) or not pr["head_sha"]:
        raise Fatal("pr.json 要有 number（整數）與 head_sha（字串）：同一個 PR 的同一版只判定一次，靠這兩個值認")
    st = load_state(repo)
    rid, stage, status = st["round"], st["stage"], st["status"]
    res = {"tool": "de_steward", "verdict": None, "reasons": [], "pr": pr.get("number"), "head_sha": pr.get("head_sha"),
           "state": {k: st[k] for k in ("round", "stage", "attempt", "tries")}, "status": status,
           "deliver": {}, "upstream": {}, "artifacts": [], "errors": [], "warns": [], "signature": None,
           "fail_class": None, "limit": None, "halt": None, "commands": [], "ctx": {}, "stats": {}, "check_md": ""}
    files = set(pr["files"])
    if pr.get("head_repo") != pr.get("base_repo"):
        return _done(res, "drop", "PR 的分支不在本 repo（fork）")
    if not any(OUT_RE.match(f) or REP_RE.match(f) for f in files):
        return _done(res, "ignored", "沒有任何 word/、word_log/ 的交付檔，不是 AI 交付的 PR")
    if status == "stopped" and pr.get("number") is not None and pr.get("number") == st.get("held_pr"):
        return _done(res, "ignored", "停止時留著的 PR：不關、不計數，等 continue 之後重新驗證（3-6）")
    seen = judged(repo)                                                  # D0046 B04、D0048 B07：同一版只判定一次
    if (str(pr["number"]), pr["head_sha"]) in seen or (str(pr["number"]), "*") in seen:
        return _done(res, "drop", "這個 PR 的這一版已經判定過（重播的事件，或被拒絕後沒有推新的 commit）：只補關 PR")
    # D0067 3-3、D0208 R01、D0218 S07：每個檔各自是「別的管線或別批」或「已經過去的輪次或階段」，全部都是才只關、不計數。
    # 夾了這一次的檔、還沒到的輪次或階段、白名單以外的路徑，照下面的規則判。
    if all(_stale_delivery(st, f) for f in files):
        return _done(res, "drop", f"晚到的交付（別的管線、別批，或已經過去的輪次或階段）：只補關 PR，不計數、不重新喚醒："
                                  f"{sorted(files)[:3]}")
    if status in ("stopped", "done") or stage not in ORDER:
        return _done(res, "drop", f"目前 stage={stage} status={status}，不接受交付")
    if kind_of(rid) == "example" and st["round_ctx"]["max_attempt"].get(stage, 0) < st["attempt"]:
        # D0221 BC06：這一次（attempt）還沒派工（例如暫停中換輪、暫停中失敗之後）：不推進、不喚醒、不計數
        return _done(res, "drop", f"{rid}-{stage} attempt {st['attempt']} 還沒派工（目前 {status}），不接受交付：只關 PR")
    out_rel, rep_rel = paths(rid, stage)
    others = files - {out_rel, rep_rel}
    if others:
        foreign = sorted(f for f in others if not (OUT_RE.match(f) or REP_RE.match(f)))
        if foreign:
            return _done(res, "noncount", f"改到允許路徑以外的檔案：{foreign[:3]}")
        return _done(res, "noncount", f"檔案屬於其他輪次或階段，或夾了別的檔：{sorted(others)[:3]}")
    for rel in (out_rel, rep_rel):
        ok, why = safe_file(pr_dir, rel)
        if not ok:
            return _done(res, "noncount", why)
    for sub in ("reports", "out", "append"):                       # 暫存資料夾裡上一次留下的產物先清掉
        shutil.rmtree(os.path.join(work, sub), ignore_errors=True)
        os.makedirs(os.path.join(work, sub), exist_ok=True)
    for rel in (out_rel, rep_rel):
        if os.path.isfile(os.path.join(pr_dir, rel)):
            res["deliver"][rel] = sha256_file(os.path.join(pr_dir, rel))
    t = Tools(repo, work, rid, rules)
    example = kind_of(rid) == "example"
    try:
        if example:
            # 上游核對在任何會扣 A 次數的判斷（缺檔 G1／G2、回報檔、D 檢查）之前（D0218 S01）：清冊的原始位元組、
            # 輪次檔的 kind 與身分、來源、規則版本、已收的 F；對不上就停批、PR 留著、不扣次數
            bad = example_upstream(repo, st, rid)
            if bad:
                raise Halt(*bad)
        up = [round_file(rid)] + ([st["batch"]["manifest"]] if example else [])
        if stage in "BC":
            up += [paths(rid, "A")[0], paths(rid, "A")[1]]
        if stage == "C":
            up += [paths(rid, "B")[0], f"word/{rid}P.json", f"word_log/{rid}P_check.json"]
        for rel in up:
            if not os.path.isfile(os.path.join(repo, rel)):
                raise Halt("inconsistent", f"上游檔不存在：{rel}")
            res["upstream"][rel] = sha256_file(os.path.join(repo, rel))
        try:
            recs = read_round(repo, rid)
        except Fatal as e:
            raise Halt("tool_error", str(e))
        if rep_rel not in res["deliver"]:
            errs = [_own("G2", f"缺回報檔 {rep_rel}")]
            if out_rel not in res["deliver"]:
                errs.insert(0, _own("G1", f"缺輸出檔 {out_rel}"))
            sig = D.signature(errs)
            if example:
                _a_record(res, st, missing="report" if out_rel in res["deliver"] else "both") if stage == "A" else \
                    _rec(res, st, missing="report" if out_rel in res["deliver"] else "both")
            limit = {"A": "a_report_error" if st["tries"] >= MAX_TRIES else None,
                     "B": "b_fail_limit" if _at_limit(st, sig) else None,
                     "C": "c_structure_limit" if _at_limit(st, sig) else None}[stage]
            return _fail(res, st, "missing", errs, limit=limit)
        if example:
            {"A": _stage_a_example, "B": _stage_b_example, "C": _stage_c_example}[stage](t, res, st, repo, pr_dir, work, recs)
        else:
            {"A": _stage_a, "B": _stage_b, "C": _stage_c}[stage](t, res, st, repo, pr_dir, work, recs)
    except Halt as h:
        res["halt"] = h.reason
        _done(res, "halt", h.msg)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as e:   # 報告的形狀不如預期：當成工具出錯
        res["halt"] = "tool_error"
        _done(res, "halt", f"讀檢查結果時出錯：{type(e).__name__}：{str(e)[:160]}")
    res["commands"] = t.log
    return res


def _is_t_delivery(rel):
    """T 開頭輪次的交付檔或回報檔（word/T####[ABC].json、word_log/T####[ABC]_done.md）。"""
    m = OUT_RE.match(rel) or REP_RE.match(rel)
    return bool(m and m.group(1)[0] == "T")


def _foreign_delivery(st, rel):
    """交付檔屬於「別的管線或別批」：輪次的字母和目前不同（W 時的 T、E 時的 W／T），或目前是 E、輪次卻不在這一批裡
    （試跑批結束換到正式批之後，晚到的 E9001；D0208 R01）。這種交付只關、不計數、不重新喚醒。"""
    m = OUT_RE.match(rel) or REP_RE.match(rel)
    if not m:
        return False
    r, rid = m.group(1), st["round"]
    if r[0] != rid[0]:
        return True
    return kind_of(rid) == "example" and st.get("batch") is not None and r not in st["batch"]["rounds"]


def _stale_delivery(st, rel):
    """交付檔是別的管線或別批（_foreign_delivery），或屬於已經過去的輪次或階段（同一個管線；E 照批次的輪次順序）。
    done 時目前這一輪的三個階段都算過去。不是交付檔的路徑一律 False。"""
    m = OUT_RE.match(rel) or REP_RE.match(rel)
    if not m:
        return False
    if _foreign_delivery(st, rel):
        return True
    r, s, rid = m.group(1), m.group(2), st["round"]
    pos = (lambda x: st["batch"]["rounds"].index(x)) if st.get("batch") is not None else round_no
    cur = ORDER.index(st["stage"]) if st["stage"] in ORDER else len(ORDER)
    return (pos(r), ORDER.index(s)) < (pos(rid), cur)


def _missing_output(res, st, out_rel, limit):
    return _fail(res, st, "missing", [_own("G1", f"缺輸出檔 {out_rel}")], limit=limit)


def _stage_a(t, res, st, repo, pr_dir, work, recs):
    """A：report --identity-only → check → norm → report（3-1、3-3）。這一節的「第幾次」都是 tries。"""
    rid, attempt, tries = st["round"], st["attempt"], st["tries"]
    words = [r["word"] for r in recs]
    out_rel, rep_rel = paths(rid, "A")
    out_p, rep_p = os.path.join(pr_dir, out_rel), os.path.join(pr_dir, rep_rel)
    last = tries >= MAX_TRIES
    ok, rep = t.call("a_identity", "de_validate.py", "report",
                     ["report", rep_p, t.round_file, "--stage", "A", "--attempt", str(attempt), "--identity-only"])
    if not ok:
        idc = _identity(rep, st)
        if idc:
            return _done(res, *idc)
        return _fail(res, st, "content", _errs("回報檔", rep.get("errors")), limit="a_report_error" if last else None)
    res["stats"]["model"] = (rep.get("fields") or {}).get("MODEL")
    if out_rel not in res["deliver"]:
        return _missing_output(res, st, out_rel, "a_file_error" if last else None)
    ok, chk = t.call("a_check", "de_check_word.py", "check",
                     ["check", out_p, t.round_file, "--stage", "A", "--attempt", str(tries)])
    res["stats"]["a_try"] = f"{chk['counts']['ERROR']}/{chk['counts']['WARN']}"
    res["stats"]["a_band_err"] = R.band_errors(chk)
    errs, warns = _errs("A 檢查", chk.get("errors")), _errs("A 檢查", chk.get("warns"))
    swap = []
    if not ok:
        if not last:
            return _fail(res, st, "check", errs, warns)
        bad_file = [e for e in chk["errors"] if e["rule"] in FILE_RULES or e["word"] not in words]
        if bad_file:
            return _fail(res, st, "check", errs, warns, limit="a_file_error")
        named = {e["word"] for e in chk["errors"]}
        swap = [w for w in words if w in named]
    norm_rel = f"out/{rid}A.json"
    ok, nrm = t.call("a_norm", "de_apply.py", "norm",
                     ["norm", out_p, t.round_file, "--attempt", str(tries), "--out-a", os.path.join(work, norm_rel)]
                     + words_args("--placeholder", swap))
    if not ok:
        if not swap:
            raise Halt("inconsistent", "A 檢查通過，de_apply norm 卻拒絕")
        errs += [_own("G4", f"de_apply norm 拒絕：{r}") for r in nrm.get("reasons") or ["（沒有原因）"]]
        return _fail(res, st, "refused", errs, warns, limit="a_norm_refused")
    cut = [w for w in nrm.get("pending") or []]
    if _over(len(cut) + len(swap), len(words)):
        errs.append(_own("G3", f"佔位 {len(cut) + len(swap)} 個（截斷 {len(cut)}、內容錯 {len(swap)}），"
                               f"超過這一輪 {len(words)} 字的 {PLACEHOLDER_PERCENT}%"))
        return _fail(res, st, "check", errs, warns, limit="a_placeholder_over")
    ok, rpt = t.call("a_report", "de_validate.py", "report",
                     ["report", rep_p, t.round_file, "--stage", "A", "--attempt", str(attempt),
                      "--a", os.path.join(work, norm_rel)])
    if not ok:
        if rpt.get("fail_class") != "content":
            raise Halt("inconsistent", f"回報檔的身分先過後不過（{rpt.get('fail_class')}）")
        return _fail(res, st, "content", _errs("回報檔", rpt.get("errors")), warns + _errs("回報檔", rpt.get("warns")),
                     limit="a_report_error" if last else None)
    ok, fin = t.call("a_final", "de_check_word.py", "check",
                     ["check", os.path.join(work, norm_rel), t.round_file, "--stage", "A", "--attempt", str(tries)])
    if not ok:
        raise Halt("inconsistent", "正規化的 A 沒有通過 A 檢查")
    a_entries = R.load_json(os.path.join(work, norm_rel))
    md = R.a_check_md(rid, attempt, tries, fin, nrm, rpt, a_entries)
    check_rel = _work_file(work, f"out/{rid}A_check.md", md)
    _artifact(res, pr_dir, f"word_log/{rid}A_raw.json", "pr", out_rel)        # 原檔先存（3-3），留給第 ④ 段對答案
    _artifact(res, work, out_rel, "work", norm_rel)                            # main 上的 A 只會是正規化的版本
    _artifact(res, pr_dir, rep_rel, "pr", rep_rel)
    _artifact(res, work, f"word_log/{rid}A_check.md", "work", check_rel)
    res["ctx"] = {"a_attempt": attempt, "a_tries": tries, "a_cut": cut,
                  "a_placeholders": {w: R.word_signature(chk["errors"], w) for w in swap}}
    res["stats"].update({"words": len(words), "warns": len(fin.get("warns") or [])})
    res["warns"] = _errs("A 檢查", fin.get("warns")) + _errs("回報檔", rpt.get("warns"))
    return _done(res, "pass")


def _identity_example(rep, st):
    """例句的回報檔身分沒過時歸哪一類（D0218 S07）：身分欄位重複 → 第 2 類（不猜）；BATCH 是已知的舊批（past_batches）
    → 第 1 類，先於 AGENT 等其他身分錯；同一個派工的舊 ATTEMPT → 第 1 類；其餘（含不認得的批次名、打錯字）第 2 類。"""
    fc = rep.get("fail_class")
    msg = "; ".join(str(e.get("msg", "")) for e in rep.get("errors") or [] if isinstance(e, dict))[:300]
    f = rep.get("fields") if isinstance(rep.get("fields"), dict) else {}
    if rep.get("identity_dups"):
        return "noncount", msg
    batch = str(f.get("BATCH", "")).strip()
    if fc in ("noncompliant", "stale") and batch in st["batch"]["past_batches"]:
        return "drop", f"已經結束的批次的交付（BATCH {batch[:40]}，現在是 {st['batch']['batch_id']}）"
    if fc == "noncompliant":
        return "noncount", msg
    if fc == "stale":
        at = str(f.get("ATTEMPT", "")).strip()
        same = (str(f.get("ROUND", "")).strip().upper() == st["round"].upper()
                and str(f.get("STAGE", "")).strip().upper() == st["stage"])
        if same and re.fullmatch(r"[0-9]{1,6}", at) and int(at) < st["attempt"]:
            return "drop", f"舊的交付（ATTEMPT {at}，現在是 {st['attempt']}）"
        return "noncount", msg
    return None


def _a_record(res, st, chk=None, missing=None, report_fail=False):
    """例句 A 這一次交付的紀錄（D0218 S04）：通過、失敗都記，總管套用時寫進 batch.log[輪次]["A"]，
    試跑的統計（R01、R03、R12）從這裡彙總，不用換輪之後重跑舊檔推算。"""
    c = chk or {}
    counts = c.get("counts") or {}
    s = c.get("stats") or {}
    res["stats"]["a_rec"] = {
        "attempt": st["attempt"], "try": st["tries"], "missing": missing, "report_fail": report_fail,
        "gate": c.get("gate"), "errors": counts.get("ERROR"), "warns": counts.get("WARN"),
        "respond": counts.get("respond"), "truncated": c.get("truncated"), "diagnosis": c.get("diagnosis"),
        "expected_sentences": c.get("expected_sentences"), "received_sentences": c.get("received_sentences"),
        "checked_sentences": c.get("checked_sentences"), "output_bytes": s.get("output_bytes"),
        "lemmas_bytes": s.get("lemmas_bytes"), "by_rule": s.get("by_rule"), "model": res["stats"].get("model")}


def _stage_a_example(t, res, st, repo, pr_dir, work, recs):
    """例句的 A：回報檔身分 → D 檢查（de_check_example check --stage A）→ 回報檔內容。沒有正規化、前段、佔位（R03）。
    上游核對已經在 _validate_pr 做過（D0218 S01）；這裡每一個結果都留一筆紀錄（S04）。"""
    rid, attempt, tries = st["round"], st["attempt"], st["tries"]
    batch = st["batch"]["batch_id"]
    out_rel, rep_rel = paths(rid, "A")
    out_p, rep_p = os.path.join(pr_dir, out_rel), os.path.join(pr_dir, rep_rel)
    last = tries >= MAX_TRIES
    rep_args = ["report", rep_p, t.round_file, "--stage", "A", "--attempt", str(attempt), f"--batch={batch}"]
    who = {"tool": "de_example_report", "round": rid, "stage": "A", "attempt": attempt, "batch": batch}
    ok, rep = t.call("a_identity", "de_example_report.py", "report", rep_args + ["--identity-only"], expect=who)
    if not ok:
        idc = _identity_example(rep, st)
        if idc:
            return _done(res, *idc)
        _a_record(res, st, report_fail=True)
        return _fail(res, st, "content", _errs("回報檔", rep.get("errors")), limit="a_report_error" if last else None)
    res["stats"]["model"] = (rep.get("fields") or {}).get("MODEL")
    if out_rel not in res["deliver"]:
        _a_record(res, st, missing="output")
        return _missing_output(res, st, out_rel, "a_file_error" if last else None)
    ok, chk = t.call("a_check", "de_check_example.py", "echeck",
                     ["check", out_p, t.round_file, "--stage", "A", "--attempt", str(tries),
                      "--accepted-dir", os.path.join(repo, "word")] + _example_round_args(repo, st, rid),
                     expect={"tool": "de_check_example", "round": rid, "stage": "A", "attempt": tries})
    counts = chk["counts"]
    res["stats"]["a_try"] = f"{counts['ERROR']}/{counts.get('WARN', '-')}"
    errs, warns = _errs("A 檢查", chk.get("errors")), _errs("A 檢查", chk.get("warns"))
    _a_record(res, st, chk)
    if not ok:
        return _fail(res, st, "check", errs, warns, limit="a_file_error" if last else None,
                     notes=["例句管線不收前段、沒有佔位：A 要整份重交（D0208 R03）。"])
    ok, rpt = t.call("a_report", "de_example_report.py", "report", rep_args, expect=who)
    if not ok:
        if rpt.get("fail_class") != "content":
            raise Halt("inconsistent", f"回報檔的身分先過後不過（{rpt.get('fail_class')}）")
        _a_record(res, st, chk, report_fail=True)
        return _fail(res, st, "content", _errs("回報檔", rpt.get("errors")), warns + _errs("回報檔", rpt.get("warns")),
                     limit="a_report_error" if last else None)
    _artifact(res, pr_dir, out_rel, "pr", out_rel)                 # 例句的 A 不正規化：main 上的 A 就是交付的原檔（R04）
    _artifact(res, pr_dir, rep_rel, "pr", rep_rel)
    _artifact(res, work, f"word_log/{rid}A_check.md", "work", "reports/a_check.md")
    res["ctx"] = {"a_attempt": attempt, "a_tries": tries}
    res["stats"].update({"words": len(recs), "warns": len(chk.get("warns") or []),
                         "sentences": chk.get("checked_sentences"),                  # 最外層（D0218 S04）
                         "output_bytes": (chk.get("stats") or {}).get("output_bytes")})
    res["warns"] = warns + _errs("回報檔", rpt.get("warns"))
    return _done(res, "pass")


def _rec(res, st, **kw):
    """例句 B、C 這一次交付的紀錄（同 _a_record，第 3b 步）。"""
    res["stats"][f"{st['stage'].lower()}_rec"] = dict({"attempt": st["attempt"], "try": st["tries"],
                                                       "model": res["stats"].get("model")}, **kw)


def _example_report(t, res, st, pr_dir, limit_reason):
    """例句 B、C 共用：回報檔身分 → 內容。回傳 True＝通過；False＝res 已經寫好結果（drop、noncount 或 fail）。"""
    rid, stage = st["round"], st["stage"]
    batch = st["batch"]["batch_id"]
    rep_p = os.path.join(pr_dir, paths(rid, stage)[1])
    args = ["report", rep_p, t.round_file, "--stage", stage, "--attempt", str(st["attempt"]), f"--batch={batch}"]
    who = {"tool": "de_example_report", "round": rid, "stage": stage, "attempt": st["attempt"], "batch": batch}
    ok, rep = t.call(f"{stage.lower()}_identity", "de_example_report.py", "report", args + ["--identity-only"], expect=who)
    if not ok:
        idc = _identity_example(rep, st)
        if idc:
            _done(res, *idc)
            return False
        errs = _errs("回報檔", rep.get("errors"))
        _rec(res, st, report_fail=True)
        _fail(res, st, "content", errs, limit=limit_reason if _at_limit(st, D.signature(errs)) else None)
        return False
    ok, rpt = t.call(f"{stage.lower()}_report", "de_example_report.py", "report", args, expect=who)
    res["stats"]["model"] = (rpt.get("fields") or {}).get("MODEL")
    if not ok:
        if rpt.get("fail_class") != "content":
            raise Halt("inconsistent", f"回報檔的身分先過後不過（{rpt.get('fail_class')}）")
        errs = _errs("回報檔", rpt.get("errors"))
        _rec(res, st, report_fail=True)
        _fail(res, st, "content", errs, _errs("回報檔", rpt.get("warns")),
              limit=limit_reason if _at_limit(st, D.signature(errs)) else None)
        return False
    res["warns"] = _errs("回報檔", rpt.get("warns"))
    return True


def _stage_b_example(t, res, st, repo, pr_dir, work, recs):
    """例句的 B（第 3b 步）：回報檔 → de_example_issue.py b（B 檔：鍵、逐句覆蓋、path、重複）→ p（P 與 P_check，
    P 的 D 檢查帶已收的 F；P_CHECK_ID 綁 A、B、A 回報檔、輪次檔、規則、已收的 F）。"""
    rid = st["round"]
    out_rel, rep_rel = paths(rid, "B")
    a_main, a_rep = (os.path.join(repo, p) for p in paths(rid, "A"))
    a_attempt = _a_attempt(st)
    if not _example_report(t, res, st, pr_dir, "b_fail_limit"):
        return res
    if out_rel not in res["deliver"]:
        g = [_own("G1", f"缺輸出檔 {out_rel}")]
        _rec(res, st, missing="output")
        return _missing_output(res, st, out_rel, "b_fail_limit" if _at_limit(st, D.signature(g)) else None)
    out_p = os.path.join(pr_dir, out_rel)
    tool = {"tool": "de_example_issue", "round": rid}
    ok, b = t.call("b_check", EXAMPLE_TOOL, "eb", ["b", a_main, out_p, t.round_file], expect=dict(tool, cmd="b"))
    if not ok:
        errs = _errs("B 檔", b.get("errors"))
        _rec(res, st, file_errors=len(errs))
        return _fail(res, st, "file", errs, res["warns"], limit="b_fail_limit" if _at_limit(st, D.signature(errs)) else None)
    p_rel = f"out/{rid}P.json"
    ok, pc = t.call("b_p", EXAMPLE_TOOL, "ep",
                    ["p", a_main, out_p, t.round_file, "--report-a", a_rep, "--a-attempt", str(a_attempt),
                     "--accepted-dir", os.path.join(repo, "word"), "--out-p", os.path.join(work, p_rel)]
                    + _example_round_args(repo, st, rid), expect=dict(tool, cmd="p"))
    if not ok or not isinstance(pc.get("p_check_id"), str):
        raise Halt("inconsistent", "B 檔通過 b，de_example_issue p 卻沒有產生 P_check")
    _artifact(res, pr_dir, out_rel, "pr", out_rel)
    _artifact(res, pr_dir, rep_rel, "pr", rep_rel)
    _artifact(res, work, f"word/{rid}P.json", "work", p_rel)
    _artifact(res, work, f"word_log/{rid}P_check.json", "work", "reports/b_p.json")
    _artifact(res, work, f"word_log/{rid}P_check.md", "work", "reports/b_p.md")
    res["ctx"] = {"p_check_id": pc["p_check_id"]}
    summary = {"issues": sum(pc["issue_counts"].values()), "status": pc["issue_counts"], "severity": pc["severity"],
               "types": pc["types"], "sentences_proposed": pc.get("sentences_proposed"),     # BC09：各依槽位去重
               "sentences_changed_p": pc.get("sentences_changed_p"),
               "p_errors": len(pc["errors"]), "p_warns": len(pc["warns"]),
               "p_respond": sum(1 for w in pc["warns"] if w.get("respond"))}
    res["stats"]["b"] = summary
    _rec(res, st, **summary)
    return _done(res, "pass")


def _stage_c_example(t, res, st, repo, pr_dir, work, recs):
    """例句的 C（第 3b 步）：回報檔 → de_example_issue.py c（決定檔；P_CHECK_ID 重算；F＝A＋apply＋extra）→
    de_check_example.py check --stage F（帶已收的 F；結果契約同 A）。F 有 ERROR 是 C 的錯（沒有救援，R03）。"""
    rid, tries = st["round"], st["tries"]
    out_rel, rep_rel = paths(rid, "C")
    a_main, a_rep = (os.path.join(repo, p) for p in paths(rid, "A"))
    b_main = os.path.join(repo, paths(rid, "B")[0])
    pc_main = os.path.join(repo, f"word_log/{rid}P_check.json")
    a_attempt = _a_attempt(st)
    if not _example_report(t, res, st, pr_dir, "c_structure_limit"):
        return res
    if out_rel not in res["deliver"]:
        g = [_own("G1", f"缺輸出檔 {out_rel}")]
        _rec(res, st, missing="output")
        return _missing_output(res, st, out_rel, "c_structure_limit" if _at_limit(st, D.signature(g)) else None)
    out_p = os.path.join(pr_dir, out_rel)
    f_rel = f"out/{rid}F.json"
    word_dir = os.path.join(repo, "word")
    ok, c = t.call("c_check", EXAMPLE_TOOL, "ec",
                   ["c", a_main, b_main, out_p, t.round_file, "--report-a", a_rep, "--a-attempt", str(a_attempt),
                    "--p", os.path.join(repo, f"word/{rid}P.json"), "--p-check", pc_main, "--accepted-dir", word_dir,
                    "--out-f", os.path.join(work, f_rel)]
                   + _example_round_args(repo, st, rid), expect={"tool": "de_example_issue", "round": rid, "cmd": "c"})
    if not ok:
        errs = _errs("決定檔", c.get("errors"))
        if c.get("fail_class") == "stale":
            return _done(res, "noncount", "; ".join(e["msg"] for e in errs)[:300] or "p_check_id 不符")
        _rec(res, st, structure_errors=len(errs))
        return _fail(res, st, "structure", errs, res["warns"],
                     limit="c_structure_limit" if _at_limit(st, D.signature(errs)) else None)
    ok, fchk = t.call("f_check", "de_check_example.py", "echeck",
                      ["check", os.path.join(work, f_rel), t.round_file, "--stage", "F", "--attempt", str(tries),
                       "--accepted-dir", word_dir] + _example_round_args(repo, st, rid),
                      expect={"tool": "de_check_example", "round": rid, "stage": "F", "attempt": tries})
    errs, warns = _errs("F 檢查", fchk.get("errors")), _errs("F 檢查", fchk.get("warns"))
    pc = R.load_json(pc_main)
    ident = lambda w: (w.get("rule"), w.get("word"), w.get("path"), w.get("msg"))     # 同一個問題（D0221 BC03）
    seen = {ident(w) for w in pc.get("warns") or []}
    introduced = [w for w in fchk.get("warns") or [] if ident(w) not in seen]          # F 有、P 沒有
    cs = c.get("stats") or {}
    summary = {"apply": cs.get("apply"), "skip": cs.get("skip"), "extra": cs.get("extra"), "fix_views": cs.get("fix_views"),
               "accept_views": cs.get("accept_views"), "p_respond": cs.get("p_respond"),
               "f_respond_new": cs.get("f_respond_new"),
               "changed_from_a": cs.get("sentences_changed_from_a"), "changed_from_p": cs.get("sentences_changed_from_p"),
               "f_errors": fchk["counts"]["ERROR"], "f_warns": len(fchk.get("warns") or []),
               "f_introduced": len(introduced), "sentences": fchk.get("checked_sentences")}
    _rec(res, st, **summary)
    if not ok:
        return _fail(res, st, "f_check", errs, res["warns"] + warns,
                     limit="c_structure_limit" if _at_limit(st, D.signature(errs)) else None,
                     notes=["F＝A＋apply 的 B 的修正＋extra；F 有 ERROR 是這一次 C 的錯（沒有救援，D0208 R03）。"])
    lines = [f"# F 檢查（例句）：{rid}", "", f"- F 檢查 {summary['sentences']} 句：ERROR 0、WARN {summary['f_warns']}；"
             f"F 有、P 沒有的 WARN {len(introduced)} 筆（D0208 R08）",
             f"- 要回應的 WARN：P 的 {summary['p_respond']} 筆（fix {summary['fix_views']}、accept {summary['accept_views']} 中含 F 新出現的"
             f" {summary['f_respond_new']} 組）；都由 de_example_issue.py c 照 F 的實際檢查驗過（D0221 BC03）", ""]
    lines += [f"- F 新出現 {w.get('rule')}{'（要回應，已 accept）' if w.get('respond') else ''} {w.get('word')} {w.get('path')}："
              f"{w.get('msg')}" for w in introduced]
    lines += ["", "## D 檢查的完整報告", "", read_bytes(t.path("f_check", "md")).decode("utf-8", "backslashreplace")]
    _artifact(res, pr_dir, out_rel, "pr", out_rel)
    _artifact(res, pr_dir, rep_rel, "pr", rep_rel)
    _artifact(res, work, f"word/{rid}F.json", "work", f_rel)
    _artifact(res, work, f"word_log/{rid}F_check.md", "work", _work_file(work, f"out/{rid}F_check.md", "\n".join(lines)))
    res["ctx"] = {"f_introduced": len(introduced)}
    res["stats"]["c"] = summary
    res["warns"] += warns
    return _done(res, "pass")


def _report_first(t, res, st, pr_dir, name, limit_reason):
    """B、C 共用：先驗回報檔（身分→內容）。回傳 True＝通過，可以往下；False＝res 已經寫好結果。"""
    rid, stage = st["round"], st["stage"]
    rep_p = os.path.join(pr_dir, paths(rid, stage)[1])
    ok, rpt = t.call(name, "de_validate.py", "report",
                     ["report", rep_p, t.round_file, "--stage", stage, "--attempt", str(st["attempt"])])
    if ok:
        res["stats"]["model"] = (rpt.get("fields") or {}).get("MODEL")
        res["warns"] = _errs("回報檔", rpt.get("warns"))
        return True
    idc = _identity(rpt, st)
    if idc:
        _done(res, *idc)
        return False
    errs = _errs("回報檔", rpt.get("errors"))
    _fail(res, st, "content", errs, _errs("回報檔", rpt.get("warns")),
          limit=limit_reason if _at_limit(st, D.signature(errs)) else None)
    return False


def _a_attempt(st):
    a = (st["round_ctx"].get("A") or {}).get("a_attempt")
    if type(a) is not int or a < 1:
        raise Halt("inconsistent", "state.json 的 round_ctx 沒有 A 通過的 attempt")
    return a


def _stage_b(t, res, st, repo, pr_dir, work, recs):
    """B：report → b → p → pcheck（3-1、3-4）。"""
    rid = st["round"]
    words = [r["word"] for r in recs]
    out_rel, rep_rel = paths(rid, "B")
    a_main, a_rep = (os.path.join(repo, p) for p in paths(rid, "A"))
    a_attempt = _a_attempt(st)
    if not _report_first(t, res, st, pr_dir, "b_report", "b_fail_limit"):
        return res
    if out_rel not in res["deliver"]:
        g = [_own("G1", f"缺輸出檔 {out_rel}")]
        return _missing_output(res, st, out_rel, "b_fail_limit" if _at_limit(st, D.signature(g)) else None)
    out_p = os.path.join(pr_dir, out_rel)
    ok, b = t.call("b_check", "de_validate.py", "b", ["b", a_main, out_p, t.round_file])
    if not ok:
        errs = _errs("B 檔", b.get("errors"))
        return _fail(res, st, "file", errs, res["warns"] + _errs("B 檔", b.get("warns")),
                     limit="b_fail_limit" if _at_limit(st, D.signature(errs)) else None)
    p_rel = f"out/{rid}P.json"
    ok, p = t.call("b_p", "de_apply.py", "p", ["p", a_main, out_p, t.round_file, "--out-p", os.path.join(work, p_rel)])
    if not ok:
        raise Halt("inconsistent", "B 檔通過 de_validate b，de_apply p 卻失敗")
    ok, pc = t.call("b_pcheck", "de_pcheck.py", "pcheck",
                    [a_main, out_p, a_rep, t.round_file, "--a-attempt", str(a_attempt), "--p", os.path.join(work, p_rel)])
    if not ok or not isinstance(pc.get("p_check_id"), str):
        raise Halt("inconsistent", "de_pcheck 沒有產生 P_check")
    _artifact(res, pr_dir, out_rel, "pr", out_rel)
    _artifact(res, pr_dir, rep_rel, "pr", rep_rel)
    _artifact(res, work, f"word/{rid}P.json", "work", p_rel)
    _artifact(res, work, f"word_log/{rid}P_check.json", "work", "reports/b_pcheck.json")
    _artifact(res, work, f"word_log/{rid}P_check.md", "work", "reports/b_pcheck.md")
    res["ctx"] = {"p_check_id": pc["p_check_id"]}
    res["stats"]["b"] = R.b_stats(p, words)
    res["warns"] += _errs("B 檔", b.get("warns"))
    return _done(res, "pass")


def _stage_c(t, res, st, repo, pr_dir, work, recs):
    """C：report → c →（到上限且只因 F 錯）救援 → F 檢查（3-1、3-5、4-1）。"""
    rid = st["round"]
    words = [r["word"] for r in recs]
    out_rel, rep_rel = paths(rid, "C")
    a_main, a_rep = (os.path.join(repo, p) for p in paths(rid, "A"))
    b_main = os.path.join(repo, paths(rid, "B")[0])
    pc_main = os.path.join(repo, f"word_log/{rid}P_check.json")
    a_attempt = _a_attempt(st)
    if not _report_first(t, res, st, pr_dir, "c_report", "c_structure_limit"):
        return res
    if out_rel not in res["deliver"]:
        g = [_own("G1", f"缺輸出檔 {out_rel}")]
        return _missing_output(res, st, out_rel, "c_structure_limit" if _at_limit(st, D.signature(g)) else None)
    out_p = os.path.join(pr_dir, out_rel)
    f_rel = f"out/{rid}F.json"
    base = ["c", a_main, b_main, out_p, t.round_file, "--report-a", a_rep, "--a-attempt", str(a_attempt),
            "--p-check", pc_main, "--out-f", os.path.join(work, f_rel)]
    ok, c = t.call("c_check", "de_validate.py", "c", base)
    rescue, rescue_sig, final = {"keep_a": [], "placeholder_f": []}, {}, c
    if not ok:
        fc = c.get("fail_class")
        errs, warns = _errs("決定檔", c.get("errors")), res["warns"] + _errs("決定檔", c.get("warns"))
        if fc == "stale":
            return _done(res, "noncount", "; ".join(e["msg"] for e in errs)[:300] or "p_check_id 不符")
        if fc == "rescue_refused":
            raise Halt("inconsistent", "沒有給救援參數，de_validate c 卻回 rescue_refused")
        limit = _at_limit(st, D.signature(errs))
        if fc != "f_only":                                           # 決定檔本身錯：到上限短暫停（D0042 B03）
            return _fail(res, st, fc, errs, warns, limit="c_structure_limit" if limit else None)
        if not limit:
            return _fail(res, st, fc, errs, warns)
        # --- 救援（3-5）：只有 de_validate c 實際回 f_only、而且到上限時 ---
        f1 = c.get("f_check") or {}
        bad = [w for w in f1.get("error_words") or [] if w in words]
        if not bad:
            errs.append(_own("G5", "F 的 ERROR 沒有具名的字可以救援"))
            return _fail(res, st, fc, errs, warns, limit="c_rescue_failed")
        if _over(len(bad), len(words)):
            errs.append(_own("G3", f"要救援的字 {len(bad)} 個，超過這一輪 {len(words)} 字的 {PLACEHOLDER_PERCENT}%"))
            return _fail(res, st, fc, errs, warns, limit="c_rescue_over")
        for w in bad:
            rescue_sig[w] = R.word_signature(f1.get("errors"), w)
        ok, c1 = t.call("c_rescue1", "de_validate.py", "c", base + words_args("--keep-a", bad))
        if ok:
            rescue, final = {"keep_a": bad, "placeholder_f": []}, c1
        else:
            f2 = c1.get("f_check_rescued") or {}
            still = [w for w in f2.get("error_words") or []]
            if c1.get("fail_class") == "f_only" and still and set(still) <= set(bad):
                keep = [w for w in bad if w not in still]
                for w in still:
                    rescue_sig[w] = R.word_signature(f2.get("errors"), w) or rescue_sig.get(w)
                ok, c2 = t.call("c_rescue2", "de_validate.py", "c",
                                base + words_args("--keep-a", keep) + words_args("--placeholder-f", still))
                if ok:
                    rescue, final = {"keep_a": keep, "placeholder_f": still}, c2
            if not ok:
                errs.append(_own("G5", f"救援失敗（退回 A 版或換佔位之後 F 仍不過，或救援被拒絕）：{bad}"))
                return _fail(res, st, fc, errs, warns, limit="c_rescue_failed")
        res["warns"] = warns
    ok, fchk = t.call("f_check", "de_check_word.py", "check",
                      ["check", os.path.join(work, f_rel), t.round_file, "--stage", "F"])
    if not ok:
        raise Halt("inconsistent", "de_validate c 通過，F 卻沒有通過 F 檢查")
    ctx = dict(st["round_ctx"].get("A") or {})
    ctx.update({"keep_a": rescue["keep_a"], "placeholder_f": rescue["placeholder_f"], "rescue_sig": rescue_sig})
    out = R.f_outputs(rid, recs, R.load_json(a_main), R.load_json(os.path.join(work, f_rel)), R.load_json(out_p),
                      final, fchk, R.load_json(pc_main), ctx)
    _artifact(res, pr_dir, out_rel, "pr", out_rel)
    _artifact(res, pr_dir, rep_rel, "pr", rep_rel)
    _artifact(res, work, f"word/{rid}F.json", "work", f_rel)
    _artifact(res, work, f"word_log/{rid}F_check.md", "work", _work_file(work, f"out/{rid}F_check.md", out["f_check_md"]))
    for dest, name, lines, header in (("word_log/de_doubts.jsonl", "de_doubts.jsonl", out["doubts"], None),
                                      ("word_log/de_pending.jsonl", "de_pending.jsonl", out["pending"], None),
                                      ("metrics/de_fields.csv", "de_fields.csv", out["fields"], R.FIELDS_HEADER)):
        rel = _work_file(work, f"append/{name}", "".join(ln + "\n" for ln in lines))
        _artifact(res, work, dest, "work", rel, mode="append", header=header)
    res["ctx"] = {"keep_a": rescue["keep_a"], "placeholder_f": rescue["placeholder_f"]}
    res["stats"]["c"] = out["stats"]
    res["warns"] += _errs("F 檢查", fchk.get("warns"))
    return _done(res, "pass")


# ---------- process-pr 的第二步：套用 ----------

def _apply_checks(repo, st, res, pr_dir, work):
    """套用前的檢查（3-11）；任何一項不符就不寫任何檔。回傳原因或 None。
    驗證與套用緊接著做，正常情況這些都不會不符；留著是為了在外面沒有守住「一次只處理一個事件」時不寫錯東西。"""
    want = res.get("state") or {}
    now = {k: st[k] for k in ("round", "stage", "attempt", "tries")}
    if want != now:
        return f"state.json 和驗證當時不同（驗證時 {want}，現在 {now}）：可能已被別次執行處理"
    if st["status"] != res.get("status"):
        return f"state.json 的 status 和驗證當時不同（驗證時 {res.get('status')}，現在 {st['status']}）"
    for rel, sha in (res.get("deliver") or {}).items():
        p = os.path.join(pr_dir or "", rel)
        if not pr_dir or not safe_file(pr_dir, rel)[0] or not os.path.isfile(p) or sha256_file(p) != sha:
            return f"PR 檢出資料夾裡的交付檔和驗過的不同：{rel}"
    for rel, sha in (res.get("upstream") or {}).items():
        p = os.path.join(repo, rel)
        if not os.path.isfile(p) or sha256_file(p) != sha:
            return f"上游檔在驗證之後變了：{rel}"
    if res.get("verdict") == "pass":
        for a in res.get("artifacts") or []:
            base = pr_dir if a.get("src") == "pr" else work
            p = os.path.join(base or "", a.get("path", ""))
            if not base or not os.path.isfile(p) or sha256_file(p) != a.get("sha256"):
                return f"產物和驗證當時的不同：{a.get('path')}"
    return None


def _apply_result(repo, res, pr_dir, work, now, actions_path=None):
    """process_pr 的第二步：依剛驗完的結果改工作目錄。回傳 actions（有給 actions_path 就同時寫檔，和工作目錄的變更同進退）。"""
    if not isinstance(res, dict) or res.get("verdict") not in ("ignored", "drop", "noncount", "fail", "halt", "pass"):
        raise Fatal("result.json 格式不對（verdict）")
    pr, v = res.get("pr"), res["verdict"]
    if v == "ignored":
        return emit(new_actions(pr), actions_path)
    tx = Tx(repo, now, pr)
    st = tx.st
    why = _apply_checks(repo, st, res, pr_dir, work)
    if why:                                                         # 拒絕套用：不寫任何檔，請外面重新驗證這個 PR
        tx.act.update({"refused": why, "revalidate_pr": pr})
        return emit(tx.act, actions_path)
    if res.get("limit") is not None and res["limit"] not in SHORT_REASONS:
        raise Fatal(f"result.json 的 limit 不認得：{res['limit']!r}")
    rid, stage = st["round"], st["stage"]
    reason = "; ".join(str(x) for x in res.get("reasons") or [])[:300]
    tx.summary = f"{rid}-{stage} PR #{pr} {v}"
    if v != "halt" and (str(pr), str(res.get("head_sha"))) not in judged(repo):     # 判定過的 PR 記一筆（D0048 B07）
        tx.append(PRS_FILE, R.csv_lines([[rid, stage, pr, res.get("head_sha"), v, now]]), PRS_HEADER)
    if v == "drop":
        tx.save_state = False
        tx.job("總管", "過期交付", f"PR #{pr}：{reason}")
        tx.act.update({"close_pr": True, "comment": f"總管：過期或不屬於本 repo 的交付，只關閉（不計數）。{reason}"})
    elif v == "noncount":
        st["noncount_streak"] += 1
        tx.job("總管", "拒絕", f"PR #{pr}：{reason}（不計 attempt，連續 {st['noncount_streak']} 次）")
        tx.act.update({"close_pr": True, "delete_branch": True,           # A5 1-b：第 2、3 類關 PR 時也刪分支
                       "comment": f"總管：不合規的交付（不計 attempt）。{reason}"})
        bad = dispatch_problem(tx.repo, st, rid) if kind_of(rid) == "example" and st["status"] == "waiting" else None
        if bad:                                                     # D0224 R02：例句重新喚醒前也先驗已落盤的上游
            stop(tx, *bad)
        elif st["noncount_streak"] >= MAX_NONCOUNT:
            short_pause(tx, "noncount_limit", f"連續 {st['noncount_streak']} 次不計 attempt 的交付")
        elif st["status"] == "waiting":
            dispatch(tx, "重新喚醒（不計 attempt）")
    elif v == "fail":
        _apply_fail(tx, res, pr_dir)
    elif v == "halt":
        code = res.get("halt") if res.get("halt") in STOP_REASONS else "tool_error"
        stop(tx, code, reason, held_pr=pr)
        tx.act["comment"] = f"總管：停止（{code}）。這個 PR 先留著；排除問題後按 continue 會重新驗證。{reason}"
    else:
        _apply_pass(tx, res, pr_dir, work)
    return tx.commit(actions_path)


def _apply_fail(tx, res, pr_dir):
    st, pr = tx.st, res.get("pr")
    rid, stage, rs = st["round"], st["stage"], st["round_stats"]
    d = f"attempts/{rid}{stage}-try{st['attempt']}"
    for rel in res.get("deliver") or {}:
        tx.write(f"{d}/{os.path.basename(rel)}", read_bytes(os.path.join(pr_dir, rel)))
    tx.write(f"{d}/check_report.md", str(res.get("check_md") or "").encode("utf-8", "backslashreplace"))
    n = len(res.get("errors") or [])
    st.update({"last_failure_report": f"{d}/check_report.md", "last_error_signature": res.get("signature"),
               "last_fail_class": res.get("fail_class"), "noncount_streak": 0})
    if stage == "A":
        _a_try(rs, res)
    tx.job("總管", "驗證失敗", f"PR #{pr}：{n} 個必修項目，{res.get('fail_class')}，簽章 {res.get('signature')}")
    tx.act.update({"close_pr": True, "delete_branch": True,           # A5 1-b：第 2、3 類關 PR 時也刪分支
                   "comment": f"總管：驗證失敗，必修 {n} 項，詳見 {d}/check_report.md。"})
    _log_try(tx, res, "fail")
    st["attempt"] += 1                                              # 到上限時照樣加 1：state 永遠寫「下一次要交第幾次」（2-4）
    st["tries"] += 1
    if _trial_limit(st, stage, res.get("limit")):
        _trial_round_failed(tx, rid, stage, res["limit"], f"{d}/check_report.md")
    elif res.get("limit"):
        short_pause(tx, res["limit"], f"見 {d}/check_report.md")
    elif st["status"] == "waiting":
        dispatch(tx, "重作")                                        # paused 時照樣計數，但不派工（2-6）


def _trial_limit(st, stage, limit):
    """這個上限在試跑批裡是「記結果、接下一輪」（R01），不是短暫停。"""
    b = st.get("batch")
    return b is not None and b["mode"] == "trial" and limit in TRIAL_LIMITS.get(stage, ())


def _log_try(tx, res, verdict):
    """例句的一次交付（扣了次數的：fail、pass）記進 batch.log[輪次][階段]（D0218 S04）。"""
    st = tx.st
    rec = (res.get("stats") or {}).get(f"{st['stage'].lower()}_rec")
    if st.get("batch") is None or rec is None:
        return
    rec = dict(rec, verdict=verdict, fail_class=res.get("fail_class"), limit=res.get("limit"),
               pr=res.get("pr"), head_sha=res.get("head_sha"), at=tx.now)
    st["batch"]["log"].setdefault(st["round"], {}).setdefault(st["stage"], []).append(rec)


def _trial_round_failed(tx, rid, stage, reason, report):
    """試跑批的一輪到上限：記進 batch.results，不短暫停，接下一輪（一輪失敗不擋下一輪；三輪跑完停在 done，R01）。
    暫停中收到的（D0218 S06）：照樣記結果、換輪，但暫停的原因與到期時間照舊，到期才派下一輪。
    attempts 拆開記（S04）：stage＝失敗的階段，last_attempt＝那個階段最後一次派工的身分（redo 之後會比交付次數大），
    tries＝那個階段這一次到上限用掉幾次，deliveries＝{A,B,C} 各階段實際扣了次數的交付（batch.log；沒到的階段是 0，D0221 BC11）。"""
    st = tx.st
    lg = st["batch"]["log"].get(rid, {})
    st["batch"]["results"][rid] = {"outcome": "failed", "stage": stage, "reason": reason, "report": report,
                                   "last_attempt": st["attempt"] - 1, "tries": st["tries"] - 1,
                                   "deliveries": {s: len(lg.get(s, [])) for s in ORDER},     # D0221 BC11：和 ok 同型
                                   "truncated_any": _truncated_any(st, rid), "at": tx.now}
    _example_row(tx, rid)
    hold = st["status"] == "paused"
    nxt = batch_next(st, rid)
    tail = "批次的最後一輪：批次結束" if nxt is None else (f"暫停中，到期才派 {nxt}" if hold else f"接 {nxt}")
    tx.job("總管", f"{rid} 試跑失敗", f"{stage} {reason}，見 {report}；{tail}", stage="整輪")
    _next_or_done(tx, rid, hold=hold)


def _truncated_any(st, rid):
    return any(x.get("truncated") for x in st["batch"]["log"].get(rid, {}).get("A", []))


def _example_row(tx, rid):
    """例句一輪有了終態（ok 或 failed）：metrics/de_example_rounds.csv 記一列（第 3b 步）。"""
    st = tx.st
    b = st["batch"]
    r, lg = b["results"][rid], b["log"].get(rid, {})
    last = lambda stage: (lg.get(stage) or [{}])[-1]
    row = [rid, b["batch_id"], r["outcome"], r.get("stage", ""), r.get("reason", ""), r.get("sentences", ""),
           len(lg.get("A", [])), len(lg.get("B", [])), len(lg.get("C", [])),
           last("B").get("issues", ""), (last("B").get("severity") or {}).get("high", ""),
           last("C").get("apply", ""), last("C").get("extra", ""), last("C").get("f_warns", ""),
           last("C").get("f_introduced", ""), int(_truncated_any(st, rid)), tx.now]
    tx.append(EXAMPLE_ROUNDS_CSV, R.csv_lines([row]), EXAMPLE_ROUNDS_HEADER)


def _finish_example_round(tx, res, rid):
    """例句的 C 通過（F 收下）：記 batch.results 的 ok（F 的 sha256、句數、各階段的交付次數）、統計列，換輪或結批（第 3b 步）。
    F、結果與統計和 state.json 同一次提交（D0218 第二節第 1 題）。"""
    st = tx.st
    b = st["batch"]
    f_sha = next(a["sha256"] for a in res["artifacts"] if a["dest"] == f"word/{rid}F.json")
    c = (res.get("stats") or {}).get("c") or {}
    lg = b["log"].get(rid, {})
    b["results"][rid] = {"outcome": "ok", "stage": "C", "reason": "", "f_sha256": f_sha,
                         "sentences": c.get("sentences"), "deliveries": {s: len(lg.get(s, [])) for s in ORDER},
                         "truncated_any": _truncated_any(st, rid), "at": tx.now}
    _example_row(tx, rid)
    st["last_ok_round"] = rid
    tx.job("總管", f"{rid} 例句整輪正確", f"F {c.get('sentences')} 句；C 新增的 WARN {c.get('f_introduced')}", stage="整輪")
    _next_or_done(tx, rid)


def _a_try(rs, res):
    s = res.get("stats") or {}
    rs.setdefault("a_tries", []).append(s.get("a_try") or "-/-")
    if rs.get("a1_band_err") is None and s.get("a_band_err") is not None:
        rs["a1_band_err"] = s["a_band_err"]


def _apply_pass(tx, res, pr_dir, work):
    st, now, pr = tx.st, tx.now, res.get("pr")
    rid, stage, rs = st["round"], st["stage"], st["round_stats"]
    s = res.get("stats") or {}
    rows, f_path = [], None
    for a in res["artifacts"]:
        data = read_bytes(os.path.join(pr_dir if a["src"] == "pr" else work, a["path"]))
        if a["mode"] == "append":
            tx.append(a["dest"], data.decode("utf-8").splitlines(), a.get("header"))
            continue
        tx.write(a["dest"], data, a["sha256"])
        rows.append([rid, a["dest"], a["sha256"], len(data), now])
        if a["dest"] == f"word/{rid}F.json":
            f_path = os.path.join(work, a["path"])
    tx.append("metrics/de_files.csv", R.csv_lines(rows), R.FILES_HEADER)
    _log_try(tx, res, "pass")
    rs["attempts"][stage] = st["attempt"]
    if rs["began"].get(stage):
        rs["sec"][stage] = seconds_between(rs["began"][stage], now)
    rs["models"][stage] = s.get("model")
    st["round_ctx"][stage] = dict(res.get("ctx") or {})
    if kind_of(rid) == "example":                                   # D0221 BC02：收下的這一版（之後的派工與收件逐檔核對）
        st["round_ctx"][stage]["files"] = {a["dest"]: a["sha256"] for a in res["artifacts"] if a["mode"] == "write"}
    if stage == "A":
        rs["words"] = s.get("words")
        _a_try(rs, res)
    elif stage == "B":
        rs["b"] = s.get("b") or {}
    else:
        rs["c"] = s.get("c") or {}
    if st.get("open_issue") is not None:                            # 任何通過都表示問題已解
        tx.act["close_issue"], st["open_issue"] = st["open_issue"], None
    n_warn = len(res.get("warns") or [])
    tx.job("總管", "驗證通過", f"PR #{pr}（{str(res.get('head_sha'))[:12]}）：{n_warn} 個 WARN")
    tx.act.update({"close_pr": True, "delete_branch": True, "close_wake_issues": True,
                   "comment": f"總管：驗證通過（{n_warn} 個 WARN），驗過的 {res.get('head_sha')} 已由總管收進 main（不合併 PR）。"})
    if stage == "A" and a_only(tx.repo, rid):                       # D0067 3-1：只跑 A 的輪次，A 通過就是這一輪的收尾
        _finish_a_only(tx, rid, now)
        return
    if stage in NEXT:
        start_stage(st, NEXT[stage], now)
        dispatch(tx, "繼續")
        return
    if kind_of(rid) == "example":                                   # 例句：沒有 emoji、疑義、待補（R02）
        return _finish_example_round(tx, res, rid)
    # --- 一輪定稿（4-1、2-2）：F 後的寫檔和換輪在同一次提交 ---
    used_p = os.path.join(tx.repo, "de_used_emoji.txt")
    old = read_bytes(used_p).decode("utf-8") if os.path.isfile(used_p) else ""
    if f_path is None:
        raise Fatal("result.json 沒有 F 的產物，不能定稿")
    add = R.emoji_additions(old, R.load_json(f_path))
    tx.append("de_used_emoji.txt", add)
    dur = seconds_between(rs["started_at"], now) if rs.get("started_at") else ""
    tx.append("metrics/de_rounds.csv", R.csv_lines([R.rounds_row(rid, rs, now, dur)]), R.ROUNDS_HEADER)
    tx.job("總管", f"{rid} 整輪正確", f"used_emoji +{len(add)}", stage="整輪")
    st["last_ok_round"] = rid
    _next_or_done(tx, rid)


def _next_or_done(tx, rid, hold=False):
    """一輪結束之後：是 last_round 就進 done，否則換輪（先換輪、再看輪次檔、再派工）。
    例句的批次照清冊的輪次順序換輪（D0218 S03）；批次做完時關掉舊的喚醒與暫停通知，開一個等人決定的通知（S06）。"""
    st = tx.st
    b = st.get("batch")
    nxt = batch_next(st, rid) if b is not None else (None if round_no(rid) >= round_no(st["last_round"]) else next_round(rid))
    if nxt is None:
        st.update({"stage": "done", "status": "done", "stage_started_at": None, "deadline_at": None,
                   "pause_reason": None, "paused_until": None, "held_pr": None, "last_failure_report": None,
                   "last_error_signature": None, "last_fail_class": None})
        tx.job("總管", "全部完成", f"做到 {st['last_round']}", stage="整輪", rid=rid)
        if b is not None:
            tx.act["close_wake_issues"] = True
            summary = "、".join(f"{r} {b['results'][r]['outcome']}" for r in b["rounds"])
            nb = next_batch(b)
            todo = ("看各輪的結果決定要不要採用、要不要調整（D0208 R01：試跑跑完停在決策點等人）。" if b["mode"] == "trial" else
                    "先在私有端做書中例句比對與獨立抽查，由人決定要不要往下（D0232）。")
            notify(tx, f"[批次結束] {b['batch_id']}：等人決定",
                   f"## 批次 {b['batch_id']}（{b['mode']}）做完\n- 各輪結果：{summary}\n- 細節在 state.json 的 batch.results、batch.log\n\n"
                   f"## 下一步\n{todo}這一批不能再 continue；"
                   + (f"下一批用 switch-batch（batch 填 {nb}）。\n" if nb else "這是最後一批。\n"))
    else:
        enter_round(tx, nxt, hold=hold)


def _finish_a_only(tx, rid, now):
    """只跑 A 的輪次，A 通過之後的收尾（D0067 3-1）。A 的共用記帳（產物、de_files.csv、de_prs.csv、round_stats、通知與喚醒）
    已經在 _apply_pass 做完；這裡只加：de_rounds.csv 一列（B、C 的欄位空白）、jobs.md 一行、換輪或 done。
    不寫 emoji 清單、de_doubts、de_pending、de_fields；last_ok_round 不動（意思維持「F 定稿的最後一輪」）。"""
    st = tx.st
    rs = st["round_stats"]
    dur = seconds_between(rs["started_at"], now) if rs.get("started_at") else ""
    tx.append("metrics/de_rounds.csv", R.csv_lines([R.rounds_row(rid, rs, now, dur, a_only=True)]), R.ROUNDS_HEADER)
    tx.job("總管", f"{rid} 只跑 A，完成", "", stage="整輪")
    _next_or_done(tx, rid)


def process_pr(repo, pr, pr_dir, work, now, rules=None, actions_path=None, result_path=None):
    """處理一個 PR：驗證完緊接著套用（對外的入口；D0048 B05）。回傳 (result, actions)。
    result.json 只是紀錄，沒有任何入口會把它讀回來套用。"""
    res = _validate_pr(repo, pr, pr_dir, work, now, rules)
    if result_path:
        jsave(result_path, res)
    return res, _apply_result(repo, res, pr_dir, work, now, actions_path)


# ---------- 人工動作 ----------

def b1_running(repo):
    """metrics/de_b1_progress.json 在、而且還沒 finished（讀不懂也當成進行中）。"""
    p = os.path.join(repo, "metrics", "de_b1_progress.json")
    if not os.path.exists(p):
        return False
    try:
        prog = D.read_json(p, "B1 進度檔")
    except D.Fatal:
        return True
    return not isinstance(prog, dict) or prog.get("phase") != "finished"


def human_action(repo, now, action, stage=None, last_round=None, note="", actions_path=None, b1=False,
                 batch_id=None, source_commit=None, work=None):
    """continue［last_round］、redo stage（2-5）、switch-batch（例句管線換批，D0208 R01）。回傳 actions。
    b1：B1 測試指揮程式自己呼叫（命令列不會設）。B1 測試進行中，--last-round 只有它能指定：切批由它負責（D0075 B02）。"""
    if action == "switch-batch":
        return switch_batch(repo, now, batch_id, source_commit, work, note, actions_path)
    tx = Tx(repo, now)
    st = tx.st
    if action == "continue" and last_round is not None and not b1 and b1_running(repo):
        raise Fatal("B1 測試進行中，不能由人指定 --last-round；切批由 de_b1_next.py advance 負責，要恢復請用不帶 --last-round 的 continue")
    note = re.sub(r"\s+", " ", note or "").strip()
    if st.get("open_issue") is not None:
        tx.act["close_issue"], st["open_issue"] = st["open_issue"], None
    if action == "continue":
        if last_round is not None:
            if not (isinstance(last_round, str) and ROUND_RE.match(last_round) and last_round[0] == st["round"][0]):
                raise Fatal(f"--last-round 格式不對，或字母和目前的輪次不同：{last_round!r}")
            if round_no(last_round) < round_no(st["round"]):
                raise Fatal(f"--last-round 不能小於目前的輪次 {st['round']}")
            if st.get("batch") is not None and last_round != st["batch"]["rounds"][-1]:
                raise Fatal(f"例句的批次 {st['batch']['batch_id']} 終點固定是 {st['batch']['rounds'][-1]}，不能改成 {last_round}"
                            "（D0218 S03：批次的每一輪都要有結果才結批；要提早停就讓它停在 stopped）")
            bad = round_problem(repo, last_round)
            if bad:
                raise Fatal(f"--last-round 的輪次檔不能用：{bad}")
            st["last_round"] = last_round
        was = st["status"]
        if was == "done":
            if st.get("batch") is not None:
                raise Fatal(f"例句的批次 {st['batch']['batch_id']} 已經做完：下一批用 switch-batch")
            if round_no(st["last_round"]) <= round_no(st["round"]):
                raise Fatal("已全部完成；要往下做請帶比目前大的 --last-round"
                            + ("（例句的批次做完了：下一批用 switch-batch）" if st.get("batch") is not None else ""))
            start_stage(st, "A", now, new_round=next_round(st["round"]))
        rid = st["round"]
        st["pause_level"] = 0
        st["round_stats"]["timer_from"] = now
        if st["round_stats"]["dispatches"] == 0:                       # 這一輪還沒派過工：從現在起算
            st["round_stats"]["started_at"] = now
        tx.job("人工", "人工動作", f"continue（原狀態 {was}）{note}".strip())
        tx.summary = f"{rid}-{st['stage']} continue"
        bad = dispatch_problem(repo, st, rid)
        if bad:
            stop(tx, *bad, held_pr=st.get("held_pr"))                   # 補上（或修好）再 continue；留著的 PR 不丟（D0221 BC07）
            return tx.commit(actions_path)
        held, st["held_pr"] = st.get("held_pr"), None
        if held is not None:                                            # 留著的 PR 重新驗證；PR 已關就照 wake 恢復（3-6）
            tx.act["revalidate_pr"] = held
        dispatch(tx, "繼續", skip_round=True, skip_daily=True)
        return tx.commit(actions_path)
    if action == "redo":
        if stage not in ("A", "B", "C"):
            raise Fatal("redo 需要 --stage A／B／C")
        if st["stage"] not in ORDER:
            raise Fatal("已全部完成，不能 redo")
        if ORDER.index(stage) > ORDER.index(st["stage"]):
            raise Fatal(f"redo 只能指目前或更前面的階段（現在是 {st['stage']}）")
        if st.get("batch") is not None and not st["round_ctx"].get("max_attempt"):
            raise Fatal(f"例句的 {st['round']} 還沒派過工（換批之後）：用 continue 開跑（D0218 S03）")
        rid, rs = st["round"], st["round_stats"]
        rb, n = f"attempts/{rid}-rollback-{stamp(now)}", 1
        while os.path.lexists(os.path.join(repo, rb)):                 # 同一個時間 redo 兩次：不蓋掉上一次搬走的檔
            n += 1
            rb = f"attempts/{rid}-rollback-{stamp(now)}-{n}"
        moved = 0
        for s in ORDER[ORDER.index(stage):]:
            for rel in stage_files(rid, s):
                if os.path.lexists(os.path.join(repo, rel)):
                    tx.moves.append((rel, f"{rb}/{os.path.basename(rel)}"))
                    moved += 1
            st["round_ctx"].pop(s, None)                               # 下游的值清掉；用過的最大 attempt 不清
            rs["began"][s] = rs["sec"][s] = rs["attempts"][s] = None
            rs["models"].pop(s, None)
        if stage == "A":
            rs.update({"a_tries": [], "a1_band_err": None, "words": None})
        if stage in "AB":
            rs["b"] = {}
        rs["c"] = {}
        held = st.get("held_pr")
        start_stage(st, stage, now)                                    # attempt 接著編、tries 回到 1
        st["pause_level"] = 0
        rs["dispatches"] = 0
        rs["timer_from"] = now
        if held is not None:                                           # 停止時留著的 PR：redo 之後作廢（整個 PR，不分版本）
            tx.act.update({"pr": held, "close_pr": True, "comment": "總管：人工動作 redo，這個 PR 作廢。"})
            tx.append(PRS_FILE, R.csv_lines([[rid, stage, held, "*", "void", now]]), PRS_HEADER)
        tx.job("人工", "人工動作", f"redo {stage}；清出 {moved} 個檔案到 {rb} {note}".strip())
        tx.summary = f"{rid}-{stage} redo"
        bad = dispatch_problem(repo, st, rid, _pending(tx))
        if bad:
            stop(tx, *bad)
        else:
            dispatch(tx, "重作")                                       # 每日上限照常檢查；一輪的次數已歸零
        return tx.commit(actions_path)
    if action == "skip":                                               # D0067 3-2：測試指揮程式呼叫，不開放給人
        if st["status"] != "stopped" or st["round"][0] != "T":
            raise Fatal(f"skip 只能用在停止（stopped）而且是測試（T 開頭）的輪次：現在是 {st['round']} {st['status']}")
        rid, stage, why, held = st["round"], st["stage"], st.get("pause_reason"), st.get("held_pr")
        tx.job("測試", "跳過", f"原輪次 {rid}、階段 {stage}、{why} {note}".strip())
        if held is not None:                                           # 停止時留著的 PR：留言並關掉
            tx.act.update({"pr": held, "close_pr": True, "comment": "總管：測試跳過這一批，這個 PR 作廢。"})
        st.update({"round": st["last_round"], "stage": "done", "status": "done", "stage_started_at": None,
                   "deadline_at": None, "pause_reason": None, "paused_until": None, "held_pr": None,
                   "last_failure_report": None, "last_error_signature": None, "last_fail_class": None})
        tx.act["close_wake_issues"] = True
        tx.summary = f"{rid}-{stage} skip"
        return tx.commit(actions_path)
    raise Fatal(f"不認得的人工動作：{action!r}")


def batch_archive(batch_id):
    """結束的批次存檔的位置（換批時寫；D0232）。"""
    return f"metrics/de_example_batch_{batch_id}.json"


def _history(repo, b):
    """換批時的歷史：{"prior": 已經收下的每一份 F, "failed": 試跑明確失敗的輪}，都照輪號（D0234 M1～M3）。
    之前的批次讀存檔（metrics/de_example_batch_*.json），剛做完的讀 state.batch。每一批都核對：清冊和換批時固定的 sha256 相同、
    輪次和清冊逐輪相同、每一輪都有結果（正式批都是 ok）、之前的批次名對得上。對不上一律 Fatal，什麼都不寫。
    F、輪次檔、清冊的內容與現在的成品，由切輪程式核對。"""
    chain = []
    for bid in b["past_batches"]:
        try:
            old = jload(os.path.join(repo, batch_archive(bid)), f"批次 {bid} 的存檔")["batch"]
            if old["batch_id"] != bid or old["past_batches"] != b["past_batches"][:len(chain)]:
                raise Fatal(f"批次 {bid} 的存檔和批次的順序對不上")
        except (TypeError, KeyError):
            raise Fatal(f"批次 {bid} 的存檔格式不對：{batch_archive(bid)}")
        chain.append(old)
    prior, failed = [], []
    for x in [*chain, b]:
        try:
            bid, mp = x["batch_id"], os.path.join(repo, x["manifest"])
            if not os.path.isfile(mp) or sha256_file(mp) != x["manifest_sha256"]:
                raise Fatal(f"{x['manifest']} 和換批時固定的 sha256 不同（被改過或不見了）")
            rounds = [r["round"] for r in jload(mp, "清冊")["rounds"]]
            if x["rounds"] != rounds or set(x["results"]) != set(rounds):
                raise Fatal(f"批次 {bid} 的輪次 {x['rounds']}、結果 {sorted(x['results'])} 和清冊的 {rounds} 不同（每一輪都要有結果）")
            for r in rounds:
                res = x["results"][r]
                if res["outcome"] == "ok":
                    prior.append({"round": r, "batch_id": bid, "f_sha256": res["f_sha256"]})
                elif res["outcome"] == "failed" and x["mode"] == "trial":
                    failed.append({"round": r, "batch_id": bid})
                else:
                    raise Fatal(f"批次 {bid} 的 {r} 結果是 {res['outcome']!r}，不能換批")
        except (TypeError, KeyError, AttributeError):
            raise Fatal(f"批次 {x.get('batch_id') if isinstance(x, dict) else '？'} 的紀錄格式不對")
    by = lambda p: p["round"]
    return {"prior": sorted(prior, key=by), "failed": sorted(failed, key=by)}


def switch_batch(repo, now, batch_id, source_commit, work, note="", actions_path=None):
    """換到例句管線的一批（D0208 R01、D0232）。順序固定：單字管線做完（W…／done）→ 試跑批 → formal-A1 → formal-A2 → formal-B1。
    條件：state.json 是 done（批次的 done 表示每一輪都有終態；正式批每一輪都是 ok）、B1 測試不在進行中、三份例句的 prompt 都在、
    這一批要寫的檔都還不存在。
    做法：在 work 裡跑 de_example_chunk.py（試跑批用 trial，正式批用 formal 加已收的 F 清單；帶 --source-commit，產生並自我核對），
    再 --verify 重切比一次；把輪次檔與清冊寫進 word/（和 state.json 同一次提交），上一批的紀錄存檔，state 換成這一批的第一輪、A、
    stopped，記批次。之後用 continue 開跑。"""
    tx = Tx(repo, now)
    st = tx.st
    old = st.get("batch")
    if b1_running(repo):
        raise Fatal("B1 測試進行中，不能換批")
    if st["status"] != "done":
        raise Fatal(f"switch-batch 只能在 done 時用（現在是 {st['round']} {st['stage']} {st['status']}）")
    if not isinstance(batch_id, str) or not BATCH_ID_RE.fullmatch(batch_id):
        raise Fatal(f"--batch-id 格式不對：{batch_id!r}")
    if old is None:
        if st["round"][0] != "W":                                      # R01：第一批只能從單字管線做完（W/done）開（D0218 S02）
            raise Fatal(f"第一批只能從單字管線做完的 W/done 換（現在是 {st['round']} {st['status']}）")
        if batch_id in FORMAL_BATCHES:
            raise Fatal(f"第一批是試跑批，不能直接換到正式批 {batch_id}（D0208 R01）")
    else:
        want = next_batch(old)
        if want is None:
            raise Fatal(f"批次 {old['batch_id']} 是最後一批，沒有下一批")
        if batch_id != want:                                           # 順序由程式固定，不能跳級、不能重來（D0232）
            raise Fatal(f"批次 {old['batch_id']} 做完，下一批只能是 {want}（填的是 {batch_id}）")
    if not isinstance(source_commit, str) or not HEX40.fullmatch(source_commit):
        raise Fatal(f"--source-commit 要是 40 碼小寫十六進位（main 的提交）：{source_commit!r}")
    if not work:
        raise Fatal("switch-batch 要給 --work（暫存資料夾）")
    miss = [p for p in EXAMPLE_PROMPTS if not os.path.isfile(os.path.join(repo, p))]
    if miss:
        raise Fatal(f"例句的 prompt 還不在 main 上（第 4 步之前不能開跑）：{miss}")
    out = os.path.join(work, f"batch-{batch_id}")
    if os.path.lexists(out):
        raise Fatal(f"暫存資料夾已經有這一批的產物：{out}")
    os.makedirs(work, exist_ok=True)
    mode = "trial" if old is None else "formal"
    base = [mode, "--repo", repo, "--out-dir", out, f"--batch-id={batch_id}", f"--source-commit={source_commit}"]
    if old is not None:
        arch = batch_archive(old["batch_id"])
        if os.path.lexists(os.path.join(repo, arch)):
            raise Fatal(f"{arch} 已經存在，不覆蓋")
        prior_p = os.path.join(work, f"prior-{batch_id}.json")
        jsave(prior_p, _history(repo, old))
        base.append(f"--prior={prior_p}")
    code, err = run_tool("de_example_chunk.py", base)
    if code != 0:
        raise Fatal(f"切輪失敗（de_example_chunk.py 結束碼 {code}）：{err}")
    code, err = run_tool("de_example_chunk.py", base + ["--verify"])
    if code != 0:
        raise Fatal(f"重切核對失敗（de_example_chunk.py --verify 結束碼 {code}）：{err}")
    names = sorted(os.listdir(out))
    man_name = f"manifest_{batch_id}.json"
    if man_name not in names:
        raise Fatal(f"切輪程式沒有產生清冊 {man_name}")
    man_raw = read_bytes(os.path.join(out, man_name))
    man = R.load_json(os.path.join(out, man_name))
    rounds = [r["round"] for r in man["rounds"]]
    want = sorted([f"{r}.json" for r in rounds] + [man_name])
    if names != want:
        raise Fatal(f"切輪程式的產物和清冊不一致：{names}")
    if man["mode"] != mode:
        raise Fatal(f"清冊的 mode 是 {man['mode']!r}，應該是 {mode}")
    for n in names:
        if os.path.lexists(os.path.join(repo, "word", n)):
            raise Fatal(f"word/{n} 已經存在，不覆蓋")
    for r in rounds:                                                   # 這一批的輪次不能已經有任何產物（D0232）
        left = [rel for s in ORDER for rel in stage_files(r, s) if os.path.lexists(os.path.join(repo, rel))]
        if left:
            raise Fatal(f"{r} 已經有產物 {left[:3]}，不能換批")
    for n in names:
        data = read_bytes(os.path.join(out, n))
        tx.write(f"word/{n}", data, sha256_bytes(data))
    if old is not None:                                                # 換掉 state.batch 之前先存檔（F 的 sha256、每次交付的紀錄）
        data = D.dump_report({"schema_version": 1, "archived_at": now, "batch": old}).encode("utf-8")
        tx.write(arch, data, sha256_bytes(data))
    prev = {k: st[k] for k in ("round", "last_round", "stage", "status", "last_ok_round")}
    st.update({"round": rounds[0], "last_round": rounds[-1], "stage": "A", "status": "stopped", "attempt": 1, "tries": 1,
               "noncount_streak": 0, "timeouts": 0, "last_failure_report": None, "last_error_signature": None,
               "last_fail_class": None, "stage_started_at": None, "deadline_at": None, "pause_level": 2,
               "pause_reason": None, "paused_until": None, "held_pr": None, "round_ctx": {"max_attempt": {}},
               "round_stats": new_round_stats(now), "last_ok_round": None})
    st["batch"] = {"batch_id": batch_id, "kind": "example", "mode": man["mode"], "rounds": rounds,
                   "manifest": f"word/{man_name}", "manifest_sha256": sha256_bytes(man_raw), "source_commit": source_commit,
                   "python": ".".join(map(str, sys.version_info[:3])), "chunker_version": man["chunker"]["version"],
                   "rules_version": man["rules_version"], "switched_at": now, "prev": prev,
                   "past_batches": [] if old is None else [*old["past_batches"], old["batch_id"]],
                   "results": {}, "log": {}}
    note = re.sub(r"\s+", " ", note or "").strip()
    reuse = f"採用試跑 {sum(a['n'] for a in man['adopted'])} 句，" if mode == "formal" else ""
    tx.job("人工", "換批", f"{batch_id}（{man['mode']}）：{rounds[0]}～{rounds[-1]}，{reuse}"
                         f"清冊 sha256 {st['batch']['manifest_sha256'][:12]}，"
                         f"來源 {source_commit[:12]}；用 continue 開跑 {note}".strip())
    tx.summary = f"換批 {batch_id}：{rounds[0]}～{rounds[-1]}"
    return tx.commit(actions_path)


def record_issue(repo, now, number):
    tx = Tx(repo, now)
    tx.st["open_issue"] = number
    tx.summary = f"記錄 Issue #{number}"
    return tx.commit()


def init_state(repo, now, rid, last_round):
    p = os.path.join(repo, "state.json")
    if os.path.lexists(p):
        raise Fatal("state.json 已經存在，不覆寫")
    for x in (rid, last_round):
        if not ROUND_RE.match(x or ""):
            raise Fatal(f"輪次格式不對：{x!r}")
    if kind_of(rid) == "example":                                      # 例句的輪次只能由 switch-batch 進（D0218 S03）
        raise Fatal("init 只給單字管線（W／T）用；例句的批次用 switch-batch")
    if rid[0] != last_round[0] or round_no(last_round) < round_no(rid):
        raise Fatal("--last-round 要和 --round 同字母，而且不能比較小")
    _dt(now)
    jsave(p, new_state(rid, last_round, now))


# ---------- 命令列 ----------

def _main(argv):
    ap = argparse.ArgumentParser(description="德語版總管主流程")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--repo", default=".")
        p.add_argument("--now", required=True)
    p = sub.add_parser("process-pr")
    common(p)
    for x in ("--pr-json", "--pr-dir", "--work", "--result", "--actions"):
        p.add_argument(x, required=True)
    p.add_argument("--rules")
    p = sub.add_parser("human-action")
    common(p)
    p.add_argument("--action", required=True, choices=["continue", "redo", "skip", "switch-batch"])
    p.add_argument("--stage")
    p.add_argument("--last-round")
    p.add_argument("--note")
    p.add_argument("--batch-id")
    p.add_argument("--source-commit")
    p.add_argument("--work")
    p.add_argument("--actions", required=True)
    p = sub.add_parser("record-issue")
    common(p)
    p.add_argument("--number", type=int, required=True)
    p = sub.add_parser("init")
    common(p)
    p.add_argument("--round", required=True)
    p.add_argument("--last-round", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "process-pr":
        res, act = process_pr(a.repo, jload(a.pr_json, "pr.json "), a.pr_dir, a.work, a.now, a.rules, a.actions, a.result)
        print(f"verdict={res['verdict']}", *res["reasons"][:3])
        print("actions:", {k: bool(v) for k, v in act.items() if v})
    elif a.cmd == "human-action":
        act = human_action(a.repo, a.now, a.action, a.stage, a.last_round, a.note, a.actions,
                           batch_id=a.batch_id, source_commit=a.source_commit, work=a.work)
        print("ok", a.action)
    elif a.cmd == "record-issue":
        record_issue(a.repo, a.now, a.number)
    else:
        init_state(a.repo, a.now, a.round, a.last_round)
    return 0


def main(argv=None):
    """外框：用法錯誤、環境錯誤、程式內部錯誤都不出現 traceback；結束碼 2。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        return _main(argv)
    except SystemExit as e:
        return 2 if e.code not in (0, None) else 0
    except Fatal as e:
        print(f"[de_steward] {e}", file=sys.stderr)
        return 2
    except Exception as e:                                           # noqa: BLE001
        print(f"[de_steward] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{str(e)[:200]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
