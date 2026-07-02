"""
预告类提取器 — 完整流水线脚本

流程（五步走）：
  A. 正则提取每篇文章的标题
  B. 50 个标题 → DeepSeek 过滤（表彰/总结/专访 → 排除）
  B+. 获取全文 → 正则扫描截取含日期的上下文（节省 token）
  C1. DeepSeek 文本提取事件 + 标记哪些文章日期不明确需 OCR
  C2. 按需 OCR（仅 AI 标记的文章）
  C3. OCR 重试（用 OCR 文字再次提取事件）

使用：
  python preview_extractor.py                    # 运行完整流水线（调试模式）
  python preview_extractor.py --account 复旦剧社  # 仅处理指定公众号
"""

import os
import sys
import argparse
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))
from db import init_db, get_accounts, add_event
from spider import search_wechat_account, fetch_article_content
from deepseek_client import call_deepseek
from regex_extractor import regex_scan_context
from prompts import (
    extract_titles_from_articles,
    build_title_batch_prompt,
    build_article_batch_prompt,
    build_ocr_retry_prompt,
    parse_stage1_result,
    parse_stage2_result,
    parse_stage2_ocr_retry,
    PROMPT_PRESETS,
)


# ── 配置 ──
PRESET_KEY = 'event_preview'
BATCH_SIZE_STAGE1 = 50   # 每批发送标题数（阶段1）
BATCH_SIZE_STAGE2 = 5    # 每批发送文章数（阶段2，太大容易超限）
FETCH_FULL_CONTENT = True
MAX_ARTICLES_PER_ACCOUNT = 5  # 每个公众号最多爬几篇（调试用，设为0则不限）


