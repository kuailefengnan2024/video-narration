"""
【功能描述】二轮打磨：逐帧对照 style + background + 初稿段落，并行压到极致
【输入】项目根、初稿文本、关键帧、模型、并发数、输出路径
【输出】打磨后的旁白文本（完成一帧写一帧）
"""

from __future__ import annotations

from pathlib import Path

from .llm_client import polish_narration_parallel


def run_polish(
    project_root: Path,
    *,
    draft: str,
    frame_paths: list[Path],
    model: str,
    polish_prompt_name: str = "polish",
    max_workers: int = 6,
    output_path: Path | None = None,
    round_label: str = "打磨",
) -> str:
    """逐帧组装打磨提示词并并行调用模型。"""
    prompts_dir = Path(project_root) / "prompts"
    return polish_narration_parallel(
        prompts_dir,
        polish_prompt_name,
        draft,
        frame_paths,
        model=model,
        max_workers=max_workers,
        output_path=output_path,
        label=round_label,
    )
