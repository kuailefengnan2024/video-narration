"""
【功能描述】旁白生成端到端流水线编排
【输入】视频名、提示词入口名、抽帧配置、项目根目录
【输出】旁白文本文件路径
"""

from __future__ import annotations

from pathlib import Path

from .frame_sampler import FrameSamplingConfig, build_sampling_plan, extract_frames, probe_duration_sec
from .llm_client import generate_narration
from .prompt_loader import resolve_prompt


def run_pipeline(
    video_name: str,
    project_root: Path,
    *,
    prompt_name: str = "user",
    sampling: FrameSamplingConfig | None = None,
) -> Path:
    """执行完整流水线：抽帧 → 组合提示词 → LLM 生成旁白 → 写文件。"""
    root = Path(project_root)
    cfg = sampling or FrameSamplingConfig()
    prompts_dir = root / "prompts"
    video_dir = root / "inputs" / "video"
    video_path = _find_video(video_dir, video_name)
    frames_dir = root / "outputs" / "frames" / video_name
    narration_path = root / "outputs" / "narration" / f"{video_name}.txt"

    prompt = resolve_prompt(prompts_dir, prompt_name)

    duration = probe_duration_sec(video_path)
    plan = build_sampling_plan(duration, cfg)
    print(
        f"  抽帧: {duration:.1f}s → {plan.frame_count} 帧 "
        f"(送 VLM, 详见 {frames_dir / 'sampling.json'})"
    )

    frame_paths = extract_frames(video_path, frames_dir, cfg)

    narration = generate_narration(prompt, frame_paths)

    narration_path.parent.mkdir(parents=True, exist_ok=True)
    narration_path.write_text(narration.strip() + "\n", encoding="utf-8")
    return narration_path


VIDEO_EXTENSIONS = (".mp4", ".mov", ".mkv", ".webm", ".avi")


def _find_video(video_dir: Path, video_name: str) -> Path:
    """按主文件名查找视频，支持常见扩展名。"""
    for ext in VIDEO_EXTENSIONS:
        candidate = video_dir / f"{video_name}{ext}"
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        f"视频不存在: {video_dir / video_name}[{','.join(VIDEO_EXTENSIONS)}]"
    )


def list_videos(video_dir: Path) -> list[str]:
    """列出 inputs/video 下所有视频主文件名（去重、排序）。"""
    names: set[str] = set()
    for ext in VIDEO_EXTENSIONS:
        for path in video_dir.glob(f"*{ext}"):
            names.add(path.stem)
    return sorted(names)
