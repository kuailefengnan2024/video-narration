"""
【功能描述】封装 Doubao 视觉模型调用；单帧送图、帧级并行、完成即落盘
【输入】提示词、帧路径、model、并发数、输出路径；密钥来自环境变量
【输出】各帧旁白按序号拼接；每完成一帧立即刷新输出文件
"""

from __future__ import annotations

import base64
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from openai import OpenAI

from .prompt_loader import resolve_prompt

FRAME_HEADING = re.compile(r"【画面\s*(\d+)】")
FRAME_SECTION = re.compile(
    r"(【画面\s*\d+】.*?)(?=【画面\s*\d+】|\Z)",
    re.DOTALL,
)


def _image_to_data_url(image_path: Path) -> str:
    suffix = image_path.suffix.lower().lstrip(".")
    mime = "jpeg" if suffix in {"jpg", "jpeg"} else suffix or "jpeg"
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:image/{mime};base64,{b64}"


def _build_messages(prompt: str, frame_paths: list[Path] | None) -> list[dict]:
    if not frame_paths:
        return [{"role": "user", "content": prompt}]

    content: list[dict] = [{"type": "text", "text": prompt}]
    for i, frame in enumerate(frame_paths, start=1):
        label = f"【画面 {i}】" if len(frame_paths) > 1 else "【当前画面】"
        content.append({"type": "text", "text": label})
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": _image_to_data_url(frame)},
            }
        )
    return [{"role": "user", "content": content}]


def chat(
    prompt: str,
    *,
    model: str,
    frame_paths: list[Path] | None = None,
    temperature: float = 0.8,
    max_tokens: int = 4096,
) -> str:
    """通用多模态 / 纯文本调用。"""
    api_key = os.environ.get("APICORE_API_KEY") or os.environ.get("ARK_API_KEY")
    base_url = os.environ.get(
        "APICORE_BASE_URL",
        "https://ark.cn-beijing.volces.com/api/v3",
    )

    if not api_key:
        raise RuntimeError("未设置 APICORE_API_KEY 或 ARK_API_KEY")
    if not model:
        raise RuntimeError("未指定 model，请在 run.py 顶部设置 MODEL")

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=180.0)
    messages = _build_messages(prompt, frame_paths)

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )

    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise RuntimeError("模型返回空内容")
    return content


def _normalize_frame_section(text: str, frame_index: int) -> str:
    """去掉围栏，并把画面编号校正为当前序号。"""
    body = text.strip()
    if body.startswith("---"):
        body = body[3:].lstrip()
    if body.endswith("---"):
        body = body[:-3].rstrip()

    if FRAME_HEADING.search(body):
        body = FRAME_HEADING.sub(f"【画面 {frame_index}】", body, count=1)
    else:
        body = f"【画面 {frame_index}】\n{body}"
    return body.strip()


def split_frame_sections(draft: str) -> dict[int, str]:
    """按【画面 N】切分初稿，供逐帧打磨。"""
    sections: dict[int, str] = {}
    for match in FRAME_SECTION.finditer(draft.strip()):
        block = match.group(1).strip()
        heading = FRAME_HEADING.search(block)
        if not heading:
            continue
        idx = int(heading.group(1))
        sections[idx] = block
    return sections


def join_sections(sections: dict[int, str]) -> str:
    """按画面序号拼接已完成段落。"""
    return "\n\n".join(sections[i] for i in sorted(sections))


def _flush_output(path: Path | None, sections: dict[int, str]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    text = join_sections(sections)
    path.write_text((text + "\n") if text else "", encoding="utf-8")


def _run_frames_parallel(
    *,
    label: str,
    total: int,
    workers: int,
    output_path: Path | None,
    tasks: list[tuple[int, object]],
) -> str:
    """
    并行跑各帧任务；每完成一帧立即按序号刷新 output_path。
    tasks: [(frame_index, callable_returning_str), ...]
    """
    if total == 0:
        raise ValueError(f"没有可{label}的帧")

    sections: dict[int, str] = {}
    errors: dict[int, str] = {}
    lock = threading.Lock()
    workers = max(1, min(workers, total))

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("", encoding="utf-8")

    print(f"  {label}: {total} 帧 | 并行 {workers} | 完成即写入 {output_path or '(仅内存)'}")

    def _call(index: int, fn):
        return index, fn()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_call, i, fn): i for i, fn in tasks}
        for future in as_completed(futures):
            index = futures[future]
            try:
                _, text = future.result()
            except Exception as exc:  # noqa: BLE001 — 单帧失败不拖垮整批
                errors[index] = str(exc)
                print(f"  [{label}] {index}/{total} 失败: {exc}")
                continue

            with lock:
                sections[index] = text
                done = len(sections)
                _flush_output(output_path, sections)
                preview = text.splitlines()[0] if text else ""
            print(f"  [{label}] {index}/{total} 完成 ({done}/{total}) {preview}")

    if errors and len(sections) == 0:
        detail = "; ".join(f"#{i}: {e}" for i, e in sorted(errors.items()))
        raise RuntimeError(f"{label}全部失败: {detail}")

    if errors:
        missing = ", ".join(f"#{i}" for i in sorted(errors))
        print(f"  [{label}] 部分失败已跳过: {missing}")

    return join_sections(sections)


def generate_narration(
    prompts_dir: Path,
    prompt_name: str,
    frame_paths: list[Path],
    *,
    model: str,
    max_workers: int = 6,
    output_path: Path | None = None,
) -> str:
    """初稿：单帧送图、帧级并行；每完成一帧刷新 output_path。"""
    total = len(frame_paths)

    def _make_task(i: int, path: Path):
        def _run() -> str:
            prompt = resolve_prompt(
                prompts_dir,
                prompt_name,
                variables={
                    "frame_index": str(i),
                    "frame_total": str(total),
                },
            )
            raw = chat(prompt, model=model, frame_paths=[path], temperature=0.8)
            return _normalize_frame_section(raw, i)

        return _run

    tasks = [(i, _make_task(i, path)) for i, path in enumerate(frame_paths, start=1)]
    return _run_frames_parallel(
        label="初稿",
        total=total,
        workers=max_workers,
        output_path=output_path,
        tasks=tasks,
    )


def polish_narration_parallel(
    prompts_dir: Path,
    polish_prompt_name: str,
    draft: str,
    frame_paths: list[Path],
    *,
    model: str,
    max_workers: int = 6,
    output_path: Path | None = None,
    label: str = "打磨",
) -> str:
    """打磨：按画面切分初稿，单帧并行打磨；每完成一帧刷新 output_path。"""
    total = len(frame_paths)
    sections = split_frame_sections(draft)

    def _make_task(i: int, path: Path):
        section = sections.get(i)
        if not section:
            section = f"【画面 {i}】\n（初稿缺失，请根据画面重写三个候选）"
            print(f"  警告: 初稿缺少画面 {i}，将按画面重写")

        def _run() -> str:
            prompt = resolve_prompt(
                prompts_dir,
                polish_prompt_name,
                variables={
                    "draft": section,
                    "frame_index": str(i),
                    "frame_total": str(total),
                },
            )
            raw = chat(prompt, model=model, frame_paths=[path], temperature=0.65)
            return _normalize_frame_section(raw, i)

        return _run

    tasks = [(i, _make_task(i, path)) for i, path in enumerate(frame_paths, start=1)]
    return _run_frames_parallel(
        label=label,
        total=total,
        workers=max_workers,
        output_path=output_path,
        tasks=tasks,
    )
