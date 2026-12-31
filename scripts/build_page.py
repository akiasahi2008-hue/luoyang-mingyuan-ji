# -*- coding: utf-8 -*-
"""
T2-1 / T2-2 / T2-3: index.html（洛陽名園記 和訳・解説ページ）を生成する。

入力:
  原文/行対応表.json, 和訳/洛陽名園記_和訳.json, 解説/校注表示選定.json,
  解説/人物地名用語一覧.json, 解説/解説カード.json, 解説/GIS対応表.json,
  assets/page.css（寺塔記ページのスタイルを踏襲）, assets/custom.css
出力:
  index.html（CSS・JSを内蔵した単一HTML。公開URL: https://aki-asahi.com/hobby/史書/洛陽名園記/index.html）

使い方: python scripts/build_page.py
"""
from __future__ import annotations

import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "index.html"

SITE_BASE = "https://aki-asahi.com/hobby/史書/洛陽名園記/"
CANONICAL = SITE_BASE + "index.html"
OGP_IMAGE = SITE_BASE + "assets/ogp.png"
PORTAL = "../史書.html"
GIS = "../洛陽伽藍記/map/index.html"

LAYER_CSS = {"原序": "layer-joyo", "本文": "layer-honbun", "靖康付加文": "layer-jingkang", "邵博記": "layer-shao", "陳瑗書": "layer-chen"}


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def line_to_idx(line_id: str) -> int:
    return int(line_id[1:]) - 1


def compress_refs(refs: list[str]) -> list[tuple[str, str]]:
    nums = sorted({int(x[1:]) for x in refs})
    runs: list[tuple[int, int]] = []
    for n in nums:
        if runs and n == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], n)
        else:
            runs.append((n, n))
    out = []
    for a, b in runs:
        first = f"L{a:03d}"
        out.append((first, first if a == b else f"L{a:03d}–L{b:03d}"))
    return out


# ---------------------------------------------------------------------------
# 括弧の分類（訳者補足 ↔ 校注）
# ---------------------------------------------------------------------------
def paren_groups(text: str) -> list[dict]:
    stack: list[int] = []
    groups: list[dict] = []
    top = 0
    opener_to_top: dict[int, int] = {}
    for i, ch in enumerate(text):
        if ch == "（":
            if not stack:
                opener_to_top[i] = top
                top += 1
            stack.append(i)
        elif ch == "）":
            if stack:
                s = stack.pop()
                depth = len(stack) + 1
                groups.append({"start": s, "end": i, "depth": depth,
                               "top_idx": opener_to_top[s] if depth == 1 else None})
    groups.sort(key=lambda g: (g["start"], g["end"]))
    return groups


COL_KEYWORDS = ("說郛", "聞見後錄", "四庫", "校注", "異文", "原文「", "原文『", "要確認", "津逮", "OCR", "參考")


def is_col_note(inner: str) -> bool:
    return any(k in inner for k in COL_KEYWORDS)


def wrap_translation_parens(text: str) -> str:
    groups = paren_groups(text)
    if not groups:
        return html.escape(text, quote=False)
    opens: dict[int, list[tuple[int, str, str]]] = {}
    closes: dict[int, list[tuple[int, str]]] = {}
    for g in groups:
        inner = text[g["start"]:g["end"] + 1]
        if g["depth"] == 1 and is_col_note(inner):
            cls, title = "col-note", "校注（異文・要確認）"
        else:
            cls, title = "tr-gloss", "訳者による補足（読み・説明）"
        opens.setdefault(g["start"], []).append((g["depth"], cls, title))
        closes.setdefault(g["end"], []).append((g["depth"], cls))
    out: list[str] = []
    for i, ch in enumerate(text):
        for _depth, cls, title in sorted(opens.get(i, []), key=lambda x: x[0]):
            out.append(f'<span class="{cls}" title="{title}">')
        out.append(html.escape(ch, quote=False))
        for _depth, _cls in sorted(closes.get(i, []), key=lambda x: -x[0]):
            out.append("</span>")
    return "".join(out)


def paren_stats(rows: list[dict]) -> dict:
    gloss = col = 0
    for row in rows:
        for g in paren_groups(row["translation"]):
            inner = row["translation"][g["start"]:g["end"] + 1]
            if g["depth"] == 1 and is_col_note(inner):
                col += 1
            else:
                gloss += 1
    return {"tr_gloss_spans": gloss, "col_note_spans": col}


def count_span_attrs(text: str, cls: str) -> int:
    return len(re.findall(rf'<span class="{cls}"', text))


