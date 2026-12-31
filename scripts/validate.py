# -*- coding: utf-8 -*-
"""
T2-4: 洛陽名園記 和訳・解説ページの総合検証スクリプト。

検証項目:
  1. Phase 0/1 の確定値: 原文44行・行分割416行（見出し21・散文395）・復元一致・層別件数・
     和訳416行（空訳0）・人物／園名／地名／用語223件・GIS19園（対応2／推定6／未収録11）・
     校注表示選定35件（必須2＋選定33）・校注候補96件・解説カード35枚。
  2. 生成物の再現性: index.html が scripts/build_page.py の再生成結果と一致すること。
  3. 表示行の照合: HTML の t-row 416行が L001〜L416 のアンカーを持ち、原文・和訳・層タグが
     行対応表／和訳JSONと1対1に一致すること。校注35件が対象行に表示されること。
  4. 目次・層タグ・フィルタ・カード: 目次24節、層バッジ5種、カード35枚・カテゴリ集計・
     行参照の実在・entity 223項目の表示・必須カード（湖園兼六句・作者表記）。
  5. T2-3 メタ情報: title/description/canonical/OGP/Twitter/license、OGP画像1200x630、
     noscript、出典・底本未確定・作者表記異同・校注・GIS/ポータルリンク、単一HTML。
  6. スマートフォン対応: viewport、@media (max-width: 900px)、1カラム化・mobile-only・
     タッチ操作用のボタン／アンカー・横スクロール対策（table-wrap・overflow-wrap）。
  7. 旧数値なし: 公開ページ・解説カードに旧数値（309行・175件・25枚・10,245 等）がないこと。
  8. 公開範囲: 公開HTMLの href/src が許可先のみ、FTPホワイトリストが index.html と
     assets/ogp.png のみ、宛先が /public_html/hobby/史書/洛陽名園記、認証情報の直書きなし。
     TASKS.md の T1・T2 がチェック済み、T3 が未チェックであること。
  9. スクリーンショット: docs/screenshots/ に PC幅・モバイル幅の画像があること（あればサイズ確認）。

使い方: python scripts/validate.py
"""
from __future__ import annotations

import html as html_mod
import importlib.util
import json
import re
import struct
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

errors: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        errors.append(msg)


def strip_tags(s: str) -> str:
    return html_mod.unescape(re.sub(r"<[^>]+>", "", s))


