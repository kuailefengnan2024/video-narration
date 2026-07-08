"""
【功能描述】封装 apicore LLM API 调用，发送多模态消息生成旁白
【输入】组合后的提示词、帧图路径列表；环境变量 APICORE_*
【输出】旁白文本字符串
"""

from __future__ import annotations

import base64
import os
from pathlib import Path

# apicore 具体 import 以包文档为准；此处预留统一入口
# from apicore.xxx import create_client


def _encode_image_b64(image_path: Path) -> str:
    return base64.b64encode(image_path.read_bytes()).decode("ascii")


def generate_narration(
    prompt: str,
    frame_paths: list[Path],
    *,
    model: str | None = None,
) -> str:
    """
    调用 apicore 多模态接口生成旁白。

    环境变量：
        APICORE_API_KEY   — API 密钥
        APICORE_BASE_URL  — API 入口
        APICORE_MODEL     — 视觉模型 ID
    """
    api_key = os.environ.get("APICORE_API_KEY")
    base_url = os.environ.get("APICORE_BASE_URL")
    resolved_model = model or os.environ.get("APICORE_MODEL")

    if not api_key:
        raise RuntimeError("未设置环境变量 APICORE_API_KEY")
    if not resolved_model:
        raise RuntimeError("未设置环境变量 APICORE_MODEL")

    # TODO: 对接 apicore 官方多模态 chat API
    # client = create_client(api_key=api_key, base_url=base_url)
    # messages = build_multimodal_messages(prompt, frame_paths)
    # return client.chat(model=resolved_model, messages=messages).content

    _ = (prompt, frame_paths, base_url)
    raise NotImplementedError(
        "请根据 apicore 文档在 llm_client.generate_narration 中实现多模态调用"
    )
