#!/usr/bin/env python3
"""第 ④ 段測試共用的架子（D0067 第 10 節）：在 seg3b_env.Env3b（真的 git＋本機空遠端、假的 gh）上，
把 repo 整理成「B1 測試開跑前」的樣子，並提供：

- 樣本檔（b1/）、答案檔（環境變數 DE_ANSWERS；不進 repo，沒給時用到它的測試會跳過）
- 迷你版（前 N 個字）的樣本、答案、計畫：隨機失敗的測試用，跑得快
- 合成的交付：A＝synth_from_sample（全對）再依指定改錯幾格；B＝沒有問題；C＝沒有決定
- adv()：照 A5 的串法跑一次 advance（de_b1_next.py advance → 有 did 就跑 de_finish.py）
- ai_round()：一輪的交付（A，第二步再 B、C），可以指定怎麼交
"""
import copy
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import seg3b_env as B                    # noqa: E402
import test_de_check_word as T           # noqa: E402

E, S = B.E, B.S
import de_b1_plan as P                   # noqa: E402,F401
import de_b1_report as RP                # noqa: E402,F401
D = RP.D

A4 = os.path.join(HERE, "..")
PLAN = os.path.join(A4, "b1", "de_b1_plan.json")
SAMPLE = os.path.join(A4, "b1", "de_sample_100.json")
ANSWERS = os.environ.get("DE_ANSWERS", "")                          # 答案檔不進 repo：沒設環境變數就跳過用到它的測試
A_BLOCK = '{"doubts":[],"unsure":[],"hints_dropped":[]}'


def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def sha(path):
    return P.sha256_file(path)


def mini_files(dest, n_words, variants=("V1", "V2", "V3", "V5"), passes=2):
    """前 n_words 個字的樣本檔、答案檔與一份計畫檔（做法同正式計畫的縮小版）。回傳 (計畫, 樣本, 答案) 的路徑。"""
    parsed = P.read_sample(SAMPLE)
    answers = jload(ANSWERS)
    words = [w["word"] for w in parsed["words"][:n_words]]
    sample_text = P.round_text(parsed, {"round": "T0001", "seq": [1, n_words]})
    sp, ap, pp = (os.path.join(dest, x) for x in ("mini_sample.json", "mini_answers.json", "mini_plan.json"))
    write(sp, sample_text)
    sub = dict(answers, count=sum(1 for w in words if w in answers["answers"]),
               answers={w: v for w, v in answers["answers"].items() if w in words})
    write(ap, json.dumps(sub, ensure_ascii=False))
    h = n_words // 2
    t = n_words * 3 // 4
    plan = jload(PLAN)
    plan["sample"] = {"sha256": sha(sp), "count": n_words}
    plan["answers_sha256"] = sha(ap)
    every = {
        "V1": {"id": "V1", "rounds": [{"seq": [1, n_words]}]},
        "V2": {"id": "V2", "rounds": [{"seq": [1, t]}]},
        "V3": {"id": "V3", "rounds": [{"seq": [1, h]}, {"seq": [h + 1, n_words]}]},
        "V5": {"id": "V5", "rounds": [{"seq": [1, n_words], "parts": [h, n_words - h], "rest_minutes": 0}]}}
    plan["variants"] = [every[v] for v in variants]
    plan["step1"]["passes"] = passes
    plan["step2"]["passes"] = passes
    write(pp, json.dumps(plan, ensure_ascii=False))
    return pp, sp, ap


def synth_entries(rid_words, answers, wrong=(), placeholders=()):
    """全對的輸出，再把 wrong 裡的字改錯一格、placeholders 裡的字換成 {word,error}。rid_words：輪次檔的 words。"""
    rnd = {"words": rid_words}
    out = T.synth_from_sample(rnd, answers)
    by = {e["word"]: e for e in out}
    for w in wrong:
        s = by[w]["senses"][0]
        if "gender" in s:
            s["gender"] = ["f"] if s["gender"] != ["f"] else ["m"]
        elif "forms" in s:
            s["forms"] = dict(s["forms"], perf="hat xyz")
        else:
            raise ValueError(f"{w} 沒有可以改錯的格子")
    for w in placeholders:
        by[w].clear()
        by[w].update({"word": w, "error": "測試：沒交出內容"})
    return out


