"""
微信公众平台 API 爬虫模块
通过 mp.weixin.qq.com 后台 API 获取公众号历史文章列表。
需要用户手动获取 token、cookie、fakeid 参数并填入 wechat_config.json。
"""
from typing import Optional, List, Dict
import json
import os
import re
import time
import random
import logging
import requests
from datetime import datetime

logger = logging.getLogger(__name__)

# ============================================================
# 配置路径
# ============================================================
_CONFIG_PATH = os.path.join(os.path.dirname(__file__), 'wechat_config.json')

# ============================================================
# API 常量
# ============================================================
API_BASE = 'https://mp.weixin.qq.com'
API_APPMSG = f'{API_BASE}/cgi-bin/appmsg'
API_SEARCH_FAKEID = f'{API_BASE}/cgi-bin/searchbiz'


def _load_config():
    """加载 wechat_config.json，不存在时返回 None"""
    if not os.path.exists(_CONFIG_PATH):
        return None
    try:
        with open(_CONFIG_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        logger.warning(f'加载 wechat_config.json 失败：{e}')
        return None


def _build_headers(config: dict) -> dict:
    """根据配置构建请求头"""
    cookie = config.get('cookie', '')
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Referer': 'https://mp.weixin.qq.com/',
        'Cookie': cookie,
        'X-Requested-With': 'XMLHttpRequest',
    }
    return headers


def get_account_fakeid(account_name: str) -> Optional[str]:
    """
    从配置中查找公众号对应的 fakeid。
    如果配置中有 search 接口参数，也可尝试在线搜索。
    """
    config = _load_config()
    if not config:
        logger.warning('[微信API] 未找到 wechat_config.json，跳过')
        return None

    # 优先从 fakeid_map 中查找
    fakeid_map = config.get('fakeid_map', {})
    if account_name in fakeid_map:
        return fakeid_map[account_name]

    # 也可尝试通过 API 搜索（需要 token 和 cookie）
    token = config.get('token', '')
    cookie = config.get('cookie', '')
    if token and cookie:
        try:
            fakeid = _search_fakeid_online(account_name, config)
            if fakeid:
                return fakeid
        except Exception as e:
            logger.warning(f'[微信API] 在线搜索 fakeid 失败：{e}')

    return None


