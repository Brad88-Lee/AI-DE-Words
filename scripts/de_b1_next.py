#!/usr/bin/env python3
"""de_b1_next.py — B1 測試指揮程式（A4 第 ④ 段，規格 D0067 第 3 版第 4、8、9 節）。

  python3 -I scripts/de_b1_next.py start   --repo . --now <時間> --plan <計畫檔> --sample <樣本檔> [--answers <答案檔>]
                                           --actions <路徑> --report <路徑>
  python3 -I scripts/de_b1_next.py advance --repo . --now <時間> --plan <計畫檔> --sample <樣本檔> [--answers <答案檔>]
                                           [--finalists V3,V6｜none] [--resume] --actions <路徑> --report <路徑>

不自己改 state.json，只呼叫總管的入口（init、human_action 的 continue、skip）；不直接呼叫 gh。
一次 advance 最多呼叫總管一次。--report 的 did 是 false 表示沒事（不寫 actions.json）；true 時外面跑 de_finish.py。
外面怎麼串（A5 照做）：每次總管的 de_finish.py 之後、每小時的時鐘之後叫 advance；did 是 true 就跑 de_finish.py，
結束碼 0 或 1（已推送）可以再叫下一次 advance；結束碼 2（沒推送）就停，工作目錄丟棄，等下一次觸發；一次觸發最多連叫 3 次。

結束碼：0＝完成（含沒事）；2＝用法、環境錯誤，或資料對不上（什麼都不改，外面不提交、工作目錄丟棄）。
收批、算分時資料被動過（sha256 不符、重跑檢查不是 PASS）不是錯誤碼：測試停下來（halted），結束碼 0，提交進度檔。

進度檔 metrics/de_b1_progress.json 是公開的：只有白名單裡的欄位（8-1），寫出前一律過濾。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import de_b1_plan as P         # noqa: E402
import de_b1_report as RP      # noqa: E402
import de_steward as S         # noqa: E402

PROGRESS = RP.PROGRESS
PROGRESS_MD = "metrics/de_b1_progress.md"
REPORT_MD, REPORT_JSON = "metrics/de_b1_report.md", "metrics/de_b1_report.json"
TOP_KEYS = ("plan_sha256", "sample_sha256", "phase", "current", "halted", "halt_reason", "void_streak", "finalists", "batches")
BATCH_KEYS = ("id", "step", "pass", "variant", "rounds", "rerun_of", "status", "collected", "commit", "stop", "snapshot")
STOP_KEYS = ("round", "stage", "reason")
SNAP_KEYS = ("dispatch", "timeouts", "pauses", "attempts", "began", "sec", "a_tries")
PHASES = ("step1", "rank_wait", "step2", "finished")
ZERO_REASONS = ("a_file_error", "a_report_error", "a_placeholder_over", "a_norm_refused", "b_fail_limit",
                "c_structure_limit", "c_rescue_failed", "c_rescue_over", "noncount_limit", "round_dispatch_limit")
STATUS_ZH = {"pending": "還沒跑", "running": "進行中", "done": "跑完", "zero": "被跳過（記 0 分）", "void": "被跳過（要補跑）"}
DOUBTS, PENDING, EMOJI = "word_log/de_doubts.jsonl", "word_log/de_pending.jsonl", "de_used_emoji.txt"
Fatal = S.Fatal


# ---------- 進度檔 ----------

def public_progress(prog):
    """只留白名單裡的欄位（8-1）。程式裡只用這些欄位，多的鍵寫出前一定被丟掉。"""
    out = {k: prog.get(k) for k in TOP_KEYS if k != "batches"}
    out["batches"] = []
    for b in prog["batches"]:
        d = {k: b.get(k) for k in BATCH_KEYS}
        d["stop"] = None if not b.get("stop") else {k: b["stop"].get(k) for k in STOP_KEYS}
        d["snapshot"] = None if not b.get("snapshot") else {k: b["snapshot"].get(k) for k in SNAP_KEYS if k in b["snapshot"]}
        out["batches"].append(d)
    return out


def check_progress(prog):
    if not isinstance(prog, dict) or any(k not in prog for k in TOP_KEYS):
        raise Fatal("進度檔的欄位不齊")
    if prog["phase"] not in PHASES or not isinstance(prog["batches"], list):
        raise Fatal("進度檔的 phase 或 batches 不合法")
    for b in prog["batches"]:
        if not isinstance(b, dict) or any(k not in b for k in BATCH_KEYS) or b["status"] not in STATUS_ZH:
            raise Fatal("進度檔的批欄位不齊或 status 不認得")
    return prog


def load_progress(repo):
    p = os.path.join(repo, PROGRESS)
    if not os.path.isfile(p):
        return None
    try:
        return check_progress(S.jload(p, "進度檔"))
    except S.Fatal:
        raise
    except Exception as e:                                          # noqa: BLE001
        raise Fatal(f"進度檔讀不了：{str(e)[:120]}")


def render_progress_md(prog):
    out = ["# B1 測試進度", "", f"- 狀態：{prog['phase']}" + ("（**停下來等人**：" + str(prog["halt_reason"]) + "）" if prog["halted"] else ""),
           f"- 目前這一批：{prog['current'] or '無'}",
           "- 進第二步的名單：" + ("尚未決定" if prog["finalists"] is None else (", ".join(prog["finalists"]) or "無")), "",
           "| 批 | 步 | 遍 | 做法 | 輪次 | 狀態 | 已收 | 補跑自 |", "|---|---|---|---|---|---|---|---|"]
    for b in prog["batches"]:
        out.append(f"| {b['id']} | {b['step']} | {b['pass']} | {b['variant']} | {b['rounds'][0]}～{b['rounds'][-1]} | "
                   f"{STATUS_ZH[b['status']]} | {'是' if b['collected'] else '否'} | {b['rerun_of'] or ''} |")
    out += ["", "> 測試進行中只列流程；分數、名次等全部跑完才公開。", ""]
    return "\n".join(out)


def write_progress(repo, prog):
    pub = public_progress(prog)
    S.jsave(os.path.join(repo, PROGRESS), pub)
    S.write_bytes(os.path.join(repo, PROGRESS_MD), render_progress_md(pub).encode("utf-8"))


# ---------- 小工具 ----------

def sha_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def head(repo):
    r = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True)
    if r.returncode != 0:
        raise Fatal("讀不到 git 的 HEAD（要有完整歷史的檢出）")
    return r.stdout.strip()


def last_round_no(prog):
    return max((S.round_no(r) for b in prog["batches"] for r in b["rounds"]), default=0)


def batch_by_id(prog, bid):
    return next((b for b in prog["batches"] if b["id"] == bid), None)


def parse_finalists(text, plan):
    """--finalists 的格式（4-6）。回傳名單（可以是空的）。"""
    if text == "none":
        return []
    names = [x.strip() for x in text.split(",")]
    skip = {v["id"] for v in plan["variants"] if v.get("skip")}
    known = {v["id"] for v in plan["variants"]}
    if "" in names or len(set(names)) != len(names):
        raise Fatal(f"--finalists 不能有空的或重複的代號：{text!r}")
    for n in names:
        if n not in known:
            raise Fatal(f"--finalists 的 {n} 不在計畫檔裡")
        if n in skip:
            raise Fatal(f"--finalists 的 {n} 標了跳過")
    if len(names) > plan["step2"]["finalists_max"]:
        raise Fatal(f"--finalists 超過上限 {plan['step2']['finalists_max']} 個")
    return names


def check_inputs(plan_path, sample_path, answers_path, prog=None):
    try:
        plan = P.load_plan(plan_path)
        errs = P.check_plan(plan) + P.check_files(plan, sample_path, answers_path)
    except P.Fatal as e:
        raise Fatal(str(e))
    if errs:
        raise Fatal("計畫檔或資料檔不合格：" + "；".join(errs))
    if prog is not None:
        if sha_file(plan_path) != prog["plan_sha256"]:
            raise Fatal("計畫檔的 sha256 和進度檔鎖定的不同")
        if sha_file(sample_path) != prog["sample_sha256"]:
            raise Fatal("樣本檔的 sha256 和進度檔鎖定的不同")
    return plan


def new_batches(plan, prog, step, ids, **kw):
    """排批、產生輪次檔（寫進 word/）。回傳批；批的初始欄位補齊到進度檔的格式。"""
    parsed = P.read_sample(kw.pop("sample_path"))
    batches, specs = P.make_batches(plan, step, ids, last_round_no(prog) + 1, len(prog["batches"]) + 1, **kw)
    return batches, specs, parsed


def blank_batch(b):
    d = {k: b.get(k) for k in BATCH_KEYS}
    d.update(status="pending", collected=False, commit=None, stop=None, snapshot=None)
    return d


# ---------- 通知與動作檔 ----------

def notice(title, body, labels=()):
    return {"title": title, "body": body, "labels": list(labels)}


def finish_actions(act, repo, msg, note=None):
    """完整的動作檔（8-3）：呼叫了總管就用總管的那一份，沒呼叫就用 new_actions()。只記一個通知編號。"""
    act = act if act is not None else S.new_actions()
    if note is not None:
        if act.get("open_issue"):
            return act, True                                        # 總管自己已經開了通知：我的那一則不發
        old = S.load_state(repo).get("open_issue")
        if old is not None and not act.get("close_issue"):
            act["close_issue"] = old
        act["open_issue"] = {"title": S.plain(note["title"]), "body": S.plain(note["body"]), "labels": note["labels"]}
    if not act.get("commit_message"):
        act["commit_message"] = S.plain(msg)
    return act, False


# ---------- start ----------

def start(repo, now, plan_path, sample_path, answers_path, actions_path):
    plan = check_inputs(plan_path, sample_path, answers_path)
    if answers_path and sha_file(answers_path) != plan["answers_sha256"]:
        raise Fatal("答案檔的 sha256 和計畫檔的不同")
    bad = []
    if os.path.lexists(os.path.join(repo, "state.json")):
        bad.append("state.json 已經存在")
    if os.path.isdir(os.path.join(repo, S.TX_DIR)):
        bad.append(f"{S.TX_DIR}/ 還在")
    if os.path.lexists(os.path.join(repo, PROGRESS)):
        bad.append("進度檔已經存在")
    wd = os.path.join(repo, "word")
    if os.path.isdir(wd) and any(re.match(r"^[WT]\d{4}.*\.json$", f) for f in os.listdir(wd)):
        bad.append("word/ 底下已經有 W 或 T 開頭的輪次檔或輸出（測試要在正式輪次之前跑）")
    em = os.path.join(repo, EMOJI)
    if os.path.exists(em) and os.path.getsize(em) > 0:
        bad.append(f"{EMOJI} 不是空的")
    for f in ("de_paradigm.json", "de_word_index.json"):
        if not os.path.isfile(os.path.join(repo, f)):
            bad.append(f"缺 {f}")
    if bad:
        raise Fatal("不能開始：" + "；".join(bad))
    ids = P.active_variants(plan)
    prog = {"plan_sha256": sha_file(plan_path), "sample_sha256": sha_file(sample_path), "phase": "step1", "current": None,
            "halted": False, "halt_reason": None, "void_streak": 0, "finalists": None, "batches": []}
    batches, specs, parsed = new_batches(plan, prog, 1, ids, sample_path=sample_path)
    prog["batches"] = [blank_batch(b) for b in batches]
    first = prog["batches"][0]
    first["status"], prog["current"] = "running", first["id"]
    made = []
    try:
        P.write_round_files(repo, specs, parsed)
        made += [os.path.join(repo, "word", f"{s['round']}.json") for s in specs]
        if not os.path.exists(em):
            S.write_bytes(em, b"")
            made.append(em)
        write_progress(repo, prog)
        made += [os.path.join(repo, PROGRESS), os.path.join(repo, PROGRESS_MD)]
        S.init_state(repo, now, first["rounds"][0], first["rounds"][-1])
        made.append(os.path.join(repo, "state.json"))
        act = S.human_action(repo, now, "continue", note="[b1]", actions_path=actions_path)
        act["commit_message"] = S.plain("B1：開始測試（第一批 " + first["id"] + "）")
        S.emit(act, actions_path)
    except BaseException:
        for p in made:                                              # 失敗時還原：外面本來就會丟棄工作目錄，這裡只是不留殘局
            if os.path.lexists(p):
                os.remove(p)
        raise
    return {"did": True, "event": "start", "steward": "continue", "batch": first["id"]}


# ---------- advance ----------

class Decision:
    """一次 advance 在記憶體裡累積的變更：全部算好之後才動檔（先呼叫總管，再寫自己的檔）。"""

    def __init__(self, repo):
        self.repo = repo
        self.remove, self.truncate = [], []
        self.steward = None                                         # ("continue", last_round) 或 ("skip", None)
        self.note = None
        self.msg = "B1：更新進度"
        self.event = "none"
        self.reports = None
        self.new_rounds = None                                      # (specs, parsed)
        self.dirty = False


def classify(reason):
    return "zero" if reason in ZERO_REASONS else "void"


def snapshot_of(st):
    rs = st.get("round_stats") or {}
    return {k: rs.get(k) for k in SNAP_KEYS}


def registered_paths(repo, rounds):
    rows = RP.read_csv(os.path.join(repo, "metrics", "de_files.csv"))
    out, sha = [], {}
    for r in rows:
        sha[r["file"]] = r["sha256"]                                # 最後一筆
    for r in rows:
        if r["round"] in rounds and r["file"] not in out:
            out.append(r["file"])
    return [(p, sha[p]) for p in out]


def collect(repo, prog, batch, d):
    """4-4：核對、記錄、把輸出從 main 移走（移檔排進 d，由呼叫的人在最後執行）。"""
    for rel, sha in registered_paths(repo, set(batch["rounds"])):
        p = os.path.join(repo, rel)
        if not os.path.isfile(p):
            raise RP.DataBad(f"{rel} 在 de_files.csv 有登記，工作目錄裡卻沒有")
        if sha_file(p) != sha:
            raise RP.DataBad(f"{rel} 的 sha256 和 de_files.csv 登記的不同")
    if batch["status"] == "running":
        batch["status"] = "done"
    batch["commit"], batch["collected"] = head(repo), True
    prog["void_streak"] = prog["void_streak"] + 1 if batch["status"] == "void" else 0
    prog["current"] = None
    for r in batch["rounds"]:
        for suffix in "ABCPF":
            d.remove.append(f"word/{r}{suffix}.json")
        d.remove += [f"word_log/{f}" for f in _listdir(repo, "word_log") if f.startswith(r)]
        d.remove += [f"attempts/{f}" for f in _listdir(repo, "attempts") if f.startswith(r)]
    d.truncate += [EMOJI, DOUBTS, PENDING]
    d.dirty = True


def _listdir(repo, rel):
    p = os.path.join(repo, rel)
    return sorted(os.listdir(p)) if os.path.isdir(p) else []


def step_complete(plan, prog, step):
    bs = [b for b in prog["batches"] if b["step"] == step]
    if not bs or any(not b["collected"] for b in bs):
        return False
    return not any(needs_rerun(plan, prog, b) for b in bs)


def needs_rerun(plan, prog, b):
    if b["status"] != "void" or b.get("rerun_of"):
        return False
    return sum(1 for x in prog["batches"] if x.get("rerun_of") == b["id"]) < plan["rerun_void"]


def run_batch(prog, batch, d):
    batch["status"], prog["current"] = "running", batch["id"]
    d.steward = ("continue", batch["rounds"][-1])
    d.dirty = True


def check_finalists_timing(plan, prog, finalists_arg):
    """--finalists 只在第一步的批全部收完之後才收（4-6）。已經決定之後再給：忽略。"""
    if finalists_arg is not None and prog["finalists"] is None and not step_complete(plan, prog, 1):
        raise Fatal("第一步還有批沒收完，現在不能給 --finalists")


def decide(env_args, plan, prog, finalists_arg, d):
    """4-5：依序看，做第一個符合的。回傳 None（做完了）。"""
    repo = env_args["repo"]
    check_finalists_timing(plan, prog, finalists_arg)
    if prog["void_streak"] >= 2:
        return halt(prog, d, "連續 2 批被跳過要補跑（多半是系統性的問題）")
    step = {"step1": 1, "step2": 2}.get(prog["phase"])
    if step:
        nxt = next((b for b in prog["batches"] if b["step"] == step and b["status"] == "pending"), None)
        if nxt:
            return run_batch(prog, nxt, d)
        orig = next((b for b in prog["batches"] if b["step"] == step and needs_rerun(plan, prog, b)), None)
        if orig:
            bs, specs, parsed = new_batches(plan, prog, step, [orig["variant"]], sample_path=env_args["sample"], passes=1,
                                            rerun_of=orig["id"], pass_no=orig["pass"])
            for b in bs:
                prog["batches"].append(blank_batch(b))
            d.new_rounds = (specs, parsed)
            return run_batch(prog, prog["batches"][-1], d)
    if prog["phase"] in ("step1", "rank_wait") and step_complete(plan, prog, 1):
        return decide_finalists(env_args, plan, prog, finalists_arg, d)
    if prog["phase"] == "step2" and step_complete(plan, prog, 2):
        return finish(env_args, plan, prog, d)
    return None


def decide_finalists(env_args, plan, prog, finalists_arg, d):
    repo = env_args["repo"]
    if prog["finalists"] is not None:
        return None
    if finalists_arg is not None:
        names = finalists_arg
    elif env_args["answers"]:
        env = RP.Env.load(repo, plan, env_args["sample"], env_args["answers"])
        try:
            names = RP.step_result(env, prog, 1)["finalists"]
        finally:
            env.close()
    else:
        if prog["phase"] == "rank_wait":
            return None
        prog["phase"] = "rank_wait"
        d.note = notice("[B1] 第一步完成，等排名", "第一步全部跑完，這個環境沒有答案檔。請在私有端跑 de_b1_report.py report 取得名單，"
                        "再用 advance --finalists 帶進來。", [])
        d.msg, d.event, d.dirty = "B1：第一步完成，等排名", "rank_wait", True
        return None
    prog["finalists"] = names
    d.dirty = True
    if not names:
        return finish(env_args, plan, prog, d)
    bs, specs, parsed = new_batches(plan, prog, 2, names, sample_path=env_args["sample"])
    for b in bs:
        prog["batches"].append(blank_batch(b))
    d.new_rounds = (specs, parsed)
    prog["phase"] = "step2"
    d.note = notice("[B1] 第一步完成", "進第二步的做法：" + ", ".join(names), [])
    d.msg, d.event = "B1：第一步完成，進第二步", "step1_done"
    return run_batch(prog, next(b for b in prog["batches"] if b["step"] == 2 and b["status"] == "pending"), d)


def finish(env_args, plan, prog, d):
    """5：收尾。state.json 留著；有答案就寫完整報告，沒有答案只寫不需要答案的部分。"""
    prog["phase"], prog["current"] = "finished", None
    d.truncate.append(EMOJI)
    d.note = notice("[B1] 全部完成", "測試全部跑完，報告在 metrics/de_b1_report.md。", [])
    d.msg, d.event, d.dirty = "B1：全部完成", "finished", True
    d.reports = report_files("full" if env_args["answers"] else "light", plan, prog, env_args)   # 先在記憶體算好：讀回失敗走 halt_out
    return None


def halt(prog, d, reason):
    prog["halted"], prog["halt_reason"] = True, reason
    d.note = notice("[B1] 測試停下來", f"原因：{reason}。處理之後用 advance --resume 接著做。", ["needs-human"])
    d.msg, d.event, d.dirty = "B1：測試停下來", "halted", True
    d.steward = None
    return None


def light_report(env_args, plan, prog):
    """沒有答案檔時的收尾報告：只有不需要答案的流程數字。"""
    repo = env_args["repo"]
    rows = {r["round"]: r for r in RP.read_csv(os.path.join(repo, "metrics", "de_rounds.csv"))}
    out = {"plan_sha256": prog["plan_sha256"], "sample_sha256": prog["sample_sha256"], "phase": prog["phase"],
           "finalists": prog["finalists"], "note": "沒有答案檔：沒有分數與名次", "batches": []}
    for b in prog["batches"]:
        rs = [rows[r] for r in b["rounds"] if r in rows]
        out["batches"].append({"id": b["id"], "step": b["step"], "pass": b["pass"], "variant": b["variant"], "rounds": b["rounds"],
                               "status": b["status"], "rerun_of": b["rerun_of"],
                               "dispatch": [sum(RP.num(r.get(f"dispatch_{c}"), int) or 0 for r in rs) for c in "ABC"],
                               "sec": [sum(RP.num(r.get(f"sec_{c}")) or 0 for r in rs) for c in "ABC"]})
    md = ["# B1 測試報告（沒有答案檔）", "", "沒有分數與名次；在私有端跑 `de_b1_report.py report` 補出完整報告。", "",
          "| 批 | 做法 | 步 | 狀態 | 派工 A/B/C | 秒數 A/B/C |", "|---|---|---|---|---|---|"]
    md += [f"| {b['id']} | {b['variant']} | {b['step']} | {STATUS_ZH[b['status']]} | {'/'.join(map(str, b['dispatch']))} | "
           f"{'/'.join(f'{x:.0f}' for x in b['sec'])} |" for b in out["batches"]]
    return "\n".join(md) + "\n", out


def advance(repo, now, plan_path, sample_path, answers_path, finalists_text, resume, actions_path):
    if os.path.isdir(os.path.join(repo, S.TX_DIR)):
        raise Fatal(f"{S.TX_DIR}/ 還在：上一次寫入被中斷，請丟棄這個工作目錄")
    prog = load_progress(repo)
    if prog is None or prog["phase"] == "finished":
        return {"did": False, "event": "none"}
    plan = check_inputs(plan_path, sample_path, answers_path, prog)
    if answers_path and sha_file(answers_path) != plan["answers_sha256"]:
        raise Fatal("答案檔的 sha256 和計畫檔的不同")
    # 名單已經決定之後再給 --finalists：忽略，不解析（4-6；D0075 B10）
    finalists_arg = parse_finalists(finalists_text, plan) if finalists_text is not None and prog["finalists"] is None else None
    env_args = {"repo": repo, "sample": sample_path, "answers": answers_path, "now": now}
    d = Decision(repo)
    if prog["halted"]:
        if not resume:
            return {"did": False, "event": "halted"}
        prog["halted"], prog["halt_reason"], prog["void_streak"] = False, None, 0
        d.dirty, d.event = True, "resume"
        d.msg = "B1：恢復測試"
    try:
        cur = batch_by_id(prog, prog["current"]) if prog["current"] else None
        if cur is not None and not cur["collected"]:
            st = S.load_state(repo)
            if st["round"] not in cur["rounds"] or st["last_round"] != cur["rounds"][-1]:
                raise RP.DataBad(f"state.json 是 {st['round']} {st['status']}（做到 {st['last_round']}），"
                                 f"進度檔的目前批是 {cur['id']}（{cur['rounds'][0]}～{cur['rounds'][-1]}）")
            if st["status"] in ("waiting", "paused"):
                check_finalists_timing(plan, prog, finalists_arg)
                return _out(repo, d, prog, actions_path, None, plan, env_args)
            if st["status"] == "stopped":
                check_finalists_timing(plan, prog, finalists_arg)
                reason = st.get("pause_reason") or "unknown"
                cur["status"] = classify(reason)
                cur["stop"] = {"round": st["round"], "stage": st["stage"], "reason": reason}
                cur["snapshot"] = snapshot_of(st)
                d.steward = ("skip", None)
                d.note = notice(f"[B1] 做法被跳過 {cur['id']}", f"{cur['variant']}（{cur['id']}）在 {st['round']} 階段 {st['stage']} "
                                f"停止（{reason}），記為「{STATUS_ZH[cur['status']]}」。", [])
                d.msg, d.event, d.dirty = f"B1：跳過 {cur['id']}", "skipped", True
                return _out(repo, d, prog, actions_path, "skip", plan, env_args)
            if st["status"] == "done" and st["round"] == cur["rounds"][-1]:
                collect(repo, prog, cur, d)
                d.event, d.msg = "collected", f"B1：收批 {cur['id']}"
            else:
                raise RP.DataBad(f"state.json 是 {st['round']} {st['status']}，進度檔的目前批是 {cur['id']}（還沒做到 {cur['rounds'][-1]}）")
        decide(env_args, plan, prog, finalists_arg, d)
    except RP.DataBad as e:
        return halt_out(repo, load_progress(repo), e, actions_path, plan, env_args)
    return _out(repo, d, prog, actions_path, None, plan, env_args)


def halt_out(repo, prog, err, actions_path, plan, env_args):
    """收批或算分時資料被動過：測試停下來（9-4）。檔都還沒動，只提交進度檔。"""
    d = Decision(repo)
    halt(prog, d, f"資料對不上：{err}")
    return _out(repo, d, prog, actions_path, None, plan, env_args, halting=True)


def _out(repo, d, prog, actions_path, called, plan, env_args, halting=False):
    """全部算好了：先呼叫總管（它自己是一次完整的交易），再動自己的檔，最後寫動作檔。"""
    if not d.dirty and d.steward is None and d.note is None:
        return {"did": False, "event": d.event}
    act = None
    if d.steward and not halting:
        kind, last = d.steward
        if d.new_rounds:
            P.write_round_files(repo, *d.new_rounds)
        if kind == "skip":
            act = S.human_action(repo, env_args["now"], "skip", note="[b1]", actions_path=None)
        else:
            act = S.human_action(repo, env_args["now"], "continue", last_round=last, note="[b1]", actions_path=None, b1=True)
    elif d.new_rounds:
        P.write_round_files(repo, *d.new_rounds)
    for rel in d.remove:
        p = os.path.join(repo, rel)
        if os.path.isdir(p):
            _rmtree(p)
        elif os.path.lexists(p):
            os.remove(p)
    for rel in dict.fromkeys(d.truncate):
        p = os.path.join(repo, rel)
        if os.path.exists(p) or rel == EMOJI:
            S.write_bytes(p, b"")
    if d.reports:
        _write_reports(repo, d.reports)
    write_progress(repo, prog)
    act, dropped = finish_actions(act, repo, d.msg, d.note)
    S.emit(act, actions_path)
    return {"did": True, "event": d.event, "steward": called or (d.steward[0] if d.steward and not halting else None),
            "notice": None if d.note is None or dropped else d.note["title"], "notice_dropped": dropped}


def _rmtree(p):
    shutil.rmtree(p, ignore_errors=True)


def _write_reports(repo, files):
    for rel, data in files.items():
        S.write_bytes(os.path.join(repo, rel), data)


def report_files(kind, plan, prog, env_args):
    """收尾報告的內容（{路徑: bytes}）。在任何檔被動之前算好（4-4、9-4）：讀回、sha256、重跑檢查不過就丟 DataBad。"""
    if kind == "full":
        env = RP.Env.load(env_args["repo"], plan, env_args["sample"], env_args["answers"])
        try:
            rep = RP.build_report(env, prog)
        finally:
            env.close()
        return {REPORT_JSON: (json.dumps(rep, ensure_ascii=False, indent=1, allow_nan=False) + "\n").encode("utf-8"),
                REPORT_MD: RP.render_md(rep).encode("utf-8")}
    md, js = light_report(env_args, plan, prog)
    return {REPORT_JSON: (json.dumps(js, ensure_ascii=False, indent=1) + "\n").encode("utf-8"), REPORT_MD: md.encode("utf-8")}


# ---------- 命令列 ----------

def _main(argv):
    ap = argparse.ArgumentParser(description="B1 測試指揮程式")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("start", "advance"):
        p = sub.add_parser(name)
        p.add_argument("--repo", default=".")
        p.add_argument("--now", required=True)
        p.add_argument("--plan", required=True)
        p.add_argument("--sample", required=True)
        p.add_argument("--answers")
        p.add_argument("--actions", required=True)
        p.add_argument("--report", required=True)
        if name == "advance":
            p.add_argument("--finalists")
            p.add_argument("--resume", action="store_true")
    a = ap.parse_args(argv)
    S._dt(a.now)
    if a.cmd == "start":
        res = start(a.repo, a.now, a.plan, a.sample, a.answers, a.actions)
    else:
        res = advance(a.repo, a.now, a.plan, a.sample, a.answers, a.finalists, a.resume, a.actions)
    res["exit"] = 0
    S.jsave(a.report, res)
    print(json.dumps(res, ensure_ascii=False))
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        return _main(argv)
    except SystemExit as e:
        return 2 if e.code not in (0, None) else 0
    except (Fatal, RP.Fatal, P.Fatal) as e:
        print(f"[de_b1_next] {e}", file=sys.stderr)
        return 2
    except RP.DataBad as e:
        print(f"[de_b1_next] 資料對不上：{e}", file=sys.stderr)
        return 2
    except Exception as e:                                           # noqa: BLE001
        print(f"[de_b1_next] 內部錯誤（程式有 bug，請回報）：{type(e).__name__}：{str(e)[:200]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
