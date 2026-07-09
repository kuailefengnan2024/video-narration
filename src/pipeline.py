"""
【功能描述】旁白生成端到端流水线编排
【输入】视频文件路径、提示词入口名、抽帧配置、项目根目录
【输出】旁白文本文件路径
"""

from __future__ import annotations

from pathlib import Path

from .frame_sampler import FrameSamplingConfig, build_sampling_plan, extract_frames, probe_duration_sec
from .llm_client import generate_narration
from .prompt_loader import resolve_prompt

VIDEO_EXTENSIONS = (".mp4", ".mov", ".mkv", ".webm", ".avi")


def run_pipeline(
    video_path: Path,
    project_root: Path,
    *,
    output_name: str | None = None,
    prompt_name: str = "user",
    sampling: FrameSamplingConfig | None = None,
    model: str,
) -> Path:
    """执行完整流水线：抽帧 → 组合提示词 → LLM 生成旁白 → 写文件。"""
    root = Path(project_root)
    cfg = sampling or FrameSamplingConfig()
    video_path = _resolve_video_path(video_path, root)

    name = output_name or video_path.stem
    prompts_dir = root / "prompts"
    frames_dir = root / "outputs" / "frames" / name
    narration_path = root / "outputs" / "narration" / f"{name}.txt"

    prompt = resolve_prompt(prompts_dir, prompt_name)

    duration = probe_duration_sec(video_path)
    plan = build_sampling_plan(duration, cfg)
    print(
        f"  视频: {video_path}\n"
        f"  抽帧: {duration:.1f}s → {plan.frame_count} 帧 "
        f"(送 VLM, 详见 {frames_dir / 'sampling.json'})"
    )

    frame_paths = extract_frames(video_path, frames_dir, cfg)
    narration = generate_narration(prompt, frame_paths, model=model)

    narration_path.parent.mkdir(parents=True, exist_ok=True)
    narration_path.write_text(narration.strip() + "\n", encoding="utf-8")
    return narration_path


def _resolve_video_path(video_path: Path, project_root: Path) -> Path:
    """解析视频路径，支持相对项目根目录。"""
    path = Path(video_path)
    if not path.is_absolute():
        path = project_root / path
    path = path.resolve()

    if not path.exists():
        raise FileNotFoundError(f"视频不存在: {path}")
    if path.suffix.lower() not in VIDEO_EXTENSIONS:
        raise ValueError(
            f"不支持的视频格式: {path.suffix}，支持 {', '.join(VIDEO_EXTENSIONS)}"
        )
    return path


def list_videos(video_dir: Path, project_root: Path | None = None) -> list[Path]:
    """列出目录下全部视频文件（去重、排序）。"""
    root = Path(project_root) if project_root else None
    path = Path(video_dir)
    if root and not path.is_absolute():
        path = root / path
    path = path.resolve()

    if not path.is_dir():
        raise NotADirectoryError(f"视频目录不存在: {path}")

    videos: list[Path] = []
    for ext in VIDEO_EXTENSIONS:
        videos.extend(path.glob(f"*{ext}"))
    return sorted({p.resolve() for p in videos}, key=lambda p: p.name.lower())
