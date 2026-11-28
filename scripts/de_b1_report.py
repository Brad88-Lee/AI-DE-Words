#!/usr/bin/env python3
"""de_b1_report.py — B1 測試的指標、對答案、算分、名次、報告（A4 第 ④ 段，規格 D0067 第 3 版第 5～8 節）。

命令列
  python3 -I scripts/de_b1_report.py report --repo <公開端的檢出，要有完整的歷史> --plan <計畫檔> --sample <樣本檔>
        --answers <答案檔> --out-dir <私有的資料夾> [--detail]
    任何時候都可以重跑（不看 phase，只算已經收了的批）。寫進 out-dir：
      de_b1_report.md、de_b1_report.json   完整報告（不含答案的值；測試跑完才可以公開）
      de_b1_names.txt                      進第二步的名單（逗號分開的做法代號；沒有就寫 none）
      --detail：de_b1_detail.md            逐字對錯與「每個字在各批的對錯」（含答案，只能放私有端）
    結束碼：0 完成；1 資料被動過、對不上（不出名次，內容寫在畫面）；2 用法或環境錯誤。

函式（給 de_b1_next.py 用）
  Env.load(repo, plan, sample_path, answers_path)   讀進計畫、樣本、答案、各種紀錄
  step_result(env, progress, step)                  一步的批分數、做法分數、名次、名單
  build_report(env, progress)                       完整報告（dict）
  render_md(report)                                 報告的 Markdown
  rank(entries, threshold, finalists_max)           名次與名單（6-3）
  score_batches(...)                                一步裡每一批的分數（6-1）

資料沒被動過的確認（5 節最後一條）：從歷史讀回來的檔，sha256 要等於 metrics/de_files.csv 同一個路徑最後一筆登記；
正規化的 A（第二步是 F）重跑一次檢查要 PASS。不過就丟 DataBad。
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import de_check_word as D      # noqa: E402
import de_b1_plan as P         # noqa: E402

PROGRESS = "metrics/de_b1_progress.json"
BAND = 25                                       # 分段字數（依樣本原始的 seq）
HUMAN_B1 = re.compile(r"^continue（原狀態 \S+）\[b1\]$")


class Fatal(Exception):
    """用法或環境錯誤（結束碼 2）。"""


class DataBad(Exception):
    """資料被動過或對不上（結束碼 1；de_b1_next.py 會讓測試停下來）。"""


# ---------- 讀資料 ----------

def _sha(data):
    return hashlib.sha256(data).hexdigest()


def read_csv(path):
    try:
        with open(path, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise DataBad(f"{path} 讀不了：{e}")


def git_show(repo, commit, rel):
    r = subprocess.run(["git", "-C", repo, "show", f"{commit}:{rel}"], capture_output=True)
    if r.returncode != 0:
        raise DataBad(f"歷史裡讀不到 {commit[:10]}:{rel}")
    return r.stdout


def git_files(repo, commit, prefix):
    r = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", commit, prefix], capture_output=True, text=True,
                       encoding="utf-8", errors="backslashreplace")
    return r.stdout.split("\n") if r.returncode == 0 else []


def num(x, kind=float):
    """csv 的欄位轉數字；空白或不是數字回 None。"""
    try:
        v = kind(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


class Env:
    """一次報告用到的全部資料。"""

    def __init__(self, repo, plan, parsed, answers):
        self.repo, self.plan, self.parsed, self.answers = repo, plan, parsed, answers
        self.vmap = P.variant_map(plan)
        self.tmp = tempfile.mkdtemp(prefix="b1report_")
        self.rows = {r["round"]: r for r in read_csv(os.path.join(repo, "metrics", "de_rounds.csv"))}
        self.prs = {}
        for r in read_csv(os.path.join(repo, "metrics", "de_prs.csv")):
            if r.get("stage") == "A" and r.get("verdict") in ("pass", "fail", "noncount"):
                self.prs.setdefault(r["round"], []).append(r["verdict"])
        self.fields = read_csv(os.path.join(repo, "metrics", "de_fields.csv"))
        self.reg = {}
        for r in read_csv(os.path.join(repo, "metrics", "de_files.csv")):
            self.reg[r["file"]] = r["sha256"]               # 同一個路徑取最後一筆
        self.jobs = self._jobs(os.path.join(repo, "jobs.md"))
        self.words = [w["word"] for w in parsed["words"]]
        self.full_cells = D.check_answers([], answers, self.words, BAND)["groups"]["全部欄位"]["total"]
        self._ctx = None

    @classmethod
    def load(cls, repo, plan, sample_path, answers_path):
        try:
            parsed = P.read_sample(sample_path)
        except P.Fatal as e:
            raise Fatal(str(e))
        try:
            answers = D.read_json(answers_path, "答案檔")["answers"]
        except D.Fatal as e:
            raise Fatal(str(e))
        except (KeyError, TypeError):
            raise Fatal("答案檔沒有 answers")
        return cls(repo, plan, parsed, answers)

    @staticmethod
    def _jobs(path):
        out = []
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    m = re.match(r"^\[[^\]]*\] (\S+) \| ([^|]*) \| ([^|]*) \| ([^|]*?)(?: \| (.*))?$", line.rstrip("\n"))
                    if m:
                        out.append({"round": m.group(1), "stage": m.group(2).strip(), "src": m.group(3).strip(),
                                    "event": m.group(4).strip(), "text": (m.group(5) or "").strip()})
        except FileNotFoundError:
            pass
        return out

    def round_json(self, rid):
        try:
            return D.read_json(os.path.join(self.repo, "word", f"{rid}.json"), "輪次檔")
        except D.Fatal as e:
            raise DataBad(str(e))

    def round_bytes(self, rid):
        try:
            return os.path.getsize(os.path.join(self.repo, "word", f"{rid}.json"))
        except OSError:
            raise DataBad(f"輪次檔 word/{rid}.json 不見了")

    def verified(self, commit, rel):
        """從歷史讀回，sha256 要等於 de_files.csv 這個路徑最後一筆登記（4-4 第 5 點）。"""
        want = self.reg.get(rel)
        if not want:
            raise DataBad(f"{rel} 在 metrics/de_files.csv 沒有登記")
        data = git_show(self.repo, commit, rel)
        if _sha(data) != want:
            raise DataBad(f"{rel} 的 sha256 和登記的不同（{commit[:10]}）")
        return data

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def tmp_file(self, name, data):
        p = os.path.join(self.tmp, name.replace("/", "_"))
        with open(p, "wb") as f:
            f.write(data)
        return p

    def check_ctx(self, stage):
        """重跑檢查用：和總管同樣的資料檔；emoji 清單用空的（輸出移走時清單也清空了）。"""
        if self._ctx is None:
            rules = D.Rules(os.path.join(SCRIPTS, "de_check_rules.json"))
            self._ctx = dict(rules=rules, paradigm=D.load_paradigm(os.path.join(self.repo, "de_paradigm.json")),
                             index=D.load_index(os.path.join(self.repo, "de_word_index.json")),
                             given_index=D.load_given_index(os.path.join(self.repo, "word")))
        c = self._ctx
        return D.Ctx(c["rules"], stage, 1, paradigm=c["paradigm"], index=c["index"], given_index=c["given_index"])


# ---------- 一輪的指標 ----------

def _cell_sum(groups):
    return {k: groups[k] for k in ("total", "unscored", "wrong", "extra")}


def _band_of(seq):
    return (seq - 1) // BAND


def _lost(c):
    return c["wrong"] + c["extra"] + c["unscored"]


def _checked(env, rnd, rid, stage, commit):
    """讀回（sha256 對照登記）、重跑檢查（要 PASS）。回傳 (entries, bad, meta, chk)。"""
    data = env.verified(commit, f"word/{rid}{stage}.json")
    entries, bad, meta = D.load_output(env.tmp_file(f"{rid}{stage}.json", data))
    try:
        chk = D.check_file(entries, bad, rnd, env.check_ctx(stage), meta)
    except D.Fatal as e:
        raise Fatal(str(e))
    gate = chk.get("gate") if isinstance(chk, dict) else getattr(chk, "gate", None)
    if gate != "PASS":
        raise DataBad(f"{rid}{stage} 重跑檢查沒有 PASS（{gate}）")
    return entries, bad, meta, chk


def eval_round(env, rid, stage, commit):
    """stage：第一步 A、第二步 F。讀回輸出、對答案（整輪、各欄位組、依樣本 seq 每 25 字一段）、重跑檢查。
    中文品質一律看正規化的 A（5 節；第二步另外讀回 A、也要重跑檢查 PASS）；原檔完整不完整看 word_log/<輪次>A_raw.json。"""
    rnd = env.round_json(rid)
    order = [w["word"] for w in rnd["words"]]
    seq = {w["word"]: w["seq"] for w in rnd["words"]}
    entries, bad, meta, chk = _checked(env, rnd, rid, stage, commit)
    whole = D.check_answers(entries, env.answers, order, BAND, bad, meta)
    bands = {}
    for b in sorted({_band_of(seq[w]) for w in order}):
        ws = [w for w in order if _band_of(seq[w]) == b]
        bands[b] = _cell_sum(D.check_answers(entries, env.answers, ws, BAND, bad, meta)["groups"]["全部欄位"])
    out = {"round": rid, "stage": stage, "words": len(order), "cells": _cell_sum(whole["groups"]["全部欄位"]),
           "main": _cell_sum(whole["groups"]["主指標合計"]),
           "groups": {g: _cell_sum(c) for g, c in whole["groups"].items()}, "bands": bands,
           "placeholders": sum(1 for e in entries if isinstance(e, dict) and "error" in e),
           "bytes": env.round_bytes(rid), "wrong": whole["wrong"], "unscored_words": whole["unscored_words"]}
    a_entries, chk_a = (entries, chk) if stage == "A" else _checked(env, rnd, rid, "A", commit)[::3]
    zh = {w["word"]: bool((w.get("hints") or {}).get("zh_hints")) for w in rnd["words"]}
    q = {b: {"senses": [], "meanings": [], "i2": 0, "i2_words": 0} for b in bands}
    for w in order:
        q[_band_of(seq[w])]["i2_words"] += bool(zh.get(w))
    for x in [f for k in ("errors", "warns", "info") for f in (chk_a.get(k) or [])]:   # I2 是 INFO，在 info（D0077）
        if x.get("rule") == "I2" and x.get("word") in seq:
            q[_band_of(seq[x["word"]])]["i2"] += 1
    for e in a_entries:
        if isinstance(e, dict) and e.get("word") in seq and isinstance(e.get("senses"), list):
            ss = [x for x in e["senses"] if isinstance(x, dict)]
            b = _band_of(seq[e["word"]])
            q[b]["senses"].append(len(ss))
            q[b]["meanings"].append(sum(len(x["zh"]) for x in ss if isinstance(x.get("zh"), list)))
    out["quality"] = q
    raw = env.verified(commit, f"word_log/{rid}A_raw.json")             # 兩步都看 A 的原檔（5 節「完整與穩定」）
    re_, rb, rm = D.load_output(env.tmp_file(f"{rid}A_raw.json", raw))
    out["raw_eligible"] = bool(D.check_answers(re_, env.answers, order, BAND, rb, rm)["eligible"])
    return out


def first_delivery(env, rid, commit):
    """第 1 次交付的診斷：對答案錯的格數，或 None（無）。只看第一筆被判定的交付（5 節「紀錄」）：
    pass 用 word_log/<輪次>A_raw.json（有登記，核對 sha256）；fail 用 attempts/<輪次>A-try1/ 裡的輸出檔
    （照輸出檔名找；attempts/ 沒有登記 sha256，只當診斷、不進排名）。"""
    rows = env.prs.get(rid) or []
    if not rows or rows[0] == "noncount":
        return None
    try:
        if rows[0] == "pass":
            data = env.verified(commit, f"word_log/{rid}A_raw.json")
        else:
            data = git_show(env.repo, commit, f"attempts/{rid}A-try1/{rid}A.json")     # 輸出檔名同 de_steward.paths
        rnd = env.round_json(rid)
        order = [w["word"] for w in rnd["words"]]
        entries, bad, meta = D.load_output(env.tmp_file(f"{rid}first.json", data))
        return _lost(D.check_answers(entries, env.answers, order, BAND, bad, meta)["groups"]["全部欄位"])
    except (DataBad, D.Fatal):
        return None


def delivery_stats(rid, prs_rows, a_tries):
    """第幾次通過、第 1 次交付的 ERROR（None＝沒有可檢查的內容）。
    prs_rows：這一輪 A 階段被判定的交付（pass、fail、noncount，依順序）；a_tries：總管記的「ERROR/WARN」，只有 pass、fail 有。"""
    tries = len(prs_rows)
    first = None
    judged = [v for v in prs_rows if v != "noncount"]
    if prs_rows and prs_rows[0] != "noncount" and len(judged) == len(a_tries or []):
        head = (a_tries or [""])[0]
        m = re.match(r"^(\d+)/(\d+)$", head)
        if m:
            first = int(m.group(1))
    return tries, first


def round_stats(env, rid):
    row = env.rows.get(rid)
    if row is None:
        raise DataBad(f"metrics/de_rounds.csv 沒有 {rid} 這一列")
    tries, first = delivery_stats(rid, env.prs.get(rid) or [], [t for t in (row.get("a_tries") or "").split(";") if t])
    return row, tries, first


def human_count(env, rids):
    return sum(1 for j in env.jobs if j["round"] in rids and j["src"] == "人工" and not HUMAN_B1.match(j["text"]))


# ---------- 一批 ----------

B_KEYS = ("b_high", "b_medium", "b_low", "b_uncertain", "b_invalid", "b_conflict")
C_KEYS = ("c_apply", "c_skip", "c_extra")


def _sumcells(cs):
    tot = {"lost": 0, "total": 0}
    for c in cs:
        tot["lost"] += _lost(c)
        tot["total"] += c["total"]
    return [tot["lost"], tot["total"]]


def _models(env, rids, cols):
    out = {c: [] for c in cols}
    for rid in rids:
        row = env.rows.get(rid) or {}
        for c in cols:
            if row.get(f"model_{c}") and row[f"model_{c}"] not in out[c]:
                out[c].append(row[f"model_{c}"])
    return out


def collect_batch(env, batch, progress, by_id):
    """一批要算分的原始數字。zero、void 的批只留狀態與停止資訊（沒有完整輸出可算）。"""
    step, stage = batch["step"], "A" if batch["step"] == 1 else "F"
    var = env.vmap[batch["variant"]]
    wcount = P.variant_words(var)
    m = {"id": batch["id"], "step": step, "pass": batch["pass"], "variant": batch["variant"], "rounds": batch["rounds"],
         "rerun_of": batch.get("rerun_of"), "status": batch["status"], "stop": batch.get("stop"),
         "snapshot": batch.get("snapshot"), "words": wcount}
    if batch["status"] != "done":
        # 被跳過的批：不算分，但已經整輪完成的輪自報的 MODEL 照樣收（0 第 4 條要標不一致；D0077）
        m["models"] = _models(env, batch["rounds"], "ABC" if step == 2 else "A")
        return m
    commit = batch.get("commit")
    if not commit:
        raise DataBad(f"批 {batch['id']} 已經跑完卻沒有 commit")
    rounds = [eval_round(env, r, stage, commit) for r in batch["rounds"]]
    orig = by_id.get(batch.get("rerun_of")) if batch.get("rerun_of") else None
    cols = "ABC" if step == 2 else "A"
    tries_l, first_l, rough, time_sec, usage, usage_eq, flags = [], [], 0, 0.0, 0.0, 0.0, []
    dispatch = {c: 0 for c in cols}
    models = {c: [] for c in cols}
    bstat, cstat = dict.fromkeys(B_KEYS, 0), dict.fromkeys(C_KEYS, 0)
    for i, rd in enumerate(rounds):
        rid = rd["round"]
        row, tries, first = round_stats(env, rid)
        if orig is not None:
            carry_tries, carry_first = _carry(env, orig, i)
            tries += carry_tries
            if carry_first is not None:
                first = carry_first[0]
        tries_l.append(tries)
        first_l.append(first)
        for c in cols:
            sec = num(row.get(f"sec_{c}"))
            time_sec = None if (time_sec is None or sec is None) else time_sec + sec
            dispatch[c] += num(row.get(f"dispatch_{c}"), int) or 0
            if row.get(f"model_{c}") and row[f"model_{c}"] not in models[c]:
                models[c].append(row[f"model_{c}"])
        rough += sum(num(row.get(f"timeouts_{c}"), int) or 0 for c in "ABC") + (num(row.get("pauses"), int) or 0)
        disp = sum(num(row.get(f"dispatch_{c}"), int) or 0 for c in cols)
        u, ue = usage_pair(env.plan["usage"], disp, rd["bytes"], rd["words"], wcount, len(env.words))
        usage += u
        usage_eq += ue
        if step == 2:
            for k in B_KEYS:
                bstat[k] += num(row.get(k), int) or 0
            for k in C_KEYS:
                cstat[k] += num(row.get(k), int) or 0
        if not rd["raw_eligible"] and "截斷" not in flags:
            flags.append("截斷")
    band = {}
    for r in rounds:
        for b, c in r["bands"].items():
            band.setdefault(b, []).append(c)
    band_lost = {str(b): _sumcells(cs) for b, cs in sorted(band.items())}
    first75 = _sumcells([c for b, cs in band.items() if b < 3 for c in cs])
    groups = {}
    for r in rounds:
        for g, c in r["groups"].items():
            groups.setdefault(g, []).append(c)
    quality = {}
    for r in rounds:
        for b, q in r["quality"].items():
            t = quality.setdefault(b, {"senses": [], "meanings": [], "i2": 0, "i2_words": 0})
            t["senses"] += q["senses"]
            t["meanings"] += q["meanings"]
            t["i2"] += q["i2"]
            t["i2_words"] += q["i2_words"]
    m.update({"cells": sum(r["cells"]["total"] for r in rounds), "lost": sum(_lost(r["cells"]) for r in rounds),
              "main_cells": sum(r["main"]["total"] for r in rounds), "main_lost": sum(_lost(r["main"]) for r in rounds),
              "wrong": sum(r["cells"]["wrong"] for r in rounds), "extra": sum(r["cells"]["extra"] for r in rounds),
              "unscored": sum(r["cells"]["unscored"] for r in rounds),
              "groups": {g: _sumcells(cs) for g, cs in groups.items()},
              "band_lost": band_lost, "first75": first75,
              "placeholders": sum(r["placeholders"] for r in rounds),
              "tries": tries_l, "first_errors": first_l, "rough": rough + human_count(env, set(batch["rounds"])),
              "time_sec": time_sec, "usage": usage, "usage_eq": usage_eq, "flags": flags,
              "dispatch": dispatch, "models": models,
              "quality": {str(b): {"senses_avg": _avg(q["senses"]), "meanings_avg": _avg(q["meanings"]),
                                   "i2": q["i2"], "i2_words": q["i2_words"]} for b, q in sorted(quality.items())},
              "first_delivery_lost": [first_delivery(env, r["round"], commit) for r in rounds],
              "_rounds": rounds})
    if step == 2:
        m["b"], m["c"], m["a_to_f"] = bstat, cstat, a_to_f(env, batch["rounds"])
    return m


def a_to_f(env, rids):
    """A 到 F 的修改率（metrics/de_fields.csv；只列出）：逐欄比的欄位 changed／in_f 合計，另列不逐欄比的字數。"""
    changed = in_f = 0
    special = {}
    for r in env.fields:
        if r.get("round") not in rids:
            continue
        if (r.get("field") or "").startswith("*"):
            special[r["field"]] = special.get(r["field"], 0) + (num(r.get("in_f"), int) or 0)
            continue
        changed += num(r.get("changed"), int) or 0
        in_f += num(r.get("in_f"), int) or 0
    return {"changed": changed, "in_f": in_f, "rate": (changed / in_f) if in_f else None, "special": special}


def usage_pair(usage, dispatches, round_bytes, round_words, variant_words, sample_words):
    """一輪的估算用量（實際值、等效 100 字的值）。固定讀取量不放大，只放大隨字數變動的部分（5 節）。"""
    var = round_bytes + round_words * usage["out_bytes_per_word"]
    return (dispatches * (usage["read_bytes_fixed"] + var),
            dispatches * (usage["read_bytes_fixed"] + var * sample_words / variant_words))


def _avg(xs):
    return round(sum(xs) / len(xs), 3) if xs else None


def _carry(env, orig, i):
    """補跑不洗掉原批的紀錄（6-2）。回傳 (原批那一輪 A 被判定的交付筆數, (第 1 次交付的 ERROR,) 或 None)。
    「沒通過的那一輪」＝原批停下來的那一輪（A 通過、停在 B 或 C 的也算：整輪沒完成；D0075 B05）；
    原批裡停下來之前已經整輪完成的輪、還沒開始的輪：什麼都不帶，只看補跑的。"""
    if i >= len(orig["rounds"]):
        return 0, None
    rid = orig["rounds"][i]
    if (orig.get("stop") or {}).get("round") != rid:
        return 0, None
    rows = env.prs.get(rid) or []
    if not rows:
        return 0, None
    _, first = delivery_stats(rid, rows, _snap_tries(orig, rid))
    return len(rows), (first,)


def _snap_tries(orig, rid):
    stop, snap = orig.get("stop") or {}, orig.get("snapshot") or {}
    return list(snap.get("a_tries") or []) if stop.get("round") == rid else []


# ---------- 算分 ----------

def _tries_pts(n, table):
    if n is None or n < 1:
        return 0.0
    return float(table["1"] if n == 1 else table["2"] if n == 2 else table["3"])


PARTS = ("answers", "first_errors", "tries", "placeholders", "time", "rough")


def score_batches(env, batches):
    """一步裡每一批的分數（6-1）。batches：collect_batch 的結果。回傳 {批代號: 分數 dict}。"""
    sc, full_words = env.plan["scoring"], len(env.words)
    out = {}
    for m in batches:
        z = {k: 0.0 for k in ("answers", "first_errors", "tries", "placeholders", "time", "rough")}
        z.update(total=0.0, insufficient=False, eligible=False)
        out[m["id"]] = z
        if m["status"] != "done":
            continue
        cconv, wconv = env.full_cells / m["cells"] if m["cells"] else 0.0, full_words / m["words"]
        z["insufficient"] = m["placeholders"] > sc["error_words_max_ratio"] * m["words"]
        z["answers"] = max(0.0, sc["answers"]["max"] - sc["answers"]["per_cell"] * m["lost"] * cconv)
        if all(f is not None for f in m["first_errors"]):
            z["first_errors"] = max(0.0, sc["first_errors"]["max"] - sc["first_errors"]["per_error"] * sum(m["first_errors"]) * wconv)
        z["tries"] = sum(_tries_pts(t, sc["tries"]) for t in m["tries"]) / len(m["tries"]) if m["tries"] else 0.0
        z["placeholders"] = max(0.0, sc["placeholders"]["max"] - sc["placeholders"]["per_word"] * m["placeholders"] * wconv)
        z["rough"] = max(0.0, sc["rough"]["max"] - sc["rough"]["per_event"] * m["rough"])
        t = m["time_sec"]
        m["time_eq"] = t * wconv if t is not None and t > 0 else None
        z["eligible"] = (not z["insufficient"]) and m["time_eq"] is not None
    fast = [m["time_eq"] for m in batches if out[m["id"]]["eligible"]]
    for m in batches:
        z = out[m["id"]]
        if m["status"] != "done":
            continue
        if z["insufficient"]:                                   # 覆蓋不足：六項都記 0（原始的觀測值留在批的數字裡；D0075 B04）
            z.update({k: 0.0 for k in PARTS})
            continue
        if fast and m.get("time_eq"):
            z["time"] = min(sc["time"]["max"], sc["time"]["max"] * min(fast) / m["time_eq"])
        z["total"] = sum(z[k] for k in PARTS)
    return out


def positions(plan, ids, step, batches):
    """每個做法在一步裡的位置（6-2）：{做法: [位置 dict]}；位置 dict 的 batch 是最後算數的那一批（補跑取代原批）。"""
    passes = plan["step1"]["passes"] if step == 1 else plan["step2"]["passes"]
    out = {}
    for v in ids:
        out[v] = []
        for p in range(1, passes + 1):
            mine = [b for b in batches if b["variant"] == v and b["pass"] == p]
            first = [b for b in mine if not b.get("rerun_of")]
            reruns = [b for b in mine if b.get("rerun_of")]
            if not first:
                out[v].append({"pass": p, "batch": None, "orig": None})
                continue
            b = first[0]
            if b["status"] == "void":
                rr = [x for x in reruns if x["rerun_of"] == b["id"]]
                out[v].append({"pass": p, "batch": rr[0] if rr else None, "orig": b})
            else:
                out[v].append({"pass": p, "batch": b, "orig": None})
    return out


def variant_scores(plan, ids, step, batches, bscores):
    """做法的分數（6-2）。回傳 [{id, positions, score, stab, corr, usage, eliminated, incomplete}]。"""
    pos = positions(plan, ids, step, batches)
    res = []
    for v in ids:
        main, stab, corr, use, rows = [], [], [], [], []
        incomplete = False
        for p in pos[v]:
            b = p["batch"]
            if b is None or b["status"] not in ("done", "zero", "void"):
                incomplete = True
                rows.append({"pass": p["pass"], "batch": None if b is None else b["id"], "score": None})
                continue
            z = bscores[b["id"]]
            if b["status"] != "done":
                z = {k: 0.0 for k in z}
            main.append(z["total"])
            dead = z["insufficient"]
            stab.append(0.0 if dead else z["tries"] + z["placeholders"])
            corr.append(0.0 if dead else z["answers"] + z["first_errors"])
            if z["eligible"]:
                use.append(b["usage_eq"])
            rows.append({"pass": p["pass"], "batch": b["id"], "orig": p["orig"]["id"] if p["orig"] else None,
                         "status": b["status"], "score": z["total"], "parts": {k: z[k] for k in
                         ("answers", "first_errors", "tries", "placeholders", "time", "rough")}})
        mean = lambda xs: sum(xs) / len(xs) if xs else 0.0                     # noqa: E731
        res.append({"id": v, "positions": rows, "score": mean(main), "stab": mean(stab), "corr": mean(corr),
                    "usage": mean(use) if use else math.inf, "incomplete": incomplete, "no_data": not main,
                    "eliminated": bool(main) and not incomplete and all(x == 0 for x in main),
                    "spread": (max(main) - min(main)) if main else 0.0})
    return res


EPS = 1e-9


def rank(entries, threshold, finalists_max):
    """名次與進第二步的名單（6-3）。entries：variant_scores 的結果。回傳 (名次的做法代號, 名單, 組)。"""
    # 淘汰的、一批都還沒收的（私有端中途重跑；D0075 B06）不排名次
    live = sorted((e for e in entries if not e["eliminated"] and not e.get("no_data")), key=lambda e: (-e["score"], e["id"]))
    groups, left = [], list(live)
    while left:
        base = left[0]
        grp = [e for e in left if base["score"] - e["score"] <= threshold + EPS]
        left = [e for e in left if e not in grp]
        grp.sort(key=lambda e: (-e["stab"], e["usage"], -e["corr"], e["id"]))
        groups.append(grp)
    order = [e for g in groups for e in g]
    top = order[:2]
    if len(order) >= 3 and abs(order[2]["score"] - min(e["score"] for e in top)) <= threshold + EPS:
        top = order[:3]
    return [e["id"] for e in order], [e["id"] for e in top[:finalists_max]], [[e["id"] for e in g] for g in groups]


# ---------- 一步、全部 ----------

def step_result(env, progress, step):
    """一步的結果。同一次執行裡算過就重用（D0075 B11）。"""
    cache = env.__dict__.setdefault("_steps", {})
    if step not in cache:
        cache[step] = _step_result(env, progress, step)
    return cache[step]


def _step_result(env, progress, step):
    plan = env.plan
    by_id = {b["id"]: b for b in progress["batches"]}
    bs = [b for b in progress["batches"] if b["step"] == step and b.get("collected")]
    if step == 1:
        ids = P.active_variants(plan)
    else:
        ids = list(progress.get("finalists") or [])
    ms = [collect_batch(env, b, progress, by_id) for b in bs]
    scores = score_batches(env, ms)
    vs = variant_scores(plan, ids, step, ms, scores)
    order, names, groups = rank(vs, plan["tie"]["threshold"], plan["step2"]["finalists_max"])
    return {"step": step, "batches": ms, "scores": scores, "variants": vs, "order": order, "finalists": names,
            "groups": groups, "complete": all(not v["incomplete"] for v in vs)}


def finalists_of(env, progress):
    """第一步全部收完之後，算進第二步的名單。"""
    return step_result(env, progress, 1)["finalists"]


def build_report(env, progress):
    r1 = step_result(env, progress, 1)
    r2 = step_result(env, progress, 2) if progress.get("finalists") else None
    last = r2 or r1
    models = {}                         # 同一個階段在所有批自報的 MODEL；A、B、C 本來就是不同的 AI，只比同一個階段（0 第 4 條）
    for r in (r1, r2):
        for m in (r or {}).get("batches") or []:
            for c, xs in (m.get("models") or {}).items():
                models.setdefault(c, [])
                models[c] += [x for x in xs if x not in models[c]]
    return {"plan_sha256": progress.get("plan_sha256"), "sample_sha256": progress.get("sample_sha256"),
            "phase": progress.get("phase"), "step1": _public(r1), "step2": _public(r2) if r2 else None,
            "finalists": progress.get("finalists"), "models": models,
            # 建議只在決定它的那一步全部收完才給（中途的私有報告不給；D0075 B06）
            "recommendation": last["order"][:1] if last["complete"] and progress.get("finalists") is not None else [],
            "limits": LIMITS}


def _public(r):
    """報告用：拿掉明細（逐字對錯）；inf 換成 null。"""
    out = {"step": r["step"], "order": r["order"], "finalists": r["finalists"], "groups": r["groups"],
           "complete": r["complete"], "batches": [], "variants": []}
    for m in r["batches"]:
        d = {k: v for k, v in m.items() if not k.startswith("_")}
        d["score"] = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r["scores"][m["id"]].items()}
        out["batches"].append(d)
    for v in r["variants"]:
        out["variants"].append({k: (None if isinstance(x, float) and math.isinf(x) else x) for k, x in v.items()})
    return out


LIMITS = ["名次建立在「AI 只讀 prompt 指定的檔」這個假設上，程式驗不了",
          "名次只代表有測到的項目（對答案的格子、格式與規則、完整性、耗時）；中文意思寫得對不對沒有測",
          "耗時包含 Claude 被叫醒的延遲、GitHub 排隊、短暫停；V2 的耗時換算是線性的估算",
          "估算用量看不到思考用掉的量；「實際用量」欄位留給人填，不計分",
          "同一個做法各位置之間的差距就是實測的雜訊；門檻是否合適看這個差距",
          "計分規則不防刻意操縱；樣本都是 A1～B1 的常用字，正確性可能沒有鑑別度",
          "第 1 次交付沒通過時，診斷數字讀 attempts/ 的輸出檔；那些檔沒有登記 sha256，只當診斷、不進排名"]


# ---------- Markdown ----------

def _f(x, nd=1):
    return "—" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def _pct(lost, total):
    return f"{lost}／{total}（{100 * lost / total:.1f}%）" if total else f"{lost}／0"


def _band_name(b):
    b = int(b)
    return f"{b * BAND + 1}～{(b + 1) * BAND}"


def render_md(rep):
    out = ["# B1 測試報告", "",
           f"- 計畫檔 sha256：{rep['plan_sha256']}", f"- 樣本檔 sha256：{rep['sample_sha256']}", f"- 狀態：{rep['phase']}",
           "- 各階段自報的 MODEL：" + ("；".join(f"{c} {', '.join(_esc(x) for x in xs) or '—'}" + ("（不一致）" if len(xs) > 1 else "")
                                              for c, xs in sorted((rep.get("models") or {}).items())) or "—"), ""]
    actual = rep.get("finalists")
    for key, title in (("step1", "第一步（只跑 A）"), ("step2", "第二步（A→B→C）")):
        s = rep.get(key)
        if not s:
            continue
        out += [f"## {title}", "", "名次：" + (" > ".join(s["order"]) or "（沒有做法可以排）"), ""]
        if key == "step1":
            out.append("進第二步：" + ("尚未決定" if actual is None else (", ".join(actual) or "無")))
            if actual is not None and list(s["finalists"]) != list(actual):
                out.append(f"（照第一步分數算出的名單是 {', '.join(s['finalists']) or '無'}；實際的名單以上一行為準）")
            out.append("")
        if not s["complete"]:
            out += ["> 有做法的位置還沒有結果（尚未收完），分數只供參考，不給建議。", ""]
        tie = {v: g for g in s["groups"] if len(g) > 1 for v in g}
        out += ["| 做法 | 分數 | 位置分數 | 位置差距 | 完整與穩定 | 正確性 | 估算用量（等效100字） | 實際用量（人填） | 標記 |",
                "|---|---|---|---|---|---|---|---|---|"]
        for v in s["variants"]:
            flags = []
            if v.get("no_data"):
                flags.append("沒有已收的批")
            if v["eliminated"]:
                flags.append("淘汰")
            if v["incomplete"]:
                flags.append("未完成")
            if v["id"] in tie:
                flags.append("分不出來（同組 " + "、".join(tie[v["id"]]) + "）")
            for p in v["positions"]:
                if p.get("orig"):
                    flags.append(f"補跑 {p['orig']}→{p['batch']}")
                if p.get("status") in ("zero", "void"):
                    flags.append(f"位置{p['pass']}被跳過")
            score = "—" if v.get("no_data") else _f(v["score"])
            out.append(f"| {v['id']} | {score} | " + "、".join(_f(p['score']) for p in v["positions"])
                       + f" | {_f(v['spread'])} | {_f(v['stab'])} | {_f(v['corr'])} | {_f(v['usage'], 0)} |  | {'、'.join(flags) or '—'} |")
        out += ["", "#### 各位置的六項分數", "",
                "| 做法 | 遍 | 批 | 對答案 | 第1次ERROR | 第幾次通過 | 沒交出內容 | 耗時 | 不順 | 位置分數 |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for v in s["variants"]:
            for p in v["positions"]:
                pt = p.get("parts")
                cells = " | ".join(_f(pt[k]) for k in PARTS) if pt else " | ".join("—" for _ in PARTS)
                out.append(f"| {v['id']} | {p['pass']} | {p.get('batch') or '—'} | {cells} | {_f(p.get('score'))} |")
        out += ["", "### 每一批", "",
                "| 批 | 做法 | 遍 | 狀態 | 總分 | 對答案（錯／格） | 前75字 | 第1次ERROR | 第幾次通過 | 沒交出內容 | 耗時 | 不順 | 派工 " +
                ("A/B/C" if key == "step2" else "A") + " | 估算用量（實際／等效） | 標記 |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for b in s["batches"]:
            z = b["score"]
            if b["status"] != "done":
                stop = b.get("stop") or {}
                out.append(f"| {b['id']} | {b['variant']} | {b['pass']} | {b['status']} | 0.0 | — | — | — | — | — | — | — | — | — | "
                           f"被跳過：{stop.get('round', '')} {stop.get('stage', '')} {stop.get('reason', '')} |")
                continue
            flags = list(b["flags"]) + (["覆蓋不足"] if z["insufficient"] else []) + ([f"補跑自 {b['rerun_of']}"] if b["rerun_of"] else [])
            disp = "/".join(str(b["dispatch"].get(c, 0)) for c in ("ABC" if key == "step2" else "A"))
            out.append(f"| {b['id']} | {b['variant']} | {b['pass']} | done | {_f(z['total'])} | {_pct(b['lost'], b['cells'])} | "
                       f"{_pct(*b['first75'])} | {b['first_errors']} | {b['tries']} | {b['placeholders']} | {_f(b['time_sec'], 0)} 秒 | "
                       f"{b['rough']} | {disp} | {_f(b['usage'], 0)}／{_f(b['usage_eq'], 0)} | {'、'.join(flags) or '—'} |")
        out += ["", "### 各組與各段的錯誤率、中文品質、紀錄", ""]
        for b in s["batches"]:
            if b["status"] != "done":
                continue
            out.append(f"- **{b['id']}**（{b['variant']}）")
            out.append("  - 各組：" + "；".join(f"{_esc(g)} {_pct(*c)}" for g, c in b["groups"].items()))
            out.append("  - 各段：" + "；".join(f"{_band_name(k)} {_pct(*c)}" for k, c in b["band_lost"].items()))
            out.append("  - 中文品質（正規化的 A，只列出）：" + "；".join(
                f"{_band_name(k)} 義項平均 {_f(q['senses_avg'], 2)}、意思平均 {_f(q['meanings_avg'], 2)}、"
                f"中文提示沒被收進去 {q['i2']}／{q['i2_words']}" for k, q in b["quality"].items()))
            if key == "step2":
                bb, cc, af = b["b"], b["c"], b["a_to_f"]
                out.append(f"  - B 的問題：高 {bb['b_high']}、中 {bb['b_medium']}、低 {bb['b_low']}、不確定 {bb['b_uncertain']}、"
                           f"無效 {bb['b_invalid']}、衝突 {bb['b_conflict']}；C：apply {cc['c_apply']}、skip {cc['c_skip']}、extra {cc['c_extra']}；"
                           f"A 到 F 的修改率 {af['changed']}／{af['in_f']}" + (f"（{100 * af['rate']:.1f}%）" if af["rate"] is not None else "")
                           + ("；不逐欄比的字：" + "、".join(f"{k} {n}" for k, n in af["special"].items()) if af["special"] else ""))
            out.append("  - MODEL：" + "；".join(f"{c} {', '.join(_esc(x) for x in xs) or '—'}" for c, xs in b["models"].items())
                       + f"；第 1 次交付對答案錯的格數（診斷）{b['first_delivery_lost']}")
        out.append("")
    rec = rep["recommendation"]
    out += ["## 建議", "", ("第一名：" + ", ".join(rec) + "。" if rec else
                              "測試已完成，沒有符合排名條件的做法。" if rep["phase"] == "finished" else "還不能給建議（測試尚未全部收完）。")
            + "每輪字數由使用者看報告決定；程式不自動切正式輪次。", "",
            "## 已知限制", ""] + [f"- {x}" for x in rep["limits"]]
    return "\n".join(out) + "\n"


def _esc(s):
    return re.sub(r"[|<>`\r\n]", " ", D.safe(str(s)))[:80]


def render_detail(env, progress):
    """逐字對錯（含答案；只放私有端）。"""
    out = ["# B1 逐字對錯明細", "", "> 含標準答案，不能放進 A、B、C 讀得到的地方。", ""]
    by_word = {}
    for step in (1, 2):
        if step == 2 and not progress.get("finalists"):
            continue
        r = step_result(env, progress, step)
        for m in r["batches"]:
            if m["status"] != "done":
                continue
            out += [f"## {m['id']}（{m['variant']}、第{step}步第{m['pass']}遍）", ""]
            for rd in m["_rounds"]:
                for x in rd["wrong"]:
                    out.append(f"- {D.safe(x['word'])}｜{x['field']}｜答案 {x['answer']!r}｜" +
                               ("沒有這個詞性的義項" if x["no_pos"] else f"輸出 {D.safe(repr(x['got']))}"))
                    by_word.setdefault(x["word"], []).append(m["id"])
                for w, why in rd["unscored_words"].items():
                    out.append(f"- {w}：沒評到（{why}）")
                    by_word.setdefault(w, []).append(m["id"])
            out.append("")
    out += ["## 每個字在各批錯的格數", ""]
    for w in env.words:
        if w in by_word:
            counts = {}
            for b in by_word[w]:
                counts[b] = counts.get(b, 0) + 1
            out.append(f"- {w}：" + "、".join(f"{b}×{n}" for b, n in sorted(counts.items())))
    return "\n".join(out) + "\n"


# ---------- 命令列 ----------

def load_progress(repo):
    try:
        return D.read_json(os.path.join(repo, PROGRESS), "進度檔")
    except D.Fatal as e:
        raise Fatal(str(e))


def _main(argv):
    ap = argparse.ArgumentParser(description="B1 測試的報告與名單")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report")
    r.add_argument("--repo", required=True)
    r.add_argument("--plan", required=True)
    r.add_argument("--sample", required=True)
    r.add_argument("--answers", required=True)
    r.add_argument("--out-dir", required=True)
    r.add_argument("--detail", action="store_true")
    a = ap.parse_args(argv)
    try:
        plan = P.load_plan(a.plan)
        errs = P.check_plan(plan) + P.check_files(plan, a.sample, a.answers)
        if errs:
            raise Fatal("計畫檔或資料檔不合格：" + "；".join(errs))
        progress = load_progress(a.repo)
        for path, key, what in ((a.plan, "plan_sha256", "計畫檔"), (a.sample, "sample_sha256", "樣本檔")):
            with open(path, "rb") as f:
                if _sha(f.read()) != progress.get(key):        # 和 advance 一樣核對進度檔鎖定的版本（D0075 B07）
                    raise Fatal(f"{what}的 sha256 和進度檔鎖定的不同")
        env = Env.load(a.repo, plan, a.sample, a.answers)
    except P.Fatal as e:
        raise Fatal(str(e))
    try:
        rep = build_report(env, progress)
        first = step_result(env, progress, 1)
        os.makedirs(a.out_dir, exist_ok=True)
        rep["finalists_computed"] = first["finalists"]
        _write(os.path.join(a.out_dir, "de_b1_report.json"), json.dumps(rep, ensure_ascii=False, indent=1, allow_nan=False) + "\n")
        _write(os.path.join(a.out_dir, "de_b1_report.md"), render_md(rep))
        _write(os.path.join(a.out_dir, "de_b1_names.txt"), (",".join(first["finalists"]) or "none") + "\n")
        if a.detail:
            _write(os.path.join(a.out_dir, "de_b1_detail.md"), render_detail(env, progress))
    finally:
        env.close()
    print("進第二步的名單（照目前已收的批算）：" + (",".join(first["finalists"]) or "none"))
    return 0


def _write(path, text):
    with open(path, "w", encoding="utf-8", errors="backslashreplace", newline="\n") as f:
        f.write(text)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        return _main(argv)
    except DataBad as e:
        print(f"[de_b1_report] 資料對不上，不出名次：{e}", file=sys.stderr)
        return 1
    except Fatal as e:
        print(f"[de_b1_report] {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
