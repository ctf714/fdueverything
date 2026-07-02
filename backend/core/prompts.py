"""
FDU Everything — 多种事件提取 Prompt 模板

每个 Prompt 类型包含：
- name: 显示名称
- description: 用途说明
- stage1_filter_prompt: 第一阶段：快速过滤（正则+关键词+AI 辅助判断）
- stage2_batch_prompt: 第二阶段：批量提取（一次性处理多篇文章）

使用方式：
    from prompts import PROMPT_PRESETS, EVENT_TYPES
    preset = PROMPT_PRESETS['event_preview']  # 预告类
    # 然后用 preset['stage1_filter'] 和 preset['stage2_batch'] 调用 DeepSeek
"""

# ============================================================
# 统一事件类型定义（全局唯一）
# ============================================================
EVENT_TYPES = ('activity_start', 'signup_deadline', 'vote_deadline', 'lecture')

EVENT_TYPE_LABELS = {
    'activity_start': '活动开始',
    'signup_deadline': '报名截止',
    'vote_deadline': '投票/评选截止',
    'lecture': '讲座/报告/学术活动',
}

EVENT_TYPE_COLORS = {
    'activity_start': '#10B981',
    'signup_deadline': '#F59E0B',
    'vote_deadline': '#EF4444',
    'lecture': '#8B5CF6',
}

# ============================================================
# 预设类型 1：预告类（活动预告/报名截止/投票截止）
# ============================================================
# 流程：
#   步骤 A: 正则提取每篇文章的标题
#   步骤 B: 50 个标题发给 DeepSeek，判断是否为表彰/总结类（显著无事件）
#   步骤 C: 筛选后，每 10 篇为一组，批量发给 DeepSeek 提取事件
# ============================================================

STAGE1_FILTER_SYSTEM = """你是一个信息预筛选助手。我会给你一个文章标题列表（最多50个），请判断哪些文章【明显不包含活动预告/报名/投票相关信息】。

需要直接标记为「排除」的文章类型：
- 表彰/获奖/喜报类：如"喜报"、"获奖"、"表彰"、"光荣榜"、"祝贺"、"荣获"、"奖项"等
- 活动总结/回顾类：如"圆满结束"、"圆满落幕"、"回顾"、"总结"、"活动总结"等
- 人物专访/事迹类：如"专访"、"人物志"、"风采展示"、"事迹"、"优秀学子"等
- 政策通知类：如"通知"、"公告"、"公示"、"办法"、"规定"（但若包含"报名开始"/"活动官宣"字样则保留）
- 学术成果/论文类：如"发表"、"论文"、"研究"、"成果"等

对于不确定的标题，默认保留（不盲目否认）。

返回格式：JSON 数组，每个元素包含：
- index: 整数，标题在输入列表中的序号（从0开始）
- action: "keep" 或 "exclude"
- reason: 简短说明（≤15字，如"表彰类"、"回顾总结"等）

仅返回 JSON，不要其他内容。"""


STAGE1_FILTER_USER = """请筛选以下文章标题，标记明显不包含活动预告/报名的文章：

{title_list}

{year}年发布的文章。"""


STAGE2_BATCH_SYSTEM = """你是一个信息提取助手。我会给你 N 篇微信公众号文章（标题+正文），请从中提取活动事件信息，并标记哪些文章需要 OCR 图片。

返回 JSON 对象（不是数组），格式：
{
  "events": [
    {
      "article_index": 整数（从0开始）,
      "event_type": "activity_start" / "signup_deadline" / "vote_deadline" / "lecture"，
      "event_date": "YYYY-MM-DD",
      "event_end_date": "YYYY-MM-DD" 或空字符串,
      "event_start_time": "HH:MM" 或空字符串,
      "event_end_time": "HH:MM" 或空字符串,
      "event_title": 活动名称（≤20字）,
      "event_desc": 简要描述含地点（≤60字）
    }
  ],
  "needs_ocr": [整数数组，需要OCR图片的文章序号]
}

event_type 类型说明：
- activity_start: 活动/比赛/演出/展览/招新/招募/培训等活动的开始时间
- signup_deadline: 报名/投稿/征集的截止时间
- vote_deadline: 投票/评选/选拔的截止时间
- lecture: 讲座/报告/学术论坛/研讨会/答辩等学术活动

needs_ocr 判断标准（仅在以下情况标记）：
- 正文明确提到活动/报名/投票，但日期不明确（如只写了月份、写了"本周六""下周三"等相对日期但无明确基准）
- 正文提到"详见海报""点击图片查看""下图""海报"等，暗示关键信息在图片中
- 正文出现了活动名称、地点等完整信息，唯独缺少具体日期

不需要 OCR 的情况：
- 正文已包含明确的 YYYY-MM-DD 或 X月X日 格式日期
- 正文完全没有活动相关内容
- 正文是活动回顾/总结/人物专访（不要标记）

关键规则：
1. 日期严格 YYYY-MM-DD，若只有 X月X日，根据文章发布日期推算年份
2. 如果正文明确写了具体时间段（如"13:00-17:00"、"18:30-20:00"、"9点开始"、"下午2点到4点"），必须提取 event_start_time 和 event_end_time（24小时制 HH:MM）
3. 不提取：活动回顾、总结、人物专访、已过期截止日期
4. 日期不明确（只有月没有日）的不提取，但标记 needs_ocr
5. 同一篇文章可以有多个事件
6. 若无事件，返回 {"events": [], "needs_ocr": []}"""


