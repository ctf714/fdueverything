"""
批量将 fudan_accounts_final.json 中的账号注册到数据库
"""
import os
import sys
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'core'))
from db import init_db, add_account

# 每个分类对应的颜色
CATEGORY_COLORS = {
    '学院/系/研究院': '#2563EB',
    '学校部门/直属单位': '#059669',
    '学生组织/社团': '#D97706',
    '信息系统/服务平台': '#7C3AED',
    '校友与职业发展': '#0891B2',
    '媒体与出版': '#DC2626',
    '学术与学科': '#4F46E5',
    '志愿公益': '#16A34A',
    '图书馆/博物馆': '#9333EA',
    '国际交流': '#0D9488',
    '勤工助学/学生服务': '#EA580C',
}

FINAL_PATH = os.path.join(os.path.dirname(__file__), 'fudan_accounts_final.json')

init_db()

with open(FINAL_PATH, 'r', encoding='utf-8') as f:
    data = json.load(f)

total = 0
added = 0
updated = 0

for cat_name, accounts in data['categories'].items():
    color = CATEGORY_COLORS.get(cat_name, '#3B82F6')
    for acc in accounts:
        name = acc['name']
        fakeid = acc.get('fakeid', '')
        total += 1
        # add_account returns existing record or new record (handles upsert)
        result = add_account(name, color, fakeid, category=cat_name)
        print(f'  [{cat_name}] {name}')
        added += 1

print(f'\n===== 批量注册完成 =====')
print(f'共 {total} 个账号')
