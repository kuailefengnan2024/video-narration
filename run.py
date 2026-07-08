"""
【功能描述】本地运行入口：批量或单条生成创意旁白草案
【输入】顶部 MODE / PROMPT / 抽帧参数；环境变量 APICORE_*
【输出】旁白写入 outputs/narration/，剪辑时直接打开选用
"""

from pathlib import Path

from src.frame_sampler import FrameSamplingConfig
from src.pipeline import list_videos, run_pipeline

# ── 参数区（直接修改后运行，不用命令行 flag）────────────────────────

MODE = "batch"          # single | batch
VIDEO_NAME = "example"  # MODE=single 时生效
PROMPT = "user"         # prompts/ 下的入口文档

# 抽帧：Doubao 2.1 送图宜少，默认已压低（详见 README）
SAMPLING = FrameSamplingConfig(
    min_frames=3,    # ≤15s 固定
    max_frames=10,   # 长视频封顶
)

# 模型：Doubao 2.1，通过环境变量注入（按 apicore 控制台 endpoint 填写）
# APICORE_MODEL=doubao-2.1-...

# ── 执行 ────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent
VIDEO_DIR = PROJECT_ROOT / "inputs" / "video"


def main() -> None:
    if MODE == "single":
        targets = [VIDEO_NAME]
    elif MODE == "batch":
        targets = list_videos(VIDEO_DIR)
        if not targets:
            raise SystemExit("inputs/video/ 下没有视频，请先放入素材")
    else:
        raise ValueError(f"未知 MODE: {MODE}，仅支持 single / batch")

    print(f"待处理 {len(targets)} 条视频")
    for name in targets:
        out = run_pipeline(name, PROJECT_ROOT, prompt_name=PROMPT, sampling=SAMPLING)
        print(f"  ✓ {name} → {out}")


if __name__ == "__main__":
    main()
