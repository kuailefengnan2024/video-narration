"""
【功能描述】本地运行入口：按文件夹并行生成创意旁白（初稿 + 打磨）
【输入】顶部 VIDEO_DIR / MODEL / 并发数 / 是否打磨；密钥来自 .env
【输出】outputs/narration/*.txt（成稿）与 *.draft.txt（初稿）
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from src.env_loader import apply_ark_defaults, load_env
from src.frame_sampler import FrameSamplingConfig
from src.pipeline import list_videos, run_pipeline

# ── 参数区（直接修改后运行，不用命令行 flag）────────────────────────

# 视频文件夹：处理该目录下全部视频（相对项目根或绝对路径均可）
VIDEO_DIR = r"inputs/video"

# 并发数：同时处理几条视频（受 API 限流约束，建议 2~4）
MAX_WORKERS = 3

PROMPT = "user"

# 二轮打磨：对照 style + background + 初稿，再压一轮到极致
ENABLE_POLISH = True
POLISH_PROMPT = "polish"

# 视觉模型（火山方舟 Model ID，改这里即可切换）
# 常用：doubao-seed-2-1-pro-260628 / doubao-seed-2-1-turbo-260628 / doubao-seed-1-6-vision-250815
MODEL = "doubao-seed-2-1-pro-260628"

SAMPLING = FrameSamplingConfig(
    min_frames=3,
    max_frames=10,
)

# ── 执行 ────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent

load_env(PROJECT_ROOT / ".env")
apply_ark_defaults()


def _process_one(video_path: Path) -> tuple[Path, Path | None, str | None]:
    """处理单条视频，返回 (视频路径, 旁白路径, 错误信息)。"""
    try:
        out = run_pipeline(
            video_path,
            PROJECT_ROOT,
            prompt_name=PROMPT,
            sampling=SAMPLING,
            model=MODEL,
            enable_polish=ENABLE_POLISH,
            polish_prompt_name=POLISH_PROMPT,
        )
        return video_path, out, None
    except Exception as exc:  # noqa: BLE001 — 并行时单条失败不拖垮整批
        return video_path, None, str(exc)


def main() -> None:
    targets = list_videos(Path(VIDEO_DIR), PROJECT_ROOT)
    if not targets:
        raise SystemExit(f"目录下没有视频: {VIDEO_DIR}")

    workers = max(1, min(MAX_WORKERS, len(targets)))
    polish_flag = "开" if ENABLE_POLISH else "关"
    print(
        f"待处理 {len(targets)} 条视频 | 并发 {workers} | "
        f"打磨 {polish_flag} | 模型: {MODEL}"
    )
    print(
        f"目录: "
        f"{Path(VIDEO_DIR) if Path(VIDEO_DIR).is_absolute() else PROJECT_ROOT / VIDEO_DIR}"
    )

    ok, fail = 0, 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_process_one, path): path for path in targets}
        for future in as_completed(futures):
            video_path, out, err = future.result()
            name = video_path.name
            if err:
                fail += 1
                print(f"  ✗ {name}: {err}")
            else:
                ok += 1
                print(f"  ✓ {name} → {out}")

    print(f"完成: 成功 {ok}，失败 {fail}")


if __name__ == "__main__":
    main()
