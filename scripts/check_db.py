import sqlite3, os
sys_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'backend', 'core')
import sys; sys.path.insert(0, sys_path)
from db import _connect

conn = _connect()

# 总统计
total = conn.execute('SELECT COUNT(*) as c FROM events').fetchone()[0]
print(f'=== 事件总数: {total} ===')

# 按公众号统计
print('\n--- 按公众号 ---')
rows = conn.execute('SELECT a.name, COUNT(e.id) as cnt FROM events e JOIN accounts a ON e.account_id=a.id GROUP BY a.name ORDER BY cnt DESC').fetchall()
for r in rows:
    print(f'  {r[0]}: {r[1]} 个')

# 按类型
print('\n--- 按事件类型 ---')
rows = conn.execute('SELECT event_type, COUNT(*) as cnt FROM events GROUP BY event_type ORDER BY cnt DESC').fetchall()
for r in rows:
    print(f'  {r[0]}: {r[1]} 个')

# 6月以来
print('\n--- 2026-06-01 之后的事件 (前30条) ---')
rows = conn.execute('''SELECT e.event_date, e.event_type, e.event_title, a.name 
FROM events e JOIN accounts a ON e.account_id=a.id 
WHERE e.event_date >= "2026-06-01" 
ORDER BY e.event_date DESC LIMIT 30''').fetchall()
if not rows:
    print('  (无)')
for r in rows:
    title = r[2][:45] if r[2] else ''
    print(f'  {r[0]} | {r[3]:8s} | {r[1]:16s} | {title}')

# 日期范围
print('\n--- 日期范围 ---')
mn = conn.execute('SELECT MIN(event_date) FROM events').fetchone()[0]
mx = conn.execute('SELECT MAX(event_date) FROM events').fetchone()[0]
print(f'  最早: {mn}  最晚: {mx}')

# 已处理URL数
pcount = conn.execute('SELECT COUNT(*) FROM processed_urls').fetchone()[0]
print(f'\n已处理文章URL: {pcount}')

conn.close()
