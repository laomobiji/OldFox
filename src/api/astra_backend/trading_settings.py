"""Persistent overrides shared by the control plane and trading processes."""
from __future__ import annotations

import json
import os
from collections.abc import Iterable, Mapping
from pathlib import Path

CONTROL_KEYS = frozenset({"ASTRA_ORDER_MODE", "ASTRA_TRADING_PAUSED"})


def config_path(root: Path, *, use_data_dir: bool = True) -> Path:
    # 交易全局配置（风控阈值等）只有主数据目录一份；子账户进程即使 ASTRA_DATA_DIR 指向
    # accounts/<id>，也应读取主目录配置，避免与后台管理页写入的副本分叉。
    base = shared_data_dir(root) if use_data_dir else root / "data"
    return base / "trading_settings.json"


def shared_data_dir(root: Path | None = None) -> Path:
    """跨账户共享的主数据目录（策略库、因子/新闻快照、全局配置等）。

    交易子进程的 ``ASTRA_DATA_DIR`` 指向 ``<主数据目录>/accounts/<id>``，
    共享文件必须回溯一级到主数据目录；普通临时目录（如测试沙箱）保持原样。
    """
    base = (Path(root) if root is not None else Path(__file__).resolve().parents[1]) / "data"
    override = os.environ.get("ASTRA_DATA_DIR", "").strip()
    if not override:
        return base
    resolved = Path(override).expanduser().resolve()
    if resolved.parent.name == "accounts":
        return resolved.parent.parent
    return resolved


def read(path: Path) -> dict[str, str | None]:
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    values = json.loads(raw)
    if not isinstance(values, dict) or any(v is not None and not isinstance(v, str) for v in values.values()):
        raise ValueError(f"Invalid trading settings file: {path}")
    return values


def load_into_environment(path: Path, keys: Iterable[str]) -> None:
    _apply_values(read(path), keys)


def _apply_values(values: Mapping[str, str | None], keys: Iterable[str]) -> None:
    for key in keys:
        if key not in values:
            continue
        value = values[key]
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def save(path: Path, changes: Mapping[str, str | None], initial: Mapping[str, str | None]) -> None:
    from .file_locks import file_lock
    from .policy.io import _atomic_write_json

    with file_lock(path):
        existing = read(path)
        # On the first write, capture the effective legacy configuration.
        values = {key: existing.get(key, value) for key, value in initial.items()}
        values.update(changes)
        _atomic_write_json(path, values)
        _apply_values(values, initial)
