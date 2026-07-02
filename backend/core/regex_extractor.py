import re

# 上下文提取窗口大小（字符数）
CONTEXT_WINDOW = 400

# 从 prompts 导入统一事件类型（用于校验）
try:
    from prompts import EVENT_TYPES
except ImportError:
    EVENT_TYPES = ('activity_start', 'signup_deadline', 'vote_deadline', 'lecture')


def regex_scan_context(content):
    """
    正则快速扫描：检测文章中是否包含日期/时间相关模式。
    返回：
      - 有匹配时：返回提取的上下文文本（拼接各匹配位置的周围文字）
      - 无匹配时：返回 None
    """
    if not content:
        return None

    # 日期扫描模式（比 extract 更宽泛，用于预检）
    scan_patterns = [
        # X月X日
        r'\d{1,2}月\d{1,2}日?',
        # X月X号
        r'\d{1,2}月\d{1,2}号',
        # YYYY-MM-DD / YYYY/MM/DD
        r'\d{4}[-/]\d{1,2}[-/]\d{1,2}',
        # 截止/报名相关
        r'截止[至到]?[\s:：]*\d',
        r'(?:报名|投稿|投票|评选)[^。]{0,20}(?:时间|截止|截至)',
        # 时间段
        r'\d{1,2}[:：]\d{2}[^\n]{0,30}[-~至到]\d{1,2}[:：]\d{2}',
        r'(?:上午|下午|晚上|晚)\d{1,2}[:：]?\d{0,2}',
        # 活动关键词 + 日期邻近
        r'(?:活动|讲座|比赛|会议|演出|展览|论坛|沙龙|培训|宣讲|面试|笔试|答辩|开题|结项|评审|选拔|面试|招募|招新|报名|征集)[^。\n]{0,60}\d{1,2}月',
        r'\d{1,2}月[^。\n]{0,60}(?:活动|讲座|比赛|会议|演出|展览|开始|举行|举办|开展)',
        # 相对日期
        r'(?:今|明|后)天[^。]{0,10}(?:[举办开]|活动|截止|报名|投票)',
        r'(?:下周|本周|下周|本月|下月)[^。]{0,20}(?:[一二三四五六日天]|[举办开])',
    ]

    all_positions = []  # (start, end)
    for pattern in scan_patterns:
        for m in re.finditer(pattern, content):
            all_positions.append((m.start(), m.end()))

    if not all_positions:
        return None

    # 按位置排序并合并重叠/临近的区间
    all_positions.sort(key=lambda x: x[0])
    merged = []
    for start, end in all_positions:
        if merged and start - merged[-1][1] < CONTEXT_WINDOW * 2:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    # 提取每个区间的上下文，加上标题区域（通常包含关键信息）
    context_parts = []

    # 先取前 500 字（标题+导语区域通常有关键信息）
    header_end = min(500, len(content))
    context_parts.append(content[:header_end])

    # 再取每个匹配区域的上下文
    for start, end in merged:
        ctx_start = max(0, start - CONTEXT_WINDOW)
        ctx_end = min(len(content), end + CONTEXT_WINDOW)
        context_parts.append(content[ctx_start:ctx_end])

    # 用换行分隔，去重（简单按行去重）
    seen_lines = set()
    result_lines = []
    for part in context_parts:
        for line in part.split('\n'):
            line_stripped = line.strip()
            if line_stripped and line_stripped not in seen_lines and len(line_stripped) > 3:
                seen_lines.add(line_stripped)
                result_lines.append(line)

    return '\n'.join(result_lines)

