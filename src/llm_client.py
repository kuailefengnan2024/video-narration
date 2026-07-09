"""
【功能描述】封装 Doubao 视觉模型多模态调用（火山方舟 OpenAI 兼容）
【输入】提示词、可选帧图路径、model；密钥来自环境变量
【输出】模型文本响应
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


def _build_messages(prompt: str, frame_paths: list[Path] | None) -> list[dict]:
    if not frame_paths:
        return [{"role": "user", "content": prompt}]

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


def chat(
    prompt: str,
    *,
    model: str,
    frame_paths: list[Path] | None = None,
    temperature: float = 0.8,
    max_tokens: int = 4096,
) -> str:
    """通用多模态 / 纯文本调用。"""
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
        max_tokens=max_tokens,
        temperature=temperature,
    )

    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise RuntimeError("模型返回空内容")
    return content


def generate_narration(
    prompt: str,
    frame_paths: list[Path],
    *,
    model: str,
) -> str:
    """初稿生成：提示词 + 关键帧。"""
    return chat(prompt, model=model, frame_paths=frame_paths, temperature=0.8)


def polish_narration(
    prompt: str,
    frame_paths: list[Path],
    *,
    model: str,
) -> str:
    """打磨：对照标准与初稿再压一轮，温度略低更稳。"""
    return chat(prompt, model=model, frame_paths=frame_paths, temperature=0.65)
