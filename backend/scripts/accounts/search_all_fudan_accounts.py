"""
批量搜索所有复旦相关微信公众号（通过 searchbiz API）。
用法：python backend/search_all_fudan_accounts.py
"""

import json
import os
import sys
import time
import requests

# Windows 下设置 UTF-8 输出
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'core'))
from wechat_api_spider import _load_config, _build_headers, API_SEARCH_FAKEID

# 医院关键词（排除附属医院）
HOSPITAL_KEYWORDS = [
    '医院', '门诊', '卫生院', '诊所', '医疗中心', '保健院',
    '中山', '华山', '肿瘤', '儿科', '妇产科', '五官科',
    '金山', '浦东', '闵行', '静安', '徐汇',
    '上海市公共卫生临床中心',
]

# 中小学关键词（排除附属中小学）
SCHOOL_KEYWORDS = [
    '中学', '小学', '初中', '高中', '附中', '附小',
    '幼儿园', '托儿所', '九年一贯制',
    '复旦二附', '复旦万科', '兰生复旦', '复旦五浦汇',
    '青浦', '徐汇实验',
]

# 明显不相关的排除关键词
NON_FDU_KEYWORDS = [
    '清华', '北大', '浙大', '交大', '上海交大', '同济',
    '公司', '企业', '集团', '有限', '贸易', '科技',
]


def is_fdu_hospital(name: str) -> bool:
    """判断是否为附属医院"""
    for kw in HOSPITAL_KEYWORDS:
        if kw in name:
            return True
    return False


def is_fdu_school(name: str) -> bool:
    """判断是否为附属中小学"""
    for kw in SCHOOL_KEYWORDS:
        if kw in name:
            return True
    return False


def is_non_fdu(name: str) -> bool:
    """判断是否明显不相关"""
    for kw in NON_FDU_KEYWORDS:
        if kw in name:
            return True
    return False


