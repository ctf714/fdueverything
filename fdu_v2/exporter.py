# -*- coding: utf-8 -*-
"""
FDU Everything v2.1 - 静态看板契约导出器（前后端唯一交互出口）
只导出干净的公开事件契约文件到 site/data/：
  - site/data/events.json (Schema v2.1: meta + digest + event_types + published events)
  - site/data/fdu.ics     (标准日历订阅文件)
不向前端暴露任何公众号 fakeid、后台配置、登录态或未发布草稿。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from fdu_v2.config import EVENT_TYPES, SITE_DATA_DIR, SITE_DIR
from fdu_v2.db import get_digest, get_settings, list_events


def _ics_escape(text: str) -> str:
    return (
        (text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _build_ics(events: list) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//FDU Everything v2.1//Campus Events//ZH",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:FDU Everything 复旦活动",
        "X-WR-TIMEZONE:Asia/Shanghai",
    ]
    now_utc = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")

    for e in events:
        sd = (e.get("start_date") or "").replace("-", "")
        if len(sd) != 8:
            continue
        lines.append("BEGIN:VEVENT")
        lines.append(f"UID:{e.get('fingerprint', e.get('id'))}@fdueverything")
        lines.append(f"DTSTAMP:{now_utc}")

        st = (e.get("start_time") or "").replace(":", "")
        et = (e.get("end_time") or "").replace(":", "")
        if len(st) == 4:
            lines.append(f"DTSTART;TZID=Asia/Shanghai:{sd}T{st}00")
            if len(et) == 4:
                ed_str = (e.get("end_date") or e["start_date"]).replace("-", "")
                lines.append(f"DTEND;TZID=Asia/Shanghai:{ed_str}T{et}00")
        else:
            lines.append(f"DTSTART;VALUE=DATE:{sd}")
            ed_raw = e.get("end_date") or e["start_date"]
            try:
                ed_plus1 = (datetime.strptime(ed_raw, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y%m%d")
                lines.append(f"DTEND;VALUE=DATE:{ed_plus1}")
            except Exception:
                pass

        tlabel = EVENT_TYPES.get(e.get("event_type", ""), {}).get("label", "活动")
        evt_title = e.get("title", "")
        summary_text = f"[{tlabel}] {evt_title}"
        lines.append("SUMMARY:" + _ics_escape(summary_text))
        desc_parts = [e.get("summary", "")]
        if e.get("highlights"):
            desc_parts.append("要点：" + "；".join(e["highlights"]))
        if e.get("account_name"):
            desc_parts.append(f"来源：{e['account_name']}")
        if e.get("article_url"):
            desc_parts.append(f"原文：{e['article_url']}")
        desc_joined = "\n".join(p for p in desc_parts if p)
        lines.append("DESCRIPTION:" + _ics_escape(desc_joined))
        if e.get("location"):
            lines.append("LOCATION:" + _ics_escape(e["location"]))
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def export_static_site(min_date: Optional[str] = None) -> Dict[str, Any]:
    """将已发布的事件与 AI 综述导出为静态看板唯一数据契约 site/data/events.json 与 fdu.ics"""
    os.makedirs(SITE_DATA_DIR, exist_ok=True)
    settings = get_settings()
    eff_start = min_date or settings["start_date"]

    events = list_events(min_date=eff_start, published_only=True)
    digest = get_digest("latest") or {
        "overview": f"自 {eff_start} 起共收录 {len(events)} 项复旦校园事件。",
        "highlights": [],
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    # 清洗为纯净公开事件结构（仅保留看板展示字段）
    public_events = []
    for e in events:
        clean_sources = []
        for s in e.get("sources") or []:
            clean_sources.append(
                {
                    "name": s.get("account_name") or e.get("account_name", ""),
                    "category": s.get("account_category") or e.get("account_category", "综合其他"),
                    "title": s.get("article_title") or e.get("article_title", ""),
                    "url": s.get("article_url") or e.get("article_url", ""),
                    "published_at": s.get("published_at") or e.get("published_at", ""),
                }
            )
        public_events.append(
            {
                "id": e["id"],
                "title": e["title"],
                "event_type": e["event_type"],
                "summary": e["summary"],
                "highlights": e.get("highlights") or [],
                "start_date": e["start_date"],
                "end_date": e.get("end_date") or "",
                "start_time": e.get("start_time") or "",
                "end_time": e.get("end_time") or "",
                "deadline": e.get("deadline") or "",
                "location": e.get("location") or "",
                "campus": e.get("campus") or "",
                "audience": e.get("audience") or "",
                "source_name": e["account_name"],
                "source_category": e.get("account_category") or "综合其他",
                "article_url": e.get("article_url") or "",
                "published_at": e.get("published_at") or "",
                "sources": clean_sources,
            }
        )

    contract = {
        "schema_version": "2.1.1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "start_date": eff_start,
        "digest": {
            "overview": digest.get("overview", ""),
            "highlights": digest.get("highlights", []),
            "generated_at": digest.get("generated_at", ""),
        },
        "event_types": EVENT_TYPES,
        "events": public_events,
    }

    events_json_path = os.path.join(SITE_DATA_DIR, "events.json")
    with open(events_json_path, "w", encoding="utf-8") as f:
        json.dump(contract, f, ensure_ascii=False, indent=2)

    ics_path = os.path.join(SITE_DATA_DIR, "fdu.ics")
    with open(ics_path, "w", encoding="utf-8") as f:
        f.write(_build_ics(events))

    return {
        "site_dir": SITE_DIR,
        "events_json": events_json_path,
        "ics_path": ics_path,
        "events_count": len(public_events),
        "start_date": eff_start,
    }
