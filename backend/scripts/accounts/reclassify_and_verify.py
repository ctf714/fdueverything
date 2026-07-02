"""
重新分类所有候选账号，对模糊账号抓取最近一篇文章来确认身份。
"""
import json
import os
import sys
import io
import time
import random
import requests

if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'core'))
from wechat_api_spider import _load_config, _build_headers, API_APPMSG

# ── 新分类体系 ──
CATEGORIES = {
    '学院/系/研究院': [],
    '学校部门/直属单位': [],
    '学生组织/社团': [],
    '信息系统/服务平台': [],
    '校友与职业发展': [],
    '媒体与出版': [],
    '学术与学科': [],
    '志愿公益': [],
    '图书馆/博物馆': [],
    '国际交流': [],
    '体育与艺术': [],
    '勤工助学/学生服务': [],
}


def crawl_one_article(fakeid: str, config: dict) -> dict:
    """抓取一个公众号最近一篇文章，返回 {title, digest, url, date}"""
    token = config.get('token', '')
    headers = _build_headers(config)
    params = {
        'action': 'list_ex',
        'begin': '0',
        'count': '1',
        'fakeid': fakeid,
        'type': '9',
        'token': token,
        'lang': 'zh_CN',
        'f': 'json',
        'ajax': '1',
    }
    try:
        resp = requests.get(API_APPMSG, params=params, headers=headers, timeout=15)
        data = resp.json()
        if data.get('base_resp', {}).get('err_msg') != 'ok':
            return {'error': data.get('base_resp', {}).get('err_msg', 'unknown')}
        msg_list = data.get('app_msg_list', [])
        if not msg_list:
            return {'empty': True, 'note': '暂无文章'}
        item = msg_list[0]
        from datetime import datetime
        ts = item.get('update_time', 0)
        pub = datetime.fromtimestamp(ts).strftime('%Y-%m-%d') if ts else ''
        return {
            'title': item.get('title', ''),
            'digest': item.get('digest', ''),
            'url': item.get('link', ''),
            'date': pub,
        }
    except Exception as e:
        return {'error': str(e)}


