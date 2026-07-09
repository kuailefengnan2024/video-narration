"""
【功能描述】从项目根目录 .env 加载密钥等环境变量
【输入】.env 文件路径
【输出】注入 os.environ（不覆盖已有变量）；模型选择不在此文件
"""

from __future__ import annotations

import os
from pathlib import Path


def load_env(env_path: Path) -> None:
    """解析 .env 并 setdefault 到环境变量。"""
    if not env_path.exists():
        return

    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def apply_ark_defaults() -> None:
    """将 .env 中的 ARK 密钥映射到调用所需变量（不含模型 ID）。"""
    if ark_key := os.environ.get("ARK_API_KEY"):
        os.environ.setdefault("APICORE_API_KEY", ark_key)

    os.environ.setdefault(
        "APICORE_BASE_URL",
        "https://ark.cn-beijing.volces.com/api/v3",
    )
