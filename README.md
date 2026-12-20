# AI-DE-Words

德語版「My First Words」單字資料的自動生成流程（A1～B1，5,566 詞條）。

**狀態：正式輪次 `W0001`～`W0056`（5,566 詞條）在 2026-12-14 全部生成完；排程任務都已暫停。生成之後的修正寫在覆蓋檔 `fix/de_overrides.json`，成品是 `final/de_final.json`（由 `scripts/de_finalize.py` 產生，不手改）。經過與實測結果見 `docs/de_pipeline.md` 第 ⑤ 段。例句（25,060 句）在 2026-12-20 全部生成完，`state.json` 現在是 `E0055`、`done`；成品是 `final/de_examples.json`，見第 ⑥ 段。**

| 位置 | 內容 |
|---|---|
| `scripts/` | D 檢查、套用、總管、收尾、時鐘、看門狗、B1 測試流程、workflow 的串接腳本 `de_event.py`；`de_check_rules.json` 是規則登記表 |
| `.github/workflows/` | `de_steward.yml`（總管：PR 事件、手動表單、每小時時鐘）、`de_watchdog.yml`（看門狗）；操作與設定頁步驟見手冊第 ③ 段 |
| `tests/` | 單元測試與本機實跑（真的 git、假的 `gh`） |
| `b1/` | B1 測試用的 100 字樣本檔與計畫檔 |
| `word/`、`word_log/` | 正式輪次的輪次檔、各階段輸出、定稿 `W####F.json` 與回報（AI 與總管的產出，不手改） |
| `fix/de_overrides.json` | 生成之後的修正（覆蓋檔） |
| `fix/de_example_overrides.json` | 例句的修正（覆蓋檔） |
| `final/` | 單字成品 `de_final.json`、例句成品 `de_examples.json` 與各自的報告 |
| `de_paradigm.json` | 12 個極不規則動詞的完整變化 |
| `de_word_index.json` | 全部詞條與級別（給檢查程式查） |
| `de_used_emoji.txt` | 已用過的 emoji（總管每輪更新） |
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