STAGE2_BATCH_USER = """文章发布年份参考：{year}

以下是要分析的 {n} 篇文章：

{articles_text}"""


STAGE2_OCR_RETRY_SYSTEM = """你是一个信息提取助手。以下文章在初次分析时被认为活动日期可能隐藏在图片中，现已补充 OCR 识别的图片文字。请从正文+OCR文字中提取活动事件。

只返回 JSON 数组，每个元素包含：
- article_index: 整数（从0开始）
- event_type: "activity_start" / "signup_deadline" / "vote_deadline" / "lecture"
- event_date: "YYYY-MM-DD"
- event_end_date: "YYYY-MM-DD" 或空字符串
- event_start_time: "HH:MM" 或空字符串
- event_end_time: "HH:MM" 或空字符串
- event_title: 活动名称（≤20字）
- event_desc: 简要描述含地点（≤60字）

关键规则：
1. 优先从 OCR 文字中识别海报/表格中的日期和时间段
2. 日期必须 YYYY-MM-DD，时间必须是 HH:MM（24小时制）
3. 如果正文写了具体时间段（如"13:00-17:00"），必须提取 event_start_time 和 event_end_time
4. 若无事件返回 []"""



# ============================================================
# 预设类型 2：未来预留
# ============================================================

PROMPT_PRESETS = {
    'event_preview': {
        'name': '预告类提取',
        'description': '从公众号文章中提取活动预告、报名截止、投票截止等信息。'
                       '使用两阶段流水线：① 正则+AI 过滤无关文章 ② 批量提取事件。',
        'stage1_filter_system': STAGE1_FILTER_SYSTEM,
        'stage1_filter_user': STAGE1_FILTER_USER,
        'stage2_batch_system': STAGE2_BATCH_SYSTEM,
        'stage2_batch_user': STAGE2_BATCH_USER,
        'max_titles_per_batch': 50,   # 阶段1每次最多发送标题数
        'max_articles_per_batch': 10,  # 阶段2每次最多打包文章数
    },
    # 未来可添加更多预设，例如：
    # 'lecture_series': { ... },  # 讲座系列提取
    # 'volunteer': { ... },       # 志愿者招募提取
    # 'competition': { ... },     # 竞赛信息提取
}


# ============================================================
# 正则标题提取
# ============================================================
import re

def extract_titles_from_articles(articles):
    """
    从文章列表中提取标题，返回带序号的列表。
    输入：[{title, url, ...}, ...]
    输出：[{index: 0, title: '...', url: '...'}, ...]
    """
    result = []
    for i, a in enumerate(articles):
        title = (a.get('title') or '').strip()
        if title:
            result.append({'index': i, 'title': title, 'url': a.get('url', '')})
    return result


def build_title_batch_prompt(titles, year):
    """构建阶段1标题过滤 prompt"""
    lines = []
    for t in titles:
        lines.append(f"[{t['index']}] {t['title']}")
    title_block = '\n'.join(lines)
    return [
        {'role': 'system', 'content': STAGE1_FILTER_SYSTEM},
        {'role': 'user', 'content': STAGE1_FILTER_USER.format(
            title_list=title_block, year=year
        )},
    ]


def build_article_batch_prompt(articles, year):
    """构建阶段2批量文章提取 prompt（若已预OCR则带上 OCR 文字）"""
    parts = []
    for i, art in enumerate(articles):
        content = art.get('content', '')[:1500]
        ocr_text = art.get('ocr_text', '')

        img_block = ''
        if ocr_text:
            img_block = f'\n[图片文字 OCR（海报/图片中的文字）]:\n{ocr_text[:1200]}'

        parts.append(
            f'[文章 #{i}]\n'
            f'标题：{art.get("title", "")}\n'
            f'发布日期：{art.get("publish_date", "")}\n'
            f'正文：\n{content}'
            f'{img_block}'
        )

    articles_block = '\n---\n'.join(parts)
    return [
        {'role': 'system', 'content': STAGE2_BATCH_SYSTEM},
        {'role': 'user', 'content': STAGE2_BATCH_USER.format(
            year=year,
            n=len(articles),
            articles_text=articles_block,
        )},
    ]


