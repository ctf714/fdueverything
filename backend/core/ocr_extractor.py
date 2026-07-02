"""
PaddleOCR 图片文字提取模块 (兼容 3.x)

安装：pip install paddlepaddle paddleocr
首次运行会自动下载模型，之后运行很快。

使用示例：
    from ocr_extractor import extract_text_from_image
    text = extract_text_from_image(numpy_image)
"""
import os
import logging
import numpy as np
from PIL import Image

# 全局单例，避免重复初始化
_ocr_instance = None


def _get_ocr():
    global _ocr_instance
    if _ocr_instance is None:
        logging.disable(logging.WARNING)
        os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK', 'True')
        from paddleocr import PaddleOCR
        _ocr_instance = PaddleOCR(lang='ch', ocr_version='PP-OCRv4')
        logging.disable(logging.NOTSET)
    return _ocr_instance


def extract_text_from_image(image, use_gpu=False):
    """
    从图片中提取文字（使用 PaddleOCR 3.x）

    Args:
        image: PIL.Image 对象、numpy.ndarray、或文件路径字符串
        use_gpu: 已废弃（PaddleOCR 3.x 不支持）

    Returns:
        str: 提取出的文字（换行分隔）
    """
    try:
        from paddleocr import PaddleOCR
    except ImportError:
        raise ImportError(
            '请先安装 PaddleOCR:\n'
            '  pip install paddlepaddle paddleocr\n'
            '（首次使用会自动下载模型文件）'
        )

    # 转换 PIL Image 为 numpy array
    if isinstance(image, Image.Image):
        if image.mode == 'RGBA':
            image = image.convert('RGB')
        image = np.array(image)

    ocr = _get_ocr()
    result = ocr.predict(image)

    if not result or len(result) == 0:
        return ''

    # PaddleOCR 3.x 返回格式：[{'rec_texts': [...], 'rec_scores': [...]}]
    lines = []
    for page in result:
        texts = page.get('rec_texts', []) or []
        scores = page.get('rec_scores', []) or []
        for text, score in zip(texts, scores):
            if score > 0.5:
                lines.append(str(text))
        # 也兼容旧格式 rec_text
        if not texts:
            rec_text = page.get('rec_text', '')
            if rec_text:
                rec_score = page.get('rec_score', 1.0)
                if rec_score > 0.5:
                    lines.append(str(rec_text))

    return '\n'.join(lines)



