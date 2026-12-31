# -*- coding: utf-8 -*-
"""
T2-2: 解説カードの編集元データ（解説/解説カード.json）を生成する。

カテゴリ: 概要(4)・出典/底本(4)・園ごと(19)・人物(1)・用語(4区分＋園名)・校注(2) の全35枚。
- 根拠と推定は ev-badge（原文根拠/他史料/推定/未詳・校注）で区別する。
- 行参照（Lxxx）は実在する行IDのみを使う（validate.py で検証）。
- 湖園「兼六」句・作者表記（李格非／李廌）は必須の校注としてカードに明示する。

使い方: python scripts/build_cards.py
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "解説" / "解説カード.json"

GARDEN_READINGS = {
    "富鄭公園": "ふていこうえん", "董氏西園": "とうしせいえん", "董氏東園": "とうしとうえん",
    "環谿": "かんけい", "劉氏園": "りゅうしえん", "叢春園": "そうしゅんえん",
    "天王院花園子": "てんのういんかえんし", "歸仁園": "きじんえん", "苖帥園": "びょうすいえん",
    "趙韓王園": "ちょうかんおうえん", "李氏仁豐園": "りしじんぽうえん", "松島": "しょうとう",
    "東園": "とうえん", "紫金臺張氏園": "しきんだいちょうしえん", "水北胡氏園": "すいほくこしえん",
    "大字寺園": "だいじじえん", "獨樂園": "どくらくえん", "湖園": "こうえん", "吕文穆園": "りょぼくえん",
}

CATEGORIES = [
    {"key": "all", "label": "すべて"},
    {"key": "overview", "label": "概要", "badge": "概要", "css": "cat-intro"},
    {"key": "source", "label": "底本・作者", "badge": "底本", "css": "cat-source"},
    {"key": "gardens", "label": "園ごと", "badge": "園", "css": "cat-garden"},
    {"key": "people", "label": "人物", "badge": "人物", "css": "cat-people"},
    {"key": "glossary", "label": "用語・施設", "badge": "用語", "css": "cat-glossary"},
    {"key": "collation", "label": "校注", "badge": "校注", "css": "cat-collation"},
]


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def ev(kind: str, label: str) -> str:
    cls = {"source": "ev-source", "other": "ev-other", "infer": "ev-infer", "note": "ev-note"}[kind]
    return f'<span class="ev-badge {cls}">{label}</span>'


def r(*ids: str) -> str:
    return "・".join(f'<button type="button" class="line-ref" data-jump-line="{i}">{i}</button>' for i in ids)


def foot(*items: tuple[str, str]) -> list[dict]:
    return [{"label": label, "line": line} for label, line in items]


def table_wrap(inner: str) -> str:
    return f'<div class="table-wrap">{inner}</div>'


BANNER = {
    "badge": "北宋・李格非『洛陽名園記』（全1巻・19園＋論曰）",
    "title": "「洛陽名園記」は何を語るか——北宋末の洛陽、19の名園とその興廃",
    "desc": (
        "北宋末の李格非（字は文叔）が洛陽の名園19所を記し、末尾の「論曰」で天下の治乱と園圃の興廃を論じた書。"
        "富鄭公園から吕文穆園まで、園主・由来・亭臺池沼・花木を描き、原序（張琰・紹興八年）・靖康付加文・邵博記・陳瑗書を伴う。"
        "原文416行・和訳416行（1行＝1行）、人物・園名・地名・用語223項目、解説カード35枚。"
    ),
}

SOURCE_NOTE = (
    "底本（暫定）: Wikisource「洛陽名園記 (四庫全書本)」 https://zh.wikisource.org/wiki/洛陽名園記_(四庫全書本) "
    "pageid 229013 / revid 14234065 / 2026-12-20T20:08:49Z。実体は文淵閣四庫全書 0587冊（葉957a〜989b）の "
    "Proofread Page（pagequality level=1 未校正）。底本は未確定。對校: Kanripo KR2k0093、Wikisource『洛陽名園記』（涵芬樓本『說郛』系）、"
    "Wikisource『聞見後錄 (四庫全書本)』卷24・25、識典古籍『說郛』卷二十六 OCR（参考）。"
)


def build() -> dict:
    tr = json.loads((ROOT / "和訳" / "洛陽名園記_和訳.json").read_text(encoding="utf-8"))
    split = json.loads((ROOT / "原文" / "行対応表.json").read_text(encoding="utf-8"))
    en = json.loads((ROOT / "解説" / "人物地名用語一覧.json").read_text(encoding="utf-8"))
    gis = json.loads((ROOT / "解説" / "GIS対応表.json").read_text(encoding="utf-8"))
    ann = json.loads((ROOT / "解説" / "校注表示選定.json").read_text(encoding="utf-8"))
    rows = tr["rows"]
    st = tr["stats"]

    ent_by_name = {x["name"]: x for x in en["items"]}
    gis_by_name = {x["name"]: x for x in gis["rows"]}
    sections: dict[str, dict] = {}
    for row in rows:
        sid = row["section_id"]
        s = sections.setdefault(sid, {"section": row["section"], "layer": row["layer"], "ids": [], "rows": []})
        s["ids"].append(row["line_id"])
        s["rows"].append(row)
    ann_by_section: dict[str, list[dict]] = {}
    for a in ann["items"]:
        for lid in a["line_ids"]:
            idx = int(lid[1:]) - 1
            sid = rows[idx]["section_id"]
            ann_by_section.setdefault(sid, [])
            if a not in ann_by_section[sid]:
                ann_by_section[sid].append(a)

    cards: list[dict] = []

    # ==================== 概要 ====================
    cards.append({
        "id": "ov-01", "category": "overview", "badge": "概要",
        "title": "洛陽名園記とは：北宋末の洛陽、19の名園と園圃の興廃",
        "row_range": ["L001", "L416"],
        "body_html": (
            f'<p>{ev("source", "原文根拠")} 『洛陽名園記』は北宋末の李格非（りかくひ、字は文叔（りぶんしゅく））が撰した全1巻の書。'
            f'洛陽にあった名園19所（富鄭公園・董氏西園・董氏東園・環谿・劉氏園・叢春園・天王院花園子・歸仁園・苖帥園・趙韓王園・李氏仁豐園・松島・東園・紫金臺張氏園・水北胡氏園・大字寺園・獨樂園・湖園・吕文穆園）を順に記し、'
            f'末尾の「論曰」（{r("L373")}〜{r("L390")}）で洛陽の盛衰を天下の治乱の候（しるし）とし、園圃の興廃を洛陽盛衰の候とする（{r("L374")}〜{r("L383")}）。</p>'
            f'<p>{ev("source", "原文根拠")} 巻頭の原序（張琰・紹興八年＝1138年、{r("L002")}〜{r("L069")}）は、洛陽の園池が隋唐の旧跡を因り、北宋の盛時に館榭池臺・花卉が華夏に比ぶるものなしと述べ、文叔の記が単なる台榭池館の賞美ではないことを説く。'
            f'本文の後には靖康付加文（{r("L391")}〜{r("L392")}）・邵博記（{r("L393")}〜{r("L398")}）・陳瑗書（{r("L399")}〜{r("L416")}）が続く。</p>'
            f'<div class="stat-grid"><div class="stat-box"><span class="stat-num">{st["total_lines"]}行</span><span class="stat-label">原文＝和訳</span></div>'
            f'<div class="stat-box"><span class="stat-num">19園</span><span class="stat-label">＋原序・論曰等</span></div>'
            f'<div class="stat-box"><span class="stat-num">{en["total"]}件</span><span class="stat-label">人物・園名・用語</span></div>'
            f'<div class="stat-box"><span class="stat-num">35枚</span><span class="stat-label">解説カード</span></div></div>'
            f'<div class="comm-callout"><strong>底本は未確定です。</strong>現在は Wikisource「洛陽名園記 (四庫全書本)」（文淵閣四庫全書 0587冊の転写・未校正）を暫定底本としています。詳細は「底本と出典」カードをご覧ください。</div>'
        ),
        "foot": foot(("原序の冒頭へ", "L001"), ("論曰へ", "L373"), ("陳瑗書の末尾へ", "L416")),
    })
    cards.append({
        "id": "ov-02", "category": "overview", "badge": "構成",
        "title": "構成と層：原序・19園・論曰・靖康付加文・邵博記・陳瑗書（全416行）",
        "row_range": ["L001", "L416"],
        "body_html": (
            f'<p>{ev("source", "原文根拠")} 本文は層タグで5層に区別しています。四庫提要は本文外（翻訳対象外）として解説でのみ扱います。</p>'
            + table_wrap(
                '<table class="gis-table"><thead><tr><th>層タグ</th><th>内容</th><th>節</th><th>行数</th><th>行ID</th></tr></thead><tbody>'
                f'<tr><td>原序</td><td>洛陽名園記原序（張琰・紹興八年三月望日）</td><td>S00</td><td>{len(sections["S00"]["ids"])}</td><td>{sections["S00"]["ids"][0]}–{sections["S00"]["ids"][-1]}</td></tr>'
                f'<tr><td>本文</td><td>19園（富鄭公園〜吕文穆園）＋論曰</td><td>B01–B19・R00</td><td>{sum(len(sections[f"B{i:02d}"]["ids"]) for i in range(1, 20)) + len(sections["R00"]["ids"])}</td><td>L070–L390</td></tr>'
                f'<tr><td>靖康付加文</td><td>洛陽名公卿園林為天下第一…</td><td>K00</td><td>{len(sections["K00"]["ids"])}</td><td>L391–L392</td></tr>'
                f'<tr><td>邵博記</td><td>予得李格非文叔洛陽名園記…河南邵博記</td><td>H00</td><td>{len(sections["H00"]["ids"])}</td><td>L393–L398</td></tr>'
                f'<tr><td>陳瑗書</td><td>晉王右軍…永嘉陳瑗伯玉書</td><td>C00</td><td>{len(sections["C00"]["ids"])}</td><td>L399–L416</td></tr>'
                '</tbody></table>'
            )
            + f'<p>{ev("source", "原文根拠")} 全{st["total_lines"]}行 ＝ 見出し{st["heading_lines"]}行（原序見出し・園名19・「論曰」）＋散文{st["prose_lines"]}行。'
            f'原文に句読点がないため、文字の追加・削除をせず、文意・句法の切れ目で分割し、連結すると原文44行（4,047字）に完全復元できます（分割根拠は各データの split_basis に記録）。</p>'
            f'<p>{ev("other", "他史料")} 四庫全書本では「論曰」の直後に靖康付加文・邵博記が連接し、陳瑗書が続きます。原序は四庫提要が「この本に佚す」と述べる一方、文淵閣四庫全書本の巻頭には現存します（提要と本文の不一致）。</p>'
        ),
        "foot": foot(("原序へ", "L001"), ("富鄭公園へ", "L070"), ("論曰へ", "L373"), ("靖康付加文へ", "L391")),
    })
    cards.append({
        "id": "ov-03", "category": "overview", "badge": "背景",
        "title": "時代背景：北宋末の洛陽・新法と党争・靖康の変・南宋紹興",
        "row_range": ["L001", "L416"],
        "body_html": (
            f'<p>{ev("source", "原文根拠")} 原序は、熙寧の変革（新法）の時「天下風靡」するなかで大丞相司馬公（司馬光）を首領として「必不可」とする者があったこと、文叔が洛陽の盛時にあって今日の禍を見通したことを述べます（{r("L026")}〜{r("L036")}）。'
            f'また文叔が元祐に太学の官にあり、建中靖国に党人として竄せられ、娘（李清照とされる）が趙挺之の子に嫁いだと記します（{r("L037")}〜{r("L041")}）。</p>'
            f'<p>{ev("source", "原文根拠")} 論曰は、唐の貞観・開元の盛時に公卿貴戚が東都に館を開いた者が千有余邸あったが、乱離と五季の酷烈によって池塘竹樹は丘墟、高亭大榭は灰燼となり、唐とともに滅びたと述べます（{r("L378")}〜{r("L382")}）。</p>'
            f'<p>{ev("source", "原文根拠")} 靖康付加文は「洛陽名公卿園林為天下第一、靖康後祝融囘祿盡取以去矣」と、靖康の後の大火で園林が失われたと記します（{r("L391")}〜{r("L392")}）。'
            f'邵博記は李格非の文を読み涙したと述べ（{r("L393")}〜{r("L398")}）、陳瑗書は王羲之・宗少文の故事を引きつつ「臥遊の意」を記します（{r("L399")}〜{r("L416")}）。</p>'
            f'<p>{ev("infer", "推定")} 原序の張琰は紹興八年（1138年）三月望日の署（{r("L069")}）。邵博記・陳瑗書も南宋期のものとみられますが、本文に年次は明記されません。'
            f'靖康付加文は四庫本では論曰の直後・邵博記の直前に連接し、聞見後錄（四庫全書本）では邵博の序説の一部として引かれます。後人の付加とみる説があり、層タグで区別しています（要確認）。</p>'
        ),
        "foot": foot(("原序の新法批判へ", "L026"), ("論曰へ", "L373"), ("靖康付加文へ", "L391")),
    })
    cards.append({
        "id": "ov-04", "category": "overview", "badge": "凡例",
        "title": "読み方・凡例：行クリックで原文、層タグ、校注35件、根拠バッジ",
        "row_range": ["L001", "L416"],
        "body_html": (
            '<ul class="linked-list">'
            '<li><strong>本文（左）</strong>：和訳は原文1行＝和訳1行のミラー。各和訳行をクリック（スマホはタップ）すると、その行の原文と校注が開きます。行IDは L001〜L416 で、各和訳行に <code>#L001</code> などのアンカーがあります。</li>'
            '<li><strong>層タグ</strong>：<span class="layer-badge layer-joyo">原序</span> <span class="layer-badge layer-honbun">本文（19園・論曰）</span> <span class="layer-badge layer-jingkang">靖康付加文</span> <span class="layer-badge layer-shao">邵博記</span> <span class="layer-badge layer-chen">陳瑗書</span> を色分けで表示。各節の見出しにも層バッジがあります。</li>'
            '<li><strong>校注</strong>：重点候補96件から表示用に選んだ35件（必須2件＝作者表記・湖園「兼六」句＋選定33件）を、該当行の原文欄の下に表示します。</li>'
            '<li><strong>訳文の括弧</strong>：<span class="tr-gloss">青色</span>＝訳者による補足（読み・説明）／<span class="col-note">橙色</span>＝校注・異文の注意（例: 說郛・聞見後錄では…に作る）。</li>'
            '<li><strong>根拠バッジ</strong>：<span class="ev-badge ev-source">原文根拠</span>本文に明記／<span class="ev-badge ev-other">他史料</span>対校資料・書誌・GIS／<span class="ev-badge ev-infer">推定</span>本文から確定しない推定／<span class="ev-badge ev-note">未詳・校注</span>未確定・異同。</li>'
            '<li><strong>表示切替</strong>：右上の「本文のみ／左右分割／解説のみ」で表示を切替。スマートフォンでは1カラムになり、同じボタンで本文と解説を切り替えられます。文字サイズは A−／スライダー／A＋ で調整できます。</li>'
            '</ul>'
        ),
        "foot": foot(("原序の冒頭へ", "L001"), ("校注の選定一覧へ", "L324")),
    })

    # ==================== 底本・作者 ====================
    cards.append({
        "id": "src-01", "category": "source", "badge": "底本",
        "title": "底本と出典：暫定底本は Wikisource「洛陽名園記 (四庫全書本)」・底本未確定",
        "row_range": ["L001", "L416"],
        "body_html": (
            f'<p>{ev("other", "他史料")} 使用したテキストは、Wikisource「洛陽名園記 (四庫全書本)」'
            f'（https://zh.wikisource.org/wiki/洛陽名園記_(四庫全書本)、pageid 229013 / revid 14234065 / 2026-12-20T20:08:49Z）です。'
            f'これは文淵閣四庫全書 0587冊（葉957a〜989b）の Proofread Page を読み込んだもので、各ページの校訂状態は <code>pagequality level="1"</code>（未校正）です。取得日は 2026-12-31（UTC）。</p>'
            f'<p>{ev("note", "未詳・校注")} したがって<strong>底本（版本）は未確定</strong>です。四庫全書系の文淵閣本を暫定底本として扱い、確定事項とはしません。'
            f'原文の文字は書き換えず、欠字・文字化けは0件（`{{{{SKchar|3392}}}}` 1箇所のみ表示文字「眩」に置換）。「朩」は四庫本の字形（木の異体）で欠字ではありません。</p>'
            f'<p>{ev("other", "他史料")} 対校資料：Kanripo KR2k0093（文淵閣四庫全書・同一版本の別転写、句読点除去後の字面で正本と完全一致・差分0）／'
            f'Wikisource「洛陽名園記」（1927年涵芬樓本『說郛』による旨の注記）＋「洛陽名園記序」／'
            f'Wikisource「聞見後錄 (四庫全書本)」卷24・卷25（邵博所引）／識典古籍『說郛』卷二十六 OCR（宛委山堂本系統と推定・参考のみ）。'
            f'津逮祕書本は公開本文電子テキスト未確認のため書誌情報のみです。</p>'
            f'<p>{ev("note", "未詳・校注")} 四庫提要は「張琰序はこの本に佚す」と述べますが、文淵閣四庫全書本の巻頭には原序が現存します（提要と本文の不一致）。'
            f'四庫提要は本文外として翻訳せず、この解説でのみ扱います。</p>'
        ),
        "foot": foot(("原序へ", "L001"), ("作者表記の異同へ", "L002")),
    })
    src02_table = table_wrap(
        '<table class="gis-table"><thead><tr><th>資料</th><th>作者表記</th><th>根拠</th></tr></thead><tbody>'
        '<tr><td>四庫全書本（暫定底本）</td><td>宋 李格非 撰</td><td>巻首・四庫提要・邵博記</td></tr>'
        '<tr><td>說郛（涵芬樓本系）</td><td>李格非</td><td>Wikisource ページの作者表記。說郛卷26 OCR も「宋李格非」</td></tr>'
        '<tr><td>聞見後錄（四庫全書本）</td><td>李格非</td><td>邵博の序説「予得李格非文叔洛陽名園記」・論曰の冒頭「李格非曰」</td></tr>'
        '<tr><td>津逮祕書本</td><td><strong>華州 李廌</strong></td><td>四庫提要、名古屋大学本・徐州図書館本等の目録（李廌撰・毛晉訂）</td></tr>'
        '<tr><td>文政11年和刻本（津逮系・松本幸彦重校）</td><td>宋 濟南 李格非撰</td><td>岩瀬文庫書誌（卷首）。津逮本を底に李格非へ訂正し校異を付す</td></tr>'
        '</tbody></table>'
    )
    cards.append({
        "id": "src-02", "category": "source", "badge": "作者",
        "title": "作者表記の異同（李格非／李廌）——津逮祕書本は「華州李廌」と誤題",
        "row_range": ["L002", "L393"],
        "body_html": (
            f'<p>{ev("source", "原文根拠")} 正本の巻首は「宋 李格非 撰」、邵博記は「予得李格非文叔洛陽名園記」（{r("L393")}）とし、原序冒頭も「山東李文叔」と記します（{r("L002")}）。'
            f'李格非（りかくひ、字は文叔（りぶんしゅく））は済南の人で、元祐末に国子博士、紹聖初に礼部郎・提点京東刑獄となり、党籍により罷免され、李清照の父とされます。</p>'
            + src02_table +
            f'<p>{ev("other", "他史料")} 四庫提要は、毛晉『津逮祕書』が「華州李廌」と題するのを誤りとし、邵博『聞見後錄』が李格非の名で全文を載せること、同時代人の記述に誤りはないことを根拠に、毛晉の誤題と断じています。'
            f'文政11年（1828年）の和刻本（松本幸彦重校）も巻首を「李格非撰」に訂正しています。</p>'
            f'<p>{ev("note", "未詳・校注")} 現段階の判断：作者は<strong>李格非</strong>。津逮祕書本の「華州李廌」は誤題とされますが、津逮本本文の直接対校と文政和刻本の校異は未確認です（要確認）。</p>'
        ),
        "foot": foot(("原序の冒頭へ", "L002"), ("邵博記へ", "L393")),
    })
    src03_table = table_wrap(
        '<table class="gis-table"><thead><tr><th>句</th><th>正本（四庫本）</th><th>說郛</th><th>聞見後錄（四庫本 卷25）</th></tr></thead><tbody>'
        '<tr><td>幽邃</td><td>少幽邃</td><td>少幽邃</td><td>少幽邃</td></tr>'
        '<tr><td>蒼古</td><td><strong>少蒼古</strong></td><td><strong>少蒼古</strong></td><td><strong>乏蒼古</strong></td></tr>'
        '<tr><td>水泉</td><td>多水泉者</td><td><strong>水泉多者</strong></td><td>多水泉者</td></tr>'
        '<tr><td>眺望</td><td><strong>艱眺望</strong></td><td><strong>艱眺望</strong></td><td><strong>無眺望</strong></td></tr>'
        '<tr><td>兼六</td><td>兼此六者</td><td>兼此六者</td><td><strong>能</strong>兼此六者</td></tr>'
        '</tbody></table>'
    )
    cards.append({
        "id": "src-03", "category": "source", "badge": "対校",
        "title": "対校資料と校注：重点候補96件から表示35件へ",
        "row_range": ["L324", "L327"],
        "body_html": (
            f'<p>{ev("other", "他史料")} 正本（四庫全書本）と、Kanripo KR2k0093・說郛（涵芬樓本系）・聞見後錄（四庫全書本 卷24・25）・說郛卷26 OCR（参考）を対校しました。'
            f'句読点除去後の字面の差分ブロック数は、四庫別転写 0件／說郛 264件／聞見後錄 263件（全件は原文/対校/自動差分.md）。'
            f'このうち意味・語句に関わるものを重点候補96件として記録し、ページに表示する校注35件（必須2件＋選定33件）を選びました。</p>'
            f'<p>{ev("note", "未詳・校注")} 湖園「兼六」句の異同（正本行38＝{r("L324")}〜{r("L327")}）は必須校注です。詳細は「校注」カテゴリの「湖園『兼六』句の異同」カードをご覧ください。</p>'
            + src03_table +
            f'<p>{ev("note", "未詳・校注")} 正本は「少蒼古」「艱眺望」を維持し、說郛・聞見後錄の異文を校注に併記します。網絡公開の現代排印本には「乏閑古」に作るものがあります（參考）。'
            f'說郛卷26 OCR は「少蒼古・難眺望」（OCRのため參考のみ）。津逮祕書本の本文と文政和刻本の校異は未確認です。</p>'
            f'<p>{ev("other", "他史料")} 構造の異同：聞見後錄（四庫全書本）は卷24（叢春園まで）・卷25（天王院花園子から）に分載し、四庫提要の「第十七巻」とは卷次が異なります。說郛は「靖康後」を「夷虜以勢役」に作ります。</p>'
        ),
        "foot": foot(("湖園の兼六句へ", "L324"), ("校注表示35件へ", "L324")),
    })
    cards.append({
        "id": "src-04", "category": "source", "badge": "出典",
        "title": "出典・ライセンス・底本未確定・リンク",
        "row_range": ["L001", "L416"],
        "body_html": (
            f'<div id="license">'
            f'<p>{ev("other", "他史料")} <strong>出典（原典）</strong>：Wikisource「洛陽名園記 (四庫全書本)」 https://zh.wikisource.org/wiki/洛陽名園記_(四庫全書本) （CC BY-SA 4.0、出典明記。原典は公有領域）。'
            f'取得版：pageid 229013 / revid 14234065 / 2026-12-20T20:08:49Z / user PacmanD。実体は文淵閣四庫全書 0587冊 の Proofread Page（葉957a〜989b・pagequality level=1 未校正）。</p>'
            f'<p>{ev("note", "未詳・校注")} <strong>底本は未確定です。</strong>四庫全書系（文淵閣四庫全書）を暫定底本としており、版本の確定は今後の課題です。</p>'
            f'<p>{ev("other", "他史料")} <strong>ライセンス</strong>：本ページの和訳・解説・解説カード・ページデザイン・OGP画像は CC BY-SA 4.0（https://creativecommons.org/licenses/by-sa/4.0/）。'
            f'原文は Wikisource の CC BY-SA 4.0 に由来し、原典は公有領域です。詳細はリポジトリの LICENSE を参照してください。</p>'
            f'<p>{ev("infer", "推定")} <strong>注意</strong>：本ページの和訳・解説には AI による翻訳を含みます。正確な内容は原文を参照してください。推定・同定には「要確認」「とみられる」と明記しています。</p>'
            f'<p>{ev("other", "他史料")} <strong>リンク</strong>：'
            f'<a class="gis-link-btn" href="../洛陽伽藍記/map/index.html" target="_blank" rel="noopener">洛陽ミクロGIS（北宋レイヤー）↗</a>'
            f'<a class="gis-link-btn" href="../史書.html">史書ポータルへ戻る</a>'
            f'</p>'
            f'<p>公開URL：https://aki-asahi.com/hobby/史書/洛陽名園記/index.html ／ 底本・対校・行分割・和訳・抽出の確定値は README.md と各JSONを参照。</p>'
            f'</div>'
        ),
        "foot": foot(("ページ先頭（原序）へ", "L001")),
    })

    # ==================== 園ごと（19枚） ====================
    for i, gname in enumerate([f"B{k:02d}" for k in range(1, 20)], 1):
        sid = gname
        s = sections[sid]
        first, last = s["ids"][0], s["ids"][-1]
        name = s["section"]
        g = gis_by_name[name]
        ent = ent_by_name.get(name)
        desc = ent["description"] if ent else ""
        reading = GARDEN_READINGS[name]
        body = [
            f'<p>{ev("source", "原文根拠")} {esc(desc)}</p>',
            f'<p>{ev("source", "原文根拠")} 本文の範囲：{r(first)}〜{r(last)}（全{len(s["ids"])}行・見出し込み）。和訳は左の本文を参照。</p>',
        ]
        # GIS
        if g["status"] == "未収録":
            body.append(
                f'<p>{ev("infer", "推定")} <strong>洛陽ミクロGIS（北宋レイヤー）</strong>：未収録（GIS未配置・確度{g["confidence"]}）。'
                f'位置の手がかり：{esc(g["clue"])} {esc(g["note"])}</p>'
            )
        else:
            label = "対応" if g["status"] == "対応" else "推定"
            badge = ev("source", "原文根拠") if g["status"] == "対応" else ev("infer", "推定")
            body.append(
                f'<p>{badge} <strong>洛陽ミクロGIS（北宋レイヤー）</strong>：{label}（GIS{g["gis_status"]}・{g["gis_ward"]}・確度{g["confidence"]}）。'
                f'{esc(g["clue"])} {esc(g["note"])}</p>'
            )
        # 校注 selected for this section
        anns = ann_by_section.get(sid, [])
        if anns:
            items = "".join(
                f'<li><button type="button" class="line-ref" data-jump-line="{a["line_ids"][0]}">{a["id"]}</button> {esc(a["title"])}：{esc(a["display"])}</li>'
                for a in anns
            )
            body.append(f'<p>{ev("note", "未詳・校注")} <strong>この園の校注（表示選定）</strong></p><ul class="linked-list">{items}</ul>')
        # 湖園: 兼六 table
        if name == "湖園":
            body.append(
                f'<p>{ev("note", "未詳・校注")} <strong>「兼六」句（必須校注）</strong>：正本は「少蒼古」「艱眺望」、說郛は「水泉多者」の語順で「少蒼古」「艱眺望」、'
                f'聞見後錄（四庫全書本 卷25）は「乏蒼古」「無眺望」「能兼此六者」に作ります。正本を維持し異文を併記します（詳細は「校注」カテゴリ）。</p>'
            )
        cards.append({
            "id": f"g{i:02d}",
            "category": "gardens",
            "badge": "園",
            "title": f"{i:02d} {name}（{reading}）",
            "row_range": [first, last],
            "body_html": "".join(body),
            "foot": foot(("この園の見出しへ", first), ("論曰へ", "L373")),
        })

    # ==================== 人物・用語（entity_category 展開カード） ====================
    cards.append({
        "id": "pe-01", "category": "people", "badge": "人物",
        "title": "人物一覧：李格非・富弼・司馬光・文彦博・邵博・陳瑗ら（36件）",
        "row_range": ["L001", "L416"],
        "entity_category": "人物",
        "intro_html": (
            f'<p>{ev("source", "原文根拠")} 本文に現れる人物36件を、読み・説明・参照行ID付きで収録しました。'
            f'本文に名のない人物（王開府・劉給事・安公・苖侯・程丞相・張氏・胡氏・呂太史・浮休侍郎など）は「名は本文に記載なし」「要確認」と明記しています。'
            f'李格非の娘は本文に名がなく、のちの李清照とみられることを「推定（要確認）」としています。</p>'
        ),
    })
    glossary_specs = [
        ("gl-01", "施設・亭臺", "施設・亭臺一覧：四景堂・探春亭・百花洲・四并堂・翠樾軒ら（56件）",
         f'<p>{ev("source", "原文根拠")} 19園に登場する亭・堂・臺・軒・樓・榭・橋・洞・庵・池・土室など56件。同名の「梅臺」は富鄭公園と湖園で別項目としています。</p>'),
        ("gl-02", "地名・坊名", "地名・坊名一覧：洛陽・河南城・歸仁坊・履道坊・伊水・洛水・邙山・大庾嶺ら（32件）",
         f'<p>{ev("source", "原文根拠")} 本文に現れる地名・坊名・河川・山名など32件。坊名が本文に明記されるのは歸仁坊（{r("L195")}）と履道坊（{r("L302")}）です。</p>'),
        ("gl-03", "花木", "花木一覧：牡丹・姚黃・魏紫・芍藥・竹・松・栝・梅・酴醿ら（27件）",
         f'<p>{ev("source", "原文根拠")} 本文に現れる花木27件。牡丹は「花王」、天王院花園子の数十万本、姚黃・魏紫は一枝千銭と記されます（{r("L185")}〜{r("L193")}）。栝はイブキ（びゃくしん）としました。</p>'),
        ("gl-04", "制度・用語", "制度・用語一覧：官職・年号・典籍・故事（45件）",
         f'<p>{ev("source", "原文根拠")} 留守・太學・黨人・節度使・門下侍郎・中書侍郎・太師・丞相・直龍圖閣・將作などの制度・官職、熙寧・元祐・紹聖・元豐・開寶・建中靖國・貞觀・開元・紹興八年・靖康などの年号、『平泉花木記』『木經』『河圖志』『東京記』『河南志』『夢華錄』『與周益州帖』などの典籍、臥遊・弧矢・覆轍・銅駝・黍離・天樞などの用語45件。'
         f'「兼六」は本文に語としては現れない後世の称である旨を説明に明記しています。</p>'),
        ("gl-05", "園名", "園名一覧：19園と本文に言及される諸園（27件）",
         f'<p>{ev("source", "原文根拠")} 19園（富鄭公園〜吕文穆園）に加え、本文に言及される會隠園・大隠莊・楊侍郎園・師子園・嘉猷・會節・恭安・溪園の8件、計27件。19園の詳細は「園ごと」カードを参照してください。</p>'),
    ]
    for cid, ecat, title, intro in glossary_specs:
        cards.append({
            "id": cid, "category": "glossary", "badge": "用語",
            "title": title,
            "row_range": ["L001", "L416"],
            "entity_category": ecat,
            "intro_html": intro,
        })

    # ==================== 校注 ====================
    cards.append({
        "id": "co-01", "category": "collation", "badge": "校注",
        "title": "【必須】湖園「兼六」句の異同——少蒼古／乏蒼古、艱眺望／無眺望",
        "row_range": ["L324", "L327"],
        "body_html": (
            f'<p>{ev("source", "原文根拠")} 正本（四庫全書本）の湖園条（{r("L324")}〜{r("L327")}）は「洛人云園圃之勝不能相兼者六務宏大者少幽邃／人力勝者少蒼古／多水泉者艱眺望／兼此六者惟湖園而巳」。'
            f'兼六園の名の由来として知られる句です。</p>'
            + table_wrap(
                '<table class="gis-table"><thead><tr><th>資料</th><th>句</th></tr></thead><tbody>'
                '<tr><td>正本（四庫全書本）</td><td>宏大者<strong>少</strong>幽邃／人力勝者<strong>少蒼古</strong>／<strong>多水泉者</strong>／<strong>艱眺望</strong>／兼此六者</td></tr>'
                '<tr><td>說郛（涵芬樓本系）</td><td>宏大者少幽邃／人力勝者<strong>少蒼古</strong>／<strong>水泉多者</strong>（語順）／<strong>艱眺望</strong>／兼此六者</td></tr>'
                '<tr><td>聞見後錄（四庫全書本 卷25）</td><td>宏大者少幽邃／人力勝者<strong>乏蒼古</strong>／多水泉者／<strong>無眺望</strong>／<strong>能</strong>兼此六者</td></tr>'
                '<tr><td>說郛卷26 OCR（參考）</td><td>…力勝者少蒼古、水泉密者難眺望、兼此六者…（OCRのため參考のみ）</td></tr>'
                '<tr><td>（參考）網絡公開の現代排印本</td><td>人力勝者<strong>乏閑古</strong>、多水泉者無眺望</td></tr>'
                '</tbody></table>'
            )
            + f'<p>{ev("note", "未詳・校注")} 正本は「少蒼古」「多水泉者」「艱眺望」「兼此六者」を維持し、說郛・聞見後錄の異文を校注に併記します。'
            f'聞見後錄（四庫全書本）は「乏蒼古」「無眺望」「能兼此六者」に作り、說郛は語順が「水泉多者」に異なります。'
            f'湖園の他の異同：聞見後錄は「百花洲」を「百花湖」に作ること（{r("L331")}）、說郛・聞見後錄は「過横地」を「過橫池」に作り「循」を補うこと（{r("L337")}）、聞見後錄は「白晝眩」を「白晝暝」に作ること（{r("L341")}）。</p>'
        ),
        "foot": foot(("湖園の見出しへ", "L323"), ("兼六句へ", "L324")),
    })
    # co-02: 校注表示35件の一覧
    li = []
    for a in ann["items"]:
        pri = '<span class="ev-badge ev-note">必須</span> ' if a["priority"] == "必須" else ""
        var = "／".join(f'{v["witness"]}「{v["text"]}」' for v in a["variants"])
        li.append(
            f'<li><strong>{a["id"]} {esc(a["title"])}</strong>（{r(*a["line_ids"])}）{pri}<br>'
            f'正本：{esc(a["base"])}<br>対校：{esc(var)}<br>表示：{esc(a["display"])}</li>'
        )
    cards.append({
        "id": "co-02", "category": "collation", "badge": "校注",
        "title": "校注表示選定35件の一覧（必須2件＋選定33件）",
        "row_range": ["L001", "L416"],
        "body_html": (
            f'<p>{ev("note", "未詳・校注")} 重点候補96件から、ページに表示する校注35件を選定しました。各項目の対象行の原文欄の下に表示されます。'
            f'正本の文字は書き換えず、異文は校注として併記します。</p>'
            f'<ol class="annotation-list">{"".join(li)}</ol>'
        ),
        "foot": foot(("原序の冒頭へ", "L001"), ("湖園の兼六句へ", "L324")),
    })

    return {
        "version": "1.0",
        "source_note": SOURCE_NOTE,
        "banner": BANNER,
        "categories": CATEGORIES,
        "cards": cards,
    }


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    doc = build()
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    from collections import Counter
    c = Counter(x["category"] for x in doc["cards"])
    print(f"解説カード: {len(doc['cards'])}枚 {dict(c)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
