# -*- coding: utf-8 -*-
"""
FDU Everything v2 - 微信读书 (WeRead) 登录态管理模块
替代已失效的 mp.weixin.qq.com 后台跨号接口，改走微信读书公众号同步通道。
支持：
1. Playwright 弹窗一键扫码登录 https://weread.qq.com/（自动捕获 wr_vid / wr_skey / wr_rt）
2. 粘贴 weread.qq.com 的 DevTools Cookies 表格 / Copy as cURL / Cookie 字符串自动解析
3. 自动检测登录态有效性，并支持使用 wr_rt 自动刷新过期 wr_skey
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime
from typing import Any, Dict, Tuple

import requests

from fdu_v2.config import DATA_DIR

WEREAD_AUTH_PATH = os.path.join(DATA_DIR, "weread_auth.json")

_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

_LOGIN_LOCK = threading.Lock()
_LOGIN_STATE: Dict[str, Any] = {
    "status": "idle",   # idle | launching | waiting_scan | success | failed
    "message": "",
    "updated_at": "",
}


def build_http_session() -> requests.Session:
    s = requests.Session()
    s.trust_env = False
    return s


def get_login_state() -> Dict[str, Any]:
    return dict(_LOGIN_STATE)


def _set_login_state(status: str, message: str) -> None:
    _LOGIN_STATE["status"] = status
    _LOGIN_STATE["message"] = message
    _LOGIN_STATE["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _cookie_str_to_dict(cookie_str: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for part in (cookie_str or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            k = k.strip()
            v = v.strip()
            if k:
                out[k] = v
    return out


def _dict_to_cookie_str(d: Dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in d.items() if k and v)


def load_weread_auth() -> Dict[str, Any]:
    if not os.path.exists(WEREAD_AUTH_PATH):
        return {"cookie": "", "wr_vid": "", "wr_skey": "", "wr_rt": "", "updated_at": "", "source": ""}
    try:
        with open(WEREAD_AUTH_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        cookie = str(data.get("cookie") or "").strip()
        cmap = _cookie_str_to_dict(cookie)
        return {
            "cookie": cookie,
            "wr_vid": str(data.get("wr_vid") or cmap.get("wr_vid") or "").strip(),
            "wr_skey": str(data.get("wr_skey") or cmap.get("wr_skey") or "").strip(),
            "wr_rt": str(data.get("wr_rt") or cmap.get("wr_rt") or "").strip(),
            "updated_at": data.get("updated_at", ""),
            "source": data.get("source", ""),
        }
    except Exception:
        return {"cookie": "", "wr_vid": "", "wr_skey": "", "wr_rt": "", "updated_at": "", "source": ""}


def save_weread_auth(cookie: str, source: str = "manual") -> Dict[str, Any]:
    os.makedirs(os.path.dirname(WEREAD_AUTH_PATH), exist_ok=True)
    cmap = _cookie_str_to_dict(cookie)
    payload = {
        "cookie": _dict_to_cookie_str(cmap) if cmap else cookie.strip(),
        "wr_vid": cmap.get("wr_vid", ""),
        "wr_skey": cmap.get("wr_skey", ""),
        "wr_rt": cmap.get("wr_rt", ""),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": source,
    }
    with open(WEREAD_AUTH_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return payload


def try_renew_skey(auth: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    """当 wr_skey 失效但存在 wr_rt 时，尝试调用微信读书续期接口刷新 wr_skey"""
    cookie = auth.get("cookie", "")
    if not cookie or not auth.get("wr_rt"):
        return False, auth
    s = build_http_session()
    try:
        resp = s.post(
            "https://weread.qq.com/web/login/renewal",
            json={"rq": "%2Fweb%2Fbook%2Fread"},
            headers={
                "User-Agent": _BROWSER_UA,
                "Referer": "https://weread.qq.com/",
                "Origin": "https://weread.qq.com",
                "Cookie": cookie,
                "Content-Type": "application/json;charset=UTF-8",
            },
            timeout=(8, 15),
        )
        new_cookies = resp.cookies.get_dict()
        if new_cookies.get("wr_skey"):
            cmap = _cookie_str_to_dict(cookie)
            cmap.update(new_cookies)
            saved = save_weread_auth(_dict_to_cookie_str(cmap), source=auth.get("source") or "auto_renew")
            return True, saved
    except Exception:
        pass
    return False, auth


def check_auth_status(allow_renew: bool = True) -> Dict[str, Any]:
    """检测微信读书登录态是否有效"""
    auth = load_weread_auth()
    if not auth.get("cookie") or not auth.get("wr_vid") or not auth.get("wr_skey"):
        return {
            "ok": False,
            "status": "missing",
            "message": "尚未登录微信读书，请点击「微信读书扫码登录」或粘贴 weread.qq.com Cookie",
            "updated_at": auth.get("updated_at", ""),
            "source": auth.get("source", ""),
        }

    def _probe(cur_auth: Dict[str, Any]) -> Tuple[bool, str, str, Any]:
        s = build_http_session()
        resp = s.get(
            "https://weread.qq.com/web/user",
            params={"userVid": cur_auth["wr_vid"]},
            headers={
                "User-Agent": _BROWSER_UA,
                "Referer": "https://weread.qq.com/",
                "Cookie": cur_auth["cookie"],
            },
            timeout=(8, 15),
        )
        if resp.status_code == 401:
            return False, "expired", "微信读书登录态已过期 (HTTP 401)，请重新扫码", 401
        if resp.status_code != 200:
            return False, "error", f"微信读书返回 HTTP {resp.status_code}", resp.status_code
        data = resp.json()
        errcode = data.get("errcode") if "errcode" in data else data.get("errCode")
        if errcode in (-2012, -2010):
            return False, "expired", f"微信读书登录态已过期 (errcode={errcode})，请重新扫码", errcode
        if errcode and errcode != 0:
            return False, "error", f"微信读书接口异常: errcode={errcode} ({data.get('errmsg') or data.get('errMsg') or ''})", errcode
        nick = data.get("name") or f"VID:{cur_auth['wr_vid']}"
        return True, "valid", f"微信读书已登录（{nick}），可尝试采集公众号", 0

    try:
        ok, st, msg, code = _probe(auth)
        if not ok and st == "expired" and allow_renew and auth.get("wr_rt"):
            renewed, new_auth = try_renew_skey(auth)
            if renewed:
                auth = new_auth
                ok, st, msg, code = _probe(auth)
        return {
            "ok": ok,
            "status": st,
            "message": msg,
            "code": code,
            "wr_vid": auth.get("wr_vid", ""),
            "updated_at": auth.get("updated_at", ""),
            "source": auth.get("source", ""),
        }
    except Exception as e:
        return {
            "ok": False,
            "status": "error",
            "message": f"连接微信读书失败: {e}",
            "updated_at": auth.get("updated_at", ""),
            "source": auth.get("source", ""),
        }


def _parse_devtools_cookie_table(text: str) -> str:
    pairs = []
    seen = set()
    for raw_line in text.splitlines():
        line = raw_line.strip("\r\n")
        if not line or "\t" not in line:
            continue
        cols = line.split("\t")
        if len(cols) < 2:
            continue
        name = cols[0].strip()
        val = cols[1].strip()
        if not name or not val:
            continue
        if name.lower() in ("name", "名称") and val.lower() in ("value", "值"):
            continue
        if re.match(r"^[A-Za-z0-9_.-]+$", name) and name not in seen:
            seen.add(name)
            pairs.append(f"{name}={val}")
    key_names = {p.split("=", 1)[0] for p in pairs}
    if len(pairs) >= 2 and (key_names & {"wr_skey", "wr_vid", "wr_rt"}):
        return "; ".join(pairs)
    return ""


def parse_weread_cookie(raw_text: str) -> str:
    """支持 Copy as cURL、DevTools Application->Cookies 表格、JSON、纯 Cookie 字符串"""
    text = (raw_text or "").strip()
    if not text:
        return ""

    # 1. JSON
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            if obj.get("cookie"):
                return str(obj["cookie"]).strip()
            if obj.get("wr_skey") and obj.get("wr_vid"):
                return _dict_to_cookie_str({k: str(v) for k, v in obj.items() if k.startswith("wr_")})
        except Exception:
            pass

    # 2. DevTools TSV 表格
    tsv = _parse_devtools_cookie_table(text)
    if tsv:
        return tsv

    # 3. Copy as cURL (bash / cmd)
    normalized = text.replace("^\n", " ").replace("^\r\n", " ").replace("^\"", "\"").replace("^&", "&")
    for pat in (
        r"""(?:-H|--header)\s+['"]cookie:\s*([^'"]+)['"]""",
        r"""(?:-b|--cookie)\s+['"]([^'"]+)['"]""",
        r"""Cookie:\s*([^\r\n]+)""",
    ):
        m = re.search(pat, normalized, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip()

    # 4. 纯 Cookie 字符串
    if "wr_skey=" in text or "wr_vid=" in text:
        return text.strip().strip("'\"")

    return ""


def import_auth_from_text(raw_text: str, token_override: str = "") -> Dict[str, Any]:
    cookie = parse_weread_cookie(raw_text)
    cmap = _cookie_str_to_dict(cookie)
    if not cmap.get("wr_vid") or not cmap.get("wr_skey"):
        return {
            "ok": False,
            "message": "未检测到微信读书登录字段（wr_vid 和 wr_skey）。请确保是在 weread.qq.com 登录后复制的 Cookies 表格或 Copy as cURL。",
        }
    save_weread_auth(cookie, source="cookie_import")
    status = check_auth_status(allow_renew=True)
    return {
        "ok": status["ok"],
        "status": status["status"],
        "message": status["message"],
        "wr_vid": cmap.get("wr_vid", ""),
    }


def _launch_qr_login_worker(timeout_sec: int = 180) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        _set_login_state("failed", "未安装 playwright，请直接用「粘贴 weread.qq.com Cookie」导入")
        return

    _set_login_state("launching", "正在打开微信读书网页版 (weread.qq.com)...")
    try:
        with sync_playwright() as p:
            browser = None
            last_err = None
            for channel in ("msedge", "chrome", None):
                try:
                    kwargs: Dict[str, Any] = {
                        "headless": False,
                        "args": ["--no-proxy-server"],
                    }
                    if channel:
                        kwargs["channel"] = channel
                    browser = p.chromium.launch(**kwargs)
                    break
                except Exception as e:
                    last_err = e
                    continue
            if not browser:
                _set_login_state("failed", f"无法启动浏览器: {last_err}")
                return

            context = browser.new_context(viewport={"width": 1160, "height": 820})
            page = context.new_page()
            page.goto("https://weread.qq.com/", wait_until="domcontentloaded", timeout=30000)

            # 尝试自动点击右上角“登录”按钮弹出二维码
            try:
                login_btn = page.locator("text=登录").first
                if login_btn.is_visible(timeout=3000):
                    login_btn.click()
            except Exception:
                pass

            _set_login_state("waiting_scan", "浏览器已打开微信读书，请点击「登录」并用微信扫码（建议用小号）...")

            deadline = time.time() + timeout_sec
            captured_cookie = ""
            while time.time() < deadline:
                try:
                    _ = page.url
                except Exception:
                    _set_login_state("failed", "浏览器已关闭，扫码登录取消")
                    return

                cookies = context.cookies("https://weread.qq.com")
                cmap = {c["name"]: c["value"] for c in cookies if c.get("name") and c.get("value")}
                if cmap.get("wr_vid") and cmap.get("wr_skey"):
                    time.sleep(1.2)
                    cookies = context.cookies("https://weread.qq.com")
                    captured_cookie = "; ".join(f"{c['name']}={c['value']}" for c in cookies if c.get("name"))
                    break
                time.sleep(0.7)

            try:
                browser.close()
            except Exception:
                pass

            if not captured_cookie:
                _set_login_state("failed", "等待扫码超时（3分钟），请重试")
                return

            save_weread_auth(captured_cookie, source="weread_qr")
            verify = check_auth_status(allow_renew=False)
            if verify["ok"]:
                _set_login_state("success", verify["message"])
            else:
                _set_login_state("failed", f"已捕获 Cookie 但验证未通过：{verify['message']}")
    except Exception as e:
        _set_login_state("failed", f"扫码流程异常：{e}")


def start_qr_login_async(timeout_sec: int = 180) -> Dict[str, Any]:
    with _LOGIN_LOCK:
        if _LOGIN_STATE["status"] in ("launching", "waiting_scan"):
            return {"ok": True, "already_running": True, "state": get_login_state()}
        _set_login_state("launching", "正在准备启动浏览器打开微信读书...")
        t = threading.Thread(target=_launch_qr_login_worker, args=(timeout_sec,), daemon=True)
        t.start()
        return {"ok": True, "already_running": False, "state": get_login_state()}


def run_qr_login_blocking(timeout_sec: int = 180) -> Dict[str, Any]:
    _launch_qr_login_worker(timeout_sec=timeout_sec)
    return get_login_state()
