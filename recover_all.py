"""
完整恢复：从 fudan_accounts_final.json + wechat_config.json 恢复全部账号
1. 注册所有账号到 DB（含新分类）
2. 从 wechat_config.json 同步所有 fakeid（含原有账号）
3. 统一分类名
4. 导出 events.json
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend', 'core'))
from db import init_db, add_account
import json

# 颜色映射（与 db.py._auto_category() 短名保持一致）
CATEGORY_COLORS = {
    '学院': '#2563EB',
    '学校部门单位': '#059669',
    '学生组织': '#D97706',
    '书院': '#06B6D4',
}

init_db()

# ===== Step 1: 从 final JSON 批量注册新账号 =====
FINAL_PATH = os.path.join(os.path.dirname(__file__), 'backend', 'fudan_accounts_final.json')
with open(FINAL_PATH, 'r', encoding='utf-8') as f:
    data = json.load(f)

added = 0
for cat_name, accounts in data['categories'].items():
    color = CATEGORY_COLORS.get(cat_name, '#3B82F6')
    for acc in accounts:
        add_account(acc['name'], color, acc.get('fakeid', ''), category=cat_name)
        added += 1

print(f'[Step 1] 已注册 {added} 个新账号')

# ===== Step 2: 从 wechat_config.json 迁移 fakeid（覆盖旧账号） =====
CONFIG_PATH = os.path.join(os.path.dirname(__file__), 'backend', 'wechat_config.json')
with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
    config = json.load(f)
fakeid_map = config.get('fakeid_map', {})

from db import set_account_fakeid

updated = 0
for name, fakeid in fakeid_map.items():
    if name == '__test_ignore__':
        continue
    set_account_fakeid(name, fakeid)
    updated += 1
print(f'[Step 2] 从配置迁移 {updated} 个 fakeid')

# ===== Step 3: 验证分类一致性 =====
# （不再需要转换，因为 Step 1 已使用与 db.py 一致的短名）
from db import get_accounts
accounts = get_accounts(enabled_only=False)
total = len(accounts)
cat_counts = {}
for a in accounts:
    c = a.get('category') or ''
    cat_counts[c] = cat_counts.get(c, 0) + 1
print(f'\n[Step 3] 总计 {total} 个账号:')
for cat, cnt in sorted(cat_counts.items(), key=lambda x: -x[1]):
    print(f'  [{cat}]: {cnt}')

# ===== Step 4: 导出前端 JSON =====
from db import export_to_json
output_path = os.path.join(os.path.dirname(__file__), 'frontend', 'events.json')
export_to_json(output_path, min_date='2020-01-01')

# 最终验证
with open(output_path, 'r', encoding='utf-8') as f:
    d = json.load(f)
print(f'\n[Done] 前端 events.json: {len(d["accounts"])} 账号, {len(d["events"])} 事件')
