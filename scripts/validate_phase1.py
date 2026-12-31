# -*- coding: utf-8 -*-
"""
Phase 1（T1-1 / T1-2 / T1-3・校注表示選定）の検証スクリプト。

- 原文の段落正本（44行）と行分割（416行）の復元一致（source_line ごと・全体）
- 行IDの連番・一意性、層タグ・節ID・節名・見出しの一致
- 和訳が全行 1 対 1 で存在し、空欄・改行がないこと、原文行と一致すること
- 人物・園名・地名・用語一覧の件数・区分・参照行IDの実在
- GIS対応表（19園・対応／推定／未収録・親GISデータとの照合）
- 校注表示選定（必須2件＝湖園兼六句・作者表記を含むこと、行IDの実在）

使い方: python scripts/validate_phase1.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GIS_PARENT = ROOT.parent / "洛陽伽藍記" / "map" / "data" / "song_reenrich_spec.json"
errors: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        errors.append(msg)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    src = (ROOT / "原文" / "洛陽名園記.txt").read_text(encoding="utf-8").splitlines()
    meta = json.loads((ROOT / "原文" / "source_meta.json").read_text(encoding="utf-8"))
    split = json.loads((ROOT / "原文" / "行対応表.json").read_text(encoding="utf-8"))
    rows = split["rows"]
    stats = split["stats"]

    check(len(src) == 44, f"原文正本の行数が44ではない: {len(src)}")
    check(len(rows) == 416, f"行分割が416行ではない: {len(rows)}")
    ids = [r["line_id"] for r in rows]
    check(ids == [f"L{i:03d}" for i in range(1, len(rows) + 1)], "line_id が L001.. の連番ではない")
    check(len(set(ids)) == len(ids), "line_id が重複")

    # 復元一致（source_line ごと）
    by_src: dict[int, list[str]] = {}
    for r in rows:
        by_src.setdefault(r["source_line"], []).append(r["text"])
    mism = [sl for sl in range(1, 45) if "".join(by_src.get(sl, [])) != src[sl - 1]]
    check(not mism, f"復元不一致の source_line: {mism}")
    check("".join(r["text"] for r in rows) == "".join(src), "全体の連結が原文正本と一致しない")
    check(stats["total_lines"] == 416 and stats["split_chars"] == stats["source_chars"] == 4047, "行対応表 stats が不正")

    kinds = Counter(r["kind"] for r in rows)
    check(kinds == Counter({"heading": 21, "prose": 395}), f"kind 件数が想定と異なる: {dict(kinds)}")
    layers = Counter(r["layer"] for r in rows)
    check(layers == Counter({"原序": 69, "本文": 321, "靖康付加文": 2, "邵博記": 6, "陳瑗書": 18}), f"層別行数が想定と異なる: {dict(layers)}")
    headings = [r["text"] for r in rows if r["kind"] == "heading"]
    expected_headings = ["洛陽名園記原序", "富鄭公園", "董氏西園", "董氏東園", "環谿", "劉氏園", "叢春園", "天王院花園子", "歸仁園", "苖帥園", "趙韓王園", "李氏仁豐園", "松島", "東園", "紫金臺張氏園", "水北胡氏園", "大字寺園", "獨樂園", "湖園", "吕文穆園", "論曰"]
    check(headings == expected_headings, "見出し行の並びが想定と一致しない")
    # 各層・節の連続性（同一 section_id が飛び飛びにならない）
    seen = []
    for r in rows:
        if not seen or seen[-1] != r["section_id"]:
            seen.append(r["section_id"])
    check(len(seen) == len(set(seen)) == 24, f"節が連続していないか節数が24でない: {len(seen)}/{len(set(seen))}")
    # split_basis が全行に記録されている
    check(all(r["split_basis"].strip() for r in rows), "split_basis が空の行がある")

    # 和訳
    tr = json.loads((ROOT / "和訳" / "洛陽名園記_和訳.json").read_text(encoding="utf-8"))
    trows = tr["rows"]
    check(len(trows) == 416, f"和訳行数が416ではない: {len(trows)}")
    check([x["line_id"] for x in trows] == ids, "和訳の line_id が原文行と一致しない")
    empties = [x["line_id"] for x in trows if not str(x["translation"]).strip()]
    check(not empties, f"空の訳文: {empties[:10]}")
    badnl = [x["line_id"] for x in trows if "\n" in x["translation"] or "\r" in x["translation"]]
    check(not badnl, f"改行を含む訳文: {badnl[:10]}")
    mism2 = [x["line_id"] for x, y in zip(rows, trows) if x["text"] != y["original"] or x["layer"] != y["layer"] or x["section_id"] != y["section_id"] or x["kind"] != y["kind"]]
    check(not mism2, f"和訳と行対応表の原文・層・節・種別が不一致: {mism2[:10]}")
    check(tr["stats"]["translated_lines"] == 416 and tr["stats"]["original_chars"] == 4047, "和訳 stats が不正")
    # 和訳ソースのファイル数（24節）
    src_files = sorted((ROOT / "和訳" / "訳文ソース").glob("*.json"))
    check(len(src_files) == 24, f"訳文ソースのファイル数が24ではない: {len(src_files)}")

    # 人物・地名・用語
    en = json.loads((ROOT / "解説" / "人物地名用語一覧.json").read_text(encoding="utf-8"))
    idset = set(ids)
    items = en["items"]
    cats = Counter(x["category"] for x in items)
    check(en["total"] == len(items), "一覧 total と items 数が一致しない")
    check(dict(cats) == en["counts"], f"区分件数が stats と一致しない: {dict(cats)} vs {en['counts']}")
    check(len({x["name"] for x in items}) == len(items), "項目名が重複している")
    bad_refs = [(x["name"], lid) for x in items for lid in x["refs"] if lid not in idset]
    check(not bad_refs, f"未知の行ID参照: {bad_refs[:5]}")
    check(all(x["refs"] and x["description"] and x["reading"] for x in items), "refs/description/reading が空の項目がある")

    # GIS対応表
    gis = json.loads((ROOT / "解説" / "GIS対応表.json").read_text(encoding="utf-8"))
    grows = gis["rows"]
    check(gis["total"] == 19 and len(grows) == 19, "GIS対応表が19園ではない")
    check(gis["counts"] == {"対応": 2, "推定": 6, "未収録": 11}, f"GIS status 件数が想定と異なる: {gis['counts']}")
    check(gis["gis_placed"] == 8 and gis["gis_unplaced"] == 11, "GIS配置/未配置の件数が8/11でない")
    check([g["name"] for g in grows] and {g["name"] for g in grows} == set(headings[1:20]), "GIS対応表の園名が正本の19園と一致しない")
    gbad = []
    for g in grows:
        a, b = g["refs_compact"].replace("–", "-").split("-")
        if a not in idset or b not in idset:
            gbad.append(g["name"])
    check(not gbad, f"GIS対応表の行範囲が不正: {gbad}")
    if GIS_PARENT.exists():
        pj = json.loads(GIS_PARENT.read_text(encoding="utf-8"))
        pmap = {g["id"]: g for g in pj.get("gardens", [])}
        for g in grows:
            pg = pmap.get(g["gis_id"])
            check(pg is not None, f"親GISデータに {g['gis_id']} がない")
            if pg:
                check(pg["name"] == g["gis_name"] and pg.get("ward", "") == g["gis_ward"] and pg.get("status", "") == g["gis_status"],
                      f"{g['gis_id']} が親GISデータと不一致")
    # 未配置11園の位置手がかりが空でない
    check(all(g["clue"] for g in grows if g["status"] == "未収録"), "未収録園の位置手がかりが空")

    # 校注表示選定
    an = json.loads((ROOT / "解説" / "校注表示選定.json").read_text(encoding="utf-8"))
    aitems = an["items"]
    check(len(aitems) == 35 and an["counts"] == {"必須": 2, "選定": 33}, f"校注表示選定の件数が想定と異なる: {len(aitems)} {an['counts']}")
    check(any("兼六" in a["title"] for a in aitems if a["priority"] == "必須"), "必須の湖園兼六句がない")
    check(any("作者表記" in a["title"] for a in aitems if a["priority"] == "必須"), "必須の作者表記がない")
    abad = [(a["id"], lid) for a in aitems for lid in a["line_ids"] if lid not in idset]
    check(not abad, f"校注表示選定に未知の行ID: {abad[:5]}")
    # 候補96件の数（原文/校注候補_対校.md）
    md = (ROOT / "原文" / "校注候補_対校.md").read_text(encoding="utf-8")
    nums = [int(x.group(1)) for x in re.finditer(r"^\| (\d+) \|", md, re.M)]
    check(nums == list(range(1, 97)), "校注候補_対校.md の重点候補が96件の連番でない")

    print("=== Phase 1 検証 ===")
    print(f"原文正本: {len(src)}行 / 行分割: {len(rows)}行（見出し{kinds['heading']}・散文{kinds['prose']}） 復元不一致: {len(mism)}")
    print(f"層別: {dict(layers)}")
    print(f"節別: {stats['lines_by_section']}")
    print(f"和訳: {len(trows)}行 / 空訳 {len(empties)} / 訳文字数 {tr['stats']['translation_chars']:,}")
    print(f"人物地名用語: {en['total']}件 {dict(cats)} / 不正参照 {len(bad_refs)}")
    print(f"GIS対応表: 19園 対応{gis['counts']['対応']} 推定{gis['counts']['推定']} 未収録{gis['counts']['未収録']}（GIS配置{gis['gis_placed']}・未配置{gis['gis_unplaced']}）")
    print(f"校注表示選定: {len(aitems)}件（必須{an['counts']['必須']}・選定{an['counts']['選定']}）")
    print(f"エラー数: {len(errors)}")
    for e in errors:
        print("  ERROR:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
