# -*- coding: utf-8 -*-
"""
T1-2: 和訳/訳文ソース/<section_id>_*.json を読み込み、
和訳/洛陽名園記_和訳.json・和訳/洛陽名園記_和訳.txt・和訳/洛陽名園記_和訳.md を生成する。

- 入力: 原文/行対応表.json（T1-1）と和訳/訳文ソース/*.json（1セクション1ファイル、line_id→訳文）
- 原文1行＝和訳1行のミラー。全行に訳文があること、余分な行IDがないことを検査する。
- 層タグ（原序／本文／靖康付加文／邵博記／陳瑗書）と節ID・節名を各行に保持する。

使い方:
  python scripts/build_translation.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "原文" / "行対応表.json"
SRC_DIR = ROOT / "和訳" / "訳文ソース"
OUT_JSON = ROOT / "和訳" / "洛陽名園記_和訳.json"
OUT_TXT = ROOT / "和訳" / "洛陽名園記_和訳.txt"
OUT_MD = ROOT / "和訳" / "洛陽名園記_和訳.md"

LAYER_ORDER = ["原序", "本文", "靖康付加文", "邵博記", "陳瑗書"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    tbl = json.loads(SRC.read_text(encoding="utf-8"))
    rows = tbl["rows"]

    # セクションIDごとのソースファイルを読む
    files = sorted(SRC_DIR.glob("*.json"))
    by_section: dict[str, dict[str, str]] = {}
    for f in files:
        sid = f.name.split("_", 1)[0]
        data = json.loads(f.read_text(encoding="utf-8"))
        if sid in by_section:
            raise RuntimeError(f"節IDが重複しています: {sid} ({f.name})")
        by_section[sid] = data

    all_ids = {r["line_id"] for r in rows}
    src_ids = set()
    for sid, m in by_section.items():
        src_ids |= set(m.keys())
    missing = sorted(all_ids - src_ids)
    extra = sorted(src_ids - all_ids)
    if missing or extra:
        raise SystemExit(f"訳文ソースの過不足: missing={missing[:20]} ({len(missing)}) / extra={extra[:20]} ({len(extra)})")

    out_rows = []
    empty = []
    for r in rows:
        lid = r["line_id"]
        tr = str(by_section[r["section_id"]].get(lid, "")).strip()
        if not tr:
            empty.append(lid)
        out_rows.append({
            "line_id": lid,
            "layer": r["layer"],
            "section_id": r["section_id"],
            "section": r["section"],
            "paragraph_no": r["paragraph_no"],
            "source_line": r["source_line"],
            "kind": r["kind"],
            "original": r["text"],
            "translation": tr,
            "note": "",
            "split_basis": r["split_basis"],
        })
    if empty:
        raise SystemExit(f"未訳行: {empty[:20]} ({len(empty)})")

    stats = {
        "total_lines": len(out_rows),
        "translated_lines": sum(1 for r in out_rows if r["translation"]),
        "heading_lines": sum(1 for r in out_rows if r["kind"] == "heading"),
        "prose_lines": sum(1 for r in out_rows if r["kind"] == "prose"),
        "original_chars": sum(len(r["original"]) for r in out_rows),
        "translation_chars": sum(len(r["translation"]) for r in out_rows),
        "sections": len({r["section_id"] for r in out_rows}),
        "lines_by_layer": {lay: sum(1 for r in out_rows if r["layer"] == lay) for lay in LAYER_ORDER},
        "lines_by_section": {},
    }
    for r in out_rows:
        stats["lines_by_section"][r["section"]] = stats["lines_by_section"].get(r["section"], 0) + 1

    doc = {
        "title": "洛陽名園記 現代日本語訳（原文1行＝和訳1行）",
        "source": "Wikisource『洛陽名園記 (四庫全書本)』revid 14234065（文淵閣四庫全書 0587冊・底本未確定）を原文/洛陽名園記.txtとして再録",
        "layer_note": "層タグ: 原序／本文（19園・論曰）／靖康付加文／邵博記／陳瑗書。四庫提要は本文外のため翻訳対象外。",
        "stats": stats,
        "rows": out_rows,
    }
    OUT_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # 可読テキスト / Markdown
    txt: list[str] = []
    cur = None
    layer_seen = None
    for r in out_rows:
        if r["section_id"] != cur:
            cur = r["section_id"]
            if r["layer"] != layer_seen:
                layer_seen = r["layer"]
                txt += ["", f"# ■層: {layer_seen}", ""]
            txt += ["", f"## {r['section']}  [{r['section_id']}]  （層: {r['layer']}）", ""]
        txt.append(f"{r['line_id']}　{r['translation']}")
    OUT_TXT.write_text("\n".join(txt).lstrip("\n") + "\n", encoding="utf-8", newline="\n")

    md: list[str] = ["# 洛陽名園記 現代日本語訳（原文1行＝和訳1行）", "",
                     "- 底本: Wikisource『洛陽名園記 (四庫全書本)』revid 14234065（文淵閣四庫全書 0587冊・**底本未確定**）",
                     "- 層タグ: 原序／本文（19園・論曰）／靖康付加文／邵博記／陳瑗書。四庫提要は本文外のため翻訳対象外。",
                     f"- 全{stats['total_lines']}行（見出し{stats['heading_lines']}・散文{stats['prose_lines']}）／訳文{stats['translation_chars']:,}字", ""]
    cur = None
    for r in out_rows:
        if r["section_id"] != cur:
            cur = r["section_id"]
            md += ["", f"## {r['section']}［{r['section_id']}／層: {r['layer']}］", ""]
        md.append(f"- **{r['line_id']}**　{r['translation']}")
    OUT_MD.write_text("\n".join(md).lstrip("\n") + "\n", encoding="utf-8", newline="\n")

    print(json.dumps({k: stats[k] for k in ["total_lines", "translated_lines", "heading_lines", "prose_lines",
                                              "original_chars", "translation_chars", "sections", "lines_by_layer"]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
