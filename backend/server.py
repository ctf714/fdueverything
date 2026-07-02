"""
FDU Everything - Flask API Server
提供前端静态文件 + 公众号管理 API
"""
import os
import sys
import threading

from flask import Flask, request, jsonify, send_from_directory

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'core'))

from db import init_db, get_accounts, get_account_by_name, add_account, export_to_json, _auto_category
from wechat_api_spider import search_fakeid
from git_sync import sync as git_sync

app = Flask(__name__, static_folder=None)

FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'frontend'))
EVENTS_FILE = os.path.join(FRONTEND_DIR, 'events.json')

# 颜色列表，新公众号自动分配
_COLORS = [
    '#3B82F6', '#8B5CF6', '#06B6D4', '#F97316', '#10B981',
    '#EF4444', '#EC4899', '#6366F1', '#14B8A6', '#F59E0B',
]


def _assign_color():
    """自动分配颜色（基于已有账号数量循环）"""
    accounts = get_accounts(enabled_only=False)
    return _COLORS[len(accounts) % len(_COLORS)]


# ============================================================
# 静态文件服务
# ============================================================
@app.route('/')
def index():
    return send_from_directory(FRONTEND_DIR, 'index.html')


@app.route('/<path:filename>')
def static_files(filename):
    return send_from_directory(FRONTEND_DIR, filename)


# ============================================================
# API
# ============================================================
@app.route('/api/accounts', methods=['GET'])
def api_accounts():
    """获取所有公众号"""
    accounts = get_accounts(enabled_only=False)
    return jsonify(accounts)


@app.route('/api/accounts/add', methods=['POST'])
def api_add_account():
    """添加公众号"""
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'ok': False, 'error': '公众号名称不能为空'}), 400

    # 检查是否已存在
    existing = get_account_by_name(name)
    if existing:
        return jsonify({'ok': False, 'error': f'公众号"{name}"已存在', 'account': existing}), 409

    category = (data.get('category') or '').strip()
    color = (data.get('color') or _assign_color()).strip()

    # 异步搜索 fakeid（不阻塞响应）
    fakeid = None
    try:
        fakeid = search_fakeid(name)
    except Exception:
        pass

    # 入库
    account = add_account(name, color, fakeid=fakeid, category=category)

    # 重新导出 events.json
    try:
        export_to_json(EVENTS_FILE)
        git_sync(log=False)
    except Exception as e:
        print(f'[Server] 导出 events.json 失败: {e}')

    return jsonify({'ok': True, 'account': account, 'fakeid': fakeid})


@app.route('/api/reload', methods=['POST'])
def api_reload():
    """重新导出 events.json（触发前端刷新）"""
    try:
        export_to_json(EVENTS_FILE)
        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@app.route('/api/ocr/recommend', methods=['GET'])
def api_ocr_recommend():
    """返回 OCR 工具推荐信息"""
    return jsonify({
        'ok': True,
        'recommendations': [
            {
                'name': 'PaddleOCR',
                'url': 'https://github.com/PaddlePaddle/PaddleOCR',
                'cost': '免费（本地部署）',
                'pros': '中文识别最强，支持表格/版面分析，GPU可选',
                'cons': '需要 Python 环境，首次安装约 500MB',
                'rating': '★★★★★',
                'recommended': True,
            },
            {
                'name': '腾讯云 OCR API',
                'url': 'https://cloud.tencent.com/product/ocr',
                'cost': '1000次/月免费，超出约 0.01元/次',
                'pros': '无需部署，即开即用，准确率高',
                'cons': '需要网络，有调用量限制',
                'rating': '★★★★☆',
            },
            {
                'name': '百度 OCR API',
                'url': 'https://ai.baidu.com/tech/ocr',
                'cost': '500次/天免费，超出约 0.005元/次',
                'pros': '免费额度大，准确率高',
                'cons': '需注册百度AI开放平台',
                'rating': '★★★★☆',
            },
            {
                'name': 'EasyOCR',
                'url': 'https://github.com/JaidedAI/EasyOCR',
                'cost': '免费（本地部署）',
                'pros': 'API简洁，支持80+语言，易于集成',
                'cons': '中文准确率不如 PaddleOCR',
                'rating': '★★★☆☆',
            },
        ],
        'efficiency_tips': {
            'title': 'DeepSeek 效率优化方案',
            'description': '避免逐篇调用 AI 消耗大量 token，推荐两阶段流水线：',
            'steps': [
                '阶段1（快速过滤）：正则表达式 + 关键词扫描，快速识别可能包含事件的文章。关键词：活动、报名、截止、时间、地点、讲座、比赛等。',
                '阶段2（批量 AI 提取）：将过滤后的 5-10 篇文章一次性发给 DeepSeek，一次 prompt 同时提取所有文章的事件，减少 API 调用次数。',
                '额外优化：先用 OCR（PaddleOCR）处理图片类文章，提取文字后再送入流水线。',
                '成本对比：逐篇调用 50 篇文章 ≈ 50次 API；两阶段流水线 ≈ 1-3次 API（节省 90%+ token）',
            ],
        },
    })


# ============================================================
# 启动
# ============================================================
if __name__ == '__main__':
    init_db()
    print(f'[Server] 前端目录: {FRONTEND_DIR}')
    print(f'[Server] 启动: http://127.0.0.1:8000')
    app.run(host='127.0.0.1', port=8000, debug=False)
