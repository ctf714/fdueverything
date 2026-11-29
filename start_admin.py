# -*- coding: utf-8 -*-
"""
独立本地后端管理后台启动入口（127.0.0.1:8081）
"""
from __future__ import annotations

import sys
import threading
import time
import webbrowser

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from fdu_v2.admin_server import create_admin_app
from fdu_v2.config import ADMIN_HOST, ADMIN_PORT


def main() -> None:
    url = f"http://{ADMIN_HOST}:{ADMIN_PORT}"
    print(f"[Admin] 本地后端管理控制台: {url}")
    app = create_admin_app()
    threading.Thread(target=lambda: (time.sleep(1.0), webbrowser.open(url)), daemon=True).start()
    app.run(host=ADMIN_HOST, port=ADMIN_PORT, debug=False, threaded=True)


if __name__ == "__main__":
    main()