def a_text(entries):
    return "[\n" + ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in entries) + "\n]\n"


class B1Env(B.Env3b):
    """repo 整理成開跑前：沒有 state.json、沒有輪次檔、索引檔涵蓋樣本的字、emoji 清單是空的。"""

    def __init__(self, plan_path=None, sample_path=None, answers_path=None):
        super().__init__(rounds=("T9001",), start=False)
        self.data = os.path.join(self.root, "data")
        os.makedirs(self.data)
        self.plan_path = plan_path or PLAN
        self.sample_path = sample_path or SAMPLE
        self.answers_path = answers_path or ANSWERS
        self.answers = jload(self.answers_path)["answers"]
        self.plan = jload(self.plan_path)
        os.remove(os.path.join(self.repo, "state.json"))
        os.remove(os.path.join(self.repo, "word", "T9001.json"))
        parsed = P.read_sample(SAMPLE)
        idx = {w["word"]: w["level"] for w in parsed["words"]}
        write(os.path.join(self.repo, "de_word_index.json"), json.dumps({"count": len(idx), "words": idx}, ensure_ascii=False))
        write(os.path.join(self.repo, "de_used_emoji.txt"), "")
        self.g(self.repo, "add", "-A")
        self.g(self.repo, "commit", "-q", "-m", "B1 開跑前的樣子")
        self.g(self.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        self.plan_args = ["--plan", self.plan_path, "--sample", self.sample_path]
        self.wrong, self.holes, self.minutes = {}, {}, {}     # 輪次 → 改錯的字／佔位的字／這一輪交付前先等幾分鐘

    # --- 指揮程式 ---
    def b1(self, cmd, answers=True, extra=(), finish=True):
        """跑一次 start 或 advance，再照串法跑 de_finish。回傳事件紀錄（ev["b1"] 是 --report）。"""
        self.fresh()
        self.tick()
        ev = self._event(cmd)
        actions, rep = self.new("actions.json"), self.new("b1report.json")
        args = [cmd, "--repo", self.repo, "--now", self.now, "--actions", actions, "--report", rep] + self.plan_args
        if answers:
            args += ["--answers", self.answers_path]
        ev["rc"]["cmd"], ev["out"], ev["err"] = self.run("de_b1_next.py", *args, *extra)
        ev["actions"], ev["b1"] = self.jread(actions), self.jread(rep)
        if ev["rc"]["cmd"] == 0 and ev["b1"] and ev["b1"]["did"] and finish:
            self._finish(ev, actions)
        return ev

    def adv(self, **kw):
        return self.b1("advance", **kw)

    def start_test(self, **kw):
        return self.b1("start", **kw)

    def progress(self):
        """遠端 main 上的進度檔。"""
        return json.loads(self.g(self.remote, "show", "main:metrics/de_b1_progress.json"))

    def remote_show(self, rel):
        return self.g(self.remote, "show", f"main:{rel}")

    def remote_raw(self, rel):
        """遠端 main 上的檔，原樣（不去掉頭尾空白）。"""
        r = subprocess.run([B.REAL_GIT, "-C", self.remote, "show", f"main:{rel}"], capture_output=True)
        return r.stdout.decode("utf-8")

    # --- 合成的交付 ---
    def round_words(self, rid):
        return E.jread(os.path.join(self.repo, "word", f"{rid}.json"))["words"]

    def good_out(self, stage, rid):
        words = self.round_words(rid)
        if stage in "AF":
            return a_text(synth_entries(words, self.answers, self.wrong.get(rid, ()), self.holes.get(rid, ())))
        ws = [w["word"] for w in words]
        if stage == "B":
            return json.dumps({"batch": rid, "checked": len(ws), "reviewed": ws, "gate": {"pass": True, "reason": ""},
                               "issues": []}, ensure_ascii=False, indent=1) + "\n"
        pc = os.path.join(self.repo, "word_log", f"{rid}P_check.json")
        return json.dumps({"p_check_id": E.jread(pc)["p_check_id"], "decisions": [], "extra": [], "doubt_views": [],
                           "warn_views": []}, ensure_ascii=False, indent=1) + "\n"

    def files_for(self, stage, out="good", rep="good", rid=None, attempt=None):
        self.fresh()
        st = self.base.state()
        rid = rid or st["round"]
        attempt = st["attempt"] if attempt is None else attempt
        out_rel, rep_rel = S.paths(rid, stage)
        return {out_rel: self.good_out(stage, rid) if out == "good" else out,
                rep_rel: E.report(rid, stage, attempt, block=A_BLOCK) if rep == "good" else rep}

    def tweak(self, files, message="測試：改 main"):
        """在遠端的 main 上直接提交一些檔（{相對路徑: 內容或 None＝刪掉}），模擬人或意外改動。"""
        self.g(self.ai, "fetch", "-q", "origin")
        self.g(self.ai, "checkout", "-q", "-B", "tmp-main", "origin/main")
        for rel, data in files.items():
            p = os.path.join(self.ai, rel)
            if data is None:
                if os.path.exists(p):
                    os.remove(p)
                continue
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data.encode("utf-8") if isinstance(data, str) else data)
        self.g(self.ai, "add", "-A")
        self.g(self.ai, "commit", "-q", "--allow-empty", "-m", message)
        self.g(self.ai, "push", "-q", "origin", "HEAD:refs/heads/main")

    def force_stop(self, reason, status="stopped"):
        """把 main 上的 state.json 改成停止（原因＝reason）：不實際重現逾時等情況，只重現它之後的狀態。"""
        st = json.loads(self.remote_show("state.json"))
        st.update(status=status, pause_reason=reason, pause_level=2, paused_until=None, held_pr=None)
        self.tweak({"state.json": json.dumps(st, ensure_ascii=False, indent=1) + "\n"}, f"測試：停止 {reason}")

    def clone_remote(self, name="clone"):
        """遠端 main 的完整檢出（私有端跑報告用）。"""
        path = os.path.join(self.root, name)
        self.g(self.root, "clone", "-q", self.remote, path)
        return path

    def state_now(self):
        return self.state()

    def ai_round(self, outs=None):
        """目前這一輪：照狀態交付，一直到這一輪結束（A；不是只跑 A 的輪次再 B、C）。回傳事件紀錄的 list。
        outs：{階段: [每一次交付的內容（'good' 或自訂）]}，沒給的階段交一次正確的。"""
        evs, outs = [], dict(outs or {})
        rid = self.state()["round"]
        for _ in range(12):
            st = self.state()
            if st["round"] != rid or st["status"] != "waiting":
                break
            stage = st["stage"]
            queue = outs.get(stage)
            out = queue.pop(0) if queue else "good"
            minutes = self.minutes.get(rid)
            if minutes:
                self.base.tick(minutes)
                self.minutes[rid] = None
            n = self.open_pr(stage, out=out)
            evs.append(self.event_pr(n))
        return evs


def drive(env, answers=True, limit=200, stop_when=None, **kw):
    """照 A5 的串法一直跑：有等著的輪次就交付、再 advance，到 finished 或 stop_when(progress)＝True 或 advance 沒事做又沒東西可交付。"""
    for _ in range(limit):
        st, pr = env.state(), env.progress()
        if pr["phase"] == "finished" or (stop_when and stop_when(pr)):
            return pr
        if st["status"] == "waiting" and not pr["halted"]:
            env.ai_round(**kw)
        ev = env.adv(answers=answers)
        if ev["rc"]["cmd"] != 0:
            raise RuntimeError(ev["err"])
        if not ev["b1"]["did"] and env.state()["status"] != "waiting":
            return env.progress()
    raise RuntimeError("drive：跑太久")