def run_preview_pipeline(account_name=None, max_articles=0, skip_ocr=False, max_pages=10):
    """
    运行预告类完整流水线。

    Args:
        account_name: 公众号名称（None=所有启用的公众号）
        max_articles: 每个公众号最多处理文章数（0=不限）
        skip_ocr: 跳过 OCR（调试用，加速测试）
        max_pages: 每个公众号最大爬取页数
    """
    preset = PROMPT_PRESETS[PRESET_KEY]
    init_db()

    # ── 选择公众号 ──
    all_accounts = get_accounts(enabled_only=True)
    if account_name:
        all_accounts = [a for a in all_accounts if a['name'] == account_name]
        if not all_accounts:
            print(f'[Preview] 未找到公众号: {account_name}')
            return

    year = str(datetime.now().year)

    for acc in all_accounts:
        print(f'\n{"="*60}')
        print(f'[Preview] 处理公众号: {acc["name"]} (id={acc["id"]})')

        # ── 获取文章列表 ──
        print(f'[Preview]   获取文章列表...')
        articles = search_wechat_account(acc['name'], max_pages=max_pages, start_date=f'{year}-06-01')
        if not articles:
            print(f'[Preview]   无文章')
            continue
        if max_articles > 0:
            articles = articles[:max_articles]
        print(f'[Preview]   获取到 {len(articles)} 篇文章')

        # ── 步骤 A: 正则提取标题 ──
        titles = extract_titles_from_articles(articles)
        print(f'[Preview]   步骤A: 提取了 {len(titles)} 个标题')

        # ── 步骤 B: 50 标题 → DeepSeek 过滤 ──
        all_kept_indices = set()
        for i in range(0, len(titles), BATCH_SIZE_STAGE1):
            batch = titles[i:i + BATCH_SIZE_STAGE1]
            print(f'[Preview]   步骤B: 过滤标题 {i+1}-{i+len(batch)}/{len(titles)}...', flush=True)
            print(f'[Preview]     调用 DeepSeek API...', flush=True)
            msgs = build_title_batch_prompt(batch, year)
            try:
                result = call_deepseek(msgs, max_tokens=8192)
            except Exception as api_err:
                print(f'[Preview]     API 异常: {api_err}，全部保留', flush=True)
                result = None
            if result:
                kept = parse_stage1_result(result)
                all_kept_indices.update(kept)
                print(f'[Preview]     保留 {len(kept)}/{len(batch)} ({len(all_kept_indices)} 累计)', flush=True)
            else:
                print(f'[Preview]     DeepSeek 无返回，全部保留', flush=True)
                all_kept_indices.update(t['index'] for t in batch)
            time.sleep(1)

        # 筛选保留的文章
        kept_articles = [a for i, a in enumerate(articles) if i in all_kept_indices]
        print(f'[Preview]   步骤B 完成: {len(kept_articles)}/{len(articles)} 篇文章进入阶段2')

        if not kept_articles:
            continue

        # ── 步骤 C0: 获取文章全文 + 正则截取上下文（节省 token）──
        print(f'[Preview]   步骤C0: 获取文章全文 + Regex 上下文截取...', flush=True)
        pre_ocr_count = 0
        context_saved = 0
        for idx, art in enumerate(kept_articles):
            if not art.get('content'):
                print(f'[Preview]     {idx+1}/{len(kept_articles)}: {art.get("title","")[:30]}...', flush=True)
                text, img_urls = fetch_article_content(art.get('url', ''))
                art['content'] = text
                art['_img_urls'] = img_urls

                # 正则扫描：截取含日期的上下文，减少发给 AI 的文本量
                if text:
                    context = regex_scan_context(text)
                    if context is not None and len(context) < len(text) * 0.6:
                        print(f'[Preview]       Regex 命中: 全文{len(text)}字 → 上下文{len(context)}字', flush=True)
                        art['content'] = context
                        art['_used_context'] = True
                        context_saved += 1

                # 正文太短（<200字）但有图片 → 大概率是海报类文章，提前 OCR
                if not skip_ocr and img_urls and len(text or '') < 200:
                    print(f'[Preview]       正文仅{len(text)}字，但有{len(img_urls)}张图 → 预OCR', flush=True)
                    art['ocr_text'] = _ocr_images_in_article(img_urls, art.get('url', ''))
                    if art['ocr_text']:
                        pre_ocr_count += 1
                        print(f'[Preview]       预OCR完成 ({len(art["ocr_text"])} 字)', flush=True)
                time.sleep(1.5)
        print(f'[Preview]   全文获取完成 ({pre_ocr_count} 篇预OCR, {context_saved} 篇已截取上下文)', flush=True)

        # ── 步骤 C1: DeepSeek 提取事件 + 标记需 OCR 的文章 ──
        total_events = 0
        all_needs_ocr = set()
        for i in range(0, len(kept_articles), BATCH_SIZE_STAGE2):
            batch = kept_articles[i:i + BATCH_SIZE_STAGE2]
            print(f'[Preview]   步骤C1: 文本提取 {i+1}-{i+len(batch)}/{len(kept_articles)}...', flush=True)
            msgs = build_article_batch_prompt(batch, year)
            result = call_deepseek(msgs, max_tokens=8192)
            if result is None:
                print(f'[Preview]     API 失败，跳过', flush=True)
            elif isinstance(result, list) and len(result) == 0:
                print(f'[Preview]     无事件', flush=True)
            else:
                events, needs_ocr = parse_stage2_result(result)
                print(f'[Preview]     事件: {len(events)}, 需OCR: {len(needs_ocr)} 篇', flush=True)
                # 将批次内索引转换为全局 kept_articles 索引
                for ni in needs_ocr:
                    if 0 <= ni < len(batch):
                        all_needs_ocr.add(i + ni)

                # 立即保存已提取的事件
                for evt in events:
                    ai = evt.get('article_index', 0)
                    if ai < len(batch):
                        art = batch[ai]
                        if _save_event(acc, art, evt):
                            total_events += 1
            time.sleep(1.5)

        # ── 步骤 C2: 按需 OCR（仅对 AI 标记的文章）──
        if not skip_ocr and all_needs_ocr:
            print(f'[Preview]   步骤C2: OCR {len(all_needs_ocr)} 篇标记文章...', flush=True)
            ocr_articles = []
            for idx in sorted(all_needs_ocr):
                if idx < len(kept_articles):
                    art = kept_articles[idx]
                    # 已有预OCR结果 → 直接用，不重复OCR
                    if art.get('ocr_text'):
                        ocr_articles.append((idx, art))
                        print(f'[Preview]     OCR [{idx}] {art.get("title","")[:25]}... (复用预OCR)', flush=True)
                    else:
                        img_urls = art.get('_img_urls', [])
                        if img_urls:
                            print(f'[Preview]     OCR [{idx}] {art.get("title","")[:25]}... ({len(img_urls[:3])} 张图)', flush=True)
                            art['ocr_text'] = _ocr_images_in_article(img_urls, art.get('url', ''))
                            if art['ocr_text']:
                                ocr_articles.append((idx, art))
                        time.sleep(0.5)

            # ── 步骤 C3: OCR 重试（仅处理有 OCR 结果的文章）──
            if ocr_articles:
                print(f'[Preview]   步骤C3: OCR 重试 {len(ocr_articles)} 篇...', flush=True)
                ocr_batch = [a for _, a in ocr_articles]
                # 建立重排序映射：batch 内索引 → 原始 kept_articles 索引
                ocr_index_map = {new_i: orig_i for new_i, (orig_i, _) in enumerate(ocr_articles)}

                msgs = build_ocr_retry_prompt(ocr_batch, year)
                result = call_deepseek(msgs, max_tokens=8192)
                if result and isinstance(result, list):
                    events = parse_stage2_ocr_retry(result)
                    new_from_ocr = 0
                    for evt in events:
                        batch_ai = evt.get('article_index', 0)
                        orig_ai = ocr_index_map.get(batch_ai, batch_ai)
                        if orig_ai < len(kept_articles):
                            art = kept_articles[orig_ai]
                            if _save_event(acc, art, evt):
                                total_events += 1
                                new_from_ocr += 1
                    print(f'[Preview]     OCR 重试新增 {new_from_ocr} 个事件', flush=True)
                time.sleep(1.5)
        elif skip_ocr:
            print(f'[Preview]   步骤C2: OCR 已跳过 (skip_ocr=True)', flush=True)
        else:
            print(f'[Preview]   步骤C2: 无需 OCR', flush=True)

        print(f'[Preview]   账号 {acc["name"]} 完成: 新增 {total_events} 个事件')