# ---------------------------------------------------------------------------
# 読み込み
# ---------------------------------------------------------------------------
def load_data() -> dict:
    d = {}
    d["split"] = json.loads((ROOT / "原文" / "行対応表.json").read_text(encoding="utf-8"))
    d["tr"] = json.loads((ROOT / "和訳" / "洛陽名園記_和訳.json").read_text(encoding="utf-8"))
    d["ann"] = json.loads((ROOT / "解説" / "校注表示選定.json").read_text(encoding="utf-8"))
    d["entities"] = json.loads((ROOT / "解説" / "人物地名用語一覧.json").read_text(encoding="utf-8"))
    d["cards"] = json.loads((ROOT / "解説" / "解説カード.json").read_text(encoding="utf-8"))
    d["gis"] = json.loads((ROOT / "解説" / "GIS対応表.json").read_text(encoding="utf-8"))
    d["page_css"] = (ROOT / "assets" / "page.css").read_text(encoding="utf-8")
    d["custom_css"] = (ROOT / "assets" / "custom.css").read_text(encoding="utf-8")
    return d


# ---------------------------------------------------------------------------
# 本文（左ペイン）
# ---------------------------------------------------------------------------
def build_toc(rows: list[dict]) -> str:
    sections: list[dict] = []
    seen = set()
    for i, row in enumerate(rows):
        sid = row["section_id"]
        if sid not in seen:
            seen.add(sid)
            sections.append({"idx": i, "line_id": row["line_id"], "sid": sid, "label": row["section"],
                             "layer": row["layer"], "start": i})
    for k, s in enumerate(sections):
        nxt = sections[k + 1]["start"] if k + 1 < len(sections) else len(rows)
        s["end"] = nxt
        s["lines"] = nxt - s["start"]
    parts = [
        '<details class="toc-details" id="toc" open>',
        f'<summary>目次（原序・19園・論曰ほか全{len(sections)}節・全{len(rows)}行）</summary>',
        '<div class="toc-inner">',
        '<ol class="toc-chapters">',
    ]
    for s in sections:
        lc = LAYER_CSS[s["layer"]]
        parts.append("<li>")
        parts.append('<div class="toc-chapter-row">')
        parts.append(f'<span class="layer-badge {lc}">{esc(s["layer"])}</span>')
        parts.append(f'<a class="toc-chapter-link" href="#{s["line_id"]}" data-jump-line="{s["line_id"]}">{esc(s["label"])}</a>')
        parts.append(f'<span class="toc-count">{s["lines"]}行（{s["line_id"]}–{rows[s["end"] - 1]["line_id"]}）</span>')
        parts.append("</div></li>")
    parts += ["</ol>", "</div>", "</details>"]
    return "\n".join(parts)


def build_rows_html(rows: list[dict], ann_by_line: dict[str, list[dict]], gis_by_section: dict[str, dict]) -> str:
    out: list[str] = []
    for i, row in enumerate(rows):
        lid = row["line_id"]
        kind = row["kind"]
        sid = row["section_id"]
        layer = row["layer"]
        lc = LAYER_CSS[layer]
        classes = ["t-row"]
        if kind == "heading":
            if row["section_id"] == "S00":
                classes += ["is-heading", "is-section-title"]
            elif row["section"] == "論曰":
                classes += ["is-heading", "is-section-title", "is-ron"]
            else:
                classes += ["is-heading", "is-subheading"]
        else:
            classes.append("is-prose")
        attrs = [
            f'id="{lid}"',
            f'class="{" ".join(classes)}"',
            f'data-row-idx="{i}"',
            f'data-line-id="{lid}"',
            f'data-kind="{kind}"',
            f'data-layer="{esc(layer)}"',
            f'data-section="{esc(row["section"])}"',
            f'data-section-id="{sid}"',
        ]
        meta = ""
        if kind == "heading":
            meta_parts = [f'<span class="layer-badge {lc}">層: {esc(layer)}</span>']
            g = gis_by_section.get(sid)
            if g:
                if g["status"] == "対応":
                    gtxt = f'GIS対応: {esc(g["gis_ward"])}（本文の坊名に拠る）'
                elif g["status"] == "推定":
                    gtxt = f'GIS推定配置: {esc(g["gis_ward"])}（要確認）'
                else:
                    gtxt = "GIS未収録（未配置）"
                meta_parts.append(
                    f'<a class="gis-link-btn gis-link-inline" href="{GIS}" target="_blank" rel="noopener" '
                    f'title="{esc(row["section"])}：{esc(gtxt)}">{esc(row["section"])} — {esc(gtxt)} ↗</a>'
                )
            meta = f'<div class="orig-meta row-header-meta">{"".join(meta_parts)}</div>'
        trans_html = wrap_translation_parens(row["translation"])
        orig_html = html.escape(row["original"], quote=False)
        anns = ann_by_line.get(lid, [])
        ann_html = ""
        if anns:
            blocks = []
            for a in anns:
                var = "／".join(f'{esc(v["witness"])}「{esc(v["text"])}」' for v in a["variants"])
                pri = "必須" if a["priority"] == "必須" else "選定"
                blocks.append(
                    f'<div class="annotation-line" data-ann-id="{esc(a["id"])}">'
                    f'<span class="note-badge collation-badge">校注 {esc(a["id"])}・{pri}</span>'
                    f'<span class="ann-title">{esc(a["title"])}</span>'
                    f'<div class="ann-body">{esc(a["display"])}</div>'
                    f'<div class="ann-variants">正本：{esc(a["base"])}　／　対校：{var}</div>'
                    f'</div>'
                )
            ann_html = '<div class="annotation-box"><div class="annotation-box-head">校注（表示選定）</div>' + "".join(blocks) + "</div>"
        has_ann = " has-ann" if anns else ""
        out.append(
            f'<div {" ".join(attrs)}>'
            + meta
            + f'<p class="translation-line{has_ann}" tabindex="0">{trans_html}</p>'
            + '<div class="original-inline"><span class="orig-label">原文</span>'
            + f'<span class="orig-text">{orig_html}</span>'
            + ann_html
            + "</div>"
            + "</div>"
        )
    return "\n".join(out)


