"""
【功能描述】按视频时长分层自适应抽帧，鲁棒送图到 VLM
【输入】视频路径、FrameSamplingConfig 配置
【输出】帧图片路径列表；可选 sampling.json 记录采样决策
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


class VideoToolError(RuntimeError):
    """ffmpeg/ffprobe/opencv 不可用或执行失败。"""


@dataclass
class FrameSamplingConfig:
    """抽帧策略参数 — 在 run.py 顶部统一调整。"""

    # < ultra_short_max（默认 10s）：只抽正中 1 帧
    ultra_short_max: float = 10.0

    tier_medium_max: float = 60.0
    tier_long_max: float = 180.0
    tier_xlong_max: float = 600.0

    tier_medium_cap: int = 5
    tier_long_cap: int = 7
    tier_xlong_cap: int = 9

    # > 10min：从 tier_xlong_cap 起按间隔继续增长，无硬封顶
    # 仍受 min_gap_sec 物理约束（帧间距不能小于该值）
    seconds_per_frame: float = 90.0

    margin_ratio: float = 0.05
    margin_max_sec: float = 2.0
    min_gap_sec: float = 0.4

    jpeg_quality: int = 90  # opencv JPEG 质量；ffmpeg 用 -q:v


@dataclass
class SamplingPlan:
    duration_sec: float
    frame_count: int
    timestamps_sec: list[float]
    config: FrameSamplingConfig = field(repr=False)
    backend: str = "ffmpeg"

    def to_dict(self) -> dict:
        return {
            "duration_sec": round(self.duration_sec, 3),
            "frame_count": self.frame_count,
            "timestamps_sec": [round(t, 3) for t in self.timestamps_sec],
            "policy": "tiered_uncapped_v2",
            "backend": self.backend,
            "config": {
                "seconds_per_frame": self.config.seconds_per_frame,
                "tier_xlong_cap": self.config.tier_xlong_cap,
                "min_gap_sec": self.config.min_gap_sec,
            },
        }


def _has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def probe_duration_sec(video_path: Path) -> float:
    """获取视频时长（秒），优先 ffprobe，回退 opencv。"""
    if not video_path.exists():
        raise FileNotFoundError(f"视频不存在: {video_path}")

    if _has_ffmpeg():
        return _probe_duration_ffprobe(video_path)
    return _probe_duration_opencv(video_path)


def _probe_duration_ffprobe(video_path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    assert ffprobe
    try:
        out = subprocess.check_output(
            [
                ffprobe,
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=nk=1:nw=1",
                str(video_path),
            ],
            text=True,
            stderr=subprocess.STDOUT,
        ).strip()
        duration = float(out)
    except (subprocess.CalledProcessError, ValueError) as exc:
        raise VideoToolError(f"无法读取视频时长: {video_path}") from exc

    if duration <= 0:
        raise VideoToolError(f"视频时长异常 ({duration}s): {video_path}")
    return duration


def _probe_duration_opencv(video_path: Path) -> float:
    try:
        import cv2
    except ImportError as exc:
        raise VideoToolError("未找到 ffmpeg，且 opencv 未安装") from exc

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise VideoToolError(f"opencv 无法打开视频: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    cap.release()

    if fps <= 0 or frame_count <= 0:
        raise VideoToolError(f"无法读取视频时长: {video_path}")
    return frame_count / fps


def compute_frame_count(duration_sec: float, cfg: FrameSamplingConfig) -> int:
    """
    | 时长           | 帧数 |
    |---------------|------|
    | < 10s         | 1（正中） |
    | 10s ~ 1min    | 1 → 5（插值） |
    | 1 ~ 3min      | 5 → 7 |
    | 3 ~ 10min     | 7 → 9 |
    | > 10min       | 9 + (t-600)/seconds_per_frame，无硬封顶 |
    """
    if duration_sec < cfg.ultra_short_max:
        return 1

    anchors: list[tuple[float, int]] = [
        (cfg.ultra_short_max, 1),
        (cfg.tier_medium_max, cfg.tier_medium_cap),
        (cfg.tier_long_max, cfg.tier_long_cap),
        (cfg.tier_xlong_max, cfg.tier_xlong_cap),
    ]

    for (d0, f0), (d1, f1) in zip(anchors, anchors[1:]):
        if duration_sec <= d1:
            t = (duration_sec - d0) / (d1 - d0)
            return max(1, int(round(f0 + t * (f1 - f0))))

    # 长视频：按间隔线性扩展；唯一上限是 min_gap 物理约束
    interval = max(cfg.seconds_per_frame, cfg.min_gap_sec)
    extra = (duration_sec - cfg.tier_xlong_max) / interval
    count = int(round(cfg.tier_xlong_cap + extra))
    max_by_gap = max(1, int(duration_sec / cfg.min_gap_sec) + 1)
    return max(cfg.tier_xlong_cap, min(count, max_by_gap))


def sample_timestamps(duration_sec: float, frame_count: int, cfg: FrameSamplingConfig) -> list[float]:
    if frame_count <= 0:
        return []

    margin = min(cfg.margin_max_sec, duration_sec * cfg.margin_ratio)
    start = margin
    end = max(start, duration_sec - margin)

    if frame_count == 1:
        return [duration_sec / 2]
    elif frame_count == 2:
        ts = [start, end]
    else:
        inner = frame_count - 2
        step = (end - start) / (inner + 1)
        ts = [start] + [start + step * (i + 1) for i in range(inner)] + [end]

    return _enforce_min_gap(ts, duration_sec, cfg.min_gap_sec)


def _enforce_min_gap(timestamps: list[float], duration_sec: float, min_gap: float) -> list[float]:
    if not timestamps:
        return []

    max_frames = len(timestamps)
    resolved: list[float] = []

    for raw in timestamps:
        t = _clamp_float(raw, 0.0, max(0.0, duration_sec - 0.05))
        if resolved and t - resolved[-1] < min_gap:
            t = min(resolved[-1] + min_gap, duration_sec - 0.05)
        if resolved and t <= resolved[-1]:
            continue
        resolved.append(t)

    if len(resolved) < max_frames and duration_sec > min_gap:
        tail = _clamp_float(duration_sec - min_gap * 0.5, 0.0, duration_sec - 0.05)
        if not resolved or tail - resolved[-1] >= min_gap:
            resolved.append(tail)

    return resolved[:max_frames]


def _clamp_float(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def build_sampling_plan(duration_sec: float, cfg: FrameSamplingConfig) -> SamplingPlan:
    count = compute_frame_count(duration_sec, cfg)
    timestamps = sample_timestamps(duration_sec, count, cfg)
    return SamplingPlan(
        duration_sec=duration_sec,
        frame_count=len(timestamps),
        timestamps_sec=timestamps,
        config=cfg,
        backend="ffmpeg" if _has_ffmpeg() else "opencv",
    )


def extract_frames(
    video_path: Path,
    output_dir: Path,
    cfg: FrameSamplingConfig | None = None,
    *,
    write_manifest: bool = True,
) -> list[Path]:
    """按采样计划抽帧，写入 output_dir/frame_NNN.jpg。"""
    cfg = cfg or FrameSamplingConfig()
    output_dir.mkdir(parents=True, exist_ok=True)

    duration = probe_duration_sec(video_path)
    plan = build_sampling_plan(duration, cfg)

    if plan.backend == "ffmpeg":
        paths = _extract_frames_ffmpeg(video_path, output_dir, plan, cfg)
    else:
        paths = _extract_frames_opencv(video_path, output_dir, plan, cfg)

    if write_manifest:
        manifest = output_dir / "sampling.json"
        manifest.write_text(
            json.dumps(plan.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    return paths


def _extract_frames_ffmpeg(
    video_path: Path,
    output_dir: Path,
    plan: SamplingPlan,
    cfg: FrameSamplingConfig,
) -> list[Path]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise VideoToolError("未找到 ffmpeg")

    paths: list[Path] = []
    for i, ts in enumerate(plan.timestamps_sec, start=1):
        out_path = output_dir / f"frame_{i:03d}.jpg"
        cmd = [
            ffmpeg, "-y",
            "-ss", f"{ts:.3f}",
            "-i", str(video_path),
            "-frames:v", "1",
            "-q:v", "2",
            str(out_path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
            stderr = (result.stderr or result.stdout or "").strip()
            raise VideoToolError(
                f"抽帧失败 @ {ts:.2f}s → {out_path.name}"
                + (f"\n{stderr}" if stderr else "")
            )
        paths.append(out_path)
    return paths


def _extract_frames_opencv(
    video_path: Path,
    output_dir: Path,
    plan: SamplingPlan,
    cfg: FrameSamplingConfig,
) -> list[Path]:
    try:
        import cv2
    except ImportError as exc:
        raise VideoToolError("未找到 ffmpeg，且 opencv 未安装") from exc

    paths: list[Path] = []
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise VideoToolError(f"opencv 无法打开视频: {video_path}")

    try:
        for i, ts in enumerate(plan.timestamps_sec, start=1):
            out_path = output_dir / f"frame_{i:03d}.jpg"
            cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000)
            ok, frame = cap.read()
            if not ok or frame is None:
                raise VideoToolError(f"opencv 抽帧失败 @ {ts:.2f}s")
            # Windows 下 cv2.imwrite 对非 ASCII 路径常失败，改用 imencode + 写字节
            ok_enc, buf = cv2.imencode(
                ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, cfg.jpeg_quality]
            )
            if not ok_enc:
                raise VideoToolError(f"opencv 编码失败: {out_path}")
            out_path.write_bytes(buf.tobytes())
            paths.append(out_path)
    finally:
        cap.release()

    return paths
