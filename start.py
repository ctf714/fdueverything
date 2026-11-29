# -*- coding: utf-8 -*-
"""
FDU Everything v2.1 - 一键启动脚本
同时启动：
1. 纯静态事件看板预览：http://127.0.0.1:8080  (仅托管 site/ 静态文件)
2. 独立本地管理后台：  http://127.0.0.1:8081  (登录 / 定时 / 公众号推文事件 CRUD / 一键发布)
"""
from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
import sys
import threading
import time
import webbrowser

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from fdu_v2.admin_server import create_admin_app
from fdu_v2.config import ADMIN_HOST, ADMIN_PORT, SITE_DIR, SITE_HOST, SITE_PORT


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def _serve_static_bg(host: str, port: int) -> None:
    handler = functools.partial(_QuietHandler, directory=SITE_DIR)
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer((host, port), handler) as httpd:
        httpd.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="一键启动 FDU Everything v2.1")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    site_url = f"http://{SITE_HOST}:{SITE_PORT}"
    admin_url = f"http://{ADMIN_HOST}:{ADMIN_PORT}"

    print("=" * 60)
    print("  FDU Everything v2.1 — 前后端彻底分离版")
    print(f"  [纯静态事件看板]  {site_url}   (目录: site/)")
    print(f"  [本地管理后台]    {admin_url}   (登录/定时/CRUD/发布)")
    print("=" * 60)

    admin_app = create_admin_app()
    threading.Thread(target=_serve_static_bg, args=(SITE_HOST, SITE_PORT), daemon=True).start()

    if not args.no_browser:
        def _open() -> None:
            time.sleep(1.0)
            try:
                webbrowser.open(site_url)
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()

    admin_app.run(host=ADMIN_HOST, port=ADMIN_PORT, debug=False, threaded=True)


if __name__ == "__main__":
    main()