def build_select_options(rows: list[dict]) -> str:
    opts = ['<option value="">節へ移動…</option>']
    seen = set()
    for i, r in enumerate(rows):
        sid = r["section_id"]
        if sid in seen:
            continue
        seen.add(sid)
        opts.append(f'<option value="{r["line_id"]}">{r["line_id"]}　{esc(r["section"])}（{esc(r["layer"])}）</option>')
    return "\n".join(opts)


# ---------------------------------------------------------------------------
# 解説（右ペイン）
# ---------------------------------------------------------------------------
def render_entity_grid(items: list[dict]) -> str:
    parts = ['<div class="entity-grid">']
    for it in items:
        name = esc(it["name"])
        reading = f'<span class="entity-reading">{esc(it["reading"])}</span>' if it.get("reading") else ""
        desc = esc(it["description"])
        refs = compress_refs(it["refs"])
        ref_btns = "".join(
            f'<button type="button" class="line-ref" data-jump-line="{first}" title="{esc(label)} の行へ">{esc(label)}</button>'
            for first, label in refs
        )
        parts.append(
            f'<article class="entity-card" data-entity-cat="{esc(it["category"])}" data-entity-name="{esc(it["name"])}">'
            f'<div class="entity-head"><span class="entity-name">{name}{reading}</span></div>'
            f'<p class="entity-desc">{desc}</p>'
            f'<div class="entity-refs"><span>参照</span>{ref_btns}</div>'
            f"</article>"
        )
    parts.append("</div>")
    return "\n".join(parts)


def refs_range(entities: list[dict]) -> tuple[int, int] | None:
    nums = [int(x[1:]) for e in entities for x in e["refs"]]
    if not nums:
        return None
    return min(nums) - 1, max(nums) - 1


def render_cards(data: dict) -> tuple[str, list[dict]]:
    cards_data = data["cards"]["cards"]
    cat_meta = {c["key"]: c for c in data["cards"]["categories"]}
    entities = data["entities"]["items"]
    by_cat: dict[str, list[dict]] = {}
    for e in entities:
        by_cat.setdefault(e["category"], []).append(e)

    parts: list[str] = []
    for c in cards_data:
        cat = c["category"]
        css = cat_meta[cat]["css"]
        body_parts: list[str] = []
        range_lids = c.get("row_range")
        range_str = ""
        if range_lids:
            range_str = f"{line_to_idx(range_lids[0])}-{line_to_idx(range_lids[1])}"
        extra_attrs = ""
        if c.get("anchor"):
            extra_attrs += f' id="{esc(c["anchor"])}"'
        if range_str:
            extra_attrs += f' data-row-range="{range_str}"'
        if c.get("entity_category"):
            ecat = c["entity_category"]
            items = by_cat.get(ecat, [])
            if c.get("intro_html"):
                body_parts.append(c["intro_html"])
            body_parts.append(f'<p class="entity-count-line">収録：<strong>{len(items)}項目</strong>（区分「{esc(ecat)}」）</p>')
            body_parts.append(render_entity_grid(items))
            rng = refs_range(items)
            if rng and not range_str:
                extra_attrs += f' data-row-range="{rng[0]}-{rng[1]}"'
        else:
            if c.get("intro_html"):
                body_parts.append(c["intro_html"])
            if c.get("body_html"):
                body_parts.append(c["body_html"])
        foot_html = ""
        if c.get("foot"):
            btns = "".join(
                f'<button type="button" class="jump-text-btn" data-jump-line="{esc(f["line"])}">{esc(f["label"])} ↗</button>'
                for f in c["foot"]
            )
            foot_html = f'<div class="comm-card-foot">{btns}</div>'
        parts.append(
            f'<section class="comm-card" data-cat="{cat}" data-card-id="{esc(c["id"])}"{extra_attrs}>'
            f'<div class="comm-card-head"><span class="comm-cat-badge {css}">{esc(c["badge"])}</span>'
            f'<h3 class="comm-card-title">{esc(c["title"])}</h3></div>'
            f'<div class="comm-card-body">{"".join(body_parts)}</div>'
            f'{foot_html}</section>'
        )
    return "\n".join(parts), []


