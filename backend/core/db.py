"""
FDU Everything - SQLite 数据库模块
存储公众号、事件、已处理URL，支持增量爬取。
"""
import sqlite3
import os
import json
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'fdu.db')

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """初始化数据库表"""
    conn = _connect()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS accounts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL UNIQUE,
            fakeid      TEXT,
            color       TEXT NOT NULL DEFAULT '#3B82F6',
            category    TEXT NOT NULL DEFAULT '',
            enabled     INTEGER NOT NULL DEFAULT 1,
            created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        );

        CREATE TABLE IF NOT EXISTS events (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id      INTEGER NOT NULL,
            event_type      TEXT NOT NULL,
            event_date      TEXT NOT NULL,
            event_title     TEXT NOT NULL,
            event_desc      TEXT DEFAULT '',
            article_title   TEXT DEFAULT '',
            article_url     TEXT DEFAULT '',
            article_date    TEXT DEFAULT '',
            extract_method  TEXT DEFAULT 'ai',
            created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (account_id) REFERENCES accounts(id)
        );

        CREATE TABLE IF NOT EXISTS processed_urls (
            url          TEXT PRIMARY KEY,
            account_id   INTEGER NOT NULL,
            processed_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (account_id) REFERENCES accounts(id)
        );

        CREATE INDEX IF NOT EXISTS idx_events_date ON events(event_date);
        CREATE INDEX IF NOT EXISTS idx_events_account ON events(account_id);
        CREATE INDEX IF NOT EXISTS idx_processed_account ON processed_urls(account_id);
    """)
    # migration: add category column if missing (for existing databases)
    try:
        conn.execute("ALTER TABLE accounts ADD COLUMN category TEXT NOT NULL DEFAULT ''")
    except sqlite3.OperationalError:
        pass  # column already exists
    # migration: add account_url column
    try:
        conn.execute("ALTER TABLE accounts ADD COLUMN account_url TEXT NOT NULL DEFAULT ''")
    except sqlite3.OperationalError:
        pass  # column already exists
    # migration: add event_end_date column for time ranges
    try:
        conn.execute("ALTER TABLE events ADD COLUMN event_end_date TEXT NOT NULL DEFAULT ''")
    except sqlite3.OperationalError:
        pass  # column already exists
    # migration: add event_start_time / event_end_time for daily time slots
    try:
        conn.execute("ALTER TABLE events ADD COLUMN event_start_time TEXT NOT NULL DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    try:
        conn.execute("ALTER TABLE events ADD COLUMN event_end_time TEXT NOT NULL DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()

    # fix: auto-correct empty categories based on name keywords
    _auto_fix_categories()


# ============================================================
# Accounts
# ============================================================
def get_accounts(enabled_only=True):
    conn = _connect()
    rows = conn.execute(
        "SELECT * FROM accounts" + (" WHERE enabled=1" if enabled_only else "") + " ORDER BY id"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_account_by_name(name):
    conn = _connect()
    row = conn.execute("SELECT * FROM accounts WHERE name=?", (name,)).fetchone()
    conn.close()
    return dict(row) if row else None


def add_account(name, color, fakeid=None, category='', account_url=''):
    """添加公众号，返回 account 对象"""
    conn = _connect()
    # auto-detect category if not provided
    if not category:
        category = _auto_category(name)
    try:
        conn.execute(
            "INSERT INTO accounts (name, fakeid, color, category, account_url) VALUES (?,?,?,?,?)",
            (name, fakeid or '', color, category, account_url or '')
        )
        conn.commit()
        return get_account_by_name(name)
    except sqlite3.IntegrityError:
        # 已存在，更新 color/fakeid/category/account_url
        conn.execute(
            "UPDATE accounts SET color=?, fakeid=?, category=?, account_url=? WHERE name=?",
            (color, fakeid or '', category, account_url or '', name)
        )
        conn.commit()
        return get_account_by_name(name)
    finally:
        conn.close()


def set_account_fakeid(name, fakeid):
    """设置公众号的 fakeid"""
    conn = _connect()
    conn.execute("UPDATE accounts SET fakeid=? WHERE name=?", (fakeid, name))
    conn.commit()
    conn.close()


def _auto_category(name):
    """根据名称关键词自动推断分类"""
    if '书院' in name:
        return '书院'
    elif any(k in name for k in ['学院', '研究院', '研究中心', '学系', '文史', '文博', 'FDU', 'MPA', 'MBA', '上医']):
        return '学院'
    elif any(k in name for k in ['党委', '团委', '机关', '部门', '图书馆', '教务处', '招生', '人事', '研究生', '学生处', '心理', '博物馆', '校友', '通识', '医保', '信息办', '保卫', '江湾', '生涯', '发展中心', '资助', '留学', '党建', '党宣', '宣传', '实践部', '青年研究', '创新中心', '文创', '团', '保保', '家园', '研招', '学生']):
        return '学校部门单位'
    elif any(k in name for k in ['学生', '社团', '剧社', '青年', '志愿', '益创', '糖心']):
        return '学生组织'
    return ''


def _auto_fix_categories():
    """自动修正空分类的公众号"""
    conn = _connect()
    rows = conn.execute("SELECT id, name FROM accounts WHERE category='' OR category IS NULL").fetchall()
    fixed = 0
    for r in rows:
        cat = _auto_category(r['name'])
        if cat:
            conn.execute("UPDATE accounts SET category=? WHERE id=?", (cat, r['id']))
            fixed += 1
    conn.commit()
    conn.close()
    if fixed:
        print(f'[DB] 自动修正了 {fixed} 个公众号的分类')


def seed_accounts(defaults):
    """首次运行时导入内置账号列表（不做重复插入）"""
    conn = _connect()
    for acc in defaults:
        conn.execute(
            "INSERT OR IGNORE INTO accounts (name, fakeid, color, category) VALUES (?,?,?,?)",
            (acc['name'], acc.get('fakeid', ''), acc['color'], acc.get('category', ''))
        )
    conn.commit()
    conn.close()


def migrate_fakeids_from_config():
    """将 wechat_config.json 中的 fakeid_map 迁移到 accounts 表"""
    import json
    config_path = os.path.join(os.path.dirname(__file__), 'wechat_config.json')
    if not os.path.exists(config_path):
        return
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        fakeid_map = config.get('fakeid_map', {})
        if not fakeid_map:
            return
        conn = _connect()
        updated = 0
        for name, fakeid in fakeid_map.items():
            result = conn.execute(
                "UPDATE accounts SET fakeid=? WHERE name=? AND (fakeid='' OR fakeid IS NULL)",
                (fakeid, name)
            )
            if result.rowcount > 0:
                updated += 1
        conn.commit()
        conn.close()
        if updated:
            print(f'[DB] 已从 wechat_config.json 迁移 {updated} 个 fakeid 到数据库')
    except Exception as e:
        print(f'[DB] 迁移 fakeid 警告（可忽略）：{e}')


# ============================================================
# Processed URLs
# ============================================================
def is_url_processed(url, account_id):
    conn = _connect()
    row = conn.execute(
        "SELECT 1 FROM processed_urls WHERE url=? AND account_id=?", (url, account_id)
    ).fetchone()
    conn.close()
    return row is not None


def mark_url_processed(url, account_id):
    conn = _connect()
    conn.execute(
        "INSERT OR IGNORE INTO processed_urls (url, account_id) VALUES (?,?)",
        (url, account_id)
    )
    conn.commit()
    conn.close()


def get_processed_urls_count(account_id):
    conn = _connect()
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM processed_urls WHERE account_id=?", (account_id,)
    ).fetchone()
    conn.close()
    return row['cnt']


# ============================================================
# Events
# ============================================================
def add_event(event):
    """插入事件，自动去重（同一 article_url + event_type + event_date）"""
    conn = _connect()
    key = (event.get('article_url', ''), event['event_type'], event['event_date'])
    exists = conn.execute(
        "SELECT id FROM events WHERE article_url=? AND event_type=? AND event_date=?",
        key
    ).fetchone()
    if exists:
        conn.close()
        return None  # 已存在
    conn.execute("""
        INSERT INTO events (account_id, event_type, event_date, event_end_date,
                            event_start_time, event_end_time,
                            event_title, event_desc,
                            article_title, article_url, article_date, extract_method)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        event['account_id'], event['event_type'], event['event_date'],
        event.get('event_end_date', ''),
        event.get('event_start_time', ''),
        event.get('event_end_time', ''),
        event['event_title'], event.get('event_desc', ''),
        event.get('article_title', ''), event.get('article_url', ''),
        event.get('article_date', ''), event.get('extract_method', 'ai'),
    ))
    conn.commit()
    conn.close()
    return True


