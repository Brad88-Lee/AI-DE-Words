#!/usr/bin/env python3
"""例句管線第 3 步（總管）測試共用的架子：一個暫存的 git repo 當 main 的工作目錄（真的成品、索引、單字管線做完的
state.json、三份例句 prompt 的佔位檔），用 switch-batch 切出試跑三輪，再模擬「交付 → 驗證 → 套用」。

- 成品與索引用 repo 裡真的 final/de_final.json、de_word_index.json（切輪程式要核對來源提交，所以暫存 repo 要 git commit）。
- A 的「正確交付」由 synth_a() 用程式造：德語句子是合成的佔位句（不是真的例句、不通順），只為了通過 D 檢查的
  格式、長度、目標字定位、不重複等確定的規則，讓總管的流程能真的跑檢查程式。壞的交付從它改出來。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)
import de_check_example as X   # noqa: E402
import de_steward as S         # noqa: E402
import seg3a_env as W          # noqa: E402  單字管線的架子（put／validate 的寫法相同）

T0 = "2026-12-20T09:00:00+08:00"
FILLER = ("Lorem", "Ipsum", "Dolor", "Sitam", "Consectetur", "Adipiscing", "Elitus", "Seddo", "Eiusmod", "Tempor",
          "Incididunt", "Utlabore", "Magnaal", "Veniamq", "Nostrud", "Exercit")
ZH_NUM = "零一二三四五六七八九"


def zh_no(n):
    return "".join(ZH_NUM[int(c)] for c in str(n))


def _target_text(word, sense):
    """目標字在句中的寫法（一個片段，或 affix 所在的那個字）與 form。"""
    kind = X.entry_kind(word)
    if "…" in word:                                                    # genauso … wie：中間放一個填充字
        parts = [p.strip() for p in word.split("…") if p.strip()]
        return " Mittelteil ".join(parts), parts
    if kind == "prefix":
        stem = word[:-1]
        return f"{stem}sachen", [stem]
    if kind == "suffix":
        stem = word[1:]
        return f"drei{stem}", [stem]
    return word, [word]


def synth_a(rnd):
    """輪次檔（dict）→ 全部通過 D 檢查的 A 輸出（list）。每句：前面是編號與填充字，中間是目標字，最後一個 . 。"""
    out, serial = [], 0
    for r in rnd["words"]:
        lv = rnd["lengths"][r["level"]]
        senses = []
        for s in r["senses"]:
            text, form = _target_text(r["word"], s)
            n_meaning = len(s["zh"])
            lens = ["短", "長"] + ["中"] * (s["n"] - 2)
            exs = []
            for j in range(s["n"]):
                serial += 1
                ln = lens[j]
                head = [f"Nr{serial}"]
                body = head + [text]
                want = max(lv[ln][0], X.count_words(" ".join(body)))       # 照下限；目標字本身比較長時照它
                assert want <= lv[ln][1], (r["word"], ln)
                fill = [FILLER[(serial + k) % len(FILLER)] for k in range(max(0, want - X.count_words(" ".join(body))))]
                de = " ".join(head + fill + [text]) + "."
                assert X.count_words(de) == want, (de, want)
                m = j % n_meaning + 1
                exs.append({"de": de, "zh": f"第{zh_no(serial)}句。", "m": m, "form": form, "len": ln, "lemmas": []})
            senses.append({"i": s["i"], "examples": exs})
        out.append({"word": r["word"], "senses": senses})
    return out


def a_text(entries):
    return "[\n" + ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in entries) + "\n]\n"


def report(rid, stage, attempt, batch, agent=None, gate="PASS", output=None, extra=""):
    return (f"ROUND: {rid}\nSTAGE: {stage}\nAGENT: {agent or W.AGENT[stage]}\nATTEMPT: {attempt}\nBATCH: {batch}\n"
            f"OUTPUT: {output or f'word/{rid}{stage}.json'}\nGATE-{stage}: {gate}\nMODEL: {W.MODEL[stage]}\n"
            f"REPORTED_AT: 2026-12-20T10:00:00+08:00\n{extra}---\n完成。\n")


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {args}: {r.stderr}")
    return r.stdout.strip()


class Env(W.Env):
    """單字管線做完（W0056／done）的 repo；switch=True 時直接換到試跑批 trial1。"""

    def __init__(self, switch=True, start=True, prompts=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.repo, self.pr, self.work = (os.path.join(self.root, x) for x in ("repo", "pr", "work"))
        for d in ("word", "word_log", "metrics", "attempts", "final", "prompts"):
            os.makedirs(os.path.join(self.repo, d))
        os.makedirs(self.pr)
        os.makedirs(self.work)
        for rel in ("final/de_final.json", "final/de_final_report.md", "de_word_index.json", "de_used_emoji.txt"):
            shutil.copy(os.path.join(ROOT, rel), os.path.join(self.repo, rel))
        shutil.copy(os.path.join(W.FIX, "word", "T9001.json"), os.path.join(self.repo, "word", "T9001.json"))
        if prompts:
            for p in S.EXAMPLE_PROMPTS:
                with open(os.path.join(self.repo, p), "w", encoding="utf-8") as f:
                    f.write("# 佔位（測試）\n")
        with open(os.path.join(self.repo, "jobs.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("# jobs\n")
        self.now = T0
        self.pr_no = 500
        self.rules = None
        self.res = self.act = None
        S.init_state(self.repo, self.now, "W0056", "W0056")                # 單字管線做完（R01：第一批只從 W/done 換）
        self.set_state(stage="done", status="done", last_ok_round="W0056")
        git(self.repo, "init", "-q")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
        self.head = git(self.repo, "rev-parse", "HEAD")
        if switch:
            self.switch()
            if start:
                self.human("continue")

    def switch(self, batch="trial1", commit=None, work=None):
        self.tick(1)
        self.pr_no += 1
        self.act = S.human_action(self.repo, self.now, "switch-batch", batch_id=batch, source_commit=commit or self.head,
                                  work=work or os.path.join(self.work, f"sw{self.pr_no}"))
        return self.act

    def round_json(self, rid=None):
        return W.jread(self.path(f"word/{rid or self.state()['round']}.json"))

    def good(self, stage, rid=None, attempt=None, issues=None, decisions=None, extra=None, views=None):
        """正確的交付。B：沒有 issue（或給定的 issues）、逐句列出 reviewed；C：照 main 上的 P_check 抄 p_check_id，
        decisions 預設全部 skip、要回應的 WARN 預設全部 accept。"""
        st = self.state()
        rid = rid or st["round"]
        attempt = st["attempt"] if attempt is None else attempt
        rep = report(rid, stage, attempt, st["batch"]["batch_id"])
        if stage == "A":
            return a_text(synth_a(self.round_json(rid))), rep
        if stage == "B":
            if not self.exists(f"word/{rid}A.json"):                      # 上游不在（測試故意拿掉）：交一個空物件
                return "{}", rep
            return json.dumps(self.b_obj(rid, issues or []), ensure_ascii=False), rep
        if not self.exists(f"word_log/{rid}P_check.json"):
            return "{}", rep
        pc = W.jread(self.path(f"word_log/{rid}P_check.json"))
        if decisions is None:
            decisions = [{"word": r["word"], "path": r["path"], "type": r["type"], "action": "skip", "reason": "測試"}
                         for r in pc["issues"]]
        if views is None:
            views = [{"id": w["id"], "view": "accept", "reason": "測試"} for w in pc["warns"] if w["respond"]]
        c = {"p_check_id": pc["p_check_id"], "decisions": decisions, "extra": extra or [], "doubt_views": [],
             "warn_views": views}
        return json.dumps(c, ensure_ascii=False), rep

    def a_main(self, rid=None):
        return W.jread(self.path(f"word/{rid or self.state()['round']}A.json"))

    def b_obj(self, rid, issues):
        a = self.a_main(rid)
        reviewed = [[e["word"], k, j] for e in a for k, s in enumerate(e["senses"]) for j in range(len(s["examples"]))]
        a_sha = S.sha256_file(self.path(f"word/{rid}A.json"))           # B 審的那一份 A（D0221 BC02）
        return {"round": rid, "a_sha256": a_sha, "checked": len(reviewed), "reviewed": reviewed,
                "gate": {"pass": True, "reason": ""}, "issues": issues}

    def run_round_ok(self):
        """A、B、C 都交正確的。回傳三個結果。"""
        return [self.deliver(s) for s in "ABC"]
