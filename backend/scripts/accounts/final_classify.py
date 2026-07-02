"""
最终精分类：利用爬取结果 + 人工判断，整理最终分类表。
"""
import json
import os
import sys
import io

if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# ── 加载爬取结果 ──
path = os.path.join(os.path.dirname(__file__), 'fudan_accounts_reclassified.json')
with open(path, 'r', encoding='utf-8') as f:
    data = json.load(f)

# 建立 verify 映射
verify_map = {u['name']: u.get('verify', {}) for u in data.get('uncertain', [])}

# 加载所有原始账号
raw_path = os.path.join(os.path.dirname(__file__), 'fudan_accounts_cleaned.json')
with open(raw_path, 'r', encoding='utf-8') as f:
    raw = json.load(f)
all_acc = {a['name']: a for a in raw['approved'] + raw['manual_review']}

# ── 最终分类（人工调优） ──

# 建议排除的
EXCLUDE = {
    '卿云': '个人诗歌号，非复旦官方/组织',
    '复二代': '暂无文章，疑似废弃',
    '复日': '暂无文章，疑似废弃',
    '复日青菽': '文学作品号，非复旦官方/组织',
    '日月光华': '仅发布图片，内容不明，建议排除',
    '复旦中山社工志愿服务': '中山医院相关',
}

# 重新定义分类
FINAL_CATS = {
    '学院/系/研究院': [
        '复旦大学微电子学院', '复旦大学管理学院', '复旦大学脑科学研究院',
        '复旦大学艺术研究院', '复旦大学国际问题研究院', '复旦大学日本研究中心',
        '复旦大学分子考古实验室', '复旦大学心理研究中心',
        '复旦大学创新与数字经济研究院', 'FDU科技伦理与人类未来研究院',
        '复旦国际文化交流学院', '复旦终身教育学院',
        '智能机器人与先进制造创新学院', '集成电路与微纳电子创新学院',
        'FudanUCityUDBA',  # 城大-复旦DBA项目
        '复旦管院本硕博教育中心',  # 管院下属教育中心
    ],

    '学校部门/直属单位': [
        '复旦信息办', '复旦总务', '复旦党建1925', '复旦学生党建',
        '复旦大学体育教学部', '复旦大学研究生教育', '复旦大学终身教育',
        '复旦大学艺术教育中心', '复旦大学财务与国资处', '复旦大学法庭科学',
        'Fudan University',  # 学校官方英文号
        '渝见复旦',  # 重庆招生组
    ],

    '学生组织/社团': [
        'FUSSA复旦新加坡学生会', '复旦人周报', '复旦团委国际青年交流中心',
        '复旦团委实践', '复旦团委校园文化中心', '复旦团委青志',
        '复旦大学团委学生艺术团', '复旦大学学生会枫林校区办公室',
        '复旦大学广播台', '复旦大数据团委学生会',
        '复旦学生舞蹈团', '复旦英语辩论与演说', '复旦音乐剧社',
        'FDU舆图社', '公共艺术课堂', '复旦国护',
        '复旦文理学社', '复旦科幻协会', '复梦模联FDU',
        '复旦大学演讲与口才协会', '复旦大学爱和猫协', '复旦大学登山探险协会',
        '复旦空协',  # 空手道协会
        '复旦iJob协会',  # 就业协会
        '复旦攀岩',  # 攀岩社团
        '复旦艺术体育表演队',  # 艺术表演社团
        '复小研',  # 研究生会/研究生公众号
        '复旦观远',  # 管院学生代表大会
        '复旦科创STI',  # 学生科创组织
        '复旦红石榴社',  # 学生社团（民族团结）
    ],

    '信息系统/服务平台': [
        'iLecture复旦讲座系统',
        '志愿服务信息系统',
        '复旦e学',  # e-learning平台
        'FDU保研助手',  # 保研信息平台
    ],

    '校友与职业发展': [
        '复旦国金校友会', '上海复旦大学校友会', '上海复旦大学校友会服务平台',
        '深圳市复旦大学校友会', '复旦大学虹桥全球校友科创中心',
        '复旦管院校友中心', '复旦校友服务平台',
        '复旦基层就业', '复旦就业', '复旦实习就业信息平台',
        '复旦管院职业发展中心CDO',
        '复旦MBA科技创新俱乐部',  # MBA校友创新
        '复旦科创',  # 科创孵化/校友创业
        '复旦管院科创',  # 管院科创企业家营
        '复旦管院科创平台',  # 管院科创服务
        'FDiCareer',  # 职业发展信息
        'i法复旦人',  # 法学院校友
    ],

    '媒体与出版': [
        '复旦大学出版社', '复旦学报', '复旦学报自然科学版',
        '复旦大学复旦学报医学版', '复旦青年', 'YOUNG FUDAN',
        '复旦记忆', '旦复旦的校史',
        '东方学刊FDU',  # 东方学研究院学术期刊
    ],

    '学术与学科': [
        '复旦学术', '复旦新学术', '复旦讲座', '复旦枫林讲座',
        '复旦FDUROP', 'FDUMath', 'FudanLogic',
        '复旦中国周边研究', '复旦人类学', '复旦社会学',
        '复旦比较政治', '复旦商业知识',
        '复旦哲学青年', '复旦外文青年', '复旦心理人',
        '复旦信院人', '复旦信院学生', '复旦芯青年',
        '复旦医学生', 'FDU医小生',
        '复旦洋葱青年',
        '复旦mlis',  # 图情档学科
        '经生经视',  # 经济学院学术
        '史迹 FudanCHT',  # 历史学科学术推送
        '古文字微刊',  # 出土文献与古文字
        'Psych Medicine 复旦心理医学',  # 心理医学学术
    ],

    '志愿公益': [
        '复旦阳光百合志愿服务队', '旦复旦兮TECC', '烛心社',
    ],

    '图书馆/博物馆': [
        '复旦大学图书馆医科馆', '复旦大学图书馆微服务',
        '复旦大学博物馆', '复旦管院图书馆',
    ],

    '国际交流': [
        '复旦大学国际合作交流', '复旦大学奥地利中心',
        '复旦留学生生存指南',
    ],

    '勤工助学/学生服务': [
        '復旦家教部',
    ],
}

