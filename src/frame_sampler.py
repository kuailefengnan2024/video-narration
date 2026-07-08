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
    """ffmpeg/ffprobe 不可用或执行失败。"""


@dataclass
class FrameSamplingConfig:
    """抽帧策略参数 — 在 run.py 顶部统一调整。"""

    min_frames: int = 3
    max_frames: int = 10

    # 时长分层（秒）：锚点间线性插值，针对 Doubao 2.1 控制送图量
    tier_short_max: float = 15.0       # ≤15s：固定 min_frames
    tier_medium_max: float = 60.0      # 60s 锚点
    tier_long_max: float = 180.0       # 3min 锚点
    tier_xlong_max: float = 600.0      # 10min 锚点
    # >10min：max_frames

    tier_medium_cap: int = 5
    tier_long_cap: int = 7
    tier_xlong_cap: int = 9

    # 采样位置：避开片头片尾黑场/转场（时长比例）
    margin_ratio: float = 0.05
    margin_max_sec: float = 2.0

    # 相邻两帧最小间隔（秒），防止超短视频采到几乎相同的画面
    min_gap_sec: float = 0.4

    jpeg_quality: int = 2  # ffmpeg -q:v，2~5 为宜


@dataclass
class SamplingPlan:
    """一次采样的决策结果，便于日志与排查。"""

    duration_sec: float
    frame_count: int
    timestamps_sec: list[float]
    config: FrameSamplingConfig = field(repr=False)

    def to_dict(self) -> dict:
        return {
            "duration_sec": round(self.duration_sec, 3),
            "frame_count": self.frame_count,
            "timestamps_sec": [round(t, 3) for t in self.timestamps_sec],
            "policy": "tiered_anchor_v1",
            "config": {
                "min_frames": self.config.min_frames,
                "max_frames": self.config.max_frames,
            },
        }


def _require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise VideoToolError(f"未找到 {name}，请安装 ffmpeg 并加入 PATH")
    return path


def probe_duration_sec(video_path: Path) -> float:
    """用 ffprobe 获取视频时长（秒）。"""
    ffprobe = _require_tool("ffprobe")
    if not video_path.exists():
        raise FileNotFoundError(f"视频不存在: {video_path}")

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


def compute_frame_count(duration_sec: float, cfg: FrameSamplingConfig) -> int:
    """
    按时长分层计算送 VLM 的帧数（锚点间线性插值，避免档位边界突变）。

    | 时长锚点   | 帧数锚点              |
    |-----------|----------------------|
    | ≤15s      | min_frames（默认 3）  |
    | 60s       | tier_medium_cap（5）  |
    | 180s      | tier_long_cap（7）    |
    | 600s      | tier_xlong_cap（9）   |
    | >600s     | max_frames（默认 10） |
    """
    if duration_sec <= cfg.tier_short_max:
        return cfg.min_frames

    anchors: list[tuple[float, int]] = [
        (cfg.tier_short_max, cfg.min_frames),
        (cfg.tier_medium_max, cfg.tier_medium_cap),
        (cfg.tier_long_max, cfg.tier_long_cap),
        (cfg.tier_xlong_max, cfg.tier_xlong_cap),
    ]

    for (d0, f0), (d1, f1) in zip(anchors, anchors[1:]):
        if duration_sec <= d1:
            t = (duration_sec - d0) / (d1 - d0)
            return _clamp(int(round(f0 + t * (f1 - f0))), cfg.min_frames, cfg.max_frames)

    return cfg.max_frames


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def sample_timestamps(duration_sec: float, frame_count: int, cfg: FrameSamplingConfig) -> list[float]:
    """
    生成采样时间点：首帧 + 尾帧锚定，中间均匀插值。
    避开片头片尾 margin，超短视频保证最小间隔。
    """
    if frame_count <= 0:
        return []

    margin = min(cfg.margin_max_sec, duration_sec * cfg.margin_ratio)
    start = margin
    end = max(start, duration_sec - margin)

    if frame_count == 1:
        ts = [duration_sec / 2]
    elif frame_count == 2:
        ts = [start, end]
    else:
        inner = frame_count - 2
        step = (end - start) / (inner + 1)
        ts = [start] + [start + step * (i + 1) for i in range(inner)] + [end]

    return _enforce_min_gap(ts, duration_sec, cfg.min_gap_sec)


def _enforce_min_gap(timestamps: list[float], duration_sec: float, min_gap: float) -> list[float]:
    """保证相邻时间戳间距，避免超短素材采到重复画面。"""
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

    # 间隔约束可能挤掉尾部帧，从尾部回补锚点
    if len(resolved) < max_frames and duration_sec > min_gap:
        tail = _clamp_float(duration_sec - min_gap * 0.5, 0.0, duration_sec - 0.05)
        if not resolved or tail - resolved[-1] >= min_gap:
            resolved.append(tail)

    return resolved[:max_frames]


def _clamp_float(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def build_sampling_plan(duration_sec: float, cfg: FrameSamplingConfig) -> SamplingPlan:
    """根据时长生成完整采样计划（不实际抽帧）。"""
    count = compute_frame_count(duration_sec, cfg)
    timestamps = sample_timestamps(duration_sec, count, cfg)
    return SamplingPlan(
        duration_sec=duration_sec,
        frame_count=len(timestamps),
        timestamps_sec=timestamps,
        config=cfg,
    )


def extract_frames(
    video_path: Path,
    output_dir: Path,
    cfg: FrameSamplingConfig | None = None,
    *,
    write_manifest: bool = True,
) -> list[Path]:
    """
    按采样计划抽帧，写入 output_dir/frame_NNN.jpg。
    失败时抛出 VideoToolError，附带 ffmpeg  stderr。
    """
    cfg = cfg or FrameSamplingConfig()
    ffmpeg = _require_tool("ffmpeg")
    output_dir.mkdir(parents=True, exist_ok=True)

    duration = probe_duration_sec(video_path)
    plan = build_sampling_plan(duration, cfg)

    paths: list[Path] = []
    for i, ts in enumerate(plan.timestamps_sec, start=1):
        out_path = output_dir / f"frame_{i:03d}.jpg"
        cmd = [
            ffmpeg, "-y",
            "-ss", f"{ts:.3f}",
            "-i", str(video_path),
            "-frames:v", "1",
            "-q:v", str(cfg.jpeg_quality),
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

    if write_manifest:
        manifest = output_dir / "sampling.json"
        manifest.write_text(
            json.dumps(plan.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    return paths
