# -*- coding: utf-8 -*-
"""
FDU Everything v2.1 - 微信读书 (WeRead) 指纹增量采集器
核心优化：
1. 拉取轻量 /web/mp/cover (~1KB) 获取最新 reviewId + title
2. 与数据库记录的 last_review_id / last_article_title 比对：
   - 未更新 → 直接跳过，不下载 4MB 正文 HTML、不入队、不消耗 DeepSeek Token
   - 有新推文 → 拉取 /web/mp/content 完整 HTML，校验日期 >= start_date 后入库并更新指纹
3. 动态读取数据库 settings 中的限速区间与起始日期
"""
from __future__ import annotations

import base64
import hashlib
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from bs4 import BeautifulSoup

from fdu_v2.config import ARTICLE_FETCH_WORKERS, MAX_ARTICLE_CHARS
from fdu_v2.db import (
    article_exists_by_title,
    get_account_by_name,
    get_settings,
    list_accounts,
    mark_account_crawled,
    update_article_content,
    update_settings,
    upsert_article,
)
from fdu_v2.weread_auth import (
    build_http_session,
    load_weread_auth,
    try_renew_skey,
)

_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


class WeReadAuthExpiredError(RuntimeError):
    """微信读书登录态失效"""


class WeReadRateLimitError(RuntimeError):
    """触发微信读书风控或频率限制"""


def fakeid_to_book_id(fakeid: str) -> str:
    fk = (fakeid or "").strip()
    if not fk:
        return ""
    if fk.startswith("MP_WXS_"):
        return fk
    if fk.isdigit():
        return f"MP_WXS_{fk}"
    try:
        dec = base64.b64decode(fk).decode("utf-8").strip()
        if dec.isdigit():
            return f"MP_WXS_{dec}"
    except Exception:
        pass
    return ""


def _ts_to_date(ts: Any) -> str:
    try:
        val = int(ts)
        if val > 10_000_000_000:
            val = val // 1000
        if val > 0:
            return datetime.fromtimestamp(val).strftime("%Y-%m-%d")
    except Exception:
        pass
    return ""


def _parse_wechat_html(html: str) -> Tuple[str, str, str, str]:
    if not html:
        return "", "", "", ""

    pub_date = ""
    m_ct = (
        re.search(r"var\s+ct\s*=\s*['\"]?(\d{10})['\"]?", html)
        or re.search(r"create_time\s*[:=]\s*['\"]?(\d{10})", html)
        or re.search(r"publish_time\s*[:=]\s*['\"]?(\d{10})", html)
    )
    if m_ct:
        pub_date = _ts_to_date(m_ct.group(1))

    real_link = ""
    m_link = (
        re.search(r"var\s+msg_link\s*=\s*['\"](https?://mp\.weixin\.qq\.com/s[^'\"]+)['\"]", html)
        or re.search(r'property="og:url"\s+content="(https?://mp\.weixin\.qq\.com/s[^"]+)"', html)
    )
    if m_link:
        real_link = (
            m_link.group(1)
            .replace("\\x26amp;", "&")
            .replace("\\x26", "&")
            .replace("&amp;", "&")
            .strip()
        )

    soup = BeautifulSoup(html, "lxml")
    h1 = soup.find(id="activity-name") or soup.find("h1") or soup.find("title")
    title = h1.get_text(" ", strip=True) if h1 else ""

    body = soup.find(id="js_content") or soup.find("article") or soup.find("body")
    clean_text = ""
    if body:
        for tag in body.find_all(["script", "style", "noscript"]):
            tag.decompose()
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in body.get_text("\n", strip=True).splitlines()]
        clean_text = "\n".join(ln for ln in lines if ln)[:MAX_ARTICLE_CHARS]

    return title, pub_date, real_link, clean_text


def _make_cover_fingerprint(book_id: str, review_id: str, title: str) -> str:
    if review_id:
        return review_id.strip()
    return hashlib.sha1(f"{book_id}|{title.strip()}".encode("utf-8")).hexdigest()[:24]


