"""
重新爬取 4 个目标公众号（6月至今），使用新的 preview 流水线。
运行前后记录事件数，完成后做对比。
"""
import sys
import os
import json
import time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend', 'core'))

from db import init_db, get_accounts, get_events, add_event
from preview_extractor import run_preview_pipeline
from git_sync import sync as git_sync

# 配置
TARGET_NAMES = ['复旦大学', '复旦大学学生会', '复旦剧社', '复旦大学腾飞书院']
MIN_DATE = '2026-06-01'
SKIP_OCR = False  # 设为 True 可跳过 OCR 加速

init_db()

# ── 1. 记录爬取前的事件 ──
print('=' * 60)
print('  【爬取前】事件统计')
print('=' * 60)

accounts = get_accounts(enabled_only=False)
targets = [a for a in accounts if a['name'] in TARGET_NAMES]

before_counts = {}
before_events = {}
for a in targets:
    events = get_events(min_date=MIN_DATE, account_id=a['id'])
    before_counts[a['name']] = len(events)
    before_events[a['name']] = [
        {'date': e['event_date'], 'type': e['event_type'],
         'title': e['event_title'], 'method': e['extract_method']}
        for e in events
    ]
    print(f'  {a["name"]}: {len(events)} 个事件')

# ── 2. 逐个运行 preview pipeline ──
print('\n' + '=' * 60)
print('  开始 Preview 流水线重爬')
print('=' * 60)

for name in TARGET_NAMES:
    print(f'\n>>> 处理: {name}')
    try:
        run_preview_pipeline(
            account_name=name,
            max_articles=0,   # 不限篇数
            skip_ocr=SKIP_OCR,
            max_pages=10,     # 与旧工作流一致
        )
    except Exception as e:
        print(f'[ERROR] {name} 失败: {e}')
    time.sleep(3)

# ── 3. 记录爬取后的事件 ──
print('\n' + '=' * 60)
print('  【爬取后】事件统计')
print('=' * 60)

after_counts = {}
after_events = {}
for a in targets:
    events = get_events(min_date=MIN_DATE, account_id=a['id'])
    after_counts[a['name']] = len(events)
    after_events[a['name']] = [
        {'date': e['event_date'], 'type': e['event_type'],
         'title': e['event_title'], 'method': e['extract_method']}
        for e in events
    ]
    print(f'  {a["name"]}: {len(events)} 个事件')

# ── 4. 对比 ──
print('\n' + '=' * 60)
print('  【对比结果】')
print('=' * 60)

for name in TARGET_NAMES:
    before = before_counts[name]
    after = after_counts[name]
    new_count = after - before
    print(f'\n  {name}: {before} → {after} (+{new_count} 新事件)')

    # 找出新事件（pipeline 提取的）
    before_set = {(e['date'], e['type'], e['title']) for e in before_events[name]}
    new_events = [e for e in after_events[name]
                  if (e['date'], e['type'], e['title']) not in before_set]

    if new_events:
        print(f'    新事件 ({len(new_events)}):')
        for e in new_events[:15]:
            print(f'      {e["date"]} | {e["type"]} | {e["title"][:40]} | via={e["method"]}')
        if len(new_events) > 15:
            print(f'      ... 还有 {len(new_events) - 15} 个')

# ── 5. 导出到前端 ──
from db import export_to_json
export_to_json(
    os.path.join(os.path.dirname(__file__), 'frontend', 'events.json'),
    min_date=MIN_DATE,
)

print('\n[Done] 重爬完成，events.json 已更新')
git_sync()
