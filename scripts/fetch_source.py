# -*- coding: utf-8 -*-
"""
Wikisource（zh.wikisource.org）の「洛陽名園記 (四庫全書本)」を MediaWiki API で取得し、
原文/洛陽名園記.txt（整形テキスト）、原文/洛陽名園記_提要.txt（四庫提要）、
原文/source_meta.json（取得情報・構成・集計）を保存する。

- 出典ページ: https://zh.wikisource.org/wiki/洛陽名園記_(四庫全書本)
  （文淵閣四庫全書 0587冊 の Proofread Page 葉957a〜989b を transclude したもの）
- 底本: 文淵閣四庫全書 0587冊（四庫全書系）。ただし Wikisource の校訂状態は
  pagequality level="1"（未校正）であり、暫定底本・底本未確定として扱う。
- 整形方針:
  - <noinclude>・コメント・<section> タグは除去。
  - <br> と {{DG|...}}（Template:換行頂格 = 改行して頂格）を改行として扱い、
    校勘ページの各行（1行おおよそ20字）を連結する。
  - {{gap|...}} は字下げ（見出し）の目印。見出し行（園名など）だけを独立行にする。
  - {{small|...}} は中身だけ残す。{{SKchar|3392}} は表示文字「眩」に置換（1箇所）。
  - 原文の文字（異体字・人名・地名等）は一切変更しない。
  - 提要・冒頭の書名/撰者行・巻末の尾題「洛陽名園記」は本文と分離して記録する。

使い方:
  python scripts/fetch_source.py
  python scripts/fetch_source.py --pages-dir path/to/saved_pages   # 再取得せず保存済みページから整形
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

TITLE = "洛陽名園記 (四庫全書本)"
API_URL = "https://zh.wikisource.org/w/api.php"
SOURCE_URL = "https://zh.wikisource.org/wiki/洛陽名園記_(四庫全書本)"
USER_AGENT = "luoyang-mingyuan-ji/0.1 (local research; contact via github akiasahi2008-hue/luoyang-mingyuan-ji)"

PAGE_PREFIX = "Page:文淵閣四庫全書 0587冊.djvu/"
PAGE_NUMBERS = list(range(244, 253))  # 葉957a〜989b を含む9ページ

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "原文"

GARDENS = [
    "富鄭公園", "董氏西園", "董氏東園", "環谿", "劉氏園", "叢春園",
    "天王院花園子", "歸仁園", "苖帥園", "趙韓王園", "李氏仁豐園", "松島",
    "東園", "紫金臺張氏園", "水北胡氏園", "大字寺園", "獨樂園", "湖園",
    "吕文穆園",
]

# {{SKchar|3392}} はレンダリング結果の alt テキストが「眩」（葉985a：「百花酣而白晝眩」）。
SKCHAR_MAP = {"3392": "眩"}

BREAK = "\uE000"  # 整形中の一時的な改行センチネル
INDENT = "\uE001"  # {{gap|...}} の目印


def api_get(params: dict, tries: int = 5) -> dict:
    url = API_URL + "?" + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:  # HTTP 429 等は待って再試行
            last = e
            time.sleep(10 + 10 * i)
    raise RuntimeError(f"API 取得に失敗しました: {last}")


def fetch_pages() -> tuple[dict[int, str], dict[int, dict]]:
    """Proofread Page を1ページずつ取得する（レート制限回避のため間隔を空ける）。"""
    pages: dict[int, str] = {}
    metas: dict[int, dict] = {}
    for n in PAGE_NUMBERS:
        title = PAGE_PREFIX + str(n)
        data = api_get({
            "action": "query", "prop": "revisions", "titles": title,
            "rvslots": "main", "rvprop": "content|ids|timestamp|user",
            "format": "json", "formatversion": "2",
        })
        page = data["query"]["pages"][0]
        if page.get("missing"):
            raise RuntimeError(f"ページがありません: {title}")
        rev = page["revisions"][0]
        pages[n] = rev["slots"]["main"]["content"]
        metas[n] = {
            "page": title,
            "pageid": page.get("pageid"),
            "revid": rev.get("revid"),
            "rev_timestamp": rev.get("timestamp"),
            "rev_user": rev.get("user"),
        }
        time.sleep(2)
    return pages, metas


def clean_page(wikitext: str, page_no: int) -> list[tuple[bool, str]]:
    """Proofread Page のウィキテキストを (indent, text) の行リストにする。"""
    s = wikitext
    s = re.sub(r"<noinclude>.*?</noinclude>", "", s, flags=re.S)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<section[^>]*/>", "", s)
    s = re.sub(r"<br\s*/?>", BREAK, s)
    s = re.sub(r"\{\{DG\|(.*?)\}\}", lambda m: BREAK + m.group(1), s, flags=re.S)
    s = re.sub(r"\{\{gap\|[^}]*\}\}", INDENT, s)
    s = re.sub(r"\{\{small\|(.*?)\}\}", r"\1", s, flags=re.S)
    s = re.sub(
        r"\{\{SKchar\|(\d+)\}\}",
        lambda m: SKCHAR_MAP.get(m.group(1)) or (_ for _ in ()).throw(
            RuntimeError(f"未登録の SKchar: {m.group(1)} (p{page_no})")
        ),
        s,
    )
    leftover = re.findall(r"\{\{.*?\}\}", s, re.S)
    if leftover:
        raise RuntimeError(f"未処理のテンプレート (p{page_no}): {leftover[:3]}")
    s = s.replace("\r", "").replace("\n", "")  # ウィキテキスト上の改行は表示上の改行ではない
    out: list[tuple[bool, str]] = []
    for seg in s.split(BREAK):
        seg = seg.strip()
        if not seg:
            continue
        indented = INDENT in seg
        text = seg.replace(INDENT, "").strip()
        if text:
            out.append((indented, text))
    return out


HAN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002ffff]")


def count_han(text: str) -> int:
    return len(HAN_RE.findall(text))


def join_page_lines(page_lines: list[list[tuple[bool, str]]]) -> list[tuple[str, str]]:
    """ページごとの行リストを1本にし、(page, text) の列にする。"""
    out: list[tuple[str, str]] = []
    for n, lines in zip(PAGE_NUMBERS, page_lines):
        for indented, text in lines:
            out.append((f"p{n}", (INDENT if indented else "") + text))
    return out


def build(wikitext_by_page: dict[int, str]):
    per_page = [clean_page(wikitext_by_page[n], n) for n in PAGE_NUMBERS]
    tagged = join_page_lines(per_page)

    def text_of(pred) -> list[str]:
        return [t.replace(INDENT, "") for p, t in tagged if pred(p)]

    # ---- 提要（p244〜p245、原序見出しまで） ----
    ti_start = next(i for i, (p, t) in enumerate(tagged) if "欽定四庫全書" in t and p == "p244")
    ti_end = next(i for i, (p, t) in enumerate(tagged) if t.replace(INDENT, "") == "洛陽名園記原序")
    ti_lines = [t.replace(INDENT, "").strip() for p, t in tagged[ti_start:ti_end]]
    # 提要内の全角空白の連続（割付用の余白）は1個の全角空白に縮める
    ti_lines = [re.sub(r"　+", "　", x).strip() for x in ti_lines]
    ti_text = "".join(ti_lines)

    # ---- 原序（「洛陽名園記原序」見出し〜p246末尾） ----
    xu_end = next(i for i, (p, t) in enumerate(tagged) if i > ti_end and "張琰徳和序" in t)
    xu_lines = [t.replace(INDENT, "").strip() for p, t in tagged[ti_end + 1:xu_end + 1]]
    xu_body = "".join(xu_lines)

    # ---- 本文（p247 の撰者行の次〜末尾） ----
    main_start = next(i for i, (p, t) in enumerate(tagged) if t.replace(INDENT, "") == "富鄭公園")
    main_tagged = tagged[main_start:]

    sections: list[dict] = []
    current: dict | None = None
    excluded_tail: list[str] = []
    for p, raw in main_tagged:
        indented = raw.startswith(INDENT)
        text = raw.replace(INDENT, "").strip()
        if indented:
            if text in GARDENS:
                current = {"kind": "garden", "title": text, "body": []}
                sections.append(current)
                continue
            if text == "洛陽名園記" and current is not None and len(sections) == len(GARDENS):
                # 巻末の尾題（版心末尾の書名）。本文ではない。
                excluded_tail.append(text)
                current = None
                continue
            raise RuntimeError(f"本文中の未知の字下げ行: {text!r} ({p})")
        if current is not None:
            current["body"].append(text)
        else:
            # 撰者行より前の書名・撰者など（富鄭公園より前は main_start で除外済み）
            raise RuntimeError(f"本文の外にテキストがあります: {text!r} ({p})")

    if len(sections) != len(GARDENS) or [s["title"] for s in sections] != GARDENS:
        raise RuntimeError("園の並びが想定と一致しません")

    # 19園の本文を結合し、論曰以降を層境界で分割する
    garden_bodies = ["".join(s["body"]) for s in sections]
    tail = garden_bodies[-1]
    # 最後の園（吕文穆園）の本文に「論曰」以降が連結されている
    idx_ron = tail.index("論曰")
    sections[-1]["body_joined"] = tail[:idx_ron]
    rest = tail[idx_ron:]

    b_ron = rest.index("論曰")
    b_jk = rest.index("洛陽名公卿園林為天下第一")
    b_shao = rest.index("予得李格非文叔洛陽名園記")
    b_chen = rest.index("晉王右軍聞成都有漢時講堂")
    assert b_ron == 0 and b_ron < b_jk < b_shao < b_chen
    parts = {
        "論曰": rest[b_ron:b_jk],
        "靖康付加文": rest[b_jk:b_shao],
        "邵博記": rest[b_shao:b_chen],
        "陳瑗書": rest[b_chen:],
    }

    # ---- 表示用の行リスト（1行＝見出しまたは段落） ----
    lines: list[str] = []
    lines.append("洛陽名園記原序")
    lines.append(xu_body)
    for k, s in enumerate(sections):
        lines.append(s["title"])
        lines.append(s["body_joined"] if k == len(sections) - 1 else garden_bodies[k])
    for key in ["論曰", "靖康付加文", "邵博記", "陳瑗書"]:
        lines.append(parts[key])

    # 再結合チェック: 全行連結＝原文（見出し・レイヤー分割を除いた連続テキスト）
    rejoined = "".join(lines)
    src_concat = "洛陽名園記原序" + xu_body + "".join(
        s["title"] + (s["body_joined"] if k == len(sections) - 1 else garden_bodies[k])
        for k, s in enumerate(sections)
    ) + rest
    if rejoined != src_concat:
        raise RuntimeError("再結合が元テキストと一致しません")

    # ---- 統計 ----
    garden_stats = []
    for k, s in enumerate(sections):
        body = s["body_joined"] if k == len(sections) - 1 else garden_bodies[k]
        garden_stats.append({
            "order": k + 1,
            "name": s["title"],
            "chars_title": len(s["title"]),
            "chars_body": len(body),
            "han_body": count_han(body),
            "chars_total": len(s["title"]) + len(body),
            "head": body[:18],
            "tail": body[-18:],
        })

    body_paras = [xu_body] + [
        (sections[k]["body_joined"] if k == len(sections) - 1 else garden_bodies[k])
        for k in range(len(sections))
    ] + [parts["論曰"], parts["靖康付加文"], parts["邵博記"], parts["陳瑗書"]]

    # ---- 文字化け・記号の走査 ----
    full_text = "\n".join(lines)
    tokens = []
    for ln, line in enumerate(lines, 1):
        for m in re.finditer(r"□|[\ufffd\ue000-\uf8ff]|\{\{", line):
            tokens.append({"line": ln, "token": m.group(0)})

    stats = {
        "line_count_total": len(lines),
        "heading_count": 1 + len(sections),  # 原序見出し＋園名19
        "paragraph_count": len(body_paras),
        "garden_count": len(sections),
        "order": ["原序"] + GARDENS + ["論曰", "靖康付加文", "邵博記", "陳瑗書"],
        "file_chars_without_newlines": sum(len(x) for x in lines),
        "body_chars": sum(len(x) for x in body_paras),
        "body_han_chars": sum(count_han(x) for x in body_paras),
        "body_other_chars": sum(len(x) - count_han(x) for x in body_paras),
        "xu_chars": len(xu_body),
        "xu_han_chars": count_han(xu_body),
        "lun_chars": len(parts["論曰"]),
        "lun_han_chars": count_han(parts["論曰"]),
        "jingkang_chars": len(parts["靖康付加文"]),
        "shao_chars": len(parts["邵博記"]),
        "shao_han_chars": count_han(parts["邵博記"]),
        "chen_chars": len(parts["陳瑗書"]),
        "chen_han_chars": count_han(parts["陳瑗書"]),
        "tiaoyao_chars": len(ti_text),
        "tiaoyao_han_chars": count_han(ti_text),
        "garden_19_chars": sum(g["chars_total"] for g in garden_stats),
        "gardens": garden_stats,
        "garbled": {
            "token_count": len(tokens),
            "tokens": tokens,
            "skchar_resolved": {"3392": "眩 (p251, 葉985a)"},
        },
        "layers": {
            "①本文": "原序を除く19園＋論曰（「論曰…唐之末路是已」）",
            "②靖康付加文": "「洛陽名公卿園林為天下第一靖康後祝融囘祿盡取以去矣」（四庫本では論曰直後・邵博記直前に連接）",
            "③張琰序": "「洛陽名園記原序」（紹興八年三月望日豳國張琰徳和序）",
            "④邵博記・陳瑗書": "「予得李格非文叔洛陽名園記…河南邵博記」「晉王右軍…永嘉陳瑗伯玉書」",
            "四庫提要": "四庫館臣の提要。本文と分離し 原文/洛陽名園記_提要.txt に保存",
        },
    }
    return ti_text, xu_body, lines, stats, sections, parts, excluded_tail


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages-dir", help="保存済みの pNNN.wikitext から整形する（再取得しない）")
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pages_dir = out_dir / "四庫全書本"
    pages_dir.mkdir(parents=True, exist_ok=True)

    fetched_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    wikitext_by_page: dict[int, str] = {}
    page_metas: dict[int, dict] = {}
    if args.pages_dir:
        for n in PAGE_NUMBERS:
            wikitext_by_page[n] = (Path(args.pages_dir) / f"p{n}.wikitext").read_text(encoding="utf-8")
            page_metas[n] = {"note": "local saved page"}
    else:
        # 親ページ（transclude 元）の版情報も記録
        data = api_get({
            "action": "query", "prop": "revisions", "titles": TITLE,
            "rvslots": "main", "rvprop": "ids|timestamp|user|comment",
            "format": "json", "formatversion": "2",
        })
        pg = data["query"]["pages"][0]
        rev = pg["revisions"][0]
        page_meta = {
            "pageid": pg.get("pageid"), "title": pg.get("title"),
            "revid": rev.get("revid"), "rev_timestamp": rev.get("timestamp"),
            "rev_user": rev.get("user"), "rev_comment": rev.get("comment", ""),
        }
        time.sleep(2)
        wikitext_by_page, page_metas = fetch_pages()
    if not args.pages_dir:
        for n in PAGE_NUMBERS:
            (pages_dir / f"p{n}.wikitext").write_text(
                wikitext_by_page[n] if wikitext_by_page[n].endswith("\n") else wikitext_by_page[n] + "\n",
                encoding="utf-8", newline="\n",
            )

    ti_text, xu_body, lines, stats, sections, parts, excluded_tail = build(wikitext_by_page)

    (out_dir / "洛陽名園記.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "洛陽名園記_提要.txt").write_text(ti_text + "\n", encoding="utf-8", newline="\n")

    meta = {
        "source_url": SOURCE_URL,
        "api_url": API_URL,
        "fetched_at_utc": fetched_at,
        "license": "CC BY-SA 4.0（Wikisource）／原典は公有領域",
        "source_note": (
            "Wikisource『洛陽名園記 (四庫全書本)』は、文淵閣四庫全書 0587冊の "
            "Proofread Page（葉957a〜989b, p244〜p252）を transclude したもの。"
            "各ページの pagequality は level=1（未校正）。"
        ),
        **({"parent_page": page_meta} if not args.pages_dir else {}),
        "pages": [page_metas[n] for n in PAGE_NUMBERS],
        "base_edition": "文淵閣四庫全書 0587冊（四庫全書系）／但し底本未確定（暫定底本）",
        "format_note": (
            "原文/洛陽名園記.txt は、Proofread Page の <br>・{{DG}} 改行を連結し、"
            "{{gap}} の付いた園名を見出し行として独立させた整形原文（1行＝見出しまたは段落）。"
            "冒頭の「欽定四庫全書／洛陽名園記／宋 李格非 撰」、四庫提要、巻末の尾題「洛陽名園記」は"
            "本文から分離。論曰・靖康付加文・邵博記・陳瑗書は層境界で行を分けたが、連接すれば原文と一致する。"
            "SKchar 3392 は表示文字「眩」に置換（1箇所）。原文の文字はそれ以外変更していない。"
        ),
        "excluded_from_body": {
            "header": ["欽定四庫全書", "洛陽名園記", "宋　李格非　撰"],
            "tiaoyao_file": "原文/洛陽名園記_提要.txt",
            "tail_title": excluded_tail,
        },
        "stats": stats,
    }
    (out_dir / "source_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({k: stats[k] for k in [
        "line_count_total", "heading_count", "paragraph_count", "garden_count",
        "file_chars_without_newlines", "body_chars", "body_han_chars", "body_other_chars",
        "xu_chars", "lun_chars", "jingkang_chars", "shao_chars", "chen_chars",
        "tiaoyao_chars", "garden_19_chars", "garbled",
    ]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
