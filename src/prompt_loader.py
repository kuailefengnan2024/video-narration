"""
【功能描述】加载并组合 prompts/ 下的提示词文档，支持 {{include:xxx}} 互相引用
【输入】提示词目录、文档名（如 user / system / background）
【输出】展开 include 后的完整提示词文本
"""

from __future__ import annotations

import re
from pathlib import Path

INCLUDE_PATTERN = re.compile(r"\{\{include:([a-zA-Z0-9_.-]+)\}\}")

# 允许省略 .txt 后缀
def _normalize_name(name: str) -> str:
    return name if name.endswith(".txt") else f"{name}.txt"


def resolve_prompt(prompts_dir: Path, name: str, *, _stack: tuple[str, ...] = ()) -> str:
    """
    读取提示词并递归展开 {{include:other}} 引用。

    示例（user.txt）：
        {{include:background}}
        {{include:style}}
        请根据附带的关键帧生成旁白。
    """
    file_name = _normalize_name(name)
    if file_name in _stack:
        chain = " → ".join((*_stack, file_name))
        raise ValueError(f"提示词循环引用: {chain}")

    path = prompts_dir / file_name
    if not path.exists():
        raise FileNotFoundError(f"提示词不存在: {path}")

    raw = path.read_text(encoding="utf-8")

    def _replace(match: re.Match[str]) -> str:
        ref = match.group(1)
        body = resolve_prompt(prompts_dir, ref, _stack=(*_stack, file_name))
        return body.strip()

    resolved = INCLUDE_PATTERN.sub(_replace, raw)
    return resolved.strip()
