# -*- coding: utf-8 -*-
"""FDU Everything v2.1 全局路径与默认配置"""
from __future__ import annotations

import os
from dotenv import load_dotenv

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
load_dotenv(os.path.join(ROOT_DIR, ".env"))

# 目录路径（前后端物理分离）
DATA_DIR = os.path.join(ROOT_DIR, "data")
SITE_DIR = os.path.join(ROOT_DIR, "site")          # 纯静态前端看板（可直接部署）
SITE_DATA_DIR = os.path.join(SITE_DIR, "data")     # 前后端唯一契约目录（events.json + fdu.ics）
ADMIN_DIR = os.path.join(ROOT_DIR, "admin")        # 独立本地管理后台前端
DIST_DIR = SITE_DIR                                # 兼容别名：site/ 本身即发布目录
WEB_DIR = SITE_DIR

DB_PATH = os.path.join(DATA_DIR, "fdu_v2.db")
WEREAD_AUTH_PATH = os.path.join(DATA_DIR, "weread_auth.json")
AUTH_PATH = os.path.join(DATA_DIR, "wechat_auth.json")
LEGACY_WECHAT_CONFIG = os.path.join(ROOT_DIR, "backend", "wechat_config.json")
LEGACY_DB_PATH = os.path.join(ROOT_DIR, "backend", "data", "fdu.db")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(SITE_DATA_DIR, exist_ok=True)

# 默认运行参数（可在管理后台 settings 表动态修改）
START_DATE = os.getenv("FDU_START_DATE", "2026-11-20")
SITE_HOST = os.getenv("FDU_HOST", "127.0.0.1")
SITE_PORT = int(os.getenv("FDU_SITE_PORT", "8080"))
ADMIN_HOST = os.getenv("FDU_ADMIN_HOST", "127.0.0.1")
ADMIN_PORT = int(os.getenv("FDU_ADMIN_PORT", "8081"))
SERVER_HOST = ADMIN_HOST
SERVER_PORT = ADMIN_PORT

DEFAULT_SETTINGS = {
    "start_date": START_DATE,
    "daily_schedule_time": "21:00",
    "schedule_enabled": "false",
    "auto_push_github": "true",
    "crawl_delay_min": "1.6",
    "crawl_delay_max": "3.0",
    "last_sync_at": "",
    "last_sync_date": "",
}

# DeepSeek LLM 配置
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
DEEPSEEK_API_BASE = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1").rstrip("/")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()

# 抓取默认参数
CRAWL_DELAY_MIN = 1.6
CRAWL_DELAY_MAX = 3.0
ARTICLE_FETCH_WORKERS = 6
MAX_ARTICLE_CHARS = 3500

# 8 类事件定义（前后端统一）
EVENT_TYPES = {
    "lecture":         {"label": "讲座报告", "icon": "📚", "color": "#7C3AED"},
    "activity_start":  {"label": "校园活动", "icon": "🎉", "color": "#10B981"},
    "signup_deadline": {"label": "报名截止", "icon": "⏰", "color": "#F59E0B"},
    "vote_deadline":   {"label": "评选截止", "icon": "🗳️", "color": "#EF4444"},
    "performance":     {"label": "演出剧目", "icon": "🎭", "color": "#EC4899"},
    "exhibition":      {"label": "展览参观", "icon": "🖼️", "color": "#06B6D4"},
    "sports":          {"label": "体育赛事", "icon": "⚽", "color": "#F97316"},
    "recruitment":     {"label": "招新招募", "icon": "🔍", "color": "#14B8A6"},
}

CATEGORY_COLORS = {
    "书院":     "#06B6D4",
    "讲座平台": "#7C3AED",
    "学生社团": "#F59E0B",
    "学校部门": "#10B981",
    "院系研究": "#2563EB",
    "学术出版": "#6366F1",
    "就业校友": "#0891B2",
    "综合其他": "#64748B",
}

EXCLUDED_ACCOUNT_NAMES = {
    "復旦家教部",
    "复旦留学生生存指南",
}

TIER1_ACCOUNT_NAMES = {
    "复旦大学",
    "复旦大学教务处",
    "复旦大学图书馆",
    "团团在复旦",
    "复旦大学团委实践部",
    "复旦青年创新中心YIC",
    "复旦大学心理健康教育中心",
    "复旦通识教育",
    "复小研",
    "复旦家园",
    "复旦江湾",
    "复旦科创",
    "书院在复旦",
    "复旦大学腾飞书院",
    "复旦大学希德书院",
    "复旦大学志德书院",
    "复旦大学克卿书院",
    "复旦大学任重书院",
    "复旦相辉学堂",
    "公共艺术课堂",
    "iLecture复旦讲座系统",
    "复旦讲座",
    "复旦枫林讲座",
    "复旦大学学生会",
    "复旦大学学生社团",
    "复旦剧社",
    "复旦音乐剧社",
    "复旦新闻青年",
    "复旦管院",
}
