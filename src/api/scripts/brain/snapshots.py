"""主脑周期的本地快照落盘。

包含 `update_factor_library_snapshot`（因子库自更新）与 `write_prompt_snapshot`
（原子替换实时提示词快照），全部外部依赖由调用方通过 kw-only 参数注入。
"""
from __future__ import annotations


def update_factor_library_snapshot(*,
        WORKSPACE_DIR,
        os,
        sys,
        data_dir=None):
    try:
        import time as _time
        shared_dir = data_dir or os.path.join(WORKSPACE_DIR, "data")
        snap_file = os.path.join(shared_dir, "factor_library_snapshot.json")
        try:
            fresh_ttl = float(os.getenv("ASTRA_FACTOR_SNAPSHOT_FRESH_SECONDS", "180") or 180)
        except (TypeError, ValueError):
            fresh_ttl = 180.0
        if fresh_ttl > 0 and os.path.exists(snap_file):
            try:
                if os.path.getsize(snap_file) > 50:
                    age_s = _time.time() - os.path.getmtime(snap_file)
                    if 0 <= age_s < fresh_ttl:
                        print(f"[AI Brain Batch] 复用新鲜因子库快照（age={age_s:.0f}s < {fresh_ttl:.0f}s），跳过重复同步刷新")
                        return
            except OSError:
                pass
        sys.path.append(os.path.join(WORKSPACE_DIR, "scripts"))
        import factor_library
        # 子账户进程的因子快照是跨账户共享的主数据文件：把落盘目标对齐到共享目录，
        # 避免 factor_library 按账户 ASTRA_DATA_DIR 写到 accounts/<id> 下造成副本分叉。
        if hasattr(factor_library, "FACTOR_LIB_CACHE_FILE"):
            factor_library.DATA_DIR = shared_dir
            factor_library.FACTOR_LIB_CACHE_FILE = snap_file
        factor_library.update_factor_library()
    except Exception as e:
        print(f"[AI Brain Batch] Factor Library update warning: {e}")


def write_prompt_snapshot(*,
        AI_LAST_PROMPT_FILE,
        _build_effective_prompt_text,
        effective_system_prompt,
        os,
        prompt,
        time_str):
    try:
        tmp_prompt = AI_LAST_PROMPT_FILE + ".tmp"
        with open(tmp_prompt, "w", encoding="utf-8") as f:
            f.write(_build_effective_prompt_text(
                effective_system_prompt=effective_system_prompt, policy_version="",
                time_str=time_str, prompt=prompt))
        os.replace(tmp_prompt, AI_LAST_PROMPT_FILE)
    except Exception:
        pass