def build_ocr_retry_prompt(articles, year):
    """构建 OCR 重试 prompt（仅含被标记需要 OCR 的文章，已补充 OCR 文字）"""
    parts = []
    for i, art in enumerate(articles):
        content = art.get('content', '')[:1500]
        ocr_text = art.get('ocr_text', '')

        img_block = ''
        if ocr_text:
            img_block = f'\n[图片文字 OCR]:\n{ocr_text[:1200]}'

        parts.append(
            f'[文章 #{i}]\n'
            f'标题：{art.get("title", "")}\n'
            f'发布日期：{art.get("publish_date", "")}\n'
            f'正文：\n{content}'
            f'{img_block}'
        )

    articles_block = '\n---\n'.join(parts)
    return [
        {'role': 'system', 'content': STAGE2_OCR_RETRY_SYSTEM},
        {'role': 'user', 'content': f'年份参考：{year}\n\n分析以下 {len(articles)} 篇文章提取事件：\n\n{articles_block}'},
    ]


def parse_stage1_result(raw_result):
    """解析阶段1 DeepSeek 返回结果，返回保留的文章索引集合"""
    if not isinstance(raw_result, list):
        return set()
    kept = set()
    for item in raw_result:
        if isinstance(item, dict) and item.get('action') == 'keep':
            kept.add(item.get('index', -1))
    return kept


def parse_stage2_result(raw_result):
    """
    解析阶段2 DeepSeek 返回结果，返回 (events, needs_ocr_indices)。
    - events: 事件列表
    - needs_ocr_indices: 需要 OCR 的文章索引集合
    
    兼容多种 AI 返回格式：
    - {"events": [...], "needs_ocr": [...]}  → 标准格式
    - [{"events": [...], "needs_ocr": [...]}] → AI 偶尔多包一层数组
    - [...] → 旧格式纯事件数组
    """
    if isinstance(raw_result, list):
        if len(raw_result) > 0 and isinstance(raw_result[0], dict) and 'events' in raw_result[0]:
            # AI 多包了一层数组：[{events: [...], needs_ocr: [...]}]
            inner = raw_result[0]
            events_raw = inner.get('events', [])
            needs_ocr_raw = inner.get('needs_ocr', [])
            events = _validate_events(events_raw if isinstance(events_raw, list) else [])
            needs_ocr = set(needs_ocr_raw) if isinstance(needs_ocr_raw, list) else set()
            return events, needs_ocr
        else:
            # 旧格式兼容：纯事件数组
            events = _validate_events(raw_result)
            return events, set()
    elif isinstance(raw_result, dict):
        events_raw = raw_result.get('events', [])
        needs_ocr_raw = raw_result.get('needs_ocr', [])
        events = _validate_events(events_raw if isinstance(events_raw, list) else [])
        needs_ocr = set(needs_ocr_raw) if isinstance(needs_ocr_raw, list) else set()
        return events, needs_ocr
    return [], set()


def parse_stage2_ocr_retry(raw_result):
    """解析 OCR 重试结果（纯事件数组）"""
    if isinstance(raw_result, list):
        return _validate_events(raw_result)
    return []


def _validate_events(items):
    """校验事件列表"""
    validated = []
    for item in items:
        if not isinstance(item, dict):
            continue
        et = item.get('event_type', '')
        ed = item.get('event_date', '')
        if et not in EVENT_TYPES:
            continue
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', ed or ''):
            continue
        end_date = item.get('event_end_date', '')
        if end_date and not re.match(r'^\d{4}-\d{2}-\d{2}$', end_date):
            end_date = ''
        # 校验时间格式 HH:MM
        st = item.get('event_start_time', '') or ''
        etime = item.get('event_end_time', '') or ''
        if st and not re.match(r'^\d{2}:\d{2}$', st):
            st = ''
        if etime and not re.match(r'^\d{2}:\d{2}$', etime):
            etime = ''
        validated.append({
            'article_index': item.get('article_index', 0),
            'event_type': et,
            'event_date': ed,
            'event_end_date': end_date,
            'event_start_time': st,
            'event_end_time': etime,
            'event_title': (item.get('event_title') or '')[:20],
            'event_desc': (item.get('event_desc') or '')[:60],
        })
    return validated
