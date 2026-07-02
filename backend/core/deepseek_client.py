import json
import re
import time
from config import DEEPSEEK_API_KEY, DEEPSEEK_API_BASE, DEEPSEEK_MODEL


def call_deepseek(prompt_messages, max_retries=2, max_tokens=4096):
    """
    调用 DeepSeek API
    返回：解析后的 JSON 数组，或 None（调用失败时）
    """
    if not DEEPSEEK_API_KEY:
        print('[DeepSeek] 未配置 API Key')
        return None

    url = f'{DEEPSEEK_API_BASE}/chat/completions'
    headers = {
        'Authorization': f'Bearer {DEEPSEEK_API_KEY}',
        'Content-Type': 'application/json',
    }
    payload = {
        'model': DEEPSEEK_MODEL,
        'messages': prompt_messages,
        'temperature': 0.1,
        'max_tokens': max_tokens,
    }

    for attempt in range(max_retries):
        try:
            import requests
            # timeout=(connect, read) - 连接超时 15s，读取超时 120s
            resp = requests.post(url, headers=headers, json=payload, timeout=(15, 120))
            resp.raise_for_status()
            result = resp.json()

            raw_content = result['choices'][0]['message']['content']
            finish_reason = result['choices'][0].get('finish_reason', 'unknown')
            content = raw_content.strip()
            # 尝试解析 JSON（可能包含 markdown 代码块）
            content = re.sub(r'^```json\s*', '', content, flags=re.MULTILINE)
            content = re.sub(r'^```\s*', '', content, flags=re.MULTILINE)
            content = re.sub(r'\s*```$', '', content, flags=re.MULTILINE)
            content = content.strip()

            parsed = json.loads(content)
            if isinstance(parsed, list):
                return parsed
            return [parsed] if isinstance(parsed, dict) else None

        except json.JSONDecodeError as e:
            print(f'[DeepSeek] JSON 解析失败 (尝试 {attempt+1}/{max_retries}): {e}')
            print(f'[DeepSeek] finish_reason={finish_reason}, 内容长度={len(raw_content)}')
            print(f'[DeepSeek] 原始返回（前500字）: {raw_content[:500]}')
            if attempt < max_retries - 1:
                time.sleep(2)
        except Exception as e:
            print(f'[DeepSeek] 调用失败 (尝试 {attempt+1}/{max_retries}): {e}')
            if attempt < max_retries - 1:
                time.sleep(2)

    return None