# ── 检查完整性 ──
classified = set()
for cat, names in FINAL_CATS.items():
    classified.update(names)

exclude_set = set(EXCLUDE.keys())
all_names = set(a['name'] for a in raw['approved'] + raw['manual_review'])
missing = all_names - classified - exclude_set

if missing:
    print(f'[WARNING] 以下账号未分类: {missing}')

# ── 输出 ──
print(f'{"=" * 70}')
print(f'最终分类结果 — 复旦公众号候选列表')
print(f'{"=" * 70}')

total = 0
for cat, names in FINAL_CATS.items():
    total += len(names)
    print(f'\n【{cat}】({len(names)} 个)')
    print('-' * 60)
    for name in names:
        acc = all_acc.get(name, {})
        svc = '服务号' if acc.get('service_type', 1) == 2 else '订阅号'
        fakeid = acc.get('fakeid', '')
        note = ''
        if name in verify_map:
            v = verify_map[name]
            if v.get('title'):
                note = f'  ← {v["date"]} {v["title"][:30]}'
        print(f'  {name:<35} {svc:<6} {fakeid}{note}')

print(f'\n【建议排除】({len(EXCLUDE)} 个)')
print('-' * 60)
for name, reason in EXCLUDE.items():
    note = ''
    if name in verify_map:
        v = verify_map[name]
        if v.get('title'):
            note = f' ← {v["title"][:40]}'
        elif v.get('empty'):
            note = ' ← 暂无文章'
    print(f'  [X] {name:<35} {reason}{note}')

print(f'\n{"=" * 70}')
print(f'统计:')
print(f'  候选加入: {total} 个 ({len(FINAL_CATS)} 个分类)')
print(f'  建议排除: {len(EXCLUDE)} 个')
print(f'  总计: {total + len(EXCLUDE)} 个')
print(f'{"=" * 70}')

# ── 保存最终分类 ──
out = {
    'categories': {
        cat: [{'name': name, 'fakeid': all_acc[name]['fakeid'],
               'service_type': all_acc[name].get('service_type', 1)}
              for name in names]
        for cat, names in FINAL_CATS.items()
    },
    'exclude': {
        name: reason for name, reason in EXCLUDE.items()
    }
}
out_path = os.path.join(os.path.dirname(__file__), 'fudan_accounts_final.json')
with open(out_path, 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(f'\n最终分类已保存: {out_path}')