def search_fakeid(account_name: str) -> Optional[str]:
    """
    公开接口：通过微信后台搜索公众号 fakeid。
    如果配置中已有则直接返回，否则在线搜索并保存到 wechat_config.json。
    """
    config = _load_config()
    if not config:
        logger.warning('[微信API] 未找到 wechat_config.json，无法搜索 fakeid')
        return None

    # 已缓存则直接返回
    fakeid_map = config.get('fakeid_map', {})
    if account_name in fakeid_map and fakeid_map[account_name]:
        return fakeid_map[account_name]

    # 在线搜索
    token = config.get('token', '')
    cookie = config.get('cookie', '')
    if not token or not cookie:
        logger.warning(f'[微信API] 缺少 token/cookie，无法搜索 {account_name} 的 fakeid')
        return None

    fakeid = _search_fakeid_online(account_name, config)
    if fakeid:
        # 保存到配置文件
        fakeid_map[account_name] = fakeid
        config['fakeid_map'] = fakeid_map
        try:
            with open(_CONFIG_PATH, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            print(f'[微信API] 已保存 {account_name} fakeid={fakeid} 到配置文件')
        except IOError as e:
            logger.warning(f'[微信API] 保存 fakeid 失败：{e}')
    return fakeid


def _search_fakeid_online(account_name: str, config: dict) -> Optional[str]:
    """通过微信后台搜索接口获取公众号 fakeid"""
    token = config['token']
    headers = _build_headers(config)
    params = {
        'action': 'search_biz',
        'begin': '0',
        'count': '5',
        'query': account_name,
        'token': token,
        'lang': 'zh_CN',
        'f': 'json',
        'ajax': '1',
    }
    resp = requests.get(API_SEARCH_FAKEID, params=params, headers=headers, timeout=15)
    data = resp.json()

    if data.get('base_resp', {}).get('err_msg') != 'ok':
        logger.warning(f'[微信API] 搜索 {account_name} fakeid 失败')
        return None

    biz_list = data.get('list', [])
    if biz_list:
        fakeid = biz_list[0].get('fakeid', '')
        logger.info(f'[微信API] 搜索到 {account_name} fakeid={fakeid}')
        return fakeid

    return None


def _build_session(config: dict) -> requests.Session:
    """构建 requests 会话，禁用系统代理避免连接失败"""
    session = requests.Session()
    session.trust_env = False  # 禁用代理环境变量
    return session


def get_account_articles(account_name: str, start_date: str = None,
                         max_pages: int = 3) -> List[Dict]:
    """
    通过微信公众平台 API 获取公众号历史文章列表。

    Args:
        account_name: 公众号名称（用于查找 fakeid）
        start_date: 起始日期（ISO 格式），只返回此日期之后的文章
        max_pages: 最大爬取页数（每页 5 篇）

    Returns:
        [{title, url, publish_date, digest, account_name}, ...]
    """
    config = _load_config()
    if not config:
        logger.warning('[微信API] wechat_config.json 不存在，无法使用 API')
        return []

    token = config.get('token', '')
    fakeid = get_account_fakeid(account_name)
    if not token or not fakeid:
        logger.warning(f'[微信API] 缺少 token 或 {account_name} 的 fakeid')
        return []

    headers = _build_headers(config)
    session = _build_session(config)
    articles = []
    count = 5

    for page in range(max_pages):
        begin = page * count
        params = {
            'action': 'list_ex',
            'begin': str(begin),
            'count': str(count),
            'fakeid': fakeid,
            'type': '9',
            'token': token,
            'lang': 'zh_CN',
            'f': 'json',
            'ajax': '1',
        }

        try:
            resp = session.get(API_APPMSG, params=params,
                                 headers=headers, timeout=15)

            # 检测是否被重定向到登录页
            if resp.status_code == 302 or 'login' in resp.url.lower():
                logger.error('[微信API] Cookie 已过期，请重新获取')
                break

            data = resp.json()
            err_msg = data.get('base_resp', {}).get('err_msg', '')

            if err_msg != 'ok':
                logger.warning(f'[微信API] API 返回错误：{err_msg}')
                break

            msg_list = data.get('app_msg_list', [])
            if not msg_list:
                logger.info(f'[微信API] 第 {page + 1} 页无文章，停止翻页')
                break

            page_count = 0
            for item in msg_list:
                title = item.get('title', '')
                link = item.get('link', '')
                update_time = item.get('update_time', 0)  # Unix 时间戳（秒）
                digest = item.get('digest', '')

                # 时间戳转换
                publish_date = ''
                if update_time:
                    publish_date = datetime.fromtimestamp(update_time).strftime('%Y-%m-%d')

                # 日期过滤
                if start_date and publish_date and publish_date < start_date:
                    continue

                articles.append({
                    'title': title,
                    'url': link,
                    'publish_date': publish_date,
                    'digest': digest,
                    'account_name': account_name,
                })
                page_count += 1

            logger.info(f'[微信API] 第 {page + 1} 页获取 {page_count} 篇，累计 {len(articles)} 篇')

            # 如果每页不足 count 篇，说明已到末尾
            if len(msg_list) < count:
                logger.info('[微信API] 已到达文章列表末尾')
                break

        except requests.RequestException as e:
            logger.error(f'[微信API] 请求失败（第 {page + 1} 页）：{e}')
            break
        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f'[微信API] 解析响应失败：{e}')
            break

        # 频率控制：随机延迟 1-3 秒
        time.sleep(1 + random.uniform(0, 2))

    logger.info(f'[微信API] {account_name} 共获取 {len(articles)} 篇文章')
    return articles
