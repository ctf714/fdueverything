# -*- coding: utf-8 -*-
"""
FDU Everything v2 - DeepSeek AI 事件抽取、总结与周期综述引擎
核心能力：
1. 批量标题预过滤（低成本过滤新闻回顾/非活动推文）
2. 批量结构化事件提取 + 一句话高质量总结 + 要点提炼
3. 全库周期综述（digest.json：近期校园活动总览 + 本周亮点 + DDL 预警）
4. 万能速录（粘贴微信群文字 / 推文链接，立即抽取并总结入库）
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from fdu_v2.config import (
    DEEPSEEK_API_BASE,
    DEEPSEEK_API_KEY,
    DEEPSEEK_MODEL,
    EVENT_TYPES,
    MAX_ARTICLE_CHARS,
    START_DATE,
)
from fdu_v2.db import (
    get_pending_articles,
    get_settings,
    list_events,
    save_digest,
    set_article_status,
    upsert_article,
    upsert_event,
)
from fdu_v2.weread_auth import build_http_session
from fdu_v2.weread_crawler import fetch_article_text, fetch_articles_content_batch

VALID_EVENT_TYPES = set(EVENT_TYPES.keys())


def check_llm_status() -> Dict[str, Any]:
    """检测 DeepSeek API Key 是否有效（直连绕开无效系统代理）"""
    if not DEEPSEEK_API_KEY:
        return {"ok": False, "message": "未配置 DEEPSEEK_API_KEY"}
    s = build_http_session()
    try:
        r = s.post(
            f"{DEEPSEEK_API_BASE}/chat/completions",
            headers={
                "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": DEEPSEEK_MODEL,
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 3,
            },
            timeout=(10, 20),
        )
        if r.status_code == 200:
            return {"ok": True, "message": f"DeepSeek API 正常 ({DEEPSEEK_MODEL})"}
        return {"ok": False, "message": f"DeepSeek API 异常 HTTP {r.status_code}: {r.text[:120]}"}
    except Exception as e:
        return {"ok": False, "message": f"无法连接 DeepSeek API: {e}"}


def call_llm_json(
    messages: List[Dict[str, str]],
    max_tokens: int = 4096,
    temperature: float = 0.1,
    retries: int = 2,
) -> Optional[Any]:
    """调用 DeepSeek 并解析 JSON 响应"""
    if not DEEPSEEK_API_KEY:
        raise RuntimeError("未配置 DEEPSEEK_API_KEY")

    s = build_http_session()
    url = f"{DEEPSEEK_API_BASE}/chat/completions"
    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    last_err = None
    for attempt in range(retries + 1):
        try:
            resp = s.post(url, headers=headers, json=payload, timeout=(15, 120))
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"].strip()
            raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
            raw = re.sub(r"\s*```$", "", raw).strip()
            return json.loads(raw)
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(2)
    raise RuntimeError(f"LLM 调用或 JSON 解析失败: {last_err}")


# ── 阶段 1：标题批量预过滤 ──

def filter_titles_batch(articles: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    批量判断哪些文章可能包含校园活动/讲座/报名/演出/展览/体育/招新/截止日期。
    返回 (keep_list, skip_list)
    """
    if not articles:
        return [], []

    keep_all: List[Dict[str, Any]] = []
    skip_all: List[Dict[str, Any]] = []

    chunk_size = 35
    for i in range(0, len(articles), chunk_size):
        chunk = articles[i : i + chunk_size]
        lines = []
        for idx, art in enumerate(chunk, 1):
            digest = (art.get("digest") or "")[:60]
            lines.append(f"{idx}. [{art['account_name']}] {art['title']}" + (f" — {digest}" if digest else ""))

        prompt = (
            "你是复旦大学校园活动筛选助手。下面是若干微信公众号文章标题及摘要。\n"
            "请判断哪些文章**可能包含面向师生的具体事件/预告/通知**（包括：讲座论坛、校园活动、比赛、演出、展览、体育赛事、社团/项目招新、报名截止、投票评选、选课/教务重要节点）。\n"
            "应排除：纯新闻回顾（如“圆满落幕”“顺利举办”“喜报”）、人物专访、理论学习心得、每日资讯合集无具体参与事项、节气祝福等。\n"
            "如果不确定，请倾向于保留，避免漏掉活动。\n\n"
            "文章列表：\n" + "\n".join(lines) + "\n\n"
            '仅输出合法 JSON 对象，格式：{"keep": [1, 3, 5]}（数组元素为保留的文章序号）。'
        )

        try:
            res = call_llm_json(
                [
                    {"role": "system", "content": "只输出合法 JSON，不要输出任何额外解释。"},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=1024,
            )
            keep_ids = set(res.get("keep", [])) if isinstance(res, dict) else set()
            for idx, art in enumerate(chunk, 1):
                if idx in keep_ids:
                    keep_all.append(art)
                else:
                    skip_all.append(art)
        except Exception:
            # 预过滤失败时保守全部保留，避免误杀
            keep_all.extend(chunk)

    return keep_all, skip_all


# ── 阶段 2：批量事件抽取 + 高质量事件总结 ──

def _build_extract_prompt(articles: List[Dict[str, Any]], start_date: str) -> List[Dict[str, str]]:
    year = start_date[:4]
    today = datetime.now().strftime("%Y-%m-%d")
    blocks = []
    for idx, art in enumerate(articles, 1):
        content = (art.get("content_text") or art.get("digest") or "")[:MAX_ARTICLE_CHARS]
        blocks.append(
            f"=== 文章 {idx} ===\n"
            f"公众号：{art['account_name']}（{art.get('account_category', '综合其他')}）\n"
            f"发布日期：{art.get('published_at', today)}\n"
            f"标题：{art['title']}\n"
            f"正文：\n{content}\n"
        )

    sys_msg = (
        "你是复旦大学校园活动事件抽取与总结专家。请从公众号文章中提取所有**具体可参与/可关注的事件**，"
        "并为每个事件撰写简洁明了的中文总结。严格只输出合法 JSON 数组。"
    )
    user_msg = (
        f"今天日期：{today}，只提取发生日期或截止日期在 {start_date} 及之后的事件（年份若省略，结合发布日期推断，默认 {year} 年）。\n"
        "事件类型 event_type 必须是以下 8 种之一：\n"
        "- lecture（讲座报告/学术论坛/沙龙）\n"
        "- activity_start（一般校园活动/工作坊/比赛/宣讲/游园）\n"
        "- signup_deadline（报名/提交/申请截止）\n"
        "- vote_deadline（投票/评选截止）\n"
        "- performance（演出/戏剧/音乐会/放映）\n"
        "- exhibition（展览/开放日参观）\n"
        "- sports（体育比赛/夜跑/球赛）\n"
        "- recruitment（社团/项目/志愿者/实习招新招募）\n\n"
        "输出要求：返回 JSON 数组，每个元素对应一个提取出的事件：\n"
        "[\n"
        "  {\n"
        '    "article_index": 1,\n'
        '    "title": "精炼明确的事件名称（10-30字，不要照抄长标题党）",\n'
        '    "event_type": "lecture",\n'
        '    "summary": "1-2句话总结（45-95字）：写清谁主办、主题/看点是什么、怎么参与或有何收获",\n'
        '    "highlights": ["要点1（如主讲人/主题）", "要点2（如时间地点或报名方式）"],\n'
        '    "start_date": "YYYY-MM-DD",\n'
        '    "end_date": "YYYY-MM-DD（单天活动留空）",\n'
        '    "start_time": "HH:MM（未知留空）",\n'
        '    "end_time": "HH:MM（未知留空）",\n'
        '    "deadline": "YYYY-MM-DD 或 YYYY-MM-DD HH:MM（无报名截止留空）",\n'
        '    "location": "具体地点或线上平台（未知留空）",\n'
        '    "campus": "邯郸/江湾/枫林/张江/线上/校外（未知留空）",\n'
        '    "audience": "面向人群（如全校师生/本科生/仅限书院，未知留空）"\n'
        "  }\n"
        "]\n"
        "注意：\n"
        "1. 若某篇文章没有具体日期的事件（纯回顾、无明确日期、或完全早于起始日期），则不要为它输出任何条目。\n"
        "2. 同一活动既有报名截止又有活动时间，可以合并为一条（填 deadline 字段），也可对重要 DDL 单独列一条。\n"
        "3. 只输出 JSON 数组，没有任何前后说明。\n\n"
        + "\n".join(blocks)
    )
    return [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}]