def classify_account(name: str) -> str:
    """根据名称和内容重新分类"""
    # 信息系统/服务平台
    if any(kw in name for kw in ['系统', '平台', '信息办', 'e学']):
        return '信息系统/服务平台'
    if name in ['iLecture复旦讲座系统', '志愿服务信息系统', 'FDU保研助手', '复旦e学']:
        return '信息系统/服务平台'

    # 图书馆/博物馆
    if any(kw in name for kw in ['图书馆', '博物馆', '医科馆', '微服务']):
        if '管院' in name:
            return '学校部门/直属单位'
        return '图书馆/博物馆'

    # 媒体与出版
    if any(kw in name for kw in ['学报', '出版社', '周报', '广播台', '广播', '媒体',
                                   '校史']):
        return '媒体与出版'
    if name in ['复旦人周报', '复旦大学广播台', '复旦青年', 'YOUNG FUDAN',
                '旦复旦的校史', '复旦记忆']:
        return '媒体与出版'

    # 校友与职业发展
    if any(kw in name for kw in ['校友', '就业', '实习', '生涯', '基层就业',
                                   '职业发展']):
        return '校友与职业发展'

    # 国际交流
    if any(kw in name for kw in ['国际', '留学', '外国', '奥地利', '新加坡',
                                   '交流']):
        if any(kw in name for kw in ['学院']):
            return '学院/系/研究院'
        return '国际交流'

    # 志愿公益
    if any(kw in name for kw in ['志愿', '公益', '支教', '烛心', 'TECC',
                                   '红石榴']):
        return '志愿公益'

    # 体育与艺术
    if any(kw in name for kw in ['体育', '艺术团', '舞蹈', '音乐', '合唱', '表演',
                                   '攀岩', '空手道', '艺术教育']):
        return '体育与艺术'

    # 勤工助学/学生服务
    if any(kw in name for kw in ['家教', '勤工']):
        return '勤工助学/学生服务'

    # 学院/系/研究院
    if any(kw in name for kw in ['学院', '研究院', '研究中心', '实验室',
                                   '研究所', '创新与数字']):
        return '学院/系/研究院'
    if name in ['智能机器人与先进制造创新学院', '集成电路与微纳电子创新学院',
                '复旦终身教育学院']:
        return '学院/系/研究院'

    # 学生组织/社团
    if any(kw in name for kw in ['学生会', '团委', '社团', '协会', '辩论',
                                   '演说', '模联', '国护', '舆图', '科幻',
                                   '文理', '剧社', '周报']):
        return '学生组织/社团'
    if name in ['复旦大学演讲与口才协会', '复旦大学爱和猫协', '复旦大学登山探险协会',
                '复旦艺术体育表演队', '复旦空协', '复旦iJob协会',
                '公共艺术课堂', '复旦音乐剧社', '复旦学生舞蹈团',
                '复旦英语辩论与演说', '复旦攀岩', '复旦科幻协会',
                '复旦文理学社', '复梦模联FDU', '复旦国护', 'FDU舆图社',
                '复旦红石榴社', 'FUSSA复旦新加坡学生会',
                '复旦大数据团委学生会', '复旦大学团委学生艺术团',
                '复旦大学学生会枫林校区办公室', '复旦团委实践',
                '复旦团委青志', '复旦团委校园文化中心',
                '复旦团委国际青年交流中心', '复旦大学广播台']:
        return '学生组织/社团'

    # 学术与学科 (各院系学生/学术公众号)
    if any(kw in name for kw in ['青年', '学生', '医学生', '医小生',
                                   '学术', '讲座', 'FDUROP', 'MLIS',
                                   '人类学', '社会学', '哲学', '心理',
                                   '比较政治', '周边研究', '外文',
                                   '信院', '芯', '数学', 'Logic',
                                   '逻辑', '经济', '商学']):
        return '学术与学科'

    # 学校部门/直属单位 (公共服务部门)
    if any(kw in name for kw in ['大学', '研究生教育', '终身教育', '教务处',
                                   '总务', '党建', '财务', '国资', '法庭',
                                   '体育教学', '人事', '招生']):
        return '学校部门/直属单位'

    return '待确认'


UNCERTAIN_ACCOUNTS = [
    'FDiCareer',
    'Psych Medicine 复旦心理医学',
    '史迹 FudanCHT',
    '复旦洋葱青年',
    '复旦观远',
    '复旦记忆',
    '复旦商业知识',
    '复旦新学术',
    '复旦科创',
    '复旦科创STI',
    'FudanUCityUDBA',
    '复旦mlis',
    '复旦管院科创',
    '复旦管院科创平台',
    '复旦管院本硕博教育中心',
    '复旦MBA科技创新俱乐部',
    '复日',
    '复日青菽',
    '旦复旦的校史',
    '卿云',
    '复旦e学',
    'YOUNG FUDAN',
    '复旦学术',
    '复旦讲座',
    '复旦枫林讲座',
    '复旦FDUROP',
    '复旦医学生',
    'FDU医小生',
    '复旦信院人',
    '复旦信院学生',
    '复旦芯青年',
    '复旦哲学青年',
    '复旦外文青年',
    '复旦心理人',
    '复旦比较政治',
    '复旦社会学',
    '复旦人类学',
    '复旦中国周边研究',
    'FudanLogic',
    'FDUMath',
    '复旦记者',
]