# ---------------------------------------------------------------------------
# JavaScript
# ---------------------------------------------------------------------------
MAIN_JS = r"""
(function() {
  function init() {
    var body = document.body;
    var rows = Array.prototype.slice.call(document.querySelectorAll('.t-row'));
    var cards = Array.prototype.slice.call(document.querySelectorAll('.comm-card'));
    var paneLeft = document.getElementById('pane-left');
    var paneRight = document.getElementById('pane-right');
    var paneLeftBody = paneLeft ? paneLeft.querySelector('.pane-body') : null;
    var paneRightBody = paneRight ? paneRight.querySelector('.pane-body') : null;
    var resizer = document.getElementById('split-resizer');
    var workspace = document.querySelector('.split-workspace');
    var syncBtn = document.getElementById('btn-sync-toggle');
    var jumpSelect = document.getElementById('section-jump-select');
    var MODE_KEY = 'lymyjViewMode';
    var FONT_KEY = 'lymyjHtmlFontPct';
    var currentMode = 'split';
    var syncEnabled = true;

    function setViewMode(mode) {
      if (mode !== 'left' && mode !== 'split' && mode !== 'right') mode = 'split';
      currentMode = mode;
      body.classList.remove('mode-left', 'mode-split', 'mode-right');
      body.classList.add('mode-' + mode);
      document.querySelectorAll('[data-mode]').forEach(function(btn) {
        var active = (btn.getAttribute('data-mode') === mode);
        btn.classList.toggle('is-active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
      try { localStorage.setItem(MODE_KEY, mode); } catch (e) {}
    }
    document.querySelectorAll('[data-mode]').forEach(function(btn) {
      btn.addEventListener('click', function() { setViewMode(btn.getAttribute('data-mode')); });
    });
    document.querySelectorAll('[data-set-mode]').forEach(function(btn) {
      btn.addEventListener('click', function() { setViewMode(btn.getAttribute('data-set-mode')); });
    });
    try {
      var savedMode = localStorage.getItem(MODE_KEY);
      setViewMode((savedMode === 'left' || savedMode === 'split' || savedMode === 'right') ? savedMode : 'split');
    } catch (e) { setViewMode('split'); }

    // ---- 行クリック／タップで原文＋校注表示 ----
    rows.forEach(function(row) {
      var p = row.querySelector('.translation-line');
      var box = row.querySelector('.original-inline');
      if (!p || !box) return;
      p.addEventListener('click', function(e) {
        if (e.target && e.target.closest && e.target.closest('a, button')) return;
        var open = box.classList.contains('is-open');
        document.querySelectorAll('.original-inline.is-open').forEach(function(x) { x.classList.remove('is-open'); });
        document.querySelectorAll('.translation-line.is-active').forEach(function(x) { x.classList.remove('is-active'); });
        if (!open) {
          box.classList.add('is-open');
          p.classList.add('is-active');
        }
      });
      p.addEventListener('keydown', function(e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); p.click(); }
      });
    });

    // ---- 文字サイズ ----
    var range = document.getElementById('novel-font-range');
    var minus = document.getElementById('novel-font-minus');
    var plus = document.getElementById('novel-font-plus');
    if (range && minus && plus) {
      var MIN = 80, MAX = 140, STEP = 5;
      var applyFont = function(pct) {
        pct = Math.round(pct / STEP) * STEP;
        if (pct < MIN) pct = MIN;
        if (pct > MAX) pct = MAX;
        range.value = String(pct);
        document.documentElement.style.fontSize = pct + '%';
        try { localStorage.setItem(FONT_KEY, String(pct)); } catch (e) {}
      };
      var savedFont = parseInt(localStorage.getItem(FONT_KEY), 10);
      applyFont((!isNaN(savedFont) && savedFont >= MIN && savedFont <= MAX) ? savedFont : 100);
      range.addEventListener('input', function() { applyFont(parseInt(range.value, 10)); });
      minus.addEventListener('click', function() { applyFont(parseInt(range.value, 10) - STEP); });
      plus.addEventListener('click', function() { applyFont(parseInt(range.value, 10) + STEP); });
    }

    // ---- 分割バーのドラッグ（PC） ----
    if (resizer && paneLeft && workspace) {
      var dragging = false;
      resizer.addEventListener('mousedown', function(e) {
        if (currentMode !== 'split') return;
        dragging = true;
        resizer.classList.add('is-dragging');
        e.preventDefault();
      });
      document.addEventListener('mousemove', function(e) {
        if (!dragging) return;
        var rect = workspace.getBoundingClientRect();
        if (rect.width <= 0) return;
        var pct = ((e.clientX - rect.left) / rect.width) * 100;
        if (pct < 25) pct = 25;
        if (pct > 75) pct = 75;
        paneLeft.style.flex = '0 0 ' + pct.toFixed(2) + '%';
      });
      document.addEventListener('mouseup', function() {
        if (!dragging) return;
        dragging = false;
        resizer.classList.remove('is-dragging');
      });
      resizer.addEventListener('dblclick', function() { paneLeft.style.flex = '0 0 50%'; });
    }

    if (syncBtn) {
      syncBtn.addEventListener('click', function() {
        syncEnabled = !syncEnabled;
        syncBtn.classList.toggle('is-on', syncEnabled);
        syncBtn.setAttribute('aria-pressed', syncEnabled ? 'true' : 'false');
        syncBtn.textContent = syncEnabled ? '追従ON' : '追従OFF';
      });
    }

    // ---- 解説カテゴリ絞り込み ----
    var filterBtns = Array.prototype.slice.call(document.querySelectorAll('.comm-filter-btn'));
    var countEl = document.getElementById('comm-filter-count');
    var totalCards = cards.length;
    var activeFilter = 'all';
    var catCounts = {};
    cards.forEach(function(c) {
      var cat = c.getAttribute('data-cat') || 'other';
      catCounts[cat] = (catCounts[cat] || 0) + 1;
    });
    filterBtns.forEach(function(btn) {
      var f = btn.getAttribute('data-filter');
      var baseLabel = btn.getAttribute('data-label') || btn.textContent;
      btn.setAttribute('data-label', baseLabel);
      btn.textContent = baseLabel + ' (' + ((f === 'all') ? totalCards : (catCounts[f] || 0)) + ')';
    });
    function applyFilter(cat) {
      activeFilter = cat;
      var visible = 0;
      cards.forEach(function(card) {
        var match = (cat === 'all') || (card.getAttribute('data-cat') === cat);
        card.classList.toggle('is-hidden', !match);
        if (match) visible += 1;
      });
      filterBtns.forEach(function(btn) { btn.classList.toggle('is-active', btn.getAttribute('data-filter') === cat); });
      if (countEl) countEl.textContent = '表示: ' + visible + ' / 全 ' + totalCards + ' 枚';
    }
    filterBtns.forEach(function(btn) {
      btn.addEventListener('click', function() { applyFilter(btn.getAttribute('data-filter') || 'all'); });
    });
    applyFilter('all');

    // ---- 行・カードへのジャンプ ----
    function jumpToLine(lid, smooth) {
      if (!lid || lid.charAt(0) !== 'L') return;
      var target = document.getElementById(lid);
      if (!target) return;
      if (currentMode === 'right') setViewMode('split');
      target.scrollIntoView({ behavior: smooth ? 'smooth' : 'auto', block: 'center' });
      document.querySelectorAll('.t-row.is-jump-highlight').forEach(function(el) { el.classList.remove('is-jump-highlight'); });
      void target.offsetWidth;
      target.classList.add('is-jump-highlight');
      setTimeout(function() { target.classList.remove('is-jump-highlight'); }, 2200);
      try { history.replaceState(null, '', '#' + lid); } catch (e) {}
    }
    document.addEventListener('click', function(e) {
      var btn = e.target && e.target.closest ? e.target.closest('[data-jump-line]') : null;
      if (btn) {
        e.preventDefault();
        jumpToLine(btn.getAttribute('data-jump-line'), true);
      }
    });
    if (jumpSelect) {
      jumpSelect.addEventListener('change', function() {
        if (jumpSelect.value !== '') { jumpToLine(jumpSelect.value, true); jumpSelect.selectedIndex = 0; }
      });
    }
    if (window.location.hash && /^#L\d{3}$/.test(window.location.hash)) {
      setTimeout(function() { jumpToLine(window.location.hash.slice(1), false); }, 60);
    }

    // 本文行クリック → 右の解説カードへ追従（PC分割時のみ）
    if (paneLeftBody) {
      paneLeftBody.addEventListener('click', function(e) {
        if (!syncEnabled || currentMode !== 'split') return;
        var rowEl = e.target && e.target.closest ? e.target.closest('.t-row') : null;
        if (!rowEl) return;
        var idx = parseInt(rowEl.getAttribute('data-row-idx'), 10);
        if (isNaN(idx)) return;
        var matched = null;
        for (var i = 0; i < cards.length; i++) {
          var rng = cards[i].getAttribute('data-row-range');
          if (!rng) continue;
          var parts = rng.split('-');
          if (parts.length !== 2) continue;
          var s = parseInt(parts[0], 10), en = parseInt(parts[1], 10);
          if (!isNaN(s) && !isNaN(en) && idx >= s && idx <= en) { matched = cards[i]; break; }
        }
        if (matched) {
          if (matched.classList.contains('is-hidden') && activeFilter !== 'all') applyFilter('all');
          cards.forEach(function(c) { c.classList.remove('is-synced'); });
          matched.classList.add('is-synced');
          if (paneRightBody && window.innerWidth > 900) matched.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
      });
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
"""


