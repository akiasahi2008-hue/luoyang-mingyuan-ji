#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
T2-4: 洛陽名園記 和訳・解説ページを FTP サーバーへアップロードするスクリプト。

- アップロード対象はホワイトリスト方式で明示したファイルのみ。
  （公開対象: index.html と assets/ogp.png。原文・和訳JSON・解説JSON・スクリプトは対象外。）
- 宛先: /public_html/hobby/史書/洛陽名園記
- --dry-run を付けると FTP へ接続せず、対象ファイル・サイズ・SHA-256・宛先だけを表示する。
  （T2-4 では --dry-run の結果のみを報告し、実際のアップロードは所有者指示後に実行する。）
- 認証情報は環境変数 FTP_HOST / FTP_USER / FTP_PASS / FTP_PORT のみを使う。
  （プロセス環境に無い場合は Windows レジストリのユーザー／マシン環境変数から読み込む。値は表示しない。）

使い方:
  python scripts/ftp_upload_rymyj.py --dry-run
  python scripts/ftp_upload_rymyj.py            # 所有者指示後に実行
  python scripts/ftp_upload_rymyj.py --dry-run ogp.png   # 対象を絞る（ホワイトリスト名で指定）
"""
from __future__ import annotations

import hashlib
import os
import sys
import time
import winreg
from ftplib import FTP
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REMOTE_ROOT = "/public_html/hobby/史書/洛陽名園記"

# (公開側の名前, ローカル相対パス, リモート相対パス)
WHITELIST: list[tuple[str, str, str]] = [
    ("index.html", "index.html", "index.html"),
    ("ogp.png", "assets/ogp.png", "assets/ogp.png"),
]

DEFAULT_TARGETS = ["index.html", "ogp.png"]


def load_env_from_registry() -> None:
    """環境変数がプロセスにない場合、Windowsレジストリ（User/Machine）から読み込む。"""
    for k in ("FTP_HOST", "FTP_USER", "FTP_PASS", "FTP_PORT"):
        if os.environ.get(k):
            continue
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as rkey:
                val, _ = winreg.QueryValueEx(rkey, k)
                if val:
                    os.environ[k] = str(val)
                    continue
        except Exception:
            pass
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment") as rkey:
                val, _ = winreg.QueryValueEx(rkey, k)
                if val:
                    os.environ[k] = str(val)
        except Exception:
            pass


load_env_from_registry()


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_targets(names: list[str]) -> list[tuple[str, Path, str]]:
    allowed = {name: (local, remote) for name, local, remote in WHITELIST}
    wanted = names or DEFAULT_TARGETS
    out: list[tuple[str, Path, str]] = []
    for name in wanted:
        key = name.replace("\\", "/")
        if key not in allowed:
            raise ValueError(f"公開ホワイトリストにないファイルです: {name}")
        local_rel, remote_rel = allowed[key]
        local_abs = (ROOT / local_rel).resolve()
        if ROOT not in local_abs.parents:
            raise ValueError(f"ローカルパスが作業フォルダ外です: {local_rel}")
        out.append((key, local_abs, REMOTE_ROOT + "/" + remote_rel))
    return out


def get_ftp_connection() -> FTP:
    host = os.environ.get("FTP_HOST")
    user = os.environ.get("FTP_USER")
    password = os.environ.get("FTP_PASS")
    port = int(os.environ.get("FTP_PORT", 21))
    if not host or not user or not password:
        raise ValueError("FTP認証情報 (FTP_HOST, FTP_USER, FTP_PASS) が環境変数に見つかりません。")
    ftp = FTP()
    ftp.connect(host, port, timeout=30)
    ftp.login(user, password)
    ftp.encoding = "utf-8"
    return ftp


def ensure_remote_dir(ftp: FTP, full_path: str) -> None:
    parts = full_path.strip("/").split("/")
    ftp.cwd("/")
    for part in parts:
        try:
            ftp.cwd(part)
        except Exception:
            print(f"  リモートディレクトリ作成: {part}")
            ftp.mkd(part)
            ftp.cwd(part)


def remote_dir_of(remote_path: str) -> str:
    return remote_path.rsplit("/", 1)[0]


def remote_name_of(remote_path: str) -> str:
    return remote_path.rsplit("/", 1)[1]


def print_targets(targets: list[tuple[str, Path, str]], dry_run: bool) -> bool:
    print("=== 洛陽名園記 和訳・解説ページ FTPアップロード ===" + ("（--dry-run: 接続しません）" if dry_run else ""))
    print(f"宛先ルート: {REMOTE_ROOT}")
    print(f"対象ファイル数: {len(targets)}（ホワイトリスト {len(WHITELIST)} 件中）")
    ok = True
    total = 0
    for name, local_abs, remote_path in targets:
        if not local_abs.is_file():
            print(f"  [NG] {name}: ローカルファイルがありません: {local_abs}")
            ok = False
            continue
        size = local_abs.stat().st_size
        total += size
        print(f"  [OK] {name}")
        print(f"       ローカル: {local_abs.relative_to(ROOT).as_posix()} ({size:,} bytes)")
        print(f"       宛先    : {remote_path}")
        print(f"       SHA-256 : {sha256_of(local_abs)}")
    print(f"  合計サイズ: {total:,} bytes")
    return ok


def upload_file(ftp: FTP, local_abs: Path, remote_path: str) -> tuple[int, str]:
    remote_dir = remote_dir_of(remote_path)
    name = remote_name_of(remote_path)
    ensure_remote_dir(ftp, remote_dir)
    local_size = local_abs.stat().st_size
    with open(local_abs, "rb") as f:
        ftp.storbinary(f"STOR {name}", f)
    print(f"  アップロード完了: {remote_path} ({local_size:,} bytes)")
    try:
        remote_size = ftp.size(f"{remote_dir}/{name}")
    except Exception:
        remote_size = None
    if remote_size is None:
        return local_size, "OK (SIZE取得スキップ)"
    if remote_size == local_size:
        return local_size, "OK (完全一致)"
    return local_size, f"NG 不一致 (local={local_size}, remote={remote_size})"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    dry_run = "--dry-run" in args
    names = [a for a in args if not a.startswith("--")]
    unknown_flags = [a for a in args if a.startswith("--") and a != "--dry-run"]
    if unknown_flags:
        print(f"エラー: 不明なオプションです: {unknown_flags}", file=sys.stderr)
        return 2
    try:
        targets = resolve_targets(names)
    except ValueError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    if not print_targets(targets, dry_run):
        print("エラー: 対象ファイルが揃っていないため中止します。", file=sys.stderr)
        return 1
    if dry_run:
        env_ready = all(os.environ.get(k) for k in ("FTP_HOST", "FTP_USER", "FTP_PASS"))
        print("FTP接続: なし（dry-run）")
        print(f"認証情報（環境変数）: {'設定あり' if env_ready else '未設定'}（値は表示しません）")
        print("dry-run 完了: 実際のアップロードは行っていません。")
        return 0
    print("\nFTPサーバーに接続中...")
    try:
        ftp = get_ftp_connection()
    except Exception as e:
        print(f"接続失敗: {type(e).__name__}", file=sys.stderr)
        return 1
    try:
        failures = 0
        total_bytes = 0
        start = time.time()
        for _name, local_abs, remote_path in targets:
            try:
                size, status = upload_file(ftp, local_abs, remote_path)
                total_bytes += size
                print(f"  検証: {remote_path}: {status}")
                if status.startswith("NG"):
                    failures += 1
            except Exception as e:
                failures += 1
                print(f"  [NG] {remote_path}: {type(e).__name__}", file=sys.stderr)
        elapsed = time.time() - start
        if failures == 0:
            print(f"\nすべてのアップロードおよびサイズ検証が正常に完了しました。（{len(targets)} ファイル, {total_bytes:,} bytes, {elapsed:.1f} 秒）")
            return 0
        print(f"\n一部のアップロードに失敗しました（失敗 {failures} 件）。", file=sys.stderr)
        return 1
    finally:
        try:
            ftp.quit()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
