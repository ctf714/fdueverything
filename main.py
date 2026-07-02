"""
FDU Everything - 主脚本
数据库驱动 + 增量爬取（统一 Preview 流水线） + --add-account 新增公众号
"""
import os
import sys
import argparse
from datetime import datetime

# 修复 Windows 控制台编码问题
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend', 'core'))

from wechat_api_spider import search_fakeid
from db import (
    init_db, seed_accounts, migrate_fakeids_from_config,
    get_accounts, get_account_by_name,
    add_account, set_account_fakeid,
    export_to_json,
)
from git_sync import sync as git_sync
from preview_extractor import run_preview_pipeline
from health_check import health_check

# ============================================================
# 配置
# ============================================================
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), 'frontend')
EVENTS_FILE = os.path.join(OUTPUT_DIR, 'events.json')

# 爬取参数
DEFAULT_MAX_PAGES = 10
DEFAULT_START_DATE = '2026-06-01'

# 内置默认公众号（首次运行时 seeding）
DEFAULT_ACCOUNTS = [
    {'name': '复旦大学', 'color': '#3B82F6', 'fakeid': '', 'category': '学校部门单位'},
    {'name': '复旦剧社', 'color': '#8B5CF6', 'fakeid': '', 'category': '学生组织'},
    {'name': '复旦大学腾飞书院', 'color': '#06B6D4', 'fakeid': '', 'category': '书院'},
    {'name': '复旦大学学生会', 'color': '#F97316', 'fakeid': '', 'category': '学生组织'},
]


# ============================================================
# 流程函数
# ============================================================
def cmd_add_account(name, color, start_date, max_pages):
    """--add-account 命令：自动搜索 fakeid → 存储 → 爬取"""
    print(f'\n{"=" * 50}')
    print(f'  新增公众号：{name}')
    print(f'{"=" * 50}')

    # 接口健康检查
    if not health_check():
        print('⚠ 健康检查未通过，建议检查配置后重试')

    # 1. 搜索 fakeid
    print(f'\n[Step 1] 搜索 {name} 的 fakeid...')
    fakeid = search_fakeid(name)
    if fakeid:
        print(f'  找到 fakeid: {fakeid}')
    else:
        print(f'  ⚠ 未找到 fakeid（可能 token/cookie 过期），将添加账号但不设置 fakeid')

    # 2. 存入数据库
    print(f'\n[Step 2] 存入数据库...')
    account = add_account(name, color, fakeid)
    print(f'  账号 id={account["id"]}, fakeid={account["fakeid"] or "(空)"}')

    # 3. 使用统一流水线爬取该公众号
    if account:
        print(f'\n[Step 3] 开始爬取 {name} 的文章（从 {start_date} 起）...')
        run_preview_pipeline(account_name=name, max_pages=max_pages)
    else:
        print(f'\n[Step 3] 跳过爬取')

    # 导出 + 同步到仓库
    export_to_json(EVENTS_FILE, min_date=start_date)
    git_sync()


def cmd_run(start_date, max_pages):
    """常规运行：使用统一流水线增量爬取所有已启用账号"""
    print('=' * 60)
    print('  FDU Everything - 增量运行（Preview 流水线）')
    print(f'  时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print(f'  起始日期：{start_date}')
    print('=' * 60)

    accounts = get_accounts(enabled_only=True)
    if not accounts:
        print('⚠ 没有已启用的公众号，请先运行 --add-account 添加')
        return

    # 接口健康检查
    if not health_check():
        print('⚠ 健康检查未通过，建议检查配置后重试')
        # 不阻断执行，仅警告

    print(f'共 {len(accounts)} 个公众号待处理\n')

    # 调用统一流水线（内部包含：标题过滤→正则截取→批量AI提取→OCR→入库）
    run_preview_pipeline(max_pages=max_pages)

    # 导出 + 同步
    export_to_json(EVENTS_FILE, min_date=start_date)
    git_sync()
    print('\n[Done] 全部完成')


# ============================================================
# 入口
# ============================================================
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='FDU Everything')
    parser.add_argument('--add-account', type=str, metavar='NAME',
                        help='新增公众号（自动搜索 fakeid 并爬取）')
    parser.add_argument('--color', type=str, default='#3B82F6',
                        help='公众号颜色（默认 #3B82F6）')
    parser.add_argument('--start-date', type=str, default=DEFAULT_START_DATE,
                        help=f'只处理此日期之后的文章（默认 {DEFAULT_START_DATE}）')
    parser.add_argument('--max-pages', type=int, default=DEFAULT_MAX_PAGES,
                        help=f'每公众号最大爬取页数（默认 {DEFAULT_MAX_PAGES}）')
    args = parser.parse_args()

    # 初始化数据库
    init_db()
    seed_accounts(DEFAULT_ACCOUNTS)
    migrate_fakeids_from_config()

    if args.add_account:
        cmd_add_account(args.add_account, args.color, args.start_date, args.max_pages)
    else:
        cmd_run(args.start_date, args.max_pages)
