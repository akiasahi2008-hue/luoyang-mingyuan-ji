# -*- coding: utf-8 -*-
"""
T0-3 対校用の公開電子テキストを取得し、原文/対校/ に保存する。

取得する対校資料:
  1. Wikisource「洛陽名園記」（1927年涵芬樓本『說郛』による旨の注記）… 說郛系
  2. Wikisource「洛陽名園記序」（同上）
  3. Wikisource「聞見後錄 (四庫全書本)」卷24・卷25 … 邵博『聞見後錄』所載文（四庫全書本）
  4. Kanripo 漢籍リポジトリ KR2k0093（文淵閣四庫全書＝正本と同一版本の別転写）
  5. 識典古籍『說郛』卷二十六（宛委山堂本系統と推定）の OCR 抜粋（OCR 誤り多し、参考のみ）

津逮祕書本は公開された本文電子テキストを確認できなかったため取得しない
（書誌情報は 原文/校注候補_対校.md に記録）。

使い方:
  python scripts/fetch_collation.py
  python scripts/fetch_collation.py --cache-dir <取得済み生データのディレクトリ>  # ネットワークを使わず整形のみ
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = "luoyang-mingyuan-ji/0.1 (local research; contact via github akiasahi2008-hue/luoyang-mingyuan-ji)"
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "原文" / "対校"

WS_API = "https://zh.wikisource.org/w/api.php"
SOURCES = {
    "shuofu": {"title": "洛陽名園記", "file": "wikisource_說郛_洛陽名園記.wikitext"},
    "shuofu_xu": {"title": "洛陽名園記序", "file": "wikisource_說郛_洛陽名園記序.wikitext"},
    "wenjian24": {"title": "聞見後錄 (四庫全書本)/卷24", "file": "wikisource_聞見後錄四庫本_卷24.wikitext"},
    "wenjian25": {"title": "聞見後錄 (四庫全書本)/卷25", "file": "wikisource_聞見後錄四庫本_卷25.wikitext"},
}
KANRIPO_FILES = [("KR2k0093_000.txt", "kanripo_KR2k0093_000.txt"), ("KR2k0093_001.txt", "kanripo_KR2k0093_001.txt")]
KANRIPO_RAW = "https://raw.githubusercontent.com/kanripo/KR2k0093/master/"
SDGJ_URL = "https://www.shidianguji.com/book/NGJ89241199900560298981/chapter/1lup39hljr392"

# Wikisource の {{SKchar|...}} は表示文字が1字に解決される。聞見後錄（四庫全書本）卷24・25 に現れるものを収録。
SKCHAR = {
    "3141": "木", "2783": "袁", "2652": "傳", "3500": "絃", "3292": "烟", "3395": "晁",
}


def fetch_url(url: str, ua: str, tries: int = 4) -> bytes:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Language": "zh-TW,zh;q=0.9"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except Exception as e:
            last = e
            time.sleep(8 + 8 * i)
    raise RuntimeError(f"取得失敗: {url}: {last}")


def ws_revision_meta(title: str) -> dict:
    params = {
        "action": "query", "prop": "revisions", "titles": title, "rvslots": "main",
        "rvprop": "ids|timestamp|user|comment", "redirects": "1", "format": "json", "formatversion": "2",
    }
    url = WS_API + "?" + urllib.parse.urlencode(params)
    data = json.loads(fetch_url(url, UA).decode("utf-8"))
    pg = data["query"]["pages"][0]
    rev = pg["revisions"][0]
    return {
        "title": pg.get("title"), "pageid": pg.get("pageid"), "revid": rev.get("revid"),
        "rev_timestamp": rev.get("timestamp"), "rev_user": rev.get("user"),
    }


def ws_raw(title: str) -> str:
    url = "https://zh.wikisource.org/w/index.php?" + urllib.parse.urlencode({"title": title, "action": "raw"})
    return fetch_url(url, UA).decode("utf-8")


def clean_shuofu(raw: str, xu_raw: str) -> str:
    """Wikisource『洛陽名園記』（說郛系）を 1行＝見出し/段落 のテキストにする。"""
    s = raw
    s = re.sub(r"^\{\{Header.*?\n\}\}\s*$", "", s, count=1, flags=re.S | re.M)
    if s.lstrip().startswith("{{Header"):
        # Header 内に入れ子テンプレートがある場合は行頭から最初の「}}\n」までを落とす
        s = re.sub(r"^\{\{Header.*?\}\}\s*\n", "", s, count=1, flags=re.S)
    xu = xu_raw
    m = re.search(r"<onlyinclude>(.*?)</onlyinclude>", xu, re.S)
    if m:
        xu = m.group(1)
    xu = re.sub(r"^\{\{Header.*?\}\}\s*", "", xu, flags=re.S)
    xu = re.sub(r"\[\[(?:w:[^|\]]*\|)?([^\]|]*)\]\]", r"\1", xu)
    xu = re.sub(r"\{\{YL\|([^}|]*)(?:\|[^}]*)?\}\}", r"\1", xu)
    xu = re.sub(r"\{\{.*?\}\}", "", xu, flags=re.S)
    xu = "\n".join(x.strip() for x in xu.splitlines() if x.strip())
    s = re.sub(r"==\s*\[\[洛陽名園記序\|序\]\]\s*==\s*\{\{:洛陽名園記序\}\}",
               lambda _: "==序==\n" + xu, s)
    out = []
    for line in s.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("{{北宋作品}}") or line.startswith("[[分类:"):
            continue
        hm = re.match(r"^==\s*(.*?)\s*==$", line)
        if hm:
            out.append(hm.group(1).strip())
            continue
        line = re.sub(r"\{\{.*?\}\}", "", line, flags=re.S)
        line = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]|]*)\]\]", r"\1", line)
        out.append(line)
    return "\n".join(out) + "\n"


def _paragraphs_from_indented_lines(s: str, break_marker: str = "\x02") -> list[str]:
    """全角空白字下げを段落頭とみなし、字下げのない物理行は前の段落の続きとして連結する。"""
    paras: list[str] = []
    for raw_line in s.splitlines():
        if not raw_line.strip("　 \t"):
            continue
        indented = raw_line.startswith("　") or raw_line.startswith(break_marker)
        t = raw_line.strip("　 \t")
        if indented or not paras:
            paras.append(t)
        else:
            paras[-1] += t
    lines: list[str] = []
    for p in paras:
        if break_marker in p:
            for seg in p.split(break_marker):
                seg = seg.strip()
                if seg:
                    lines.append(seg)
        else:
            lines.append(p.strip())
    return lines


def clean_wenjian(raw: str, volume: int) -> str:
    """Wikisource「聞見後錄 (四庫全書本)」を整形し、洛陽名園記の引用部分だけを抜く。"""
    s = raw
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"\{\{SKQS header.*?\}\}", "", s, count=1, flags=re.S)
    s = re.sub(r"\{\{SKQS footer.*?\}\}", "", s, count=1, flags=re.S)
    s = re.sub(r"\{\{SKchar\|(\d+)\}\}",
               lambda m: SKCHAR.get(m.group(1)) or (_ for _ in ()).throw(RuntimeError("未登録SKchar " + m.group(1))), s)
    s = re.sub(r"\{\{SK anchor\|(.*?)\}\}", lambda m: "\x02" + m.group(1) + "\x02", s, flags=re.S)
    s = re.sub(r"</?onlyinclude>|</?poem>", "", s)
    s = re.sub(r"\{\{.*?\}\}", "", s, flags=re.S)
    lines = _paragraphs_from_indented_lines(s)
    if volume == 24:
        start = next(i for i, x in enumerate(lines) if x.startswith("洛陽名公卿園林"))
        end = next(i for i, x in enumerate(lines) if i > start and re.match(r"^聞見後録?卷二十四$", x.strip()))
        return "\n".join(lines[start:end]) + "\n"
    # 卷25: 冒頭の「欽定四庫全書／聞見後録卷二十五　宋 邵博 撰」等を除き、洛陽名園記引用部分のみ
    idx = next(i for i, x in enumerate(lines) if "天王院花園子" in x)
    first = lines[idx]
    k = first.find("天王院")
    head, body1 = first[:k].strip(), first[k:]
    end = next(i for i, x in enumerate(lines) if i > idx and x.startswith("予昔遊長安"))
    res = ([head] if head else []) + [body1] + lines[idx + 1:end]
    return "\n".join(res) + "\n"


def clean_kanripo(raw: str, volume: int) -> str:
    """Kanripo KR2k0093（mandoku-view 形式）を整形する。"""
    raw_lines = [line.replace("¶", "") for line in raw.splitlines()
                 if not line.startswith("#") and not line.startswith("<pb:")]
    if volume == 0:
        # 提要・原序とも各行に字下げ（全角空白）があるレイアウト。全行を連結して見出しで分ける。
        txt = "".join(line.strip("　 \t") for line in raw_lines if line.strip("　 \t"))
        marker = "洛陽名園記原序"
        i = txt.index(marker)
        return "【提要】\n" + txt[:i] + "\n【原序】\n" + txt[i + len(marker):] + "\n"
    # 本文: 字下げ行（全角空白で始まる行）は見出し（園名・書名など）、
    # 字下げのない行は直前の見出しに続く本文。見出しの次の本文行から新しい段落を作る。
    out: list[str] = []
    need_body = False
    for line in raw_lines:
        if not line.strip("　 \t"):
            continue
        if line.startswith("　"):
            out.append(line.strip("　 \t"))
            need_body = True
        else:
            t = line.strip("　 \t")
            if need_body or not out:
                out.append(t)
                need_body = False
            else:
                out[-1] += t
    return "\n".join(out) + "\n"


def extract_sdgj_suofu26(html: str) -> str:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "svg", "header", "footer", "nav"]):
        tag.decompose()
    lines = [x.strip() for x in soup.get_text("\n").split("\n") if x.strip()]
    start = next((i for i, x in enumerate(lines) if re.search(r"[格洛][阳陽]名[园園]记", x) and "宋李格非" in x), None)
    if start is None:
        start = next(i for i, x in enumerate(lines) if "名园记" in x)
    end = next(i for i, x in enumerate(lines) if i > start and re.search(r"[洛格][阳陽]花木记", x))
    body = [x for x in lines[start:end] if not re.search(r"<[^>]+>|全文|識典|识典", x)]
    return "\n".join(body) + "\n"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", help="取得済みの生データ（wikitext / kanripo / sdgj HTML）のディレクトリ")
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = Path(args.cache_dir) if args.cache_dir else None
    fetched_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    meta: dict = {"fetched_at_utc": fetched_at, "sources": {}}

    raws: dict[str, str] = {}
    for key, info in SOURCES.items():
        if cache:
            raws[key] = (cache / info["file"]).read_text(encoding="utf-8")
        else:
            raws[key] = ws_raw(info["title"])
            (out_dir / info["file"]).write_text(raws[key], encoding="utf-8", newline="\n")
            time.sleep(2)
        meta["sources"][key] = {"title": info["title"], "file": info["file"]}
    if not cache:
        for key in SOURCES:
            meta["sources"][key].update(ws_revision_meta(SOURCES[key]["title"]))
            time.sleep(1)

    shuofu = clean_shuofu(raws["shuofu"], raws["shuofu_xu"])
    (out_dir / "說郛本_整形.txt").write_text(shuofu, encoding="utf-8", newline="\n")

    wj24 = clean_wenjian(raws["wenjian24"], 24)
    wj25 = clean_wenjian(raws["wenjian25"], 25)
    (out_dir / "聞見後錄四庫本_卷24_洛陽名園記引用.txt").write_text(wj24, encoding="utf-8", newline="\n")
    (out_dir / "聞見後錄四庫本_卷25_洛陽名園記引用.txt").write_text(wj25, encoding="utf-8", newline="\n")
    (out_dir / "聞見後錄四庫本_洛陽名園記引用_連接.txt").write_text(wj24 + wj25, encoding="utf-8", newline="\n")

    for remote, local in KANRIPO_FILES:
        if cache:
            txt = (cache / local).read_text(encoding="utf-8")
        else:
            txt = fetch_url(KANRIPO_RAW + remote, UA).decode("utf-8")
            (out_dir / local).write_text(txt, encoding="utf-8", newline="\n")
            time.sleep(1)
        vol = 0 if "_000" in local else 1
        cleaned = clean_kanripo(txt, vol)
        (out_dir / f"kanripo_KR2k0093_{'提要原序' if vol == 0 else '本文'}_整形.txt").write_text(cleaned, encoding="utf-8", newline="\n")
        meta["sources"][local] = {"url": KANRIPO_RAW + remote, "sha256": hashlib.sha256(txt.encode("utf-8")).hexdigest()}

    # 識典古籍『說郛』卷二十六 OCR（参考）
    if cache:
        html = (cache / "sdgj_suofu26.html").read_text(encoding="utf-8")
    else:
        html = fetch_url(SDGJ_URL, BROWSER_UA).decode("utf-8", "replace")
    ocr = extract_sdgj_suofu26(html)
    (out_dir / "sd_說郛卷26_洛陽名園記_OCR.txt").write_text(
        "# 識典古籍『說郛』卷二十六（宛委山堂本系統と推定）のOCR抜粋。OCR誤りが多いため参考資料。\n"
        "# 出典: " + SDGJ_URL + "（取得 " + fetched_at + "）\n" + ocr,
        encoding="utf-8", newline="\n",
    )
    meta["sources"]["sdgj_suofu26"] = {"url": SDGJ_URL, "note": "OCR、参考のみ"}

    (out_dir / "collation_sources_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({k: len(v) for k, v in {
        "說郛本_整形": shuofu, "聞見後錄_卷24": wj24, "聞見後錄_卷25": wj25, "sd_說郛卷26_OCR": ocr,
    }.items()}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