def build_html(data: dict) -> str:
    rows = data["tr"]["rows"]
    assert len(rows) == 416, len(rows)
    entities = data["entities"]["items"]
    cards_doc = data["cards"]
    ann = data["ann"]
    gis_doc = data["gis"]
    line_count = len(rows)
    total_cards = len(cards_doc["cards"])
    total_entities = len(entities)

    ann_by_line: dict[str, list[dict]] = {}
    for a in ann["items"]:
        for lid in a["line_ids"]:
            ann_by_line.setdefault(lid, []).append(a)
    gis_by_section = {f"B{i:02d}": g for i, g in enumerate(gis_doc["rows"], 1)}

    toc_html = build_toc(rows)
    rows_html = build_rows_html(rows, ann_by_line, gis_by_section)
    select_opts = build_select_options(rows)
    cards_html, _ = render_cards(data)

    filter_btns = ['<button type="button" class="comm-filter-btn is-active" data-filter="all">すべて</button>']
    for c in cards_doc["categories"]:
        if c["key"] == "all":
            continue
        filter_btns.append(f'<button type="button" class="comm-filter-btn" data-filter="{c["key"]}">{esc(c["label"])}</button>')
    filter_html = "\n".join(filter_btns)

    banner = cards_doc["banner"]
    banner_html = (
        '<div class="comm-intro-banner">'
        f'<div class="comm-intro-banner-badge">{esc(banner["badge"])}</div>'
        f'<h2 class="comm-intro-banner-title">{esc(banner["title"])}</h2>'
        f'<p class="comm-intro-banner-desc">{esc(banner["desc"])}</p>'
        '<div class="banner-legend">'
        '<span class="legend-item"><span class="ev-badge ev-source">原文根拠</span>本文に明記</span>'
        '<span class="legend-item"><span class="ev-badge ev-other">他史料</span>対校資料・書誌・GIS</span>'
        '<span class="legend-item"><span class="ev-badge ev-infer">推定</span>本文から直接確定しない推定</span>'
        '<span class="legend-item"><span class="ev-badge ev-note">未詳・校注</span>未確定・異同</span>'
        '</div></div>'
    )

    title = "洛陽名園記 和訳・解説（北宋・李格非／19園＋論曰）"
    desc = (
        "北宋末・李格非『洛陽名園記』の現代日本語訳と解説。洛陽の名園19所と論曰・原序・邵博記・陳瑗書を"
        f"原文1行＝和訳1行で示し、全{line_count}行・人物園名用語{total_entities}項目・校注35件を収録。底本未確定（暫定底本: Wikisource 四庫全書本）。"
    )
    css = data["page_css"] + "\n/* === 洛陽名園記 追加スタイル === */\n" + data["custom_css"]
    assert "</style" not in css.lower()

    head = f"""<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{esc(title)}</title>
    <meta name="description" content="{esc(desc)}">
    <meta name="license" content="CC BY-SA 4.0（出典: Wikisource『洛陽名園記 (四庫全書本)』／底本未確定）">
    <link rel="canonical" href="{CANONICAL}">
    <meta property="og:type" content="article">
    <meta property="og:title" content="{esc(title)}">
    <meta property="og:description" content="{esc(desc)}">
    <meta property="og:url" content="{CANONICAL}">
    <meta property="og:image" content="{OGP_IMAGE}">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta property="og:site_name" content="史書 和訳・解説">
    <meta property="og:locale" content="ja_JP">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{esc(title)}">
    <meta name="twitter:description" content="{esc(desc)}">
    <meta name="twitter:image" content="{OGP_IMAGE}">
    <style>
{css}
    </style>
</head>
<body class="has-commentary mode-split">
<noscript>
    <style>
        .original-inline {{ display: block !important; }}
        .comm-filter-bar {{ display: none; }}
        .toc-details {{ display: none; }}
    </style>
    <div class="noscript-banner">JavaScriptを無効にしています。和訳本文・原文・解説はすべてHTMLに含まれており読めます。原文は各行の下に常時表示しています。行クリックでの開閉・文字サイズ調整・表示モード切替はご利用いただけません。</div>
</noscript>
    <header class="app-header">
        <div class="header-main">
            <div class="header-title-block">
                <div class="header-kicker">北宋・李格非『洛陽名園記』 和訳・解説</div>
                <div class="header-title-row">
                    <h1 class="header-book-title">洛陽名園記 和訳・解説</h1>
                    <span class="header-period-badge">北宋末（11世紀末〜12世紀初）洛陽の名園19所</span>
                </div>
            </div>
            <div class="view-mode-group" role="group" aria-label="表示レイアウト切替">
                <button type="button" id="btn-mode-left" class="view-mode-btn" data-mode="left" aria-pressed="false" title="本文（和訳）だけを表示">
                    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><rect x="2" y="2.5" width="12" height="11" rx="1.5"/><line x1="4.5" y1="6" x2="11.5" y2="6"/><line x1="4.5" y1="8.5" x2="11.5" y2="8.5"/><line x1="4.5" y1="11" x2="9" y2="11"/></svg>
                    <span>本文のみ</span>
                </button>
                <button type="button" id="btn-mode-split" class="view-mode-btn is-active" data-mode="split" aria-pressed="true" title="左右分割（本文と解説を並べて表示）">
                    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><rect x="1.5" y="2.5" width="13" height="11" rx="1.5"/><line x1="8" y1="2.5" x2="8" y2="13.5"/><line x1="3.5" y1="6" x2="6" y2="6"/><line x1="3.5" y1="8.5" x2="6" y2="8.5"/><line x1="10" y1="6" x2="12.5" y2="6"/><line x1="10" y1="8.5" x2="12.5" y2="8.5"/></svg>
                    <span>左右分割</span>
                </button>
                <button type="button" id="btn-mode-right" class="view-mode-btn" data-mode="right" aria-pressed="false" title="解説だけを表示">
                    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><rect x="2" y="2.5" width="12" height="11" rx="1.5"/><circle cx="5.2" cy="6" r="1" fill="currentColor" stroke="none"/><line x1="7.5" y1="6" x2="12" y2="6"/><circle cx="5.2" cy="9" r="1" fill="currentColor" stroke="none"/><line x1="7.5" y1="9" x2="12" y2="9"/><line x1="4.5" y1="11.5" x2="11" y2="11.5"/></svg>
                    <span>解説のみ</span>
                </button>
            </div>
        </div>
        <div class="header-sub">
            <div class="breadcrumb"><a id="portal-back-link" href="{PORTAL}">← 史書ポータルへ戻る</a> ｜ <a href="#toc">目次</a> ｜ <a id="gis-link" href="{GIS}" target="_blank" rel="noopener">洛陽ミクロGIS（北宋）↗</a> ｜ <a href="#license">出典・ライセンス</a></div>
            <div aria-label="文字サイズ" class="header-font-tools" role="toolbar">
                <span class="font-toolbar-label">文字サイズ</span>
                <button aria-label="文字を小さく" id="novel-font-minus" type="button">A−</button>
                <input aria-label="文字サイズのスライダー" id="novel-font-range" max="140" min="80" step="5" type="range" value="100"/>
                <button aria-label="文字を大きく" id="novel-font-plus" type="button">A＋</button>
            </div>
        </div>
    </header>
    <main class="split-workspace">
        <section id="pane-left" class="split-pane pane-left" aria-label="本文（和訳）">
            <div class="pane-header">
                <span class="pane-title">本文（和訳・行タップで原文と校注）</span>
                <div class="pane-controls">
                    <select id="section-jump-select" class="pane-select" aria-label="節へ移動">
{select_opts}
                    </select>
                    <button type="button" class="pane-mini-btn only-in-split" data-set-mode="left" title="本文だけを大きく表示">本文のみ</button>
                    <button type="button" class="pane-mini-btn only-in-single" data-set-mode="split" title="左右分割（スマホは本文と解説の縦並び）に戻す">分割に戻す</button>
                    <a class="pane-mini-btn mobile-only" href="#pane-right" title="解説へ移動">解説へ ↓</a>
                </div>
            </div>
            <div class="pane-body">
                <div class="container-inner">
                    <div class="work-header">
                        <p class="work-kicker">北宋・李格非 撰／全1巻（原序・19園・論曰・靖康付加文・邵博記・陳瑗書）／底本未確定（暫定底本: Wikisource 四庫全書本）</p>
                        <h1>洛陽名園記</h1>
                        <h2 class="chapter-title">洛陽の名園19所と園圃の興廃——原文1行＝和訳1行（全{line_count}行）</h2>
                        {toc_html}
                        <div class="display-legend">
                            <div class="legend-row">
                                <span class="layer-badge layer-joyo">原序</span>
                                <span class="layer-badge layer-honbun">本文（19園・論曰）</span>
                                <span class="layer-badge layer-jingkang">靖康付加文</span>
                                <span class="layer-badge layer-shao">邵博記</span>
                                <span class="layer-badge layer-chen">陳瑗書</span>
                            </div>
                            <div class="legend-row">
                                <span class="legend-item"><span class="tr-gloss">青色の括弧</span>＝訳者による補足（読み・説明）</span>
                                <span class="legend-item"><span class="col-note">橙色の括弧</span>＝校注（異文・要確認）</span>
                            </div>
                            <div>行をタップ（クリック）すると原文と校注（表示選定35件）が開きます。各園の見出しには洛陽ミクロGIS（北宋レイヤー）へのリンクと配置状況があります。スマートフォンでは1カラム表示になり、右上のボタンで本文・解説を切り替えられます。</div>
                        </div>
                    </div>
{rows_html}
                    <div class="nav-bottom"><a href="#toc">↑ 目次へ</a><a id="gis-link-bottom" href="{GIS}" target="_blank" rel="noopener">洛陽ミクロGIS（北宋）へ ↗</a><a href="#license">出典・ライセンス</a></div>
                    <div class="footer">※ 本資料はAIによる翻訳を含みます。正確な内容については原文をご参照ください。<br>
出典：Wikisource『洛陽名園記 (四庫全書本)』revid 14234065（CC BY-SA 4.0）／<strong>底本（版本）は未確定です。</strong>文淵閣四庫全書 0587冊を暫定底本とし、對校資料（Kanripo KR2k0093・說郛・聞見後錄四庫本）との異同は校注として記録しています。詳細は右の解説「出典・ライセンス」をご覧ください。</div>
                </div>
            </div>
        </section>
        <div id="split-resizer" class="split-resizer" role="separator" aria-orientation="vertical" aria-label="左右パネルの幅を調整" title="ドラッグで幅を調整（ダブルクリックで50:50に戻す）"></div>
        <section id="pane-right" class="split-pane pane-right" aria-label="解説">
            <div class="pane-header">
                <span class="pane-title">解説（概要・底本・園ごと・人物・用語・校注・出典）</span>
                <div class="pane-controls">
                    <a class="pane-mini-btn mobile-only" href="#pane-left" title="本文へ戻る">本文へ ↑</a>
                    <button type="button" id="btn-sync-toggle" class="pane-mini-btn is-on" aria-pressed="true" title="本文の行をクリックしたときに該当する解説へ自動スクロール">追従ON</button>
                    <button type="button" class="pane-mini-btn only-in-split" data-set-mode="right" title="解説だけを大きく表示">解説のみ</button>
                    <button type="button" class="pane-mini-btn only-in-single" data-set-mode="split" title="左右分割（スマホは縦並び）に戻す">分割に戻す</button>
                    <button type="button" class="pane-mini-btn" data-set-mode="left" title="本文のみ表示に戻す">× 本文のみに戻す</button>
                </div>
            </div>
            <div class="comm-filter-bar" role="region" aria-label="解説カテゴリ絞り込み">
                <div class="comm-filter-pills">
{filter_html}
                </div>
                <div id="comm-filter-count" class="comm-filter-count">表示: {total_cards} / 全 {total_cards} 枚</div>
            </div>
            <div class="pane-body">
                <div class="commentary-inner">
{banner_html}
{cards_html}
                </div>
            </div>
        </section>
    </main>
    <script>
{MAIN_JS}
    </script>
</body>
</html>
"""
    return head


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    data = load_data()
    html_text = build_html(data)
    OUT.write_text(html_text, encoding="utf-8", newline="\n")
    rows = data["tr"]["rows"]
    ps = paren_stats(rows)
    print(f"生成: {OUT}（{len(html_text):,} 文字）")
    print(f"行: {len(rows)} / 節: {len({r['section_id'] for r in rows})} / 解説カード: {len(data['cards']['cards'])} / 人物地名用語: {len(data['entities']['items'])} / 校注行: {len({l for a in data['ann']['items'] for l in a['line_ids']})}")
    print(f"括弧: 訳者補足 {ps['tr_gloss_spans']} / 校注 {ps['col_note_spans']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
