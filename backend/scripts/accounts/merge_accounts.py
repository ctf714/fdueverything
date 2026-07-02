"""
将 fudan_accounts_final.json 中的所有账号合并到 wechat_config.json 的 fakeid_map
"""
import json
import os

CONFIG_PATH = os.path.join(os.path.dirname(__file__), 'wechat_config.json')
FINAL_PATH = os.path.join(os.path.dirname(__file__), 'fudan_accounts_final.json')

# 1. 加载现有配置
with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
    config = json.load(f)

# 2. 加载最终分类
with open(FINAL_PATH, 'r', encoding='utf-8') as f:
    final_data = json.load(f)

# 3. 收集所有账号
fakeid_map = config.get('fakeid_map', {})
# 移除测试条目
fakeid_map.pop('__test_ignore__', None)

added = 0
skipped = 0

for cat_name, accounts in final_data['categories'].items():
    for acc in accounts:
        name = acc['name']
        fakeid = acc['fakeid']
        if name in fakeid_map:
            # 已存在，检查 fakeid 是否一致
            if fakeid_map[name] != fakeid:
                print(f'[冲突] {name}: 旧={fakeid_map[name]}, 新={fakeid}, 保留旧的')
            else:
                skipped += 1
        else:
            fakeid_map[name] = fakeid
            added += 1
            print(f'[新增] {name}  ({cat_name})')

# 4. 保存
config['fakeid_map'] = fakeid_map
with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
    json.dump(config, f, ensure_ascii=False, indent=2)

print(f'\n=== 合并完成 ===')
print(f'新增: {added}')
print(f'已存在(跳过): {skipped}')
print(f'总账号数: {len(fakeid_map)}')