def search_all_fudan(config: dict) -> list:
    """分页搜索所有复旦相关公众号"""
    token = config['token']
    headers = _build_headers(config)
    all_accounts = []
    seen_fakeids = set()

    begin = 0
    count = 20  # 每页最多20个
    max_pages = 30  # 最多搜600个
    total_results = None

    for page in range(max_pages):
        params = {
            'action': 'search_biz',
            'begin': str(begin),
            'count': str(count),
            'query': '复旦',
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
                print(f'  第 {page + 1} 页 API 返回错误，停止翻页')
                break

            if total_results is None:
                total_results = data.get('total', 0)
                print(f'  共计 {total_results} 个搜索结果')

            biz_list = data.get('list', [])
            if not biz_list:
                print(f'  第 {page + 1} 页无结果，停止翻页')
                break

            for item in biz_list:
                fakeid = item.get('fakeid', '')
                nickname = item.get('nickname', '')
                service_type = item.get('service_type', 0)
                if fakeid and fakeid not in seen_fakeids:
                    seen_fakeids.add(fakeid)
                    all_accounts.append({
                        'nickname': nickname,
                        'fakeid': fakeid,
                        'service_type': service_type,
                        'round_head_img': item.get('round_head_img', ''),
                    })

            print(f'  第 {page + 1} 页: begin={begin}, 获取 {len(biz_list)} 条, '
                  f'累计 {len(all_accounts)} 个不重复账号')

            # 如果本页结果数 < count，说明已到末尾
            if len(biz_list) < count:
                print('  已到达搜索结果末尾')
                break

            begin += count
            time.sleep(1.5)  # 频率控制

        except requests.RequestException as e:
            print(f'  第 {page + 1} 页请求失败：{e}')
            break
        except (json.JSONDecodeError, KeyError) as e:
            print(f'  第 {page + 1} 页解析失败：{e}')
            break

    return all_accounts


def classify_account(name: str) -> str:
    """自动分类"""
    name_lower = name.lower()

    # 学生组织/社团
    if any(kw in name for kw in ['学生会', '团委', '社团', '团学联', '研究生会',
                                   '艺术团', '辩论', '合唱', '舞蹈', '剧社',
                                   '志愿者', '青志', '青年', '校园媒体',
                                   '周报', '广播', '电视台']):
        return '学生组织/社团'
    if any(kw in name for kw in ['团委', '青志', '实践部', '团组', '团校']):
        return '学生组织/社团'

    # 书院
    if '书院' in name:
        return '书院'

    # 学院/系/研究院
    if any(kw in name for kw in ['学院', '系', '研究院', '研究所', '研究中心',
                                   '实验室', '中心']):
        return '学院/系/研究院'

    # 学校部门/单位
    if any(kw in name for kw in ['大学', '招生', '教务', '图书馆', '保卫',
                                   '总务', '信息办', '资助', '就业', '生涯',
                                   '校友', '人事', '财务', '后勤', '校医院',
                                   '心理健康', '学生发展', '通识', '课程',
                                   '国际', '留学', '外事', '党建', '党校',
                                   '出版社', '学报', '博物馆', '档案馆',
                                   '体育', '场馆', '网络', '信息中心']):
        return '学校部门/单位'

    # 学术/学科平台
    if any(kw in name for kw in ['通识', '人文', '学术', '科研', '讲座',
                                   '论坛', '学科']):
        return '学术/学科平台'

    return '其他'


def main():
    config = _load_config()
    if not config or not config.get('token') or not config.get('cookie'):
        print('错误：wechat_config.json 中缺少 token 或 cookie')
        return

    print('=' * 70)
    print('批量搜索复旦相关微信公众号')
    print('=' * 70)

    all_accounts = search_all_fudan(config)

    print(f'\n共搜索到 {len(all_accounts)} 个不重复公众号\n')

    # ── 分类与筛选 ──
    existing_fakeids = set(v for v in config.get('fakeid_map', {}).values() if v)

    excluded_hospital = []
    excluded_school = []
    excluded_other = []
    already_tracked = []
    new_candidates = []

    for acc in all_accounts:
        name = acc['nickname']

        # 排除附属医院
        if is_fdu_hospital(name):
            excluded_hospital.append(acc)
            continue

        # 排除附属中小学
        if is_fdu_school(name):
            excluded_school.append(acc)
            continue

        # 排除明显不相关的
        if is_non_fdu(name):
            excluded_other.append(acc)
            continue

        # 分类
        acc['category'] = classify_account(name)

        # 是否已在跟踪列表
        if acc['fakeid'] in existing_fakeids:
            already_tracked.append(acc)
        else:
            new_candidates.append(acc)

    # ── 输出表格 ──
    existing_map = config.get('fakeid_map', {})

    def print_table(accounts, title, show_status=True):
        if not accounts:
            print(f'\n{title}: (无)\n')
            return

        print(f'\n{"─" * 70}')
        print(f'{title} ({len(accounts)} 个)')
        print(f'{"─" * 70}')

        # 按分类排序
        accounts.sort(key=lambda x: (x.get('category', '其他'), x['nickname']))

        # 表头
        header = f'{"序号":>4}  {"公众号名称":<28} {"分类":<16} {"类型":<6} {"状态":<10} {"fakeid"}'
        print(header)
        print('-' * len(header.expandtabs()))

        for i, acc in enumerate(accounts, 1):
            name = acc['nickname']
            cat = acc.get('category', '其他')
            svc = '服务号' if acc['service_type'] == 1 else '订阅号'

            # 状态
            if not show_status:
                status = ''
            elif acc['fakeid'] in existing_map:
                config_name = [k for k, v in existing_map.items() if v == acc['fakeid']]
                if config_name and config_name[0] == name:
                    status = '[OK] 已跟踪'
                else:
                    status = f'[~] 别名({config_name[0] if config_name else "?"})'
            else:
                status = '[--] 未跟踪'

            print(f'{i:>4}  {name:<28} {cat:<16} {svc:<6} {status:<10} {acc["fakeid"]}')

    # 输出各个类别
    print_table(already_tracked, '【A】已在跟踪列表')
    print_table(new_candidates, '【B】新候选（待审核）', show_status=False)

    print(f'\n{"─" * 70}')
    print(f'【X】已自动排除')
    print(f'{"─" * 70}')
    print(f'  附属医院: {len(excluded_hospital)} 个')
    for acc in excluded_hospital:
        print(f'    [X] {acc["nickname"]}')
    print(f'  附属中小学: {len(excluded_school)} 个')
    for acc in excluded_school:
        print(f'    [X] {acc["nickname"]}')
    print(f'  其他不相关: {len(excluded_other)} 个')
    for acc in excluded_other:
        print(f'    [X] {acc["nickname"]}')

    # ── 汇总统计 ──
    print(f'\n{"=" * 70}')
    print(f'统计汇总')
    print(f'{"=" * 70}')
    print(f'  搜索结果总数:       {len(all_accounts)}')
    print(f'  已跟踪:             {len(already_tracked)}')
    print(f'  新候选:             {len(new_candidates)}')
    print(f'  已排除 - 附属医院:  {len(excluded_hospital)}')
    print(f'  已排除 - 附属中小学: {len(excluded_school)}')
    print(f'  已排除 - 其他:      {len(excluded_other)}')

    # ── 生成可导入的 JSON ──
    output = {
        'already_tracked': [{'name': a['nickname'], 'fakeid': a['fakeid'],
                              'category': a['category']} for a in already_tracked],
        'new_candidates': [{'name': a['nickname'], 'fakeid': a['fakeid'],
                             'category': a['category']} for a in new_candidates],
        'excluded_hospitals': [a['nickname'] for a in excluded_hospital],
        'excluded_schools': [a['nickname'] for a in excluded_school],
        'excluded_others': [a['nickname'] for a in excluded_other],
    }

    output_path = os.path.join(os.path.dirname(__file__), 'fudan_accounts_search_result.json')
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f'\n结果已保存到: {output_path}')
    print('\n请审核【B】列表，确认要加入跟踪的公众号后告诉我。')


if __name__ == '__main__':
    main()
