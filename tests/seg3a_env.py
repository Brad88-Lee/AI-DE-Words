#!/usr/bin/env python3
"""第 ③a 段測試共用的架子（D0041 5-1）：一個暫存資料夾當 repo（main 的工作目錄）、一個當 PR 檢出資料夾、一個當暫存產物。
模擬「交付 → 驗證 → 套用」：分開呼叫 process_pr 的兩個內部步驟（_validate_pr、_apply_result），方便在中間看結果或動手腳。test_de_steward.py、regen_segment3a.py、run_segment3a.py 共用。

- 基準：T9001（18 字，第 ② 段的基準檔）與 T9002（3 字，fixtures/seg3a/，只給「兩輪」的測試用）。
- 壞的交付一律用程式從正確的檔改出來，不另存壞檔。
- 決定檔的 p_check_id 由這裡照 main 上的 P_check 填（模擬 C 照抄第一行），所以不受規則檔、輪次檔數目影響。
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
import de_check_word as D   # noqa: E402,F401（測試檔經由這裡取用）
import de_round as R        # noqa: E402,F401
import de_steward as S      # noqa: E402

FIX = os.path.join(HERE, "fixtures")
FIX3 = os.path.join(FIX, "seg3a")
PARADIGM = os.environ.get("DE_PARADIGM", os.path.join(HERE, "..", "de_paradigm.json"))
T0 = "2026-11-23T09:00:00+08:00"
AGENT = {"A": "claude", "B": "codex", "C": "claude"}
MODEL = {"A": "claude-sonnet-5-5", "B": "gpt-6", "C": "claude-opus-5-5"}


def fixture(rid, name):
    """基準檔的位置：T9001 在 fixtures/（輪次檔在 fixtures/word/），其餘在 fixtures/seg3a/。"""
    if rid == "T9001":
        return os.path.join(FIX, "word", name) if name == "T9001.json" else os.path.join(FIX, name)
    return os.path.join(FIX3, name)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def jread(path):
    return json.loads(read(path))


def a_lines(rid="T9001"):
    """正確的 A（一字一行）拆成 [每個字的那一行]，方便改壞或截斷。"""
    return [json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in jread(fixture(rid, f"{rid}A.json"))]


def a_text(lines):
    return "[\n" + ",\n".join(lines) + "\n]\n"


def bad_entry(line, how="topics"):
    """把一個字改成有內容 ERROR 的樣子（預設：刪掉必有的 topics）。"""
    e = json.loads(line)
    if how == "topics":
        del e["topics"]
    elif how == "senses":
        e["senses"] = []
    return json.dumps(e, ensure_ascii=False, separators=(",", ":"))


def report(rid, stage, attempt, agent=None, gate="PASS", block=True, model=None, output=None, extra=""):
    t = (f"ROUND: {rid}\nSTAGE: {stage}\nAGENT: {agent or AGENT[stage]}\nATTEMPT: {attempt}\n"
         f"OUTPUT: {output or f'word/{rid}{stage}.json'}\nGATE-{stage}: {gate}\nMODEL: {model or MODEL[stage]}\n"
         f"REPORTED_AT: 2026-11-23T10:00:00+08:00\n{extra}---\n完成。\n")
    if stage == "A" and block:
        if block is True:
            block = read(fixture(rid, f"{rid}A_done.md")).split("```json\n", 1)[1].split("\n```", 1)[0]
        t += "\n```json\n" + block + "\n```\n"
    return t


class Env:
    """repo（main 的工作目錄）＋ pr（PR head 的檔案）＋ work（驗證的暫存產物）。時間由 self.now 管，tick() 往後撥。"""

    def __init__(self, rounds=("T9001",), last_round=None, start=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.repo, self.pr, self.work = (os.path.join(self.root, x) for x in ("repo", "pr", "work"))
        for d in ("word", "word_log", "metrics", "attempts"):
            os.makedirs(os.path.join(self.repo, d))
        os.makedirs(self.pr)
        os.makedirs(self.work)
        for rid in rounds:
            shutil.copy(fixture(rid, f"{rid}.json"), os.path.join(self.repo, "word", f"{rid}.json"))
        shutil.copy(os.path.join(FIX, "de_word_index.json"), os.path.join(self.repo, "de_word_index.json"))
        shutil.copy(os.path.join(FIX, "de_used_emoji.txt"), os.path.join(self.repo, "de_used_emoji.txt"))
        shutil.copy(PARADIGM, os.path.join(self.repo, "de_paradigm.json"))
        with open(os.path.join(self.repo, "jobs.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("# jobs\n")
        self.now = T0
        self.pr_no = 100
        self.rules = None
        self.res = self.act = None
        S.init_state(self.repo, self.now, rounds[0], last_round or rounds[-1])
        if start:
            self.human("continue")

    def close(self):
        self.tmp.cleanup()

    # --- 時間與狀態 ---
    def tick(self, minutes=10):
        self.now = (S._dt(self.now) + S.timedelta(minutes=minutes)).isoformat(timespec="seconds")
        return self.now

    def state(self):
        return jread(os.path.join(self.repo, "state.json"))

    def set_state(self, **kw):
        st = self.state()
        st.update(kw)
        S.jsave(os.path.join(self.repo, "state.json"), st)

    def path(self, rel):
        return os.path.join(self.repo, rel)

    def exists(self, rel):
        return os.path.exists(self.path(rel))

    def text(self, rel):
        return read(self.path(rel))

    def jobs(self):
        return self.text("jobs.md")

    def snapshot(self):
        """工作目錄每個檔的 sha256（比「沒有任何變化」用）。"""
        out = {}
        for base, _, names in os.walk(self.repo):
            for n in names:
                p = os.path.join(base, n)
                out[os.path.relpath(p, self.repo)] = S.sha256_file(p)
        return out

    # --- 正確的交付 ---
    def good(self, stage, rid=None, attempt=None):
        """回傳 (輸出檔內容, 回報檔內容)。C 的 p_check_id 照 main 上的 P_check 填。"""
        st = self.state()
        rid = rid or st["round"]
        attempt = st["attempt"] if attempt is None else attempt
        if stage == "A":
            out = a_text(a_lines(rid))
        elif stage == "B":
            out = read(fixture(rid, f"{rid}B.json"))
        else:
            c = jread(fixture(rid, f"{rid}C.json"))
            pc = self.path(f"word_log/{rid}P_check.json")
            if os.path.exists(pc):
                c["p_check_id"] = jread(pc)["p_check_id"]
            out = json.dumps(c, ensure_ascii=False, indent=1) + "\n"
        return out, report(rid, stage, attempt)

    # --- 交付、驗證、套用 ---
    def put(self, files):
        """把 {相對路徑: 內容（str、bytes，或 None＝不放）} 寫進 PR 檢出資料夾（先清空）。"""
        shutil.rmtree(self.pr)
        os.makedirs(self.pr)
        for rel, data in files.items():
            if data is None:
                continue
            p = os.path.join(self.pr, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data.encode("utf-8") if isinstance(data, str) else data)

    def validate(self, files, head_repo="o/r", extra_files=(), listed=None):
        """files：{相對路徑: 內容}。listed：pr.json 的 files（預設＝有放的檔＋extra_files）。回傳 result。"""
        self.put(files)
        self.pr_no += 1
        names = listed if listed is not None else [k for k, v in files.items() if v is not None] + list(extra_files)
        self.pr_json = {"number": self.pr_no, "head_repo": head_repo, "base_repo": "o/r",
                        "head_sha": f"{self.pr_no:08x}" * 5, "files": names}
        self.res = S._validate_pr(self.repo, self.pr_json, self.pr, self.work, self.now, self.rules)
        return self.res

    def apply(self, res=None):
        self.act = S._apply_result(self.repo, res or self.res, self.pr, self.work, self.now)
        return self.act

    def deliver(self, stage, out="good", rep="good", rid=None, attempt=None, apply=True, **kw):
        """交付一次。out、rep：'good'＝正確的檔；None＝不放；其他＝照給的內容。回傳 result（apply=True 時已套用）。"""
        st = self.state()
        rid = rid or st["round"]
        g_out, g_rep = self.good(stage, rid, attempt)
        out_rel, rep_rel = S.paths(rid, stage)
        self.tick(5)
        res = self.validate({out_rel: g_out if out == "good" else out, rep_rel: g_rep if rep == "good" else rep}, **kw)
        if apply:
            self.apply()
        return res

    def run_round(self):
        """目前這一輪 A、B、C 都交正確的檔。回傳三個 verdict。"""
        return [self.deliver(s)["verdict"] for s in "ABC"]

    def human(self, action, **kw):
        self.tick(1)
        self.act = S.human_action(self.repo, self.now, action, **kw)
        return self.act


# ---------- 改壞的交付（從正確的檔改出來） ----------

def a_with_bad(indexes, rid="T9001", how="topics"):
    """A：指定位置的字改成有內容 ERROR。"""
    lines = a_lines(rid)
    for i in indexes:
        lines[i] = bad_entry(lines[i], how)
    return a_text(lines)


def a_long_note(index=17, rid="T9001"):
    """A：某個字的 note 61 字（A 階段只是 WARN，F 階段是 ERROR，而且退回 A 版也救不了）。"""
    lines = a_lines(rid)
    d = json.loads(lines[index])
    d["senses"][0]["note"] = "字" * 61
    lines[index] = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    return a_text(lines)


def a_truncated(keep, rid="T9001"):
    """A：只有前 keep 個字，最後一行寫到一半就斷了（沒有收尾的 ]）。"""
    lines = a_lines(rid)
    return "[\n" + ",\n".join(lines[:keep]) + ",\n" + lines[keep][:25]


def c_lockbreak(env, rid="T9001"):
    """決定檔：改採用會破壞鎖定的那一筆（gut 的 sup 改成 null）→ 決定檔本身合格，只有 F 出 ERROR（f_only）。"""
    c = json.loads(env.good("C", rid)[0])
    for d in c["decisions"]:
        if d["word"] == "gut":
            d["action"] = "apply" if d["type"] == "comp_wrong" else "skip"
    for v in c["warn_views"]:
        if v["id"] == "w001":
            v["view"] = "accept"
    return json.dumps(c, ensure_ascii=False, indent=1) + "\n"


def c_missing_decision(env, rid="T9001", drop=0):
    """決定檔：少一筆決定（C7，決定檔本身錯）。drop 換不同的位置可以得到不同的簽章。"""
    c = json.loads(env.good("C", rid)[0])
    del c["decisions"][drop]
    return json.dumps(c, ensure_ascii=False, indent=1) + "\n"


def b_broken(rid="T9001", how="issues"):
    """B 檔整份失敗。how：頂層鍵的名字＝少那個鍵（B2）；gate＝自報 gate.pass false（B5）；checked＝筆數不符（B6）。
    三種的錯誤簽章不同。"""
    b = jread(fixture(rid, f"{rid}B.json"))
    if how == "gate":
        b["gate"] = {"pass": False, "reason": "做不完"}
    elif how == "checked":
        b["checked"] -= 1
    else:
        del b[how]
    return json.dumps(b, ensure_ascii=False, indent=1) + "\n"


# ---------- 5-4 的實跑情境（也是 F 後寫檔的基準） ----------

EXPECTED = os.path.join(FIX3, "expected")
BASELINE_FILES = ("de_used_emoji.txt", "word_log/de_doubts.jsonl", "word_log/de_pending.jsonl",
                  "metrics/de_rounds.csv", "metrics/de_fields.csv", "metrics/de_files.csv",
                  "word_log/T9001A_check.md", "word_log/T9001F_check.md")


def scenario_54(env, log=None):
    """T9001 一整輪（D0041 5-4）：A 失敗重作兩次 → 第 3 次佔位超過 10% 短暫停 → 6 小時後恢復 → 第 4 次 1 個佔位收下
    → B 通過 → C 只因 F 的 ERROR 失敗 → 同簽章第二次，救援（gut 退回 A 版）→ F 通過、整輪定稿。
    回傳每一步的 (說明, verdict, status)。"""
    steps = []

    def note(what, res=None):
        st = env.state()
        steps.append((what, res["verdict"] if res else "-", f"{st['round']}-{st['stage']} {st['status']}"
                      f" attempt {st['attempt']} tries {st['tries']} pause_level {st['pause_level']}"))
        if log:
            log(steps[-1])
    note("啟動（continue）")
    note("A 第 1 次：und 少 topics", env.deliver("A", out=a_with_bad([17])))
    note("A 第 2 次：Haus、und 少 topics", env.deliver("A", out=a_with_bad([0, 17])))
    note("A 第 3 次：Haus、und 仍有錯（佔位 2 個，超過 10%）→ 短暫停", env.deliver("A", out=a_with_bad([0, 17])))
    env.now = env.state()["paused_until"]
    env.act = S.on_resume_due(env.repo, env.now)
    note("6 小時後恢復（on_resume_due）")
    note("A 第 4 次：只剩 und 有錯 → 換佔位收下", env.deliver("A", out=a_with_bad([17])))
    note("B 第 1 次：通過", env.deliver("B"))
    note("C 第 1 次：決定檔合格，F 的鎖定檢查失敗", env.deliver("C", out=c_lockbreak(env)))
    note("C 第 2 次：同簽章 → 救援（gut 退回 A 版）→ 通過", env.deliver("C", out=c_lockbreak(env)))
    return steps
