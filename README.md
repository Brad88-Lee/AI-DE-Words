# AI-DE-Words

德語版「My First Words」單字資料的自動生成流程（A1～B1，5,566 詞條）。

**狀態：A5 第 ③ 段（程式、測試、資料檔、A／B／C 的 prompt、`CLAUDE.md`、`AGENTS.md`、兩個 workflow）。workflow 的 GitHub 這一側在 A6 第 ① 段（2026-12-04）實際跑過一輪（交付由人開 PR 模擬）；A6 第 ② 段（2026-12-06～09）建好排程任務（Claude、Codex），用三輪、各 3 個字的測試輪次跑過 AI 交付（見 `docs/de_pipeline.md` 第 ③ 段最後一節）。目前任務與排程都暫停，`main` 上沒有 `state.json`，所以不會處理任何東西。**

| 位置 | 內容 |
|---|---|
| `scripts/` | D 檢查、套用、總管、收尾、時鐘、看門狗、B1 測試流程、workflow 的串接腳本 `de_event.py`；`de_check_rules.json` 是規則登記表 |
| `.github/workflows/` | `de_steward.yml`（總管：PR 事件、手動表單、每小時時鐘）、`de_watchdog.yml`（看門狗）；操作與設定頁步驟見手冊第 ③ 段 |
| `tests/` | 單元測試與本機實跑（真的 git、假的 `gh`） |
| `b1/` | B1 測試用的 100 字樣本檔與計畫檔 |
| `de_paradigm.json` | 12 個極不規則動詞的完整變化 |
| `de_word_index.json` | 全部詞條與級別（給檢查程式查） |
| `de_used_emoji.txt` | 已用過的 emoji（目前是空的） |
| `docs/de_pipeline.md` | 操作手冊：每支命令、檔案格式、結束碼、已知限制 |
| `prompts/` | A（生成）、B（審查）、C（決定）的 prompt |
| `CLAUDE.md`、`AGENTS.md` | 管線排程任務的規則（Claude 做 A、C；Codex 做 B） |

## 驗證

需要 Python 3 與 `emoji` 套件（`python3 -m pip install emoji`），一律用 `-I` 執行。

```
python3 -I -m unittest discover -s tests        # 全部測試，約 10 分鐘；沒有答案檔時有 34 項會跳過
```

## 不放在這裡的東西

- 標準答案檔（B1 測試對答案用）：不進任何 repo。
- 課本章節對應、書中例句與解釋、官方字表檔。
- 密碼與金鑰。
