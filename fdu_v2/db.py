# -*- coding: utf-8 -*-
"""
FDU Everything v2.1 - SQLite 存储层（平滑迁移，零数据丢失）
新增能力：
1. settings 表：持久化 start_date / daily_schedule_time / schedule_enabled / last_sync_at 等
2. excluded_accounts 表：管理后台删除的公众号永久排除，不被旧配置回填
3. accounts 表增强：last_review_id / last_article_title / last_article_date，支持未更新秒跳过
4. 完整 CRUD：Accounts / Articles / Events / Settings / Digests / CrawlRuns
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fdu_v2.config import (
    CATEGORY_COLORS,
    DB_PATH,
    DEFAULT_SETTINGS,
    EXCLUDED_ACCOUNT_NAMES,
    LEGACY_DB_PATH,
    LEGACY_WECHAT_CONFIG,
    START_DATE,
    TIER1_ACCOUNT_NAMES,
)


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, col: str, col_def: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")


def init_db() -> None:
    """初始化并无损迁移 v2.1 数据表"""
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key         TEXT PRIMARY KEY,
                value       TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS excluded_accounts (
                name        TEXT PRIMARY KEY,
                created_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS accounts (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                name                TEXT UNIQUE NOT NULL,
                fakeid              TEXT DEFAULT '',
                category            TEXT DEFAULT '综合其他',
                color               TEXT DEFAULT '#2563EB',
                tier                INTEGER DEFAULT 2,
                enabled             INTEGER DEFAULT 1,
                last_crawled_at     TEXT DEFAULT '',
                article_count       INTEGER DEFAULT 0,
                last_review_id      TEXT DEFAULT '',
                last_article_title  TEXT DEFAULT '',
                last_article_date   TEXT DEFAULT '',
                notes               TEXT DEFAULT '',
                created_at          TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS articles (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                url_hash         TEXT UNIQUE NOT NULL,
                url              TEXT NOT NULL,
                account_name     TEXT NOT NULL,
                account_category TEXT DEFAULT '综合其他',
                title            TEXT NOT NULL,
                digest           TEXT DEFAULT '',
                published_at     TEXT NOT NULL,
                content_text     TEXT DEFAULT '',
                status           TEXT DEFAULT 'pending',
                error_msg        TEXT DEFAULT '',
                source_type      TEXT DEFAULT 'weread_mp',
                created_at       TEXT NOT NULL,
                updated_at       TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_articles_status ON articles(status);
            CREATE INDEX IF NOT EXISTS idx_articles_pub ON articles(published_at);

            CREATE TABLE IF NOT EXISTS events (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint      TEXT UNIQUE NOT NULL,
                title            TEXT NOT NULL,
                event_type       TEXT NOT NULL DEFAULT 'activity_start',
                summary          TEXT NOT NULL DEFAULT '',
                highlights_json  TEXT NOT NULL DEFAULT '[]',
                start_date       TEXT NOT NULL,
                end_date         TEXT DEFAULT '',
                start_time       TEXT DEFAULT '',
                end_time         TEXT DEFAULT '',
                deadline         TEXT DEFAULT '',
                location         TEXT DEFAULT '',
                campus           TEXT DEFAULT '',
                audience         TEXT DEFAULT '',
                account_name     TEXT NOT NULL,
                account_category TEXT DEFAULT '综合其他',
                article_title    TEXT DEFAULT '',
                article_url      TEXT DEFAULT '',
                published_at     TEXT DEFAULT '',
                sources_json     TEXT NOT NULL DEFAULT '[]',
                is_manual        INTEGER DEFAULT 0,
                published        INTEGER DEFAULT 1,
                created_at       TEXT NOT NULL,
                updated_at       TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_events_start ON events(start_date);
            CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);

            CREATE TABLE IF NOT EXISTS digests (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                scope_key       TEXT UNIQUE NOT NULL,
                overview        TEXT NOT NULL DEFAULT '',
                highlights_json TEXT NOT NULL DEFAULT '[]',
                stats_json      TEXT NOT NULL DEFAULT '{}',
                generated_at    TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS crawl_runs (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                mode                TEXT NOT NULL,
                status              TEXT NOT NULL DEFAULT 'running',
                message             TEXT DEFAULT '',
                accounts_total      INTEGER DEFAULT 0,
                accounts_done       INTEGER DEFAULT 0,
                accounts_unchanged  INTEGER DEFAULT 0,
                articles_new        INTEGER DEFAULT 0,
                events_added        INTEGER DEFAULT 0,
                started_at          TEXT NOT NULL,
                finished_at         TEXT DEFAULT ''
            );
            """
        )

        # 平滑迁移旧库缺少的列
        _ensure_column(conn, "accounts", "last_review_id", "TEXT DEFAULT ''")
        _ensure_column(conn, "accounts", "last_article_title", "TEXT DEFAULT ''")
        _ensure_column(conn, "accounts", "last_article_date", "TEXT DEFAULT ''")
        _ensure_column(conn, "accounts", "notes", "TEXT DEFAULT ''")
        _ensure_column(conn, "events", "is_manual", "INTEGER DEFAULT 0")
        _ensure_column(conn, "events", "published", "INTEGER DEFAULT 1")
        _ensure_column(conn, "crawl_runs", "accounts_unchanged", "INTEGER DEFAULT 0")

        now = _now_str()
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                (k, str(v), now),
            )
        for ex in EXCLUDED_ACCOUNT_NAMES:
            conn.execute(
                "INSERT OR IGNORE INTO excluded_accounts (name, created_at) VALUES (?, ?)",
                (ex, now),
            )

        # 为已有账号回填最近一篇已抓取文章的标题与日期（方便增量识别）
        conn.execute(
            """
            UPDATE accounts
            SET last_article_title = COALESCE(
                    (SELECT a.title FROM articles a WHERE a.account_name = accounts.name ORDER BY a.published_at DESC, a.id DESC LIMIT 1),
                    last_article_title
                ),
                last_article_date = COALESCE(
                    (SELECT a.published_at FROM articles a WHERE a.account_name = accounts.name ORDER BY a.published_at DESC, a.id DESC LIMIT 1),
                    last_article_date
                )
            WHERE (last_article_title IS NULL OR last_article_title = '')
              AND EXISTS (SELECT 1 FROM articles a WHERE a.account_name = accounts.name)
            """
        )

        conn.commit()
    finally:
        conn.close()


