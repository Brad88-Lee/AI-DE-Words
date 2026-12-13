# AI-DE-Words

德語版「My First Words」單字資料的自動生成流程（A1～B1，5,566 詞條）。

**狀態：B1（單字版型試跑與比較）在 2026-12-11 做完，結果見 `docs/de_pipeline.md`。`main` 已換成正式輪次：`state.json` 是 `W0001`、`stopped`，正式輪次檔 `word/W0001.json`～`word/W0056.json`（56 輪、5,566 詞條）已放齊。還沒開跑：Claude 與 Codex 的排程任務都停用，送出 `continue` 之前不會派工。**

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
