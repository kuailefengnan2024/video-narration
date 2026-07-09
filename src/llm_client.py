"""
【功能描述】封装 Doubao 视觉模型多模态调用（火山方舟 OpenAI 兼容）
【输入】提示词、帧图路径、model；密钥来自环境变量
【输出】旁白文本字符串
"""

from __future__ import annotations

import base64
import os
from pathlib import Path

from openai import OpenAI


def _image_to_data_url(image_path: Path) -> str:
    suffix = image_path.suffix.lower().lstrip(".")
    mime = "jpeg" if suffix in {"jpg", "jpeg"} else suffix or "jpeg"
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:image/{mime};base64,{b64}"


def _build_messages(prompt: str, frame_paths: list[Path]) -> list[dict]:
    content: list[dict] = [{"type": "text", "text": prompt}]
    for i, frame in enumerate(frame_paths, start=1):
        content.append({"type": "text", "text": f"【画面 {i}】"})
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": _image_to_data_url(frame)},
            }
        )
    return [{"role": "user", "content": content}]


def generate_narration(
    prompt: str,
    frame_paths: list[Path],
    *,
    model: str,
) -> str:
    """
    调用 Doubao 视觉模型生成旁白。

    model 由 run.py 顶部参数传入。
    环境变量仅提供密钥与入口：
        APICORE_API_KEY / ARK_API_KEY
        APICORE_BASE_URL（默认火山方舟北京）
    """
    api_key = os.environ.get("APICORE_API_KEY") or os.environ.get("ARK_API_KEY")
    base_url = os.environ.get(
        "APICORE_BASE_URL",
        "https://ark.cn-beijing.volces.com/api/v3",
    )

    if not api_key:
        raise RuntimeError("未设置 APICORE_API_KEY 或 ARK_API_KEY")
    if not model:
        raise RuntimeError("未指定 model，请在 run.py 顶部设置 MODEL")

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=180.0)
    messages = _build_messages(prompt, frame_paths)

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=4096,
        temperature=0.8,
    )

    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise RuntimeError("模型返回空内容")
    return content