# ── 系统设置 CRUD ──

def get_settings() -> Dict[str, Any]:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        data = dict(DEFAULT_SETTINGS)
        for r in rows:
            data[r["key"]] = r["value"]
        return {
            "start_date": data.get("start_date") or START_DATE,
            "daily_schedule_time": data.get("daily_schedule_time") or "21:00",
            "schedule_enabled": str(data.get("schedule_enabled", "false")).lower() in ("true", "1", "yes"),
            "auto_push_github": str(data.get("auto_push_github", "true")).lower() in ("true", "1", "yes"),
            "crawl_delay_min": float(data.get("crawl_delay_min") or 1.6),
            "crawl_delay_max": float(data.get("crawl_delay_max") or 3.0),
            "last_sync_at": data.get("last_sync_at") or "",
            "last_sync_date": data.get("last_sync_date") or "",
        }
    finally:
        conn.close()


def update_settings(updates: Dict[str, Any]) -> Dict[str, Any]:
    allowed = {
        "start_date",
        "daily_schedule_time",
        "schedule_enabled",
        "auto_push_github",
        "crawl_delay_min",
        "crawl_delay_max",
        "last_sync_at",
        "last_sync_date",
    }
    now = _now_str()
    conn = get_conn()
    try:
        for k, v in updates.items():
            if k not in allowed or v is None:
                continue
            val_str = "true" if isinstance(v, bool) and v else "false" if isinstance(v, bool) else str(v).strip()
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (k, val_str, now),
            )
        conn.commit()
    finally:
        conn.close()
    return get_settings()


# ── 公众号 CRUD 与旧库迁移 ──