def _clean_date(d: str) -> str:
    m = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", str(d or ""))
    if not m:
        return ""
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


def extract_events_from_articles(
    articles: List[Dict[str, Any]],
    start_date: str = START_DATE,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, int]:
    """对给定文章列表执行正文抓取 + DeepSeek 批量抽取 + 入库"""
    if not articles:
        return {"processed": 0, "events_added": 0, "events_merged": 0, "failed": 0}

    # 先补齐缺失正文
    fetch_articles_content_batch(articles, progress_cb=progress_cb)

    # 重新读取最新正文（确保拿到刚抓取的 content_text）
    from fdu_v2.db import get_conn
    ids = [a["id"] for a in articles]
    conn = get_conn()
    try:
        placeholders = ",".join("?" for _ in ids)
        fresh = {
            r["id"]: dict(r)
            for r in conn.execute(f"SELECT * FROM articles WHERE id IN ({placeholders})", ids).fetchall()
        }
    finally:
        conn.close()
    ordered = [fresh[i] for i in ids if i in fresh]

    batch_size = 4
    events_added = 0
    events_merged = 0
    processed = 0
    failed = 0

    for i in range(0, len(ordered), batch_size):
        batch = ordered[i : i + batch_size]
        if progress_cb:
            progress_cb(f"DeepSeek 正在总结事件：第 {i + 1}-{min(i + batch_size, len(ordered))}/{len(ordered)} 篇")

        try:
            msgs = _build_extract_prompt(batch, start_date=start_date)
            parsed = call_llm_json(msgs, max_tokens=4096)
            if not isinstance(parsed, list):
                parsed = []

            for item in parsed:
                if not isinstance(item, dict):
                    continue
                a_idx = item.get("article_index", 1)
                if not isinstance(a_idx, int) or a_idx < 1 or a_idx > len(batch):
                    a_idx = 1
                art = batch[a_idx - 1]

                sd = _clean_date(item.get("start_date"))
                if not sd:
                    # 若没给 start_date 但给了 deadline，用 deadline 的日期
                    sd = _clean_date(item.get("deadline"))
                if not sd:
                    continue
                ed = _clean_date(item.get("end_date"))
                if sd < start_date and (not ed or ed < start_date):
                    continue

                etype = str(item.get("event_type") or "activity_start").strip()
                if etype not in VALID_EVENT_TYPES:
                    etype = "activity_start"

                evt_payload = {
                    "title": str(item.get("title") or art["title"]).strip(),
                    "event_type": etype,
                    "summary": str(item.get("summary") or "").strip(),
                    "highlights": item.get("highlights") or [],
                    "start_date": sd,
                    "end_date": ed if ed and ed > sd else "",
                    "start_time": str(item.get("start_time") or "").strip()[:5],
                    "end_time": str(item.get("end_time") or "").strip()[:5],
                    "deadline": str(item.get("deadline") or "").strip(),
                    "location": str(item.get("location") or "").strip(),
                    "campus": str(item.get("campus") or "").strip(),
                    "audience": str(item.get("audience") or "").strip(),
                    "account_name": art["account_name"],
                    "account_category": art.get("account_category", "综合其他"),
                    "article_title": art["title"],
                    "article_url": art["url"],
                    "published_at": art.get("published_at", ""),
                }
                eid, created = upsert_event(evt_payload)
                if eid > 0:
                    if created:
                        events_added += 1
                    else:
                        events_merged += 1

            for art in batch:
                set_article_status(art["id"], "extracted")
                processed += 1
        except Exception as e:
            for art in batch:
                set_article_status(art["id"], "failed", str(e))
                failed += 1

    return {
        "processed": processed,
        "events_added": events_added,
        "events_merged": events_merged,
        "failed": failed,
    }


