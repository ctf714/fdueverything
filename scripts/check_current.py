"""检查当前数据库中的事件状态"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), 'backend', 'core'))
from db import init_db, get_accounts, get_events

init_db()
accounts = get_accounts(enabled_only=False)
target_names = ['复旦大学', '复旦大学学生会', '复旦剧社', '复旦大学腾飞书院']
targets = [a for a in accounts if a['name'] in target_names]

print('=== 目标账号 ===')
for a in targets:
    print(f'  id={a["id"]}, name={a["name"]}, enabled={a["enabled"]}')

print('\n=== 当前事件数 (6月至今) ===')
for a in targets:
    events = get_events(min_date='2026-06-01', account_id=a['id'])
    print(f'  {a["name"]}: {len(events)} 个事件')
    for e in events[:10]:
        print(f'    {e["event_date"]} | {e["event_type"]} | {e["event_title"][:40]} | via={e["extract_method"]}')
    if len(events) > 10:
        print(f'    ... ({len(events)} total)')
    print()
