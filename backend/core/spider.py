import re
import requests
from bs4 import BeautifulSoup
from config import SPIDER_USER_AGENTS, SPIDER_DELAY, SPIDER_TIMEOUT


def get_random_ua():
    import random
    return random.choice(SPIDER_USER_AGENTS)


def search_wechat_account(account_name, start_date=None, max_pages=3):
    """
    查找公众号文章列表（通过微信公众平台 API）。

    返回：[{title, url, publish_date, digest, account_name}, ...]
    """
    from wechat_api_spider import get_account_articles as _wechat_api_articles
    print(f'[Spider] 使用微信 API 获取 {account_name} 的文章...')
    articles = _wechat_api_articles(account_name, start_date=start_date, max_pages=max_pages)
    if articles:
        print(f'[Spider] 微信 API 成功获取 {len(articles)} 篇文章')
    else:
        print(f'[Spider] 微信 API 未获取到文章')
    return articles or []


def fetch_article_content(article_url):
    """
    获取微信文章全文内容和图片URL列表
    返回：(文章正文纯文本, 图片URL列表)
    """
    if not article_url:
        return '', []

    try:
        headers = {
            'User-Agent': get_random_ua(),
            'Accept': 'text/html,application/xhtml+xml',
            'Accept-Language': 'zh-CN,zh;q=0.9',
        }
        session = requests.Session()
        session.trust_env = False
        resp = session.get(article_url, headers=headers, timeout=SPIDER_TIMEOUT)
        resp.encoding = 'utf-8'
        soup = BeautifulSoup(resp.text, 'lxml')

        # 微信文章正文在 #js_content 容器中
        content_div = soup.select_one('#js_content')
        if not content_div:
            return '', []

        # 提取图片 URL（data-src 优先级高于 src，微信懒加载）
        img_urls = []
        for img in content_div.select('img'):
            src = img.get('data-src') or img.get('src') or ''
            if src and 'mmbiz.qpic.cn' in src:
                img_urls.append(src)

        # 移除脚本和样式
        for tag in content_div.select('script, style'):
            tag.decompose()

        text = content_div.get_text(separator='\n', strip=True)
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text[:8000], img_urls

    except Exception as e:
        print(f'[Spider] 获取文章全文失败：{article_url[:80]}，错误：{e}')
        return '', []


# ============================================================
# 独立测试
# ============================================================
if __name__ == '__main__':
    results = search_wechat_account('复旦大学', max_pages=1)
    for r in results[:5]:
        print(f'\n标题：{r["title"]}')
        print(f'链接：{r["url"][:80]}...')
        print(f'日期：{r["publish_date"]}')
        if r['url'] and 'mp.weixin.qq.com' in r['url']:
            content, img_urls = fetch_article_content(r['url'])
            print(f'正文长度：{len(content)} 字符，图片：{len(img_urls)} 张')
            if content:
                print(f'正文前100字：{content[:100]}')