def load_json(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")

    LINE_COUNT = 416
    PARA_COUNT = 44
    FILE_CHARS = 4047
    TRANSLATION_CHARS = 10383
    ENTITY_COUNT = 223
    CARD_COUNT = 35
    ANN_COUNT = 35

    # ------------------------------------------------------------------
    # 1. Phase 0/1 の確定値
    # ------------------------------------------------------------------
    src_paras = (ROOT / "原文" / "洛陽名園記.txt").read_text(encoding="utf-8").splitlines()
    split_lines = (ROOT / "原文" / "洛陽名園記_行分割.txt").read_text(encoding="utf-8").splitlines()
    check(len(src_paras) == PARA_COUNT, f"原文正本の行数が{PARA_COUNT}ではない: {len(src_paras)}")
    check(len(split_lines) == LINE_COUNT, f"行分割が{LINE_COUNT}行ではない: {len(split_lines)}")
    check(sum(len(x) for x in src_paras) == FILE_CHARS, "原文正本の字数が4,047ではない")
    check("".join(split_lines) == "".join(src_paras), "行分割を連結しても原文正本と一致しない")

    split = load_json("原文/行対応表.json")
    tr = load_json("和訳/洛陽名園記_和訳.json")
    en = load_json("解説/人物地名用語一覧.json")
    cards_doc = load_json("解説/解説カード.json")
    gis = load_json("解説/GIS対応表.json")
    ann = load_json("解説/校注表示選定.json")
    rows = tr["rows"]
    srows = split["rows"]
    all_ids = {r["line_id"] for r in rows}
    id_list = [r["line_id"] for r in rows]

    check(len(srows) == LINE_COUNT and len(rows) == LINE_COUNT, "行対応表／和訳の行数が416ではない")
    check(id_list == [f"L{i:03d}" for i in range(1, LINE_COUNT + 1)], "line_id が L001..L416 の連番ではない")
    check(tr["stats"]["translated_lines"] == LINE_COUNT and not any(not r["translation"].strip() for r in rows), "空の和訳がある")
    check(sum(len(r["translation"]) for r in rows) == TRANSLATION_CHARS, "訳文字数が10,383ではない")
    check(split["stats"]["heading_lines"] == 21 and split["stats"]["prose_lines"] == 395, "見出し21・散文395でない")
    layers = Counter(r["layer"] for r in rows)
    check(layers == Counter({"原序": 69, "本文": 321, "靖康付加文": 2, "邵博記": 6, "陳瑗書": 18}), f"層別件数が不一致: {dict(layers)}")
    check(sum(len(p) for p in split_lines) == FILE_CHARS, "行分割の総字数が4,047ではない")
    # 行対応表と和訳の原文一致
    check(all(a["text"] == b["original"] and a["layer"] == b["layer"] and a["section_id"] == b["section_id"] for a, b in zip(srows, rows)), "行対応表と和訳が不一致")
    check(en["total"] == ENTITY_COUNT == len(en["items"]), f"人物地名用語が{ENTITY_COUNT}件ではない: {en['total']}")
    check(gis["total"] == 19 and gis["counts"] == {"対応": 2, "推定": 6, "未収録": 11}, "GIS対応表の件数が想定と異なる")
    check(gis["gis_placed"] == 8 and gis["gis_unplaced"] == 11, "GIS配置8・未配置11でない")
    check(ann["total"] == ANN_COUNT == len(ann["items"]) and ann["counts"] == {"必須": 2, "選定": 33}, "校注表示選定が35件（必須2・選定33）でない")
    cand_md = (ROOT / "原文" / "校注候補_対校.md").read_text(encoding="utf-8")
    check([int(x.group(1)) for x in re.finditer(r"^\| (\d+) \|", cand_md, re.M)] == list(range(1, 97)), "校注候補96件の連番が一致しない")
    check(len(cards_doc["cards"]) == CARD_COUNT, f"解説カードが{CARD_COUNT}枚ではない: {len(cards_doc['cards'])}")

    # ------------------------------------------------------------------
    # 2. 生成物の存在と再生成一致
    # ------------------------------------------------------------------
    for rel in ("index.html", "解説/解説カード.json", "解説/GIS対応表.json", "解説/校注表示選定.json",
                "assets/ogp.png", "assets/page.css", "assets/custom.css", "LICENSE"):
        check((ROOT / rel).is_file(), f"ファイルが存在しない: {rel}")
    import build_page
    data = build_page.load_data()
    expected_html = build_page.build_html(data)
    html_text = (ROOT / "index.html").read_text(encoding="utf-8")
    check(expected_html == html_text, "index.html が現在の入力データからの再生成結果と一致しない（scripts/build_page.py を再実行）")

    # ------------------------------------------------------------------
    # 3. 行（row）の照合
    # ------------------------------------------------------------------
    markers = list(re.finditer(r'<div id="(L\d{3})" class="t-row', html_text))
    check(len(markers) == LINE_COUNT, f"HTML の t-row が{LINE_COUNT}行ではない: {len(markers)}")
    nav_pos = html_text.find('<div class="nav-bottom">')
    chunks: list[str] = []
    for i, m in enumerate(markers):
        end = markers[i + 1].start() if i + 1 < len(markers) else nav_pos
        chunks.append(html_text[m.start():end])
    check(len(chunks) == LINE_COUNT, "row チャンク数が416ではない")

    ann_by_line: dict[str, list[dict]] = {}
    for a in ann["items"]:
        for lid in a["line_ids"]:
            ann_by_line.setdefault(lid, []).append(a)
    ann_lines_total = 0
    for i, (chunk, row) in enumerate(zip(chunks, rows)):
        lid = row["line_id"]
        m_id = re.search(r'<div id="(L\d{3})"', chunk)
        check(bool(m_id) and m_id.group(1) == lid, f"{lid}: 行アンカーIDが一致しない")
        check(f'data-line-id="{lid}"' in chunk, f"{lid}: data-line-id が一致しない")
        check(f'data-layer="{row["layer"]}"' in chunk, f"{lid}: data-layer が一致しない")
        m_tr = re.search(r'<p class="translation-line[^"]*"[^>]*>(.*?)</p>', chunk, re.S)
        check(bool(m_tr), f"{lid}: 和訳行が見つからない")
        if m_tr:
            vis = strip_tags(m_tr.group(1))
            vis = re.sub(r"校注$", "", vis)  # CSS ::after ではなく実テキストは無いが念のため
            check(vis == row["translation"], f"{lid}: 表示和訳が和訳JSONと不一致")
        m_or = re.search(r'<span class="orig-text">(.*?)</span>', chunk, re.S)
        check(bool(m_or), f"{lid}: 原文表示が見つからない")
        if m_or:
            check(strip_tags(m_or.group(1)) == row["original"], f"{lid}: 表示原文が原文と不一致")
        # 校注
        expected_anns = ann_by_line.get(lid, [])
        if expected_anns:
            ann_lines_total += 1
            found = re.findall(r'data-ann-id="(A\d{2})"', chunk)
            exp_ids = sorted(a["id"] for a in expected_anns)
            check(sorted(found) == exp_ids, f"{lid}: 校注IDが一致しない: {found} vs {exp_ids}")
            for a in expected_anns:
                if a["display"] not in strip_tags(chunk):
                    errors.append(f"{lid}: 校注 {a['id']} の表示文が一致しない")
        else:
            check('class="annotation-box"' not in chunk, f"{lid}: 校注対象外の行に校注表示がある")
    check(ann_lines_total == len(ann_by_line), f"校注表示行数が一致しない: {ann_lines_total} vs {len(ann_by_line)}")
    check("{r(" not in html_text and "&#x27;" not in html_text, "HTMLに生のテンプレート断片や不要なエスケープが残っている")

    # ------------------------------------------------------------------
    # 4. 目次・層タグ・カード
    # ------------------------------------------------------------------
    sections = [r for i, r in enumerate(rows) if i == 0 or r["section_id"] != rows[i - 1]["section_id"]]
    check(len(sections) == 24, f"節数が24ではない: {len(sections)}")
    toc_links = re.findall(r'class="toc-chapter-link" href="#(L\d{3})" data-jump-line="(L\d{3})"', html_text)
    check(len(toc_links) == 24, f"目次の節リンクが24ではない: {len(toc_links)}")
    check([a for a, _ in toc_links] == [r["line_id"] for r in sections], "目次リンクの行IDが節の先頭と一致しない")
    check(html_text.count('class="layer-badge layer-') >= 24 * 1, "層バッジが目次・見出しに表示されていない")
    for cls in ("layer-joyo", "layer-honbun", "layer-jingkang", "layer-shao", "layer-chen"):
        check(f'class="layer-badge {cls}"' in html_text, f"層バッジ {cls} がない")
    # カード
    card_ids = [c["id"] for c in cards_doc["cards"]]
    check(len(set(card_ids)) == len(card_ids), "カードIDが重複")
    ccount = Counter(c["category"] for c in cards_doc["cards"])
    check(dict(ccount) == {"overview": 4, "source": 4, "gardens": 19, "people": 1, "glossary": 5, "collation": 2}, f"カードのカテゴリ集計が不一致: {dict(ccount)}")
    check(sum(1 for c in cards_doc["cards"] if c.get("entity_category")) == 6, "entity_category カードが6枚でない")
    ent_cats = Counter(x["category"] for x in en["items"])
    check(sum(ent_cats[c["entity_category"]] for c in cards_doc["cards"] if c.get("entity_category")) == ENTITY_COUNT, "entityカードの収録件数合計が223でない")
    # 行参照（全カード・本文に実在するか）
    refs_used = set(re.findall(r'data-jump-line="(L\d{3})"', html_text))
    check(refs_used <= all_ids, f"未知の行ID参照: {sorted(refs_used - all_ids)[:10]}")
    # HTML内のカード数・entity-card数
    check(len(re.findall(r'<section class="comm-card"', html_text)) == CARD_COUNT, "HTMLのカード数が35でない")
    check(len(re.findall(r'<article class="entity-card"', html_text)) == ENTITY_COUNT, f"HTMLのentity-card数が{ENTITY_COUNT}でない")
    check('data-card-id="co-01"' in html_text and "湖園「兼六」句の異同" in html_text, "湖園兼六句の必須カードがない")
    check('data-card-id="src-02"' in html_text and "作者表記の異同（李格非／李廌）" in html_text, "作者表記の必須カードがない")
    check('data-card-id="g18"' in html_text and "18 湖園" in html_text, "湖園の園カードがない")
    # row_range の整合
    for c in cards_doc["cards"]:
        rr = c.get("row_range")
        if rr:
            check(len(rr) == 2 and rr[0] in all_ids and rr[1] in all_ids and int(rr[0][1:]) <= int(rr[1][1:]), f"{c['id']}: row_range が不正: {rr}")

    # ------------------------------------------------------------------
    # 5. T2-3 メタ情報・リンク
    # ------------------------------------------------------------------
    for needle in ('<meta name="viewport" content="width=device-width, initial-scale=1.0">',
                   '<link rel="canonical" href="https://aki-asahi.com/hobby/史書/洛陽名園記/index.html">',
                   '<meta property="og:title"', '<meta property="og:image" content="https://aki-asahi.com/hobby/史書/洛陽名園記/assets/ogp.png">',
                   '<meta name="twitter:card" content="summary_large_image">', '<meta name="license"',
                   "<noscript>", "底本（版本）は未確定です", "底本未確定", "CC BY-SA 4.0",
                   "AIによる翻訳", "作者表記", "李格非", "李廌", "校注35件", "兼六"):
        check(needle in html_text, f"HTMLに必要な文言・メタがない: {needle[:50]}")
    check('id="gis-link" href="../洛陽伽藍記/map/index.html"' in html_text, "GIS（北宋レイヤー）リンクがない／宛先が不正")
    check('id="portal-back-link" href="../史書.html"' in html_text, "ポータルへのパンくずリンクがない／宛先が不正")
    check('href="../史書.html"' in html_text and "史書ポータル" in html_text, "ポータルリンクがない")
    check('<link rel="stylesheet"' not in html_text and '<script src=' not in html_text, "単一HTMLではなく外部CSS/JSを参照している")
    # OGP画像サイズ
    ogp = (ROOT / "assets" / "ogp.png").read_bytes()
    check(ogp[:8] == b"\x89PNG\r\n\x1a\n", "ogp.png がPNGではない")
    w, h = struct.unpack(">II", ogp[16:24])
    check((w, h) == (1200, 630), f"ogp.png のサイズが1200x630ではない: {w}x{h}")

    # ------------------------------------------------------------------
    # 6. スマートフォン対応
    # ------------------------------------------------------------------
    check("@media (max-width: 900px)" in html_text, "モバイル用 @media (max-width: 900px) がない")
    check("body.has-commentary {\n    display: block;\n    height: auto;" in html_text or "min-height: 100vh;" in html_text, "モバイルで1カラム（高さ自動）にする上書きがない")
    check(".mobile-only { display: inline-flex !important; }" in html_text, "モバイル専用の切替ボタン表示がない")
    check("table-wrap" in html_text and ".table-wrap { width: 100%; max-width: 100%; overflow-x: auto;" in html_text, "表の横スクロール対策がない")
    check("overflow-wrap: anywhere" in html_text, "長語の折り返し対策がない")
    check("data-mode=\"left\"" in html_text and "data-mode=\"right\"" in html_text, "本文／解説の切替ボタンがない")
    check('class="pane-mini-btn mobile-only" href="#pane-right"' in html_text and 'href="#pane-left"' in html_text, "モバイルの本文↔解説ジャンプがない")

    # ------------------------------------------------------------------
    # 7. 旧数値なし
    # ------------------------------------------------------------------
    for bad in ("309行", "175件", "175項目", "25枚", "10,245"):
        check(bad not in html_text, f"公開HTMLに旧数値が残る: {bad}")
        check(bad not in json.dumps(cards_doc, ensure_ascii=False), f"解説カードに旧数値が残る: {bad}")
    # 公開ページの可視テキストに別書名が混ざっていない（CSSコメントの踏襲元明記は除く）
    visible_html = re.sub(r"<style>.*?</style>", "", html_text, flags=re.S)
    visible_html = re.sub(r"<script>.*?</script>", "", visible_html, flags=re.S)
    check("寺塔記" not in visible_html, "公開HTMLの可視テキストに別書名（寺塔記）が残る")
    check("寺塔記" not in json.dumps(cards_doc, ensure_ascii=False), "解説カードに別書名（寺塔記）が残る")

    # ------------------------------------------------------------------
    # 8. 公開範囲・FTP・TASKS
    # ------------------------------------------------------------------
    hrefs = re.findall(r'(?:href|src)="([^"]+)"', html_text)
    allowed_prefixes = ("#", "../史書.html", "../洛陽伽藍記/map/index.html", "https://aki-asahi.com/hobby/史書/洛陽名園記/")
    bad_hrefs = [h for h in hrefs if not h.startswith(allowed_prefixes)]
    check(not bad_hrefs, f"公開HTMLに許可外のリンク先がある: {bad_hrefs[:10]}")
    ftp_src = (ROOT / "scripts" / "ftp_upload_rymyj.py").read_text(encoding="utf-8")
    check('REMOTE_ROOT = "/public_html/hobby/史書/洛陽名園記"' in ftp_src, "FTP宛先が /public_html/hobby/史書/洛陽名園記 でない")
    check('("index.html", "index.html", "index.html")' in ftp_src and '("ogp.png", "assets/ogp.png", "assets/ogp.png")' in ftp_src, "FTPホワイトリストが index.html・assets/ogp.png のみでない")
    check(len(re.findall(r'^\s*\("[^"]+",\s*"[^"]+",\s*"[^"]+"\),?\s*$', ftp_src, re.M)) == 2, "FTPホワイトリストの件数が2件でない")
    check("FTP_PASS =" not in ftp_src and "password =" not in ftp_src.replace("password = os.environ.get", ""), "FTPスクリプトに認証情報の直書きがある")
    r = subprocess.run([sys.executable, str(SCRIPTS / "ftp_upload_rymyj.py"), "--dry-run"], capture_output=True, text=True, encoding="utf-8")
    check(r.returncode == 0 and "dry-run 完了" in r.stdout and "認証情報（環境変数）" in r.stdout and "未設定" in r.stdout or "設定あり" in r.stdout, "FTP dry-run が正常終了しない")
    check("接続しません" in r.stdout, "FTP dry-run が接続しない旨を表示していない")
    tasks = (ROOT / "TASKS.md").read_text(encoding="utf-8")
    for tid in ("T0-1", "T0-2", "T0-3", "T1-1", "T1-2", "T1-3", "T2-1", "T2-2", "T2-3", "T2-4"):
        check(re.search(rf"^- \[x\] {re.escape(tid)}\.", tasks, re.M) is not None, f"TASKS.md の {tid} がチェック済みでない")
    check(re.search(r"^- \[x\] T3-1\.", tasks, re.M) is not None, "TASKS.md の T3-1（公開）がチェック済みでない")
    for tid in ("T3-2", "T3-3"):
        check(re.search(rf"^- \[ \] {re.escape(tid)}\.", tasks, re.M) is not None, f"TASKS.md の {tid} が未チェックでない")

    # ------------------------------------------------------------------
    # 9. スクリーンショット（docs/screenshots/）
    # ------------------------------------------------------------------
    shots = ROOT / "docs" / "screenshots"
    if shots.is_dir():
        pc = sorted(shots.glob("pc_*.png"))
        sp = sorted(shots.glob("mobile_*.png"))
        check(len(pc) >= 1, "PC幅スクリーンショットが docs/screenshots/ にない")
        check(len(sp) >= 1, "モバイル幅スクリーンショットが docs/screenshots/ にない")
        for p in pc + sp:
            b = p.read_bytes()
            check(b[:8] == b"\x89PNG\r\n\x1a\n", f"{p.name} がPNGではない")
    else:
        errors.append("docs/screenshots/ ディレクトリがない（PC幅・モバイル幅のスクリーンショット）")

    print("=== Phase 2 総合検証 ===")
    print(f"原文: {len(src_paras)}行・{sum(len(x) for x in src_paras)}字 / 行分割: {len(srows)}行（見出し21・散文395） / 和訳: {len(rows)}行・{sum(len(r['translation']) for r in rows):,}字")
    print(f"層別: {dict(layers)}")
    print(f"人物地名用語: {en['total']}件 / GIS: 19園 対応{gis['counts']['対応']} 推定{gis['counts']['推定']} 未収録{gis['counts']['未収録']} / 校注表示: {ann['total']}件（行カバー {len(ann_by_line)}行）")
    print(f"解説カード: {len(cards_doc['cards'])}枚 {dict(ccount)} / entity-card {len(re.findall(r'<article class=.entity-card.', html_text))}件")
    print(f"目次: {len(toc_links)}節 / HTML: {len(html_text):,}文字 / OGP: {w}x{h}")
    print(f"エラー数: {len(errors)}")
    for e in errors:
        print("  ERROR:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