def seed_accounts_from_legacy() -> Dict[str, int]:
    init_db()
    fakeid_map: Dict[str, str] = {}
    if os.path.exists(LEGACY_WECHAT_CONFIG):
        try:
            with open(LEGACY_WECHAT_CONFIG, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            fakeid_map = cfg.get("fakeid_map", {}) or {}
        except Exception:
            fakeid_map = {}

    legacy_meta: Dict[str, Tuple[str, str]] = {}
    if os.path.exists(LEGACY_DB_PATH) and os.path.getsize(LEGACY_DB_PATH) > 0:
        try:
            lconn = sqlite3.connect(LEGACY_DB_PATH)
            for row in lconn.execute("SELECT name, category, color FROM accounts").fetchall():
                legacy_meta[row[0]] = (row[1] or "综合其他", row[2] or "#2563EB")
            lconn.close()
        except Exception:
            pass

    all_names = list(dict.fromkeys(list(fakeid_map.keys()) + list(legacy_meta.keys())))
    now = _now_str()
    inserted = 0
    updated = 0

    conn = get_conn()
    try:
        excluded = {r[0] for r in conn.execute("SELECT name FROM excluded_accounts").fetchall()} | set(EXCLUDED_ACCOUNT_NAMES)
        for ex_name in excluded:
            conn.execute("DELETE FROM accounts WHERE name=?", (ex_name,))

        for name in all_names:
            if not name or name == "__test_ignore__" or name in excluded:
                continue
            fakeid = (fakeid_map.get(name) or "").strip()
            cat, color = legacy_meta.get(name, ("综合其他", CATEGORY_COLORS.get("综合其他", "#64748B")))
            if not color:
                color = CATEGORY_COLORS.get(cat, "#2563EB")
            tier = 1 if name in TIER1_ACCOUNT_NAMES else 2

            existing = conn.execute("SELECT id, fakeid FROM accounts WHERE name=?", (name,)).fetchone()
            if existing:
                if fakeid and not existing["fakeid"]:
                    conn.execute("UPDATE accounts SET fakeid=? WHERE id=?", (fakeid, existing["id"]))
                    updated += 1
            else:
                conn.execute(
                    """
                    INSERT INTO accounts (name, fakeid, category, color, tier, enabled, created_at)
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (name, fakeid, cat, color, tier, now),
                )
                inserted += 1
        conn.commit()
    finally:
        conn.close()

    return {"inserted": inserted, "updated": updated, "total": len(all_names)}


def list_accounts(tier: Optional[int] = None, enabled_only: bool = True) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        sql = "SELECT * FROM accounts WHERE 1=1"
        params: List[Any] = []
        if enabled_only:
            sql += " AND enabled=1"
        if tier is not None:
            sql += " AND tier=?"
            params.append(tier)
        sql += " ORDER BY tier ASC, last_crawled_at ASC, id ASC"
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def get_account_by_name(name: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        r = conn.execute("SELECT * FROM accounts WHERE name=?", (name,)).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def get_account_by_id(account_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        r = conn.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def create_account(
    name: str,
    fakeid: str = "",
    category: str = "综合其他",
    tier: int = 2,
    notes: str = "",
) -> Dict[str, Any]:
    name = (name or "").strip()
    if not name:
        raise ValueError("公众号名称不能为空")
    cat = (category or "综合其他").strip()
    color = CATEGORY_COLORS.get(cat, "#2563EB")
    tier_val = 1 if int(tier) == 1 else 2
    now = _now_str()

    conn = get_conn()
    try:
        # 若此前被排除，手动新增时解除排除
        conn.execute("DELETE FROM excluded_accounts WHERE name=?", (name,))
        cur = conn.execute(
            """
            INSERT INTO accounts (name, fakeid, category, color, tier, enabled, notes, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (name, (fakeid or "").strip(), cat, color, tier_val, (notes or "").strip(), now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM accounts WHERE id=?", (cur.lastrowid,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def update_account(account_id: int, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = {"name", "fakeid", "category", "tier", "enabled", "notes"}
    sets = []
    params: List[Any] = []
    for k, v in fields.items():
        if k not in allowed or v is None:
            continue
        if k == "tier":
            v = 1 if int(v) == 1 else 2
        elif k == "enabled":
            v = 1 if bool(v) else 0
        else:
            v = str(v).strip()
        sets.append(f"{k}=?")
        params.append(v)
        if k == "category":
            sets.append("color=?")
            params.append(CATEGORY_COLORS.get(v, "#2563EB"))
    if not sets:
        return get_account_by_id(account_id)
    params.append(account_id)
    conn = get_conn()
    try:
        conn.execute(f"UPDATE accounts SET {', '.join(sets)} WHERE id=?", params)
        conn.commit()
        row = conn.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def delete_account(account_id: int, permanent_exclude: bool = True) -> bool:
    conn = get_conn()
    try:
        row = conn.execute("SELECT name FROM accounts WHERE id=?", (account_id,)).fetchone()
        if not row:
            return False
        name = row["name"]
        conn.execute("DELETE FROM accounts WHERE id=?", (account_id,))
        if permanent_exclude:
            conn.execute(
                "INSERT OR IGNORE INTO excluded_accounts (name, created_at) VALUES (?, ?)",
                (name, _now_str()),
            )
        conn.commit()
        return True
    finally:
        conn.close()


def update_account_tier(account_id: int, tier: int) -> None:
    update_account(account_id, {"tier": tier})


def toggle_account_enabled(account_id: int, enabled: bool) -> None:
    update_account(account_id, {"enabled": enabled})


def mark_account_crawled(
    account_id: int,
    added_articles: int = 0,
    review_id: str = "",
    article_title: str = "",
    article_date: str = "",
) -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            UPDATE accounts
            SET last_crawled_at=?,
                article_count=article_count+?,
                last_review_id=COALESCE(NULLIF(?, ''), last_review_id),
                last_article_title=COALESCE(NULLIF(?, ''), last_article_title),
                last_article_date=COALESCE(NULLIF(?, ''), last_article_date)
            WHERE id=?
            """,
            (_now_str(), added_articles, review_id, article_title, article_date, account_id),
        )
        conn.commit()
    finally:
        conn.close()


# ── 文章 CRUD 与状态机 ──

def url_hash(url: str) -> str:
    clean = (url or "").strip().split("#")[0]
    return hashlib.sha1(clean.encode("utf-8")).hexdigest()


def article_exists_by_title(account_name: str, title: str) -> bool:
    if not account_name or not title:
        return False
    conn = get_conn()
    try:
        r = conn.execute(
            "SELECT 1 FROM articles WHERE account_name=? AND title=? LIMIT 1",
            (account_name, title.strip()),
        ).fetchone()
        return r is not None
    finally:
        conn.close()


def upsert_article(
    url: str,
    account_name: str,
    account_category: str,
    title: str,
    published_at: str,
    digest: str = "",
    content_text: str = "",
    source_type: str = "weread_mp",
) -> Tuple[int, bool]:
    h = url_hash(url)
    now = _now_str()
    conn = get_conn()
    try:
        row = conn.execute("SELECT id, status, content_text FROM articles WHERE url_hash=?", (h,)).fetchone()
        if row:
            if content_text and not row["content_text"]:
                conn.execute(
                    "UPDATE articles SET content_text=?, updated_at=? WHERE id=?",
                    (content_text, now, row["id"]),
                )
                conn.commit()
            return row["id"], row["status"] in ("pending", "failed")

        cur = conn.execute(
            """
            INSERT INTO articles
                (url_hash, url, account_name, account_category, title, digest,
                 published_at, content_text, status, source_type, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)
            """,
            (h, url, account_name, account_category, title, digest,
             published_at, content_text, source_type, now, now),
        )
        conn.commit()
        return int(cur.lastrowid), True
    finally:
        conn.close()


def list_articles(status: str = "", search: str = "", limit: int = 120) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        sql = (
            "SELECT id, url, account_name, account_category, title, digest, published_at, "
            "length(content_text) AS content_len, status, error_msg, source_type, created_at, updated_at "
            "FROM articles WHERE 1=1"
        )
        params: List[Any] = []
        if status:
            sql += " AND status=?"
            params.append(status)
        if search:
            sql += " AND (title LIKE ? OR account_name LIKE ?)"
            like = f"%{search}%"
            params.extend([like, like])
        sql += " ORDER BY published_at DESC, id DESC LIMIT ?"
        params.append(limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def get_article_by_id(article_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        r = conn.execute("SELECT * FROM articles WHERE id=?", (article_id,)).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def get_pending_articles(min_date: str = START_DATE, limit: int = 300) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT * FROM articles
            WHERE status IN ('pending', 'failed') AND published_at >= ?
            ORDER BY published_at DESC, id DESC
            LIMIT ?
            """,
            (min_date, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def update_article_content(article_id: int, content_text: str) -> None:
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE articles SET content_text=?, updated_at=? WHERE id=?",
            (content_text, _now_str(), article_id),
        )
        conn.commit()
    finally:
        conn.close()


def set_article_status(article_id: int, status: str, error_msg: str = "") -> None:
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE articles SET status=?, error_msg=?, updated_at=? WHERE id=?",
            (status, error_msg[:500], _now_str(), article_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_article(article_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM articles WHERE id=?", (article_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# ── 事件 CRUD 与去重合并 ──

def _normalize_title(title: str) -> str:
    t = re.sub(r"[\s\-—–·•:：,，。!！?？【】\[\]()（）《》「」\"'“”]+", "", (title or "").lower())
    return t[:40]


def make_event_fingerprint(title: str, start_date: str, event_type: str) -> str:
    key = f"{_normalize_title(title)}|{start_date}|{event_type}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def upsert_event(event: Dict[str, Any]) -> Tuple[int, bool]:
    title = (event.get("title") or "").strip()
    start_date = (event.get("start_date") or "").strip()
    event_type = (event.get("event_type") or "activity_start").strip()
    if not title or not start_date:
        return -1, False

    fp = make_event_fingerprint(title, start_date, event_type)
    now = _now_str()
    highlights = event.get("highlights") or []
    if isinstance(highlights, str):
        highlights = [x.strip() for x in highlights.splitlines() if x.strip()]
    src_entry = {
        "account_name": event.get("account_name", "手动录入"),
        "account_category": event.get("account_category", "综合其他"),
        "article_title": event.get("article_title", title),
        "article_url": event.get("article_url", ""),
        "published_at": event.get("published_at", ""),
    }
    is_manual = 1 if event.get("is_manual") else 0

    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM events WHERE fingerprint=?", (fp,)).fetchone()
        if row:
            # 保护手工编辑过的事件不被自动爬虫覆盖
            if row["is_manual"] and not is_manual:
                return int(row["id"]), False

            sources = json.loads(row["sources_json"] or "[]")
            seen = {(s.get("account_name"), s.get("article_url")) for s in sources}
            if (src_entry["account_name"], src_entry["article_url"]) not in seen:
                sources.append(src_entry)

            old_summary = row["summary"] or ""
            new_summary = (event.get("summary") or "").strip()
            best_summary = new_summary if (is_manual or len(new_summary) > len(old_summary)) else old_summary

            old_hl = json.loads(row["highlights_json"] or "[]")
            best_hl = highlights if (is_manual or len(highlights) > len(old_hl)) else old_hl

            conn.execute(
                """
                UPDATE events
                SET summary=?, highlights_json=?,
                    end_date=COALESCE(NULLIF(?, ''), end_date),
                    start_time=COALESCE(NULLIF(?, ''), start_time),
                    end_time=COALESCE(NULLIF(?, ''), end_time),
                    deadline=COALESCE(NULLIF(?, ''), deadline),
                    location=COALESCE(NULLIF(?, ''), location),
                    campus=COALESCE(NULLIF(?, ''), campus),
                    audience=COALESCE(NULLIF(?, ''), audience),
                    sources_json=?, is_manual=MAX(is_manual, ?), updated_at=?
                WHERE id=?
                """,
                (
                    best_summary,
                    json.dumps(best_hl, ensure_ascii=False),
                    event.get("end_date") or "",
                    event.get("start_time") or "",
                    event.get("end_time") or "",
                    event.get("deadline") or "",
                    event.get("location") or "",
                    event.get("campus") or "",
                    event.get("audience") or "",
                    json.dumps(sources, ensure_ascii=False),
                    is_manual,
                    now,
                    row["id"],
                ),
            )
            conn.commit()
            return int(row["id"]), False

        cur = conn.execute(
            """
            INSERT INTO events (
                fingerprint, title, event_type, summary, highlights_json,
                start_date, end_date, start_time, end_time, deadline,
                location, campus, audience,
                account_name, account_category, article_title, article_url, published_at,
                sources_json, is_manual, published, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                fp,
                title,
                event_type,
                (event.get("summary") or "").strip(),
                json.dumps(highlights, ensure_ascii=False),
                start_date,
                (event.get("end_date") or "").strip(),
                (event.get("start_time") or "").strip(),
                (event.get("end_time") or "").strip(),
                (event.get("deadline") or "").strip(),
                (event.get("location") or "").strip(),
                (event.get("campus") or "").strip(),
                (event.get("audience") or "").strip(),
                src_entry["account_name"],
                src_entry["account_category"],
                src_entry["article_title"],
                src_entry["article_url"],
                src_entry["published_at"],
                json.dumps([src_entry], ensure_ascii=False),
                is_manual,
                now,
                now,
            ),
        )
        conn.commit()
        return int(cur.lastrowid), True
    finally:
        conn.close()


def create_manual_event(data: Dict[str, Any]) -> Dict[str, Any]:
    payload = dict(data)
    payload["is_manual"] = True
    payload.setdefault("account_name", "人工录入")
    payload.setdefault("account_category", "综合其他")
    payload.setdefault("published_at", datetime.now().strftime("%Y-%m-%d"))
    eid, _ = upsert_event(payload)
    if eid <= 0:
        raise ValueError("事件标题和开始日期不能为空")
    return get_event_by_id(eid)


def get_event_by_id(event_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        r = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["highlights"] = json.loads(d.pop("highlights_json", "[]") or "[]")
        d["sources"] = json.loads(d.pop("sources_json", "[]") or "[]")
        return d
    finally:
        conn.close()


def update_event(event_id: int, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = {
        "title", "event_type", "summary", "start_date", "end_date",
        "start_time", "end_time", "deadline", "location", "campus",
        "audience", "account_name", "account_category", "article_url", "published",
    }
    sets = []
    params: List[Any] = []
    for k, v in fields.items():
        if k == "highlights" and v is not None:
            hl = [x.strip() for x in v.splitlines() if x.strip()] if isinstance(v, str) else list(v)
            sets.append("highlights_json=?")
            params.append(json.dumps(hl, ensure_ascii=False))
            continue
        if k not in allowed or v is None:
            continue
        if k == "published":
            v = 1 if bool(v) else 0
        else:
            v = str(v).strip()
        sets.append(f"{k}=?")
        params.append(v)

    if not sets:
        return get_event_by_id(event_id)

    sets.append("is_manual=1")
    sets.append("updated_at=?")
    params.append(_now_str())
    params.append(event_id)

    conn = get_conn()
    try:
        conn.execute(f"UPDATE events SET {', '.join(sets)} WHERE id=?", params)
        conn.commit()
    finally:
        conn.close()
    return get_event_by_id(event_id)


def list_events(min_date: Optional[str] = None, published_only: bool = False) -> List[Dict[str, Any]]:
    if min_date is None:
        min_date = get_settings()["start_date"]
    conn = get_conn()
    try:
        sql = (
            "SELECT * FROM events "
            "WHERE (start_date >= ? OR (end_date != '' AND end_date >= ?) OR (deadline != '' AND deadline >= ?))"
        )
        params: List[Any] = [min_date, min_date, min_date]
        if published_only:
            sql += " AND published=1"
        sql += " ORDER BY start_date ASC, start_time ASC, id DESC"
        rows = conn.execute(sql, params).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["highlights"] = json.loads(d.pop("highlights_json", "[]") or "[]")
            d["sources"] = json.loads(d.pop("sources_json", "[]") or "[]")
            result.append(d)
        return result
    finally:
        conn.close()


def delete_event(event_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM events WHERE id=?", (event_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# ── 综述 & 运行记录 ──

def save_digest(scope_key: str, overview: str, highlights: List[str], stats: Dict[str, Any]) -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO digests (scope_key, overview, highlights_json, stats_json, generated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(scope_key) DO UPDATE SET
                overview=excluded.overview,
                highlights_json=excluded.highlights_json,
                stats_json=excluded.stats_json,
                generated_at=excluded.generated_at
            """,
            (
                scope_key,
                overview,
                json.dumps(highlights, ensure_ascii=False),
                json.dumps(stats, ensure_ascii=False),
                _now_str(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_digest(scope_key: str = "latest") -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        r = conn.execute("SELECT * FROM digests WHERE scope_key=?", (scope_key,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["highlights"] = json.loads(d.pop("highlights_json", "[]") or "[]")
        d["stats"] = json.loads(d.pop("stats_json", "{}") or "{}")
        return d
    finally:
        conn.close()


def create_crawl_run(mode: str, accounts_total: int = 0) -> int:
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO crawl_runs (mode, status, accounts_total, started_at) VALUES (?, 'running', ?, ?)",
            (mode, accounts_total, _now_str()),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def update_crawl_run(
    run_id: int,
    status: Optional[str] = None,
    message: Optional[str] = None,
    accounts_total: Optional[int] = None,
    accounts_done: Optional[int] = None,
    accounts_unchanged: Optional[int] = None,
    articles_new: Optional[int] = None,
    events_added: Optional[int] = None,
    finished: bool = False,
) -> None:
    fields = []
    params: List[Any] = []
    for col, val in (
        ("status", status),
        ("message", message),
        ("accounts_total", accounts_total),
        ("accounts_done", accounts_done),
        ("accounts_unchanged", accounts_unchanged),
        ("articles_new", articles_new),
        ("events_added", events_added),
    ):
        if val is not None:
            fields.append(f"{col}=?")
            params.append(val)
    if finished:
        fields.append("finished_at=?")
        params.append(_now_str())
    if not fields:
        return
    params.append(run_id)
    conn = get_conn()
    try:
        conn.execute(f"UPDATE crawl_runs SET {', '.join(fields)} WHERE id=?", params)
        conn.commit()
    finally:
        conn.close()


def list_crawl_runs(limit: int = 12) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM crawl_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
    finally:
        conn.close()


def get_system_stats() -> Dict[str, Any]:
    settings = get_settings()
    start_date = settings["start_date"]
    conn = get_conn()
    try:
        acc_total = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        acc_tier1 = conn.execute("SELECT COUNT(*) FROM accounts WHERE tier=1 AND enabled=1").fetchone()[0]
        acc_enabled = conn.execute("SELECT COUNT(*) FROM accounts WHERE enabled=1").fetchone()[0]
        art_total = conn.execute("SELECT COUNT(*) FROM articles WHERE published_at >= ?", (start_date,)).fetchone()[0]
        art_pending = conn.execute(
            "SELECT COUNT(*) FROM articles WHERE status IN ('pending','failed') AND published_at >= ?",
            (start_date,),
        ).fetchone()[0]
        evt_total = conn.execute("SELECT COUNT(*) FROM events WHERE published=1 AND start_date >= ?", (start_date,)).fetchone()[0]
        today = datetime.now().strftime("%Y-%m-%d")
        evt_upcoming = conn.execute(
            "SELECT COUNT(*) FROM events WHERE published=1 AND (start_date >= ? OR (deadline != '' AND deadline >= ?))",
            (today, today),
        ).fetchone()[0]
        last_run = conn.execute("SELECT * FROM crawl_runs ORDER BY id DESC LIMIT 1").fetchone()
        return {
            "start_date": start_date,
            "accounts_total": acc_total,
            "accounts_enabled": acc_enabled,
            "accounts_tier1": acc_tier1,
            "articles_total": art_total,
            "articles_pending": art_pending,
            "events_total": evt_total,
            "events_upcoming": evt_upcoming,
            "last_sync_at": settings["last_sync_at"],
            "last_run": dict(last_run) if last_run else None,
        }
    finally:
        conn.close()
