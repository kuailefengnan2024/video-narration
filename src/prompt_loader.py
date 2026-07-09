"""
【功能描述】加载并组合 prompts/ 下的提示词，支持 include 与变量占位符
【输入】提示词目录、文档名、可选 variables（如 draft）
【输出】展开后的完整提示词文本
"""

from __future__ import annotations

import re
from pathlib import Path

INCLUDE_PATTERN = re.compile(r"\{\{include:([a-zA-Z0-9_.-]+)\}\}")
VAR_PATTERN = re.compile(r"\{\{([a-zA-Z0-9_]+)\}\}")


def _normalize_name(name: str) -> str:
    return name if name.endswith(".txt") else f"{name}.txt"


def resolve_prompt(
    prompts_dir: Path,
    name: str,
    *,
    variables: dict[str, str] | None = None,
    _stack: tuple[str, ...] = (),
) -> str:
    """
    读取提示词并递归展开 {{include:other}}；
    再替换 {{var}} 变量（如 {{draft}}）。
    """
    file_name = _normalize_name(name)
    if file_name in _stack:
        chain = " → ".join((*_stack, file_name))
        raise ValueError(f"提示词循环引用: {chain}")

    path = prompts_dir / file_name
    if not path.exists():
        raise FileNotFoundError(f"提示词不存在: {path}")

    raw = path.read_text(encoding="utf-8")

    def _replace_include(match: re.Match[str]) -> str:
        ref = match.group(1)
        body = resolve_prompt(
            prompts_dir,
            ref,
            variables=None,
            _stack=(*_stack, file_name),
        )
        return body.strip()

    resolved = INCLUDE_PATTERN.sub(_replace_include, raw)

    if variables:
        def _replace_var(match: re.Match[str]) -> str:
            key = match.group(1)
            if key == "include":
                return match.group(0)
            if key in variables:
                return variables[key]
            return match.group(0)

        resolved = VAR_PATTERN.sub(_replace_var, resolved)

    return resolved.strip()
