"""
【功能描述】二轮打磨：用 style + background + 初稿，把旁白压到极致
【输入】项目根、初稿文本、关键帧、模型
【输出】打磨后的旁白文本
"""

from __future__ import annotations

from pathlib import Path

from .llm_client import polish_narration
from .prompt_loader import resolve_prompt


def run_polish(
    project_root: Path,
    *,
    draft: str,
    frame_paths: list[Path],
    model: str,
    polish_prompt_name: str = "polish",
) -> str:
    """组装打磨提示词并调用模型。"""
    prompts_dir = Path(project_root) / "prompts"
    prompt = resolve_prompt(
        prompts_dir,
        polish_prompt_name,
        variables={"draft": draft.strip()},
    )
    return polish_narration(prompt, frame_paths, model=model)
