"""
【功能描述】旁白生成端到端流水线：抽帧 → 初稿 →（可选）打磨
【输入】视频路径、提示词、抽帧配置、帧并发、是否打磨、模型
【输出】旁白文本路径（初稿另存 .draft.txt；完成一帧写一帧）
"""

from __future__ import annotations

from pathlib import Path

from .frame_sampler import FrameSamplingConfig, build_sampling_plan, extract_frames, probe_duration_sec
from .llm_client import generate_narration
from .polish import run_polish

VIDEO_EXTENSIONS = (".mp4", ".mov", ".mkv", ".webm", ".avi")


def run_pipeline(
    video_path: Path,
    project_root: Path,
    *,
    output_name: str | None = None,
    prompt_name: str = "user",
    sampling: FrameSamplingConfig | None = None,
    model: str,
    enable_polish: bool = True,
    polish_rounds: int = 2,
    polish_prompt_name: str = "polish",
    frame_workers: int = 6,
) -> Path:
    """执行完整流水线：抽帧 → 并行初稿 → 可选多轮并行打磨；完成即落盘。"""
    root = Path(project_root)
    cfg = sampling or FrameSamplingConfig()
    video_path = _resolve_video_path(video_path, root)

    name = output_name or video_path.stem
    prompts_dir = root / "prompts"
    frames_dir = root / "outputs" / "frames" / name
    narration_dir = root / "outputs" / "narration"
    draft_path = narration_dir / f"{name}.draft.txt"
    narration_path = narration_dir / f"{name}.txt"
    narration_dir.mkdir(parents=True, exist_ok=True)

    duration = probe_duration_sec(video_path)
    plan = build_sampling_plan(duration, cfg)
    rounds = max(0, polish_rounds) if enable_polish else 0
    print(
        f"  视频: {video_path}\n"
        f"  抽帧: {duration:.1f}s → {plan.frame_count} 帧 "
        f"(并行×{frame_workers}, 打磨{rounds}遍, 详见 {frames_dir / 'sampling.json'})"
    )

    # 帧数变化时清掉旧帧，避免残留干扰排查
    if frames_dir.exists():
        for old in frames_dir.glob("frame_*.jpg"):
            old.unlink(missing_ok=True)

    frame_paths = extract_frames(video_path, frames_dir, cfg)
    current = generate_narration(
        prompts_dir,
        prompt_name,
        frame_paths,
        model=model,
        max_workers=frame_workers,
        output_path=draft_path,
    )
    print(f"  初稿完成: {draft_path}")

    if rounds > 0:
        for r in range(1, rounds + 1):
            print(f"  打磨第 {r}/{rounds} 遍…")
            # 中间轮写 .p{n}.txt，最后一轮写正式成稿
            out_path = narration_path if r == rounds else narration_dir / f"{name}.p{r}.txt"
            current = run_polish(
                root,
                draft=current,
                frame_paths=frame_paths,
                model=model,
                polish_prompt_name=polish_prompt_name,
                max_workers=frame_workers,
                output_path=out_path,
                round_label=f"打磨{r}/{rounds}",
            )
            print(f"  打磨第 {r}/{rounds} 遍完成: {out_path}")
    else:
        narration_path.write_text(current.strip() + "\n", encoding="utf-8")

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
    """列出目录下全部视频文件（去重、排序；兼容大小写扩展名）。"""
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
        videos.extend(path.glob(f"*{ext.upper()}"))
    return sorted({p.resolve() for p in videos}, key=lambda p: p.name.lower())