def main():
    config = _load_config()
    if not config or not config.get('token') or not config.get('cookie'):
        print('错误：缺少 token/cookie')
        return

    # 加载已有数据
    path = os.path.join(os.path.dirname(__file__), 'fudan_accounts_cleaned.json')
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    all_accounts = data['approved'] + data['manual_review']
    # 建立 fakeid -> name 映射
    fakeid_map = {a['fakeid']: a['name'] for a in all_accounts}

    # ── 第一步：重新分类 ──
    print('=' * 70)
    print('Step 1: 重新分类所有 131 个候选账号')
    print('=' * 70)

    recategorized = {cat: [] for cat in CATEGORIES}
    uncertain = []
    excluded_manual = []

    for acc in all_accounts:
        name = acc['name']
        new_cat = classify_account(name)

        # 手动排除：中山医院
        if '中山' in name and '志愿' in name:
            excluded_manual.append(acc)
            continue

        if new_cat == '待确认':
            uncertain.append(acc)
        else:
            recategorized[new_cat].append(acc)

    # ── 第二步：对不确定的账号抓取文章 ──
    print(f'\n{"=" * 70}')
    print(f'Step 2: 抓取 {len(uncertain)} 个不确定账号的最近文章来确认身份')
    print(f'{"=" * 70}')

    verify_results = {}
    for i, acc in enumerate(uncertain):
        name = acc['name']
        fakeid = acc['fakeid']
        print(f'  [{i+1}/{len(uncertain)}] 抓取: {name} ...')
        result = crawl_one_article(fakeid, config)
        verify_results[name] = result
        if 'error' in result:
            print(f'    [ERROR] {result["error"]}')
        elif 'empty' in result:
            print(f'    [EMPTY] {result["note"]}')
        else:
            print(f'    标题: {result["title"][:60]}')
            print(f'    摘要: {result["digest"][:80] if result["digest"] else "(无)"}')
            print(f'    日期: {result["date"]}')
        time.sleep(0.5 + random.uniform(0, 1))

    # ── 第三步：输出重新分类后的完整表格 ──
    print(f'\n\n{"=" * 70}')
    print('最终分类结果')
    print('=' * 70)

    for cat, accounts in recategorized.items():
        if not accounts:
            continue
        print(f'\n【{cat}】({len(accounts)} 个)')
        print('-' * 50)
        for acc in accounts:
            svc = '服务号' if acc.get('service_type', 1) == 2 else '订阅号'
            print(f'  {acc["name"]:<35} {svc}  {acc["fakeid"]}')

    if uncertain:
        print(f'\n【待确认 - 需人工判断】({len(uncertain)} 个)')
        print('-' * 50)
        for acc in uncertain:
            name = acc['name']
            info = verify_results.get(name, {})
            print(f'\n  名称: {name}')
            if 'title' in info:
                print(f'  最近文章: {info["title"]}')
                if info.get('digest'):
                    print(f'  摘要: {info["digest"]}')
                if info.get('date'):
                    print(f'  日期: {info["date"]}')
            elif 'error' in info:
                print(f'  错误: {info["error"]}')
            elif 'empty' in info:
                print(f'  状态: 暂无文章')

    if excluded_manual:
        print(f'\n【建议排除】({len(excluded_manual)} 个)')
        print('-' * 50)
        for acc in excluded_manual:
            print(f'  [X] {acc["name"]} - 中山医院相关')

    # 统计
    total = sum(len(v) for v in recategorized.values())
    print(f'\n{"=" * 70}')
    print(f'统计: 分类完成 {total} 个 | 待确认 {len(uncertain)} 个 | 建议排除 {len(excluded_manual)} 个')
    print(f'=' * 70)

    # ── 保存结果 ──
    output = {
        'categories': {cat: [{'name': a['name'], 'fakeid': a['fakeid'],
                              'service_type': a.get('service_type', 1)}
                             for a in accounts]
                       for cat, accounts in recategorized.items() if accounts},
        'uncertain': [{'name': a['name'], 'fakeid': a['fakeid'],
                       'verify': verify_results.get(a['name'], {})}
                      for a in uncertain],
        'excluded_manual': [a['name'] for a in excluded_manual],
    }
    out_path = os.path.join(os.path.dirname(__file__), 'fudan_accounts_reclassified.json')
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f'\n分类结果已保存: {out_path}')


if __name__ == '__main__':
    main()
