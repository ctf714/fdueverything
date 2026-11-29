# -*- coding: utf-8 -*-
"""
纯静态前端看板预览服务器（127.0.0.1:8080）
仅使用 Python 标准库 http.server 托管 site/ 目录，完全脱离任何后端服务与数据库。
"""
from __future__ import annotations

import functools
import http.server
import socketserver
import threading
import time
import webbrowser

from fdu_v2.config import SITE_DIR, SITE_HOST, SITE_PORT


def run_static_site(host: str = SITE_HOST, port: int = SITE_PORT, open_browser: bool = True) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE_DIR)
    url = f"http://{host}:{port}"
    print(f"[Static Site] 纯静态看板: {url} (目录: {SITE_DIR})")
    if open_browser:
        def _open() -> None:
            time.sleep(0.8)
            try:
                webbrowser.open(url)
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()
    with socketserver.TCPServer((host, port), handler) as httpd:
        httpd.serve_forever()


if __name__ == "__main__":
    run_static_site()
