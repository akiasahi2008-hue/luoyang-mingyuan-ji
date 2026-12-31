# -*- coding: utf-8 -*-
"""
T2-1/T2-4 補助: Chrome ヘッドレス（CDP）で index.html を開き、
PC幅（1440x900）・モバイル幅（375x812）のスクリーンショットを docs/screenshots/ に保存し、
スマートフォン表示（1カラム・横スクロールなし・行タップ・文字サイズ・表示切替）を実測検証する。

使い方: python scripts/capture_screenshots.py
"""
from __future__ import annotations

import base64
import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests
import websocket

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "screenshots"
INDEX = ROOT / "index.html"
CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


class CDP:
    def __init__(self, ws_url: str):
        self.ws = websocket.create_connection(ws_url, timeout=30, suppress_origin=True)
        self.n = 0
        self.events = []

    def send(self, method: str, params: dict | None = None):
        self.n += 1
        mid = self.n
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
            self.events.append(msg)

    def eval(self, expr: str, await_promise: bool = True):
        r = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": await_promise})
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS exception: {r['exceptionDetails']}")
        return r.get("result", {}).get("value")

    def shot(self, path: Path) -> None:
        r = self.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
        path.write_bytes(base64.b64decode(r["data"]))


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_ready(cdp: CDP, timeout: float = 20.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if cdp.eval("document.readyState === 'complete' && !!document.querySelector('.t-row')"):
                time.sleep(0.4)
                return
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError("ページの準備がタイムアウトしました")


def metrics_js() -> str:
    return r"""
(() => {
  const de = document.documentElement, b = document.body;
  const rect = (id) => { const el = document.getElementById(id); if (!el) return null; const r = el.getBoundingClientRect(); return {top: Math.round(r.top + window.scrollY), left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width), height: Math.round(r.height), display: getComputedStyle(el).display}; };
  const over = [];
  document.querySelectorAll('body *').forEach(el => {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return;
    // 横スクロール可能な祖先（.table-wrap 等）の内側はページのはみ出しとみなさない
    let p = el.parentElement, clipped = false;
    while (p && p !== document.body) {
      const pcs = getComputedStyle(p);
      if (['auto', 'scroll', 'hidden', 'clip'].indexOf(pcs.overflowX) !== -1) { clipped = true; break; }
      p = p.parentElement;
    }
    if (clipped) return;
    const r = el.getBoundingClientRect();
    if (r.width > 0 && (r.right > window.innerWidth + 1 || r.left < -1)) {
      over.push({tag: el.tagName, cls: (el.className && el.className.toString ? el.className.toString().slice(0,60) : ''), id: el.id || '', left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width)});
    }
  });
  return {
    innerWidth: window.innerWidth, innerHeight: window.innerHeight,
    scrollWidth: de.scrollWidth, bodyScrollWidth: b.scrollWidth, scrollHeight: de.scrollHeight,
    bodyClass: b.className, htmlFont: getComputedStyle(de).fontSize,
    rows: document.querySelectorAll('.t-row').length,
    cardsVisible: Array.from(document.querySelectorAll('.comm-card')).filter(c => !c.classList.contains('is-hidden')).length,
    tocLinks: document.querySelectorAll('.toc-chapter-link').length,
    paneLeft: rect('pane-left'), paneRight: rect('pane-right'),
    overflowCount: over.length, overflow: over.slice(0, 12),
    mobileOnlyDisplay: getComputedStyle(document.querySelector('.mobile-only')).display,
    tocVisible: getComputedStyle(document.querySelector('.toc-details')).display,
  };
})()
"""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    chrome = next((p for p in CHROME_CANDIDATES if Path(p).exists()), None)
    if not chrome:
        raise SystemExit("Chrome/Edge が見つかりません")
    port = free_port()
    profile = tempfile.mkdtemp(prefix="lymyj_chrome_")
    url = INDEX.as_uri()
    proc = subprocess.Popen([
        chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
        f"--remote-debugging-port={port}", "--remote-allow-origins=*", f"--user-data-dir={profile}",
        "--window-size=1440,900", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ws_url = None
        for _ in range(60):
            try:
                lst = requests.get(f"http://127.0.0.1:{port}/json/list", timeout=2).json()
                pages = [t for t in lst if t.get("type") == "page"]
                if pages:
                    ws_url = pages[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                time.sleep(0.25)
        if not ws_url:
            raise RuntimeError("Chrome のデバッグポートに接続できません")
        cdp = CDP(ws_url)
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        out: dict = {"url": url, "pc": {}, "mobile": {}, "checks": []}

        def check(name, cond, detail=None):
            out["checks"].append({"name": name, "ok": bool(cond), "detail": detail})

        # ---------- PC 1440x900 ----------
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": url})
        wait_ready(cdp)
        m = cdp.eval(metrics_js())
        out["pc"]["initial"] = m
        check("PC: 416行表示", m["rows"] == 416, m["rows"])
        check("PC: カード35枚", m["cardsVisible"] == 35, m["cardsVisible"])
        check("PC: 目次24節", m["tocLinks"] == 24, m["tocLinks"])
        check("PC: 横スクロールなし", m["scrollWidth"] <= m["innerWidth"], [m["scrollWidth"], m["innerWidth"]])
        check("PC: 分割表示（左右）", m["paneLeft"] and m["paneRight"] and m["paneLeft"]["left"] < m["paneRight"]["left"])
        cdp.shot(OUT_DIR / "pc_1440_top.png")
        # 湖園 L324 を開いて校注（兼六句）を表示
        cdp.eval("document.getElementById('L324').scrollIntoView({block:'center'}); document.querySelector('#L324 .translation-line').click();")
        time.sleep(0.4)
        ann = cdp.eval("(() => { const el = document.querySelector('#L324 .annotation-box'); const box = document.querySelector('#L324 .original-inline'); return {open: box.classList.contains('is-open'), text: el ? el.innerText : '', title: document.title}; })()")
        out["pc"]["annotation_L324"] = {"open": ann["open"], "has_kenroku": "兼六" in ann["text"], "text_head": ann["text"][:120]}
        check("PC: L324行タップで原文・校注が開く", ann["open"])
        check("PC: L324校注に『兼六』を含む", "兼六" in ann["text"])
        cdp.shot(OUT_DIR / "pc_1440_annotation_L324.png")

        # ---------- Mobile 375x812 ----------
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 1, "mobile": True})
        cdp.send("Page.navigate", {"url": url})
        wait_ready(cdp)
        m = cdp.eval(metrics_js())
        out["mobile"]["initial"] = m
        check("Mobile: 416行表示", m["rows"] == 416, m["rows"])
        check("Mobile: 横スクロールなし（documentElement）", m["scrollWidth"] <= 375, [m["scrollWidth"], m["innerWidth"]])
        check("Mobile: 横スクロールなし（body）", m["bodyScrollWidth"] <= 375, [m["bodyScrollWidth"], m["innerWidth"]])
        check("Mobile: はみ出し要素0", m["overflowCount"] == 0, m["overflow"])
        check("Mobile: 1カラム（本文の下に解説）", m["paneLeft"] and m["paneRight"] and m["paneLeft"]["width"] <= 375 and m["paneRight"]["width"] <= 375 and m["paneRight"]["top"] >= m["paneLeft"]["top"] + m["paneLeft"]["height"] - 2, [m["paneLeft"], m["paneRight"]])
        check("Mobile: モバイル専用ボタン表示", m["mobileOnlyDisplay"] in ("inline-flex", "flex"), m["mobileOnlyDisplay"])
        cdp.shot(OUT_DIR / "mobile_375_top.png")

        # 行タップ（L001）
        cdp.eval("document.getElementById('L001').scrollIntoView({block:'center'}); document.querySelector('#L001 .translation-line').click();")
        time.sleep(0.3)
        a1 = cdp.eval("document.querySelector('#L001 .original-inline').classList.contains('is-open')")
        check("Mobile: 行タップで原文が開く（L001）", a1)
        cdp.shot(OUT_DIR / "mobile_375_original_L001.png")

        # 湖園 L324 を開く
        cdp.eval("document.getElementById('L324').scrollIntoView({block:'center'}); document.querySelector('#L324 .translation-line').click();")
        time.sleep(0.3)
        a2 = cdp.eval("(() => { const el = document.querySelector('#L324 .annotation-box'); const box = document.querySelector('#L324 .original-inline'); return {open: box.classList.contains('is-open'), has_kenroku: !!el && el.innerText.indexOf('兼六') !== -1}; })()")
        out["mobile"]["annotation_L324"] = a2
        check("Mobile: L324行タップで校注（兼六）が開く", a2["open"] and a2["has_kenroku"], a2)
        m2 = cdp.eval(metrics_js())
        check("Mobile: 校注展開後も横スクロールなし", m2["scrollWidth"] <= 375 and m2["overflowCount"] == 0, [m2["scrollWidth"], m2["overflow"]])
        cdp.shot(OUT_DIR / "mobile_375_annotation_L324.png")

        # 文字サイズ（A+ 2回 → 110%）
        fs0 = cdp.eval("getComputedStyle(document.documentElement).fontSize")
        cdp.eval("document.getElementById('novel-font-plus').click(); document.getElementById('novel-font-plus').click();")
        time.sleep(0.2)
        fs1 = cdp.eval("getComputedStyle(document.documentElement).fontSize")
        out["mobile"]["font"] = {"before": fs0, "after_plus2": fs1}
        check("Mobile: 文字サイズ拡大が動作", fs1 != fs0, [fs0, fs1])
        cdp.eval("document.getElementById('novel-font-minus').click(); document.getElementById('novel-font-minus').click();")
        fs2 = cdp.eval("getComputedStyle(document.documentElement).fontSize")
        check("Mobile: 文字サイズを元に戻せる", fs2 == fs0, [fs2, fs0])

        # 表示切替: 解説のみ
        cdp.eval("document.getElementById('btn-mode-right').click(); window.scrollTo(0, 0);")
        time.sleep(0.3)
        mr = cdp.eval(metrics_js())
        out["mobile"]["mode_right"] = mr
        check("Mobile: 『解説のみ』切替で本文が非表示・解説が表示", mr["paneLeft"]["display"] == "none" and mr["paneRight"]["display"] != "none" and mr["paneRight"]["width"] <= 375, [mr["paneLeft"]["display"], mr["paneRight"]["display"], mr["paneRight"]["width"]])
        check("Mobile: 解説表示でも横スクロールなし", mr["scrollWidth"] <= 375 and mr["bodyScrollWidth"] <= 375, [mr["scrollWidth"], mr["bodyScrollWidth"], mr["overflow"]])
        cdp.shot(OUT_DIR / "mobile_375_commentary.png")

        # 校注カテゴリに絞り込み、湖園兼六カードへ
        cdp.eval("document.querySelector('.comm-filter-btn[data-filter=\"collation\"]').click(); document.querySelector('[data-card-id=\"co-01\"]').scrollIntoView({block:'center'});")
        time.sleep(0.3)
        mc = cdp.eval("(() => { const b = document.querySelector('[data-card-id=\"co-01\"]'); const r = b.getBoundingClientRect(); return {text_has_kenroku: b.innerText.indexOf('兼六') !== -1, width: Math.round(r.width), right: Math.round(r.right), scrollWidth: document.documentElement.scrollWidth}; })()")
        out["mobile"]["co01"] = mc
        check("Mobile: 解説『校注』カードに兼六句表示・はみ出しなし", mc["text_has_kenroku"] and mc["right"] <= 375 and mc["scrollWidth"] <= 375, mc)
        cdp.shot(OUT_DIR / "mobile_375_collation_co01.png")

        # 表示切替: 本文のみ
        cdp.eval("document.getElementById('btn-mode-left').click(); window.scrollTo(0, 0);")
        time.sleep(0.3)
        ml = cdp.eval(metrics_js())
        out["mobile"]["mode_left"] = ml
        check("Mobile: 『本文のみ』切替で解説が非表示・本文が表示", ml["paneRight"]["display"] == "none" and ml["paneLeft"]["display"] != "none", [ml["paneRight"]["display"], ml["paneLeft"]["display"]])
        cdp.shot(OUT_DIR / "mobile_375_body_only.png")

        # 分割（縦並び）に戻す
        cdp.eval("document.querySelector('#pane-left [data-set-mode=\"split\"]').click(); window.scrollTo(0, 0);")
        time.sleep(0.3)
        ms = cdp.eval(metrics_js())
        check("Mobile: 『分割に戻す』で縦並びに戻る", ms["bodyClass"].find("mode-split") != -1 and ms["paneRight"]["display"] != "none" and ms["scrollWidth"] <= 375, [ms["bodyClass"], ms["scrollWidth"]])

        # セレクトで節移動（湖園へ）
        cdp.eval("const s = document.getElementById('section-jump-select'); s.value = 'L323'; s.dispatchEvent(new Event('change'));")
        time.sleep(0.5)
        j = cdp.eval("(() => { const r = document.getElementById('L323').getBoundingClientRect(); return {top: Math.round(r.top), hash: location.hash, visible: r.top > 0 && r.top < window.innerHeight}; })()")
        out["mobile"]["jump_select"] = j
        check("Mobile: 節セレクトで湖園へ移動", j["visible"] and j["hash"].startswith("#L323"), j)

        # コンソール例外
        exceptions = [e for e in cdp.events if e.get("method") == "Runtime.exceptionThrown"]
        out["exceptions"] = len(exceptions)
        check("JS例外なし", len(exceptions) == 0, exceptions[:2])

        (OUT_DIR / "verification.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        bad = [c for c in out["checks"] if not c["ok"]]
        print(json.dumps({"checks": len(out["checks"]), "ng": len(bad), "ng_items": bad}, ensure_ascii=False, indent=2))
        print("PC initial:", json.dumps({k: out["pc"]["initial"][k] for k in ["innerWidth", "scrollWidth", "rows", "cardsVisible", "tocLinks", "bodyClass"]}, ensure_ascii=False))
        print("Mobile initial:", json.dumps({k: out["mobile"]["initial"][k] for k in ["innerWidth", "scrollWidth", "bodyScrollWidth", "overflowCount", "bodyClass", "htmlFont"]}, ensure_ascii=False))
        return 0 if not bad else 1
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