def _save_event(acc, art, evt):
    """保存单个事件，返回是否成功"""
    return add_event({
        'account_id': acc['id'],
        'event_type': evt['event_type'],
        'event_date': evt['event_date'],
        'event_end_date': evt.get('event_end_date', ''),
        'event_start_time': evt.get('event_start_time', ''),
        'event_end_time': evt.get('event_end_time', ''),
        'event_title': evt['event_title'],
        'event_desc': evt['event_desc'],
        'article_title': art.get('title', ''),
        'article_url': art.get('url', ''),
        'article_date': art.get('publish_date', ''),
        'extract_method': 'preview_pipeline',
    })


def _ocr_images_in_article(img_urls, article_url=''):
    """OCR 文章中的图片（传入已提取的 img_urls 列表）"""
    try:
        import re
        import requests
        from io import BytesIO
        from PIL import Image
        from ocr_extractor import extract_text_from_image

        if not img_urls:
            return ''

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        # 只 OCR 前 2 张图片（海报通常在最前面）
        ocr_results = []
        session = requests.Session()
        session.headers.update(headers)
        for url in img_urls[:2]:
            try:
                img_resp = session.get(url, timeout=8)
                img = Image.open(BytesIO(img_resp.content))
                text = extract_text_from_image(img)
                if text:
                    ocr_results.append(f'[图] {text}')
            except Exception as e:
                pass  # 静默跳过失败图片

        return '\n'.join(ocr_results) if ocr_results else ''

    except Exception as e:
        print(f'[Preview] 图片 OCR 失败: {e}')
        return ''


# ── CLI ──
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='预告类事件提取流水线')
    parser.add_argument('--account', type=str, default=None, help='指定公众号名称')
    parser.add_argument('--max', type=int, default=MAX_ARTICLES_PER_ACCOUNT,
                        help='每个公众号最多处理几篇（0=不限）')
    parser.add_argument('--skip-ocr', action='store_true', help='跳过图片 OCR')
    args = parser.parse_args()

    run_preview_pipeline(
        account_name=args.account,
        max_articles=args.max,
        skip_ocr=args.skip_ocr,
    )