def process_pending_pipeline(
    start_date: str = START_DATE,
    skip_title_filter: bool = False,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """处理所有待处理/失败重试的文章，并重新生成周期综述"""
    pending = get_pending_articles(min_date=start_date, limit=300)
    if not pending:
        digest = generate_digest(start_date=start_date)
        return {"pending": 0, "kept": 0, "skipped": 0, "events_added": 0, "events_merged": 0, "failed": 0, "digest": digest}

    if skip_title_filter or len(pending) <= 5:
        kept, skipped = pending, []
    else:
        if progress_cb:
            progress_cb(f"正在用 AI 预筛 {len(pending)} 篇文章标题...")
        kept, skipped = filter_titles_batch(pending)
        for art in skipped:
            set_article_status(art["id"], "skipped")

    res = extract_events_from_articles(kept, start_date=start_date, progress_cb=progress_cb)

    if progress_cb:
        progress_cb("正在生成近期事件 AI 综述与 DDL 预警...")
    digest = generate_digest(start_date=start_date)

    return {
        "pending": len(pending),
        "kept": len(kept),
        "skipped": len(skipped),
        "events_added": res["events_added"],
        "events_merged": res["events_merged"],
        "failed": res["failed"],
        "digest": digest,
    }


# ── 阶段 3：周期综述生成（digest.json） ──

def generate_digest(start_date: Optional[str] = None) -> Dict[str, Any]:
    """基于自 start_date 起的全部已发布事件生成 AI 校园活动综述"""
    if not start_date:
        start_date = get_settings()["start_date"]
    events = list_events(min_date=start_date, published_only=True)
    today = datetime.now().strftime("%Y-%m-%d")

    upcoming = [e for e in events if e["start_date"] >= today or (e.get("deadline") and e["deadline"][:10] >= today)]
    deadlines = [
        e for e in events
        if (e.get("deadline") and e["deadline"][:10] >= today)
        or (e["event_type"] in ("signup_deadline", "vote_deadline") and e["start_date"] >= today)
    ]

    type_counts: Dict[str, int] = {}
    for e in events:
        t = e["event_type"]
        type_counts[t] = type_counts.get(t, 0) + 1

    stats = {
        "start_date": start_date,
        "today": today,
        "total_events": len(events),
        "upcoming_count": len(upcoming),
        "deadline_count": len(deadlines),
        "by_type": type_counts,
    }

    if not events:
        overview = f"自 {start_date} 起暂未收录活动事件。点击右上角「扫码续期并采集」拉取复旦公众号最新推文，或使用「快捷速录」粘贴任意活动通知即可立即生成总结。"
        highlights = [
            "本地已就绪 193 个复旦公众号（含 29 个 Tier 1 核心高频号）",
            "支持微信扫码一键续期，自动兼容 appmsg 与 appmsgpublish 接口",
            "也可直接粘贴微信群文字或单篇推文链接，秒级生成结构化总结",
        ]
        save_digest("latest", overview, highlights, stats)
        return {"overview": overview, "highlights": highlights, "stats": stats, "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

    # 取最具代表性的近期事件给 DeepSeek 写综述（最多 40 条）
    sample = (upcoming[:25] + [e for e in events if e not in upcoming][:15])[:40]
    lines = []
    for e in sample:
        tlabel = EVENT_TYPES.get(e["event_type"], {}).get("label", e["event_type"])
        ddl_val = e.get("deadline") or ""
        ddl_str = f" | 即将截止:{ddl_val}" if (ddl_val and ddl_val[:10] >= today) else ""
        lines.append(f"- [{e['start_date']}][{tlabel}] {e['title']}（{e['account_name']}）{ddl_str}：{e['summary'][:70]}")

    prompt = (
        f"今天是 {today}。以下是复旦大学各公众号自 {start_date} 以来汇总的活动事件：\n"
        + "\n".join(lines)
        + "\n\n请用自然流畅、信息密度高的中文生成校园动态综述，返回 JSON 对象：\n"
        "{\n"
        '  "overview": "2-3句总览（80-150字），概括近期复旦活动热点、高频主题和最值得关注的时间节点（只将晚于或等于今天的日期视为即将截止，不要把已过期日期写成即将截止）",\n'
        '  "highlights": ["精选看点1（含具体日期与活动名）", "精选看点2", "精选看点3", "即将截止提醒（仅限今天及之后截止，若无则写其他精选看点）"]\n'
        "}\n只输出合法 JSON。"
    )

    try:
        res = call_llm_json(
            [
                {"role": "system", "content": "你是复旦大学校园资讯编辑，输出简洁准确的中文 JSON 综述。"},
                {"role": "user", "content": prompt},
            ],
            max_tokens=1024,
            temperature=0.3,
        )
        overview = str(res.get("overview") or "").strip() if isinstance(res, dict) else ""
        highlights = res.get("highlights") if isinstance(res, dict) and isinstance(res.get("highlights"), list) else []
        if not overview:
            overview = f"自 {start_date} 起共收录 {len(events)} 项复旦校园事件，其中未来待办 {len(upcoming)} 项、临近截止 {len(deadlines)} 项。"
    except Exception:
        overview = f"自 {start_date} 起共收录 {len(events)} 项复旦校园事件，其中未来待办 {len(upcoming)} 项、临近截止 {len(deadlines)} 项。"
        highlights = [f"{e['start_date']} · {e['title']}（{e['account_name']}）" for e in upcoming[:4]]

    save_digest("latest", overview, [str(x) for x in highlights[:5]], stats)
    return {
        "overview": overview,
        "highlights": [str(x) for x in highlights[:5]],
        "stats": stats,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


# ── 阶段 4：万能手动速录（文本 / 单篇链接） ──

def ingest_manual(
    raw_text: str = "",
    url: str = "",
    account_name: str = "手动速录",
    account_category: str = "综合其他",
    title_hint: str = "",
) -> Dict[str, Any]:
    """
    手动粘贴文本或单篇公众号/网页链接，立即抽取事件总结并入库。
    """
    url = (url or "").strip()
    content = (raw_text or "").strip()
    title = (title_hint or "").strip()

    if url and not content:
        fetched_title, fetched_text = fetch_article_text(url)
        if fetched_title and not title:
            title = fetched_title
        content = fetched_text
        if not content:
            return {"ok": False, "message": "无法从该链接自动提取正文，请直接复制文章文字粘贴到下方文本框中。"}

    if not content:
        return {"ok": False, "message": "请提供推文链接或活动文本内容。"}

    if not title:
        first_line = content.splitlines()[0].strip()
        title = first_line[:45] if first_line else "手动录入活动"

    today = datetime.now().strftime("%Y-%m-%d")
    art_url = url or f"manual://{int(time.time() * 1000)}"
    art_id, _ = upsert_article(
        url=art_url,
        account_name=(account_name or "手动速录").strip(),
        account_category=(account_category or "综合其他").strip(),
        title=title,
        published_at=today,
        digest=content[:120],
        content_text=content[:MAX_ARTICLE_CHARS],
        source_type="manual_url" if url else "manual_text",
    )

    art_dict = {
        "id": art_id,
        "url": art_url,
        "account_name": (account_name or "手动速录").strip(),
        "account_category": (account_category or "综合其他").strip(),
        "title": title,
        "published_at": today,
        "digest": content[:120],
        "content_text": content[:MAX_ARTICLE_CHARS],
    }

    res = extract_events_from_articles([art_dict], start_date=START_DATE)
    digest = generate_digest(start_date=START_DATE)
    total_extracted = res["events_added"] + res["events_merged"]
    return {
        "ok": res["failed"] == 0,
        "events_added": res["events_added"],
        "events_merged": res["events_merged"],
        "message": (
            f"已成功总结并入库 {total_extracted} 个事件（新增 {res['events_added']}，合并 {res['events_merged']}）"
            if total_extracted > 0
            else "AI 分析完成，未检测到 2026-11-20 之后带具体日期的活动事件"
        ),
        "digest": digest,
    }
