"""大陸／非台灣用語清單（de_check_word.py 的 W7a 用）。

以英文版 scripts/taiwan_terms.py（實跑 118 輪用的那一份）為底。
與英文版的差別：拿掉「地鐵」（德語的 U-Bahn 譯成地鐵是正常的，留著只會一直誤報；使用者 2026-11-20 決定）。
德語版要增刪，改這一份，不要回頭改英文版。
"""
MAINLAND = ("軟件 視頻 質量 信息 網絡 程序 出租車 土豆 鼠標 屏幕 內存 公交車 酸奶 頭盔 默認 激活 文檔 硬盤 "
            "服務器 調試 登錄 短信 校服 堵塞 項目 打印 激光 優化 數據庫 老師傅").split()
# 在特定情境下台灣也會用，附註提醒人工確認。值是附註文字。
CONTEXT_NOTES = {
    '質量': 'mass 在物理上台灣也用「質量」；指品質時才是大陸用語',
    '程序': 'program 指程式時才是大陸用語；「手術程序」等正式用法可保留',
}
# 這些詞若該字的 topics 含「科學」，視為物理／科學用法，不警告。
SCIENCE_OK = {'質量'}


def hits(texts, topics=()):
    """回傳 [(term, note)]。texts 是要掃描的字串列表；同一詞只回報一次。"""
    blob = '\n'.join(t for t in texts if t)
    out = []
    for m in MAINLAND:
        if m in blob:
            if m in SCIENCE_OK and '科學' in (topics or ()):
                continue
            out.append((m, CONTEXT_NOTES.get(m, '')))
    return out
