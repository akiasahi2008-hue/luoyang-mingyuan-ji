# -*- coding: utf-8 -*-
"""
T0-3 対校: 正本（Wikisource 四庫全書本）と対校資料の機械差分を出力する。

- 正本: 原文/洛陽名園記.txt（44行＝見出し20＋段落24）
- 対校:
  A. Kanripo KR2k0093（文淵閣四庫全書・同一版本の別転写）… 原序・19園・論曰・付加文・邵博記・陳瑗書
  B. Wikisource『洛陽名園記』（說郛系）… 序・19園・論曰・（靖康+邵博記）・陳瑗書
  C. Wikisource『聞見後錄 (四庫全書本)』卷24+卷25（邵博所引）… 19園・論曰（冒頭に邵博の序説）
- 比較は句読点・空白を除いた字面（漢字・かな）で行う。異体字・通用字もそのまま差分として出る。
- 出力: 原文/対校/自動差分.json / 自動差分.md

使い方:
  python scripts/collate.py
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "原文"
COL = SRC / "対校"

GARDENS = [
    "富鄭公園", "董氏西園", "董氏東園", "環谿", "劉氏園", "叢春園",
    "天王院花園子", "歸仁園", "苖帥園", "趙韓王園", "李氏仁豐園", "松島",
    "東園", "紫金臺張氏園", "水北胡氏園", "大字寺園", "獨樂園", "湖園",
    "吕文穆園",
]

PUNCT_RE = re.compile(r"[，。、；：？！︰‥「」『』（）《》〈〉〔〕【】―…‧·．　\s,.;:?!'\"()\[\]«»→←—–-]")


def norm(s: str) -> str:
    return PUNCT_RE.sub("", s)


def load_base():
    lines = (SRC / "洛陽名園記.txt").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 44, len(lines)
    sec = {}
    ln = {}
    sec["原序"] = lines[1]; ln["原序"] = 2
    for k, g in enumerate(GARDENS):
        assert lines[2 + 2 * k] == g, (k, lines[2 + 2 * k])
        sec[g] = lines[3 + 2 * k]
        ln[g] = 3 + 2 * k
    sec["論曰"] = lines[40]; ln["論曰"] = 41
    sec["靖康付加文"] = lines[41]; ln["靖康付加文"] = 42
    sec["邵博記"] = lines[42]; ln["邵博記"] = 43
    sec["陳瑗書"] = lines[43]; ln["陳瑗書"] = 44
    return sec, ln


def load_kanripo():
    t0 = (COL / "kanripo_KR2k0093_提要原序_整形.txt").read_text(encoding="utf-8").splitlines()
    xu = t0[t0.index("【原序】") + 1]
    lines = (COL / "kanripo_KR2k0093_本文_整形.txt").read_text(encoding="utf-8").splitlines()
    # 0 欽定四庫全書 / 1 洛陽名園記 / 2 宋 李格非 撰
    sec = {"原序": xu}
    idx = 3
    for g in GARDENS[:-1]:
        assert lines[idx] == g, (g, lines[idx])
        sec[g] = lines[idx + 1]
        idx += 2
    assert lines[idx] == GARDENS[-1] == "吕文穆園"
    rest = lines[idx + 1]
    b1 = rest.index("論曰")
    b2 = rest.index("洛陽名公卿園林為天下第一")
    b3 = rest.index("予得李格非文叔洛陽名園記")
    b4 = rest.index("晉王右軍聞成都有漢時講堂")
    sec["吕文穆園"] = rest[:b1]
    sec["論曰"] = rest[b1:b2]
    sec["靖康付加文"] = rest[b2:b3]
    sec["邵博記"] = rest[b3:b4]
    sec["陳瑗書"] = rest[b4:]
    assert lines[idx + 2] == "洛陽名園記"
    return sec


def load_shuofu():
    lines = (COL / "說郛本_整形.txt").read_text(encoding="utf-8").splitlines()
    sec = {}
    # 序: 見出し「序」の次の行から富鄭公園見出しまでを連結
    i = lines.index("序")
    j = lines.index("富鄭公園")
    sec["原序"] = "".join(lines[i + 1:j])
    idx = j
    for g in GARDENS:
        # 說郛本は見出しの異体字（呂／吕 等）があるため、順序で対応付ける
        sec[g] = lines[idx + 1]
        idx += 2
    # 残り: 論曰 / 靖康+邵博記 / 陳瑗書
    ron, shao, chen = lines[idx], lines[idx + 1], lines[idx + 2]
    assert ron.startswith("論曰")
    sec["論曰"] = ron
    # 說郛本は「靖康付加文」と「邵博記」が1段落に連接している
    sec["靖康付加文+邵博記"] = shao
    sec["陳瑗書"] = chen
    assert idx + 3 == len(lines), (idx, len(lines))
    return sec


def load_wenjian():
    l24 = (COL / "聞見後錄四庫本_卷24_洛陽名園記引用.txt").read_text(encoding="utf-8").splitlines()
    l25 = (COL / "聞見後錄四庫本_卷25_洛陽名園記引用.txt").read_text(encoding="utf-8").splitlines()
    sec = {}
    # 卷24: intro + 6園
    assert l24[0].startswith("洛陽名公卿園林")
    sec["靖康付加文+邵博記"] = l24[0]
    idx = 1
    gs24 = GARDENS[:6]
    for g in gs24:
        # 見出し名は四庫本と一致（環溪のみ異体字）
        sec[g] = l24[idx + 1]
        idx += 2
    assert idx == len(l24), (idx, len(l24))
    # 卷25: header + 13園 + 論曰
    assert "聞見後録卷二十五" in l25[0]
    idx = 1
    for g in GARDENS[6:]:
        sec[g] = l25[idx + 1]
        idx += 2
    assert l25[idx].startswith("李格非曰")
    sec["論曰"] = l25[idx]
    assert idx + 1 == len(l25), (idx, len(l25))
    return sec


def diff_section(a: str, b: str, ctx: int = 6):
    na, nb = norm(a), norm(b)
    sm = difflib.SequenceMatcher(None, na, nb, autojunk=False)
    ops = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        ops.append({
            "tag": tag,
            "a_pos": i1, "b_pos": j1,
            "a": na[i1:i2], "b": nb[j1:j2],
            "context": na[max(0, i1 - ctx):i1] + "【" + na[i1:i2] + "】" + na[i2:i2 + ctx],
        })
    return ops, len(na), len(nb)


def median_ops(ops):
    return [o for o in ops if o["tag"] in ("replace", "insert", "delete")]


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    base, ln = load_base()
    wit = {
        "kanripo": load_kanripo(),
        "shuofu": load_shuofu(),
        "wenjian": load_wenjian(),
    }
    report = {"base": {"file": "原文/洛陽名園記.txt", "line_of_section": ln}, "witnesses": {}}
    md = ["# 自動差分（T0-3 対校・機械抽出）", ""]
    md.append("正本: `原文/洛陽名園記.txt`（Wikisource 四庫全書本）。句読点・空白を除いた字面で比較し、")
    md.append("置換・挿入・削除の各ブロックを前後6字付きで示す。異体字・通用字もそのまま差分に含まれる。")
    md.append("「靖康付加文+邵博記」は、說郛本・聞見後錄本が両者を1段落に連接しているため合成した比較枠。")
    md.append("")
    for wname, wsec in wit.items():
        report["witnesses"][wname] = {}
        md.append(f"## 対校: {wname}")
        md.append("")
        keys = list(base.keys())
        if wname in ("shuofu", "wenjian"):
            keys = [k for k in keys if k not in ("靖康付加文", "邵博記")] + ["靖康付加文+邵博記"]
        for k in keys:
            if k == "靖康付加文+邵博記":
                a = base["靖康付加文"] + base["邵博記"]
            else:
                a = base[k]
            b = wsec.get(k)
            if b is None:
                md.append(f"### {k}: 対校資料になし")
                report["witnesses"][wname][k] = {"missing": True}
                md.append("")
                continue
            ops, la, lb = diff_section(a, b)
            report["witnesses"][wname][k] = {
                "base_chars_norm": la, "witness_chars_norm": lb, "diff_count": len(ops), "ops": ops,
            }
            md.append(f"### {k}（正本 {la}字 / 対校 {lb}字 / 差分 {len(ops)}件）")
            md.append("")
            for o in ops:
                md.append(f"- `{o['tag']}` 正本【{o['a']}】→ 対校【{o['b']}】 … {o['context']}")
            md.append("")
    (COL / "自動差分.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (COL / "自動差分.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    summary = {w: sum(v.get("diff_count", 0) for v in secs.values()) for w, secs in report["witnesses"].items()}
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