def fetch_latest_incremental(
    account: Dict[str, Any],
    auth: Dict[str, Any],
    start_date: str,
    session=None,
    force_refetch: bool = False,
) -> Dict[str, Any]:
    """
    对单个公众号执行指纹增量探测：
    1. 请求 /web/mp/cover（仅 ~1KB）
    2. 对比 last_review_id / last_article_title / articles 已有记录：
       - 若一致且非 force_refetch → 直接返回 skipped_unchanged=True（不拉 4MB 正文）
    3. 仅当有新文章时请求 /web/mp/content 解析日期、链接与正文
    """
    account_name = account["name"]
    book_id = fakeid_to_book_id(account.get("fakeid", ""))
    if not book_id:
        return {"articles": [], "skipped_unchanged": False, "review_id": "", "title": "", "publish_date": ""}

    s = session or build_http_session()
    headers = {
        "User-Agent": _BROWSER_UA,
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://weread.qq.com/",
        "Cookie": auth["cookie"],
    }

    r = s.get("https://weread.qq.com/web/mp/cover", params={"bookId": book_id}, headers=headers, timeout=(10, 20))
    if r.status_code == 401:
        renewed, new_auth = try_renew_skey(auth)
        if renewed:
            auth.update(new_auth)
            headers["Cookie"] = auth["cookie"]
            r = s.get("https://weread.qq.com/web/mp/cover", params={"bookId": book_id}, headers=headers, timeout=(10, 20))
        else:
            raise WeReadAuthExpiredError("微信读书登录态已过期 (HTTP 401)，请重新扫码")
    if r.status_code in (403, 429):
        raise WeReadRateLimitError(f"触发微信读书访问限制 (HTTP {r.status_code})")
    if r.status_code != 200:
        return {"articles": [], "skipped_unchanged": False, "review_id": "", "title": "", "publish_date": ""}

    try:
        data = r.json()
    except Exception:
        return {"articles": [], "skipped_unchanged": False, "review_id": "", "title": "", "publish_date": ""}

    errcode = data.get("errcode") if "errcode" in data else data.get("errCode")
    if errcode in (-2012, -2010):
        renewed, new_auth = try_renew_skey(auth)
        if renewed:
            auth.update(new_auth)
            return fetch_latest_incremental(account, auth, start_date, session=s, force_refetch=force_refetch)
        raise WeReadAuthExpiredError(f"微信读书登录态已过期 (errcode={errcode})")
    if errcode in (-2013, -1003):
        raise WeReadRateLimitError(f"触发微信读书频控 (errcode={errcode})")

    rid = str(data.get("reviewId") or "").strip()
    cover_title = str(data.get("title") or "").strip()
    if not rid and not cover_title:
        return {"articles": [], "skipped_unchanged": False, "review_id": "", "title": "", "publish_date": ""}

    fp = _make_cover_fingerprint(book_id, rid, cover_title)
    prev_fp = (account.get("last_review_id") or "").strip()
    prev_title = (account.get("last_article_title") or "").strip()

    # 指纹/标题命中 → 确认无新推送，直接跳过 4MB 正文下载
    if not force_refetch:
        if (prev_fp and fp == prev_fp) or (prev_title and cover_title and cover_title == prev_title) or article_exists_by_title(account_name, cover_title):
            return {
                "articles": [],
                "skipped_unchanged": True,
                "review_id": fp,
                "title": cover_title,
                "publish_date": account.get("last_article_date") or "",
            }

    # 有新文章 → 拉取完整 HTML（含真实发布日期、永久链接与正文）
    pub_date = ""
    real_link = ""
    clean_text = ""
    html_title = ""
    if rid:
        r2 = s.get(
            "https://weread.qq.com/web/mp/content",
            params={"bookId": book_id, "reviewId": rid},
            headers={**headers, "Accept": "text/html,application/xhtml+xml,*/*"},
            timeout=(10, 25),
        )
        if r2.status_code == 200 and r2.text:
            if r2.text.lstrip().startswith("{"):
                try:
                    j2 = r2.json()
                    real_link = str(j2.get("msg_link") or j2.get("url") or "")
                    if j2.get("content"):
                        html_title, pub_date, _, clean_text = _parse_wechat_html(j2["content"])
                except Exception:
                    pass
            else:
                html_title, pub_date, real_link, clean_text = _parse_wechat_html(r2.text)

    final_title = cover_title or html_title
    final_url = real_link or f"weread://{book_id}/{rid}"

    # 自动过滤僵尸号超过 14 天前的陈旧推文（仅记录指纹，不再入队总结）
    cutoff_date = start_date
    if not cutoff_date:
        from datetime import timedelta
        cutoff_date = (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")
    if pub_date and pub_date < cutoff_date:
        return {
            "articles": [],
            "skipped_unchanged": False,
            "review_id": fp,
            "title": final_title,
            "publish_date": pub_date,
        }

    if not final_title or not final_url:
        return {"articles": [], "skipped_unchanged": False, "review_id": fp, "title": final_title, "publish_date": pub_date}

    return {
        "articles": [
            {
                "title": final_title,
                "url": final_url,
                "review_id": fp,
                "book_id": book_id,
                "publish_date": pub_date or datetime.now().strftime("%Y-%m-%d"),
                "digest": clean_text[:120],
                "content_text": clean_text,
                "account_name": account_name,
            }
        ],
        "skipped_unchanged": False,
        "review_id": fp,
        "title": final_title,
        "publish_date": pub_date or datetime.now().strftime("%Y-%m-%d"),
    }


def probe_single_account(account_name: str = "复旦大学") -> Dict[str, Any]:
    acc = get_account_by_name(account_name)
    if not acc or not acc.get("fakeid"):
        return {"ok": False, "message": f"未找到公众号 {account_name}"}
    book_id = fakeid_to_book_id(acc["fakeid"])
    auth = load_weread_auth()
    if not auth.get("cookie") or not auth.get("wr_skey"):
        return {"ok": False, "message": "尚未登录微信读书", "book_id": book_id}
    try:
        res = fetch_latest_incremental(acc, auth, start_date="2020-01-01", force_refetch=True)
        if res["articles"]:
            first = res["articles"][0]
            return {
                "ok": True,
                "account": account_name,
                "book_id": book_id,
                "latest_title": first["title"],
                "publish_date": first["publish_date"],
                "content_chars": len(first.get("content_text") or ""),
                "url": first["url"],
                "message": f"测试成功！「{account_name}」最新推文（{first['publish_date']}）：{first['title'][:36]}（正文 {len(first.get('content_text') or '')} 字）",
            }
        return {"ok": False, "account": account_name, "book_id": book_id, "message": "未返回最新推文"}
    except Exception as e:
        return {"ok": False, "account": account_name, "book_id": book_id, "message": str(e)}


def fetch_article_text(url: str, session=None) -> Tuple[str, str]:
    if not url:
        return "", ""
    if url.startswith("weread://"):
        parts = url.replace("weread://", "").split("/", 1)
        if len(parts) == 2:
            auth = load_weread_auth()
            s = session or build_http_session()
            try:
                r = s.get(
                    "https://weread.qq.com/web/mp/content",
                    params={"bookId": parts[0], "reviewId": parts[1]},
                    headers={"User-Agent": _BROWSER_UA, "Referer": "https://weread.qq.com/", "Cookie": auth.get("cookie", "")},
                    timeout=(10, 25),
                )
                if r.status_code == 200:
                    title, _, _, text = _parse_wechat_html(r.text)
                    return title, text
            except Exception:
                pass
        return "", ""

    s = session or build_http_session()
    try:
        resp = s.get(url, headers={"User-Agent": _BROWSER_UA, "Accept-Language": "zh-CN,zh;q=0.9"}, timeout=(10, 20))
        resp.encoding = resp.apparent_encoding or "utf-8"
        if resp.status_code != 200:
            return "", ""
        title, _, _, clean_text = _parse_wechat_html(resp.text)
        return title, clean_text
    except Exception:
        return "", ""


def fetch_articles_content_batch(
    articles: List[Dict[str, Any]],
    progress_cb: Optional[Callable[[str], None]] = None,
) -> int:
    need_fetch = [a for a in articles if not (a.get("content_text") or "").strip() and a.get("url")]
    if not need_fetch:
        return 0

    def _job(art: Dict[str, Any]) -> Tuple[int, str]:
        _, text = fetch_article_text(art["url"])
        return art["id"], text

    fetched = 0
    workers = 2 if any((a.get("url") or "").startswith("weread://") for a in need_fetch) else ARTICLE_FETCH_WORKERS
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_job, a): a for a in need_fetch}
        for idx, fut in enumerate(as_completed(futures), 1):
            try:
                art_id, text = fut.result()
                if text:
                    update_article_content(art_id, text)
                    fetched += 1
            except Exception:
                pass
            if progress_cb and (idx % 5 == 0 or idx == len(need_fetch)):
                progress_cb(f"正在抓取文章正文 {idx}/{len(need_fetch)}（成功 {fetched}）")
    return fetched


