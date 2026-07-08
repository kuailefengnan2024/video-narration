"""
【功能描述】本地运行入口：批量或单条生成创意旁白草案
【输入】顶部视频路径 / PROMPT / 抽帧参数；环境变量 APICORE_*
【输出】旁白写入 outputs/narration/，剪辑时直接打开选用
"""

from pathlib import Path

from src.frame_sampler import FrameSamplingConfig
from src.pipeline import list_videos, run_pipeline

# ── 参数区（直接修改后运行，不用命令行 flag）────────────────────────

MODE = "single"  # single = 处理一个视频；batch = 处理目录下全部视频

# 单个视频路径（MODE=single 时填写）
# 支持绝对路径，或相对本项目根目录的路径
VIDEO_PATH = r"inputs/video/example.mp4"

# 批量视频目录（MODE=batch 时填写）
# 留空则默认 inputs/video/
VIDEO_DIR = r""

PROMPT = "user"  # prompts/ 下的入口文档

# 抽帧：Doubao 2.1 送图宜少，默认已压低（详见 README）
SAMPLING = FrameSamplingConfig(
    min_frames=3,
    max_frames=10,
)

# 模型：Doubao 2.1，通过环境变量注入（按 apicore 控制台 endpoint 填写）
# APICORE_MODEL=doubao-2.1-...

# ── 执行 ────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_VIDEO_DIR = PROJECT_ROOT / "inputs" / "video"


def _resolve_targets() -> list[Path]:
    if MODE == "single":
        return [Path(VIDEO_PATH)]
    if MODE == "batch":
        video_dir = Path(VIDEO_DIR) if VIDEO_DIR.strip() else DEFAULT_VIDEO_DIR
        targets = list_videos(video_dir, PROJECT_ROOT)
        if not targets:
            raise SystemExit(f"目录下没有视频: {video_dir}")
        return targets
    raise ValueError(f"未知 MODE: {MODE}，仅支持 single / batch")


def main() -> None:
    targets = _resolve_targets()
    print(f"待处理 {len(targets)} 条视频")
    for video_path in targets:
        out = run_pipeline(
            video_path,
            PROJECT_ROOT,
            prompt_name=PROMPT,
            sampling=SAMPLING,
        )
        print(f"  ✓ {out}")


if __name__ == "__main__":
    main()
