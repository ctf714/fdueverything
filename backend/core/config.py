import os
from dotenv import load_dotenv

# 加载 .env 文件（若存在）
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

# ============================================================
# FDU Everything - 配置文件
# 敏感配置从环境变量读取（GitHub Secrets）
# ============================================================

# DeepSeek API 配置
DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY', '')
DEEPSEEK_API_BASE = 'https://api.deepseek.com/v1'
DEEPSEEK_MODEL = 'deepseek-chat'

# 爬虫配置
SPIDER_USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
]
SPIDER_DELAY = 3  # 请求间隔（秒）
SPIDER_TIMEOUT = 15  # 请求超时（秒）

# 文章全文截断长度（字符数，避免 API 费用过高）
MAX_ARTICLE_CONTENT_LENGTH = 3000
