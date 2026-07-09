"""
【功能描述】本地运行入口：批量或单条生成创意旁白草案
【输入】顶部视频路径 / 模型 / PROMPT / 抽帧参数；密钥来自 .env
【输出】旁白写入 outputs/narration/，剪辑时直接打开选用
"""

from pathlib import Path

from src.env_loader import apply_ark_defaults, load_env
from src.frame_sampler import FrameSamplingConfig
from src.pipeline import list_videos, run_pipeline

# ── 参数区（直接修改后运行，不用命令行 flag）────────────────────────

MODE = "list"  # single | batch | list

# 显式视频列表（MODE=list 时使用，可填绝对路径）
VIDEO_PATHS = [
    r"C:\Users\Admin\AppData\Local\JianyingPro\User Data\Projects\com.lveditor.draft\.cloud_cache_3389124890604531\0116-2-副本\video\ABDINYM0-4FN5-G34E-GYO4-CECA1GAVKAJV.mp4",
    r"C:\Users\Admin\AppData\Local\JianyingPro\User Data\Projects\com.lveditor.draft\.cloud_cache_3389124890604531\0116-2-副本\video\YJ19WLAM-L9R9-SYMR-HNUP-HDDHJ5P9L5NC.mp4",
    r"C:\Users\Admin\AppData\Local\JianyingPro\User Data\Projects\com.lveditor.draft\.cloud_cache_3389124890604531\0116-2-副本\video\2E5XRHNN-EVMI-4ATK-PJ3V-ZCP8S5IS3XKR.mp4",
]

# 单个视频（MODE=single）
VIDEO_PATH = r"inputs/video/example.mp4"

# 批量目录（MODE=batch，留空则 inputs/video/）
VIDEO_DIR = r""

PROMPT = "user"

# 视觉模型（火山方舟 Model ID，改这里即可切换）
# 常用：doubao-seed-2-1-pro-260628 / doubao-seed-2-1-turbo-260628 / doubao-seed-1-6-vision-250815
MODEL = "doubao-seed-2-1-pro-260628"

SAMPLING = FrameSamplingConfig(
    min_frames=3,
    max_frames=10,
)

# ── 执行 ────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_VIDEO_DIR = PROJECT_ROOT / "inputs" / "video"

load_env(PROJECT_ROOT / ".env")
apply_ark_defaults()


def _resolve_targets() -> list[Path]:
    if MODE == "list":
        return [Path(p) for p in VIDEO_PATHS]
    if MODE == "single":
        return [Path(VIDEO_PATH)]
    if MODE == "batch":
        video_dir = Path(VIDEO_DIR) if VIDEO_DIR.strip() else DEFAULT_VIDEO_DIR
        targets = list_videos(video_dir, PROJECT_ROOT)
        if not targets:
            raise SystemExit(f"目录下没有视频: {video_dir}")
        return targets
    raise ValueError(f"未知 MODE: {MODE}，支持 single / batch / list")


def main() -> None:
    targets = _resolve_targets()
    print(f"待处理 {len(targets)} 条视频 | 模型: {MODEL}")
    for video_path in targets:
        out = run_pipeline(
            video_path,
            PROJECT_ROOT,
            prompt_name=PROMPT,
            sampling=SAMPLING,
            model=MODEL,
        )
        print(f"  ✓ {out}")


if __name__ == "__main__":
    main()
