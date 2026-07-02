"""
多关键词批量搜索复旦相关公众号，扩大覆盖面。
"""
import json
import os
import sys
import time
import requests
import io

if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'core'))
from wechat_api_spider import _load_config, _build_headers, API_SEARCH_FAKEID

# 搜索关键词列表
SEARCH_QUERIES = [
    '复旦',
    '复旦大学',
    'FDU',
    '复旦学院',
    '复旦书院',
    '复旦团委',
    '复旦学生会',
    '复旦研究生',
    '复旦校友',
    '复旦招生',
    '复旦学术',
    '复旦讲座',
    '复旦社团',
    '复旦志愿者',
    '复旦就业',
    '复旦艺术',
    '复旦体育',
    '复旦心理',
    '复旦科创',
    '复旦国际',
    '复旦留学生',
    '复旦继续教育',
    '复旦图书馆',
    '复旦校史',
    '复旦党建',
    '复日',
    '日月光华',
    '卿云',
    '复旦青年',
    '复旦周报',
    '复旦广播',
    '复旦电视台',
    '复旦杂志',
    '复旦学报',
    '复旦出版社',
    '复二代',
    'fudan',
    'fdu',
]

# ── 过滤规则 ──
HOSPITAL_KW = ['医院', '门诊', '卫生院', '诊所', '保健院', '医疗中心',
               '附属肿瘤', '附属眼耳', '附属金山', '附属华山', '附属儿科',
               '妇产科', '附属中山', '公共卫生临床', '上海市第五',
               '附属妇产', '附属口腔']

SCHOOL_KW = ['中学', '小学', '初中', '高中', '附中', '附小',
             '幼儿园', '托儿所', '九年', '复旦二附', '复旦万科',
             '兰生复旦', '复旦五浦汇', '青浦分校']

NON_FDU_KW = ['公司', '企业', '集团', '贸易', '科技有限',
              '清华', '北大', '浙大', '交大', '同济',
              '药店', '药房', '美容', '房产']


def is_hospital(name): return any(kw in name for kw in HOSPITAL_KW)
def is_school(name): return any(kw in name for kw in SCHOOL_KW)
def is_non_fdu(name): return any(kw in name for kw in NON_FDU_KW)


def classify(name):
    if any(kw in name for kw in ['学生会', '社团', '艺术团', '辩论', '合唱',
                                   '舞蹈', '剧社', '志愿者', '青志', '周报',
                                   '广播', '电视台', '校园媒体']):
        return '学生组织/社团'
    if '团委' in name or '团学联' in name or '研究生会' in name:
        return '学生组织/社团'
    if '书院' in name:
        return '书院'
    if any(kw in name for kw in ['学院', '系', '研究院', '研究所',
                                   '研究中心', '实验室']):
        return '学院/系/研究院'
    if any(kw in name for kw in ['大学', '招生', '教务', '图书馆', '保卫',
                                   '总务', '信息办', '资助', '就业', '生涯',
                                   '校友', '人事', '财务', '后勤', '心理健康',
                                   '学生发展', '通识', '国际', '留学', '外事',
                                   '党建', '党校', '出版社', '学报', '博物馆',
                                   '档案馆', '体育', '场馆', '校医院']):
        return '学校部门/单位'
    return '其他'


