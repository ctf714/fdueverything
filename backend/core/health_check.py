"""
FDU Everything - 接口健康检查模块
在每次爬取前检测所有外部接口是否通畅。
"""
import os
import sys
import sqlite3
import requests

# 确保可导入同目录模块
sys.path.insert(0, os.path.dirname(__file__))

from config import DEEPSEEK_API_KEY, DEEPSEEK_API_BASE, DEEPSEEK_MODEL
from db import DB_PATH


def check_db() -> dict:
    """检查 SQLite 数据库是否可用"""
    label = "SQLite 数据库"
    try:
        if not os.path.exists(DB_PATH):
            return {"name": label, "ok": False, "reason": f"文件不存在: {DB_PATH}"}
        import sqlite3
        conn = sqlite3.connect(DB_PATH)
        cur = conn.execute("SELECT COUNT(*) FROM accounts")
        count = cur.fetchone()[0]
        conn.close()
        return {"name": label, "ok": True, "reason": f"正常，共 {count} 个账号"}
    except Exception as e:
        return {"name": label, "ok": False, "reason": str(e)}


def check_wechat_api() -> dict:
    """检查微信公众号 API (cookie/token 是否有效)"""
    label = "微信公众号 API"
    config_path = os.path.join(os.path.dirname(__file__), 'wechat_config.json')
    try:
        if not os.path.exists(config_path):
            return {"name": label, "ok": False, "reason": "wechat_config.json 不存在"}

        import json
        with open(config_path, 'r', encoding='utf-8') as f:
            cfg = json.load(f)

        cookie = cfg.get('cookie', '')
        token = cfg.get('token', '')
        if not cookie or not token:
            return {"name": label, "ok": False, "reason": "cookie 或 token 为空"}

        # 用搜索接口做轻量探测（不实际发请求，只验证能否连上）
        url = 'https://mp.weixin.qq.com/cgi-bin/searchbiz'
        headers = {
            'User-Agent': 'Mozilla/5.0',
            'Cookie': cookie,
            'Referer': 'https://mp.weixin.qq.com/',
        }
        params = {'action': 'search_biz', 'query': '__test__', 'begin': 0, 'count': 1, 'token': token}
        resp = requests.get(url, headers=headers, params=params, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            if data.get('base_resp', {}).get('ret') == 0:
                return {"name": label, "ok": True, "reason": "Cookie / Token 有效"}
            else:
                ret = data.get('base_resp', {}).get('ret', 'unknown')
                err = data.get('base_resp', {}).get('err_msg', '')
                return {"name": label, "ok": False, "reason": f"接口返回 ret={ret}, {err}"}
        else:
            return {"name": label, "ok": False, "reason": f"HTTP {resp.status_code}"}
    except requests.exceptions.Timeout:
        return {"name": label, "ok": False, "reason": "连接超时"}
    except Exception as e:
        return {"name": label, "ok": False, "reason": str(e)}


def check_deepseek_api() -> dict:
    """检查 DeepSeek API Key 是否有效"""
    label = "DeepSeek API"
    if not DEEPSEEK_API_KEY:
        return {"name": label, "ok": False, "reason": "未配置 DEEPSEEK_API_KEY"}

    try:
        url = f'{DEEPSEEK_API_BASE}/chat/completions'
        headers = {
            'Authorization': f'Bearer {DEEPSEEK_API_KEY}',
            'Content-Type': 'application/json',
        }
        payload = {
            'model': DEEPSEEK_MODEL,
            'messages': [{'role': 'user', 'content': 'ping'}],
            'max_tokens': 1,
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=15)
        if resp.status_code == 200:
            return {"name": label, "ok": True, "reason": "API Key 有效"}
        elif resp.status_code == 401:
            return {"name": label, "ok": False, "reason": "API Key 无效或已过期 (401)"}
        else:
            return {"name": label, "ok": False, "reason": f"HTTP {resp.status_code}: {resp.text[:100]}"}
    except requests.exceptions.Timeout:
        return {"name": label, "ok": False, "reason": "连接超时"}
    except Exception as e:
        return {"name": label, "ok": False, "reason": str(e)}


def health_check() -> bool:
    """
    执行全部接口健康检查，打印结果并返回是否全部通过。
    返回 True 表示所有关键接口正常，可以开始爬取。
    """
    print('\n' + '=' * 50)
    print('  接口健康检查')
    print('=' * 50)

    checks = [check_db(), check_wechat_api(), check_deepseek_api()]
    all_ok = True

    for r in checks:
        status = '[OK]' if r['ok'] else '[FAIL]'
        print(f"  {status} {r['name']}: {r['reason']}")
        if not r['ok']:
            all_ok = False

    print('=' * 50)
    if all_ok:
        print('  全部接口正常\n')
    else:
        print('  [WARN] 部分接口异常，爬取可能失败！\n')

    return all_ok


if __name__ == '__main__':
    # 修复 Windows 控制台编码
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ok = health_check()
    sys.exit(0 if ok else 1)