def select_accounts_for_mode(
    mode: str = "daily",
    batch_size: int = 30,
    account_name: str = "",
) -> List[Dict[str, Any]]:
    if mode == "single" and account_name:
        acc = get_account_by_name(account_name)
        return [acc] if acc and acc.get("fakeid") else []
    if mode == "tier1":
        return [a for a in list_accounts(tier=1, enabled_only=True) if a.get("fakeid")]
    if mode == "tier2_batch":
        tier2 = [a for a in list_accounts(tier=2, enabled_only=True) if a.get("fakeid")]
        return tier2[: max(1, batch_size)]
    # daily / all: 全部已启用且有 fakeid 的账号，利用指纹跳过实现极速增量更新
    return [a for a in list_accounts(tier=None, enabled_only=True) if a.get("fakeid")]


def crawl_accounts(
    accounts: List[Dict[str, Any]],
    start_date: Optional[str] = None,
    max_pages: int = 1,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    force_refetch: bool = False,
) -> Dict[str, Any]:
    settings = get_settings()
    # 默认滚动过滤 14 天前的僵尸号陈旧推文，无需手动填起始日期
    from datetime import timedelta
    eff_start_date = start_date or (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")
    delay_min = max(0.5, float(settings.get("crawl_delay_min") or 1.6))
    delay_max = max(delay_min, float(settings.get("crawl_delay_max") or 3.0))

    auth = load_weread_auth()
    if not auth.get("cookie") or not auth.get("wr_skey"):
        return {
            "accounts_total": len(accounts),
            "accounts_done": 0,
            "accounts_unchanged": 0,
            "articles_new": 0,
            "stopped_reason": "尚未登录微信读书，请先扫码登录",
        }

    s = build_http_session()
    total = len(accounts)
    done = 0
    unchanged = 0
    new_articles = 0
    stopped_reason = ""

    for idx, acc in enumerate(accounts, 1):
        name = acc["name"]
        cat = acc.get("category", "综合其他")

        if idx > 1:
            # 未更新仅发了 1KB cover 请求，间隔可更轻快；刚抓了正文则用标准间隔
            time.sleep(random.uniform(delay_min, delay_max))

        if progress_cb:
            progress_cb(idx - 1, total, f"[{idx}/{total}] 增量检测：{name}")

        try:
            res = fetch_latest_incremental(
                account=acc,
                auth=auth,
                start_date=eff_start_date,
                session=s,
                force_refetch=force_refetch,
            )

            if res["skipped_unchanged"]:
                unchanged += 1
                mark_account_crawled(
                    acc["id"],
                    added_articles=0,
                    review_id=res["review_id"],
                    article_title=res["title"],
                    article_date=res["publish_date"],
                )
                done += 1
                if progress_cb:
                    progress_cb(idx, total, f"[{idx}/{total}] {name}：无新推文（指纹一致，已跳过）")
                continue

            acc_new = 0
            for a in res["articles"]:
                _, is_pending = upsert_article(
                    url=a["url"],
                    account_name=name,
                    account_category=cat,
                    title=a["title"],
                    published_at=a["publish_date"] or eff_start_date,
                    digest=a.get("digest", ""),
                    content_text=a.get("content_text", ""),
                    source_type="weread_mp",
                )
                if is_pending:
                    acc_new += 1
                    new_articles += 1

            mark_account_crawled(
                acc["id"],
                added_articles=acc_new,
                review_id=res["review_id"],
                article_title=res["title"],
                article_date=res["publish_date"],
            )
            done += 1
            if progress_cb:
                status_txt = f"发现新推文（{res['publish_date']}）" if acc_new else f"早于 {eff_start_date} 或已存在"
                progress_cb(idx, total, f"[{idx}/{total}] {name}：{status_txt}")

        except (WeReadAuthExpiredError, WeReadRateLimitError) as e:
            stopped_reason = str(e)
            break
        except Exception as e:
            done += 1
            if progress_cb:
                progress_cb(idx, total, f"[{idx}/{total}] {name} 跳过（异常: {e}）")

    now_dt = datetime.now()
    if done > 0:
        update_settings(
            {
                "last_sync_at": now_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "last_sync_date": now_dt.strftime("%Y-%m-%d"),
            }
        )

    return {
        "accounts_total": total,
        "accounts_done": done,
        "accounts_unchanged": unchanged,
        "articles_new": new_articles,
        "stopped_reason": stopped_reason,
    }