def get_events(min_date=None, max_date=None, account_id=None):
    """查询事件列表"""
    conn = _connect()
    sql = """
        SELECT e.*, a.name as account_name, a.color as account_color
        FROM events e JOIN accounts a ON e.account_id = a.id
        WHERE 1=1
    """
    params = []
    if min_date:
        sql += " AND e.event_date >= ?"
        params.append(min_date)
    if max_date:
        sql += " AND e.event_date <= ?"
        params.append(max_date)
    if account_id:
        sql += " AND e.account_id = ?"
        params.append(account_id)
    sql += " ORDER BY e.event_date ASC, e.id ASC"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_stats():
    """获取统计信息"""
    conn = _connect()
    total_urls = conn.execute("SELECT COUNT(*) as c FROM processed_urls").fetchone()['c']
    total_events = conn.execute("SELECT COUNT(*) as c FROM events").fetchone()['c']
    conn.close()
    return {'total_articles_fetched': total_urls, 'total_events': total_events}


# ============================================================
# 导出（供前端使用）
# ============================================================
def export_to_json(output_path, min_date=None):
    """导出 events 到前端 events.json"""
    conn = _connect()
    acc_rows = conn.execute("SELECT id, name, color, category, account_url FROM accounts WHERE enabled=1 ORDER BY id").fetchall()
    accounts = [{'id': r['id'], 'name': r['name'], 'color': r['color'], 'category': r['category'] or '', 'account_url': r['account_url'] or ''} for r in acc_rows]

    events = get_events(min_date=min_date)
    event_list = []
    for e in events:
        # 构造 FullCalendar 兼容的 start/end 字符串
        start_date = e['event_date']
        start_time = e.get('event_start_time', '') or ''
        end_date = e.get('event_end_date', '') or ''
        end_time = e.get('event_end_time', '') or ''

        # start: 如果有时间则用完整 ISO 格式，否则仅日期
        start_str = f'{start_date}T{start_time}' if start_time else start_date
        # end: FullCalendar 的 end 是"排除边界"，多天时用 end_date+1天，当天时间段用 end_time
        if end_date and end_date != start_date:
            # 多天事件：end 设为结束日期+1天（FullCalendar exclusive end）
            # 这里简单地用 end_date，FullCalendar 自己处理
            end_str = f'{end_date}T{end_time}' if end_time else end_date
        elif end_time:
            # 同一天的时间段
            end_str = f'{start_date}T{end_time}'
        elif end_date and end_date == start_date:
            end_str = None  # 同一天，忽略
        else:
            end_str = None

        item = {
            'id': e['id'],
            'title': e['event_title'],
            'start': start_str,
            'color': e.get('account_color', '#3B82F6'),
            'event_type': e['event_type'],
            'event_desc': e.get('event_desc', ''),
            'article_title': e.get('article_title', ''),
            'article_url': e.get('article_url', ''),
            'account_name': e.get('account_name', ''),
            'account_color': e.get('account_color', ''),
            'extract_method': e.get('extract_method', ''),
        }
        # 时间段 / 多天
        if end_str:
            item['end'] = end_str

        event_list.append(item)
    conn.close()

    data = {
        'accounts': accounts,
        'events': event_list,
        'processed_urls': [],  # 前端不再需要
        'stats': get_stats(),
        'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f'[DB] 已导出 {len(event_list)} 个事件 → {output_path}')
