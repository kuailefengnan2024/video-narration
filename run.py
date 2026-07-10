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

# 视频级并发：同时处理几条视频（长视频建议 1，把并发留给帧）
MAX_WORKERS = 1

# 帧级并发：同一视频内同时打几张图（受 API 限流约束，建议 4~8）
FRAME_WORKERS = 8

PROMPT = "user"

# 打磨：每帧润色轮数（1=一遍，2=两遍…）；每遍完成即写入成稿文件
ENABLE_POLISH = True
POLISH_ROUNDS = 2
POLISH_PROMPT = "polish"

# 视觉模型（火山方舟 Model ID，改这里即可切换）
# 常用：doubao-seed-2-1-pro-260628 / doubao-seed-2-1-turbo-260628 / doubao-seed-1-6-vision-250815
MODEL = "doubao-seed-2-1-pro-260628"

# 抽帧：短片分层插值；>10min 按 seconds_per_frame 线性扩展，无硬封顶
# 本片约 73min、spf=20 → 约 198 帧（目标 ~200）
SAMPLING = FrameSamplingConfig(
    seconds_per_frame=20.0,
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
            polish_rounds=POLISH_ROUNDS,
            polish_prompt_name=POLISH_PROMPT,
            frame_workers=FRAME_WORKERS,
        )
        return video_path, out, None
    except Exception as exc:  # noqa: BLE001 — 并行时单条失败不拖垮整批
        return video_path, None, str(exc)


def main() -> None:
    targets = list_videos(Path(VIDEO_DIR), PROJECT_ROOT)
    if not targets:
        raise SystemExit(f"目录下没有视频: {VIDEO_DIR}")

    workers = max(1, min(MAX_WORKERS, len(targets)))
    polish_flag = f"{POLISH_ROUNDS}遍" if ENABLE_POLISH else "关"
    print(
        f"待处理 {len(targets)} 条视频 | 视频并发 {workers} | "
        f"帧并发 {FRAME_WORKERS} | 打磨 {polish_flag} | 模型: {MODEL}"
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
                print(f"  [FAIL] {name}: {err}")
            else:
                ok += 1
                print(f"  [OK] {name} -> {out}")

    print(f"完成: 成功 {ok}，失败 {fail}")


if __name__ == "__main__":
    main()