def main():
    config = _load_config()
    if not config or not config.get('token') or not config.get('cookie'):
        print('错误：缺少 token/cookie')
        return

    token = config['token']
    headers = _build_headers(config)

    # 已跟踪的 fakeid 集合
    existing_fakeids = set(v for v in config.get('fakeid_map', {}).values() if v)
    existing_names = set(config.get('fakeid_map', {}).keys())

    all_accounts = {}  # fakeid -> dict
    excluded = {'hospital': [], 'school': [], 'other': []}

    print('=' * 70)
    print(f'多关键词批量搜索 ({len(SEARCH_QUERIES)} 个关键词)')
    print('=' * 70)

    for qi, query in enumerate(SEARCH_QUERIES):
        new_for_query = 0
        count = 20
        begin = 0

        params = {
            'action': 'search_biz',
            'begin': '0',
            'count': str(count),
            'query': query,
            'token': token,
            'lang': 'zh_CN',
            'f': 'json',
            'ajax': '1',
        }

        try:
            resp = requests.get(API_SEARCH_FAKEID, params=params,
                                headers=headers, timeout=15)
            data = resp.json()

            if data.get('base_resp', {}).get('err_msg') != 'ok':
                print(f'  [{qi+1}/{len(SEARCH_QUERIES)}] "{query}" -> API错误')
                time.sleep(1)
                continue

            total = data.get('total', 0)
            biz_list = data.get('list', [])

            for item in biz_list:
                fakeid = item.get('fakeid', '')
                nickname = item.get('nickname', '')
                if not fakeid or fakeid in all_accounts:
                    continue

                all_accounts[fakeid] = {
                    'nickname': nickname,
                    'fakeid': fakeid,
                    'service_type': item.get('service_type', 0),
                    'round_head_img': item.get('round_head_img', ''),
                }
                new_for_query += 1

            print(f'  [{qi+1}/{len(SEARCH_QUERIES)}] "{query}" -> total={total}, '
                  f'new={new_for_query}, cumulative={len(all_accounts)}')

        except Exception as e:
            print(f'  [{qi+1}/{len(SEARCH_QUERIES)}] "{query}" -> 异常: {e}')

        time.sleep(1)

    # ── 分类与统计 ──
    already_tracked = []
    new_candidates = []

    for fakeid, acc in all_accounts.items():
        name = acc['nickname']
        acc['category'] = classify(name)

        if is_hospital(name):
            excluded['hospital'].append(acc)
        elif is_school(name):
            excluded['school'].append(acc)
        elif is_non_fdu(name):
            excluded['other'].append(acc)
        elif fakeid in existing_fakeids:
            already_tracked.append(acc)
        else:
            new_candidates.append(acc)

    # ── 输出 ──
    already_tracked.sort(key=lambda x: (x['category'], x['nickname']))
    new_candidates.sort(key=lambda x: (x['category'], x['nickname']))

    def print_section(accounts, title):
        if not accounts:
            return
        print(f'\n{"─" * 70}')
        print(f'{title} ({len(accounts)} 个)')
        print(f'{"─" * 70}')
        cats = {}
        for a in accounts:
            cats.setdefault(a['category'], []).append(a)
        for cat, items in sorted(cats.items()):
            print(f'\n  [{cat}]')
            for a in items:
                svc = '服务号' if a['service_type'] == 1 else '订阅号'
                print(f'    {a["nickname"]:<30} {svc:<6} {a["fakeid"]}')

    print_section(already_tracked, '[A] 已在跟踪列表')
    print_section(new_candidates, '[B] 新候选（待你审核）')

    print(f'\n{"─" * 70}')
    print(f'[X] 已自动排除')
    print(f'{"─" * 70}')
    for key, label in [('hospital', '附属医院'), ('school', '附属中小学'), ('other', '其他不相关')]:
        items = excluded[key]
        print(f'  {label}: {len(items)} 个')
        for a in items:
            print(f'    [X] {a["nickname"]}')

    print(f'\n{"=" * 70}')
    print(f'统计: 共 {len(all_accounts)} 个 | '
          f'已跟踪 {len(already_tracked)} | '
          f'新候选 {len(new_candidates)} | '
          f'排除 {sum(len(v) for v in excluded.values())}')
    print(f'{"=" * 70}')

    # ── 保存 JSON ──
    output = {
        'new_candidates': [{'name': a['nickname'], 'fakeid': a['fakeid'],
                             'category': a['category'], 'service_type': a['service_type']}
                           for a in new_candidates],
    }
    path = os.path.join(os.path.dirname(__file__), 'fudan_accounts_candidates.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f'\n新候选名单已保存: {path}')


if __name__ == '__main__':
    main()
