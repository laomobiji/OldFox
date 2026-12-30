"""Gateway-owned scheduler running existing jobs in isolated subprocesses."""
from __future__ import annotations
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import subprocess
import sys
from typing import Any

from astra_backend.time_utils import parse_beijing
from astra_backend.schedule_store import load_schedule
from astra_backend.backup_store import list_jobs as list_backup_jobs
from astra_gateway.store import GatewayStore

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
BJ_TZ = timezone(timedelta(hours=8))


@dataclass(frozen=True)
class JobSpec:
    name: str
    script: str
    interval_seconds: int | None = None
    timeout_seconds: int = 600
    schedule_key: str = ""
    default_times: tuple[str, ...] = ()
    offset_seconds: int = 0
    args: tuple[str, ...] = ()


JOBS = (
    # trader 周期超时留足投委会预算与单模型重连裕度
    JobSpec("trader", "ai_factor_trader.py", 15 * 60, 1260),
    # 子账户跟单：每分钟同步主账户持仓，只做交易所读写与风控定仓，不调用 AI
    JobSpec("copy_trader", "copy_trader.py", 60, 90, offset_seconds=15),
    # 子账户交易台账：定期按交易所平仓历史对账，补齐手动/历史成交与手续费、资金费等字段
    JobSpec("ledger_sync", "sync_full_ledger.py", 5 * 60, 120, offset_seconds=40),
    # 限价单成交后快速补建主账户追踪器：把成交→建档窗口从 15 分钟缩到约 1 分钟
    JobSpec("tracker_adopt", "tracker_adopt.py", 60, 90, offset_seconds=45),
    JobSpec("protection_watchdog", "protection_watchdog.py", 30, 25),
    JobSpec("event_sentinel", "event_sentinel.py", 60, 50),
    JobSpec("factor_library", "factor_library.py", 60, 55),
    # 每日交易池轮动：把标的池末尾 5 个位置替换为 24H 涨幅最高的 5 个标的
    JobSpec("instrument_pool_rotation", "instrument_pool_rotator.py", None, 180, default_times=("00:05",)),
    JobSpec("news", "news_sentiment_harvester.py", 10 * 60, 300, offset_seconds=180),
    JobSpec("history_ingest", "backtest/ingest_history.py", 6 * 60 * 60, 300, offset_seconds=240,
            args=("--incremental", "--bars", "1m,15m,1H,4H", "--mark-prices", "--oi-history")),
    # OI 数据以 5m 粒度重建，每 6 小时增量回填一次即可保持 30m 鲜度门槛以内
    JobSpec("daily_briefing", "daily_summary_and_backup.py", None, 600, "briefing_times", ("08:00", "20:00")),
    JobSpec("self_improvement", "self_improvement_engine.py", None, 1200, "self_improvement_times", ("02:00", "08:00", "14:00", "20:00")),
)


def backup_job_specs() -> tuple[JobSpec, ...]:
    specs: list[JobSpec] = []
    for index, job in enumerate(list_backup_jobs()):
        if not job.get("enabled"):
            continue
        name = "nightly_backup" if index == 0 or job.get("id") == "nightly-default" else f"backup:{job['id']}"
        specs.append(JobSpec(name, "nightly_backup_and_clean.py", None, 1800, f"backup_job:{job['id']}", tuple(job.get("schedule_times", ["02:00"]))))
    return tuple(specs)


def current_jobs() -> tuple[JobSpec, ...]:
    return (*JOBS, *backup_job_specs())


def trader_targets(job_name: str | None = None) -> list[tuple[str, dict[str, str] | None]]:
    """账户级作业本轮要拉起的账户清单：主账户 + 每个启用且允许托管的注册账户。

    主账户沿用本进程环境（主数据目录 + 主凭证），用 ``None`` 表示不改 env；
    注册账户注入 ``ASTRA_ACCOUNT_ID`` / ``ASTRA_DATA_DIR`` / ``ASTRA_EDITION``，
    各自落到独立数据目录、独立凭证与独立进程锁，从而并行交易。
    普通用户接入的账户默认不托管（``auto_trading=False``），不会被自动交易。

    传入 ``job_name`` 时按作业过滤：``trader`` / ``event_sentinel`` /
    ``self_improvement`` 仅主账户运行；``copy_trader`` 仅注册子账户运行；
    ``protection_watchdog`` 等其余作业仍覆盖主账户 + 子账户。
    """
    main_targets: list[tuple[str, dict[str, str] | None]] = [("main", None)]
    account_targets: list[tuple[str, dict[str, str] | None]] = []
    try:
        from astra_backend.trading_accounts import account_data_dir, is_auto_trading, list_accounts, runtime_overrides
        accounts = list_accounts()
    except Exception:
        if job_name in SUBACCOUNT_ONLY_JOBS:
            return []
        return main_targets
    for account in accounts:
        if not (account.get("enabled") and account.get("has_credentials")):
            continue
        if not is_auto_trading(account):
            continue
        account_id = str(account.get("id") or "")
        if not account_id:
            continue
        try:
            overrides = runtime_overrides(account_id)
        except Exception:
            continue
        if not overrides:
            continue
        label = str(account.get("name") or account_id)
        env = {
            "ASTRA_ACCOUNT_ID": account_id,
            "ASTRA_DATA_DIR": str(account_data_dir(account_id)),
            "ASTRA_EDITION": str(overrides["venue"]).upper(),
        }
        if job_name == "ledger_sync":
            # 子账户台账对账只补历史，不重复推送平仓通知（平仓通知由主账户链路负责）
            env["ASTRA_LEDGER_SYNC_SILENT"] = "1"
        account_targets.append((label, env))
    if job_name in MAIN_ONLY_JOBS:
        return main_targets
    if job_name in SUBACCOUNT_ONLY_JOBS:
        return account_targets
    return main_targets + account_targets


#: 需要按账户扇出运行的作业（主账户或子账户，具体由 trader_targets 过滤）。
ACCOUNT_FANOUT_JOBS = frozenset({
    "trader",
    "copy_trader",
    "ledger_sync",
    "protection_watchdog",
    "event_sentinel",
    "self_improvement",
})
#: 仅主账户运行的账户级作业：子账户跟单主账户，不再独立跑 AI 决策/复盘。
MAIN_ONLY_JOBS = frozenset({"trader", "event_sentinel", "self_improvement"})
#: 仅注册子账户运行的账户级作业。
SUBACCOUNT_ONLY_JOBS = frozenset({"copy_trader", "ledger_sync"})
#: 资源/额度敏感的账户级作业，按账户顺序执行而不是并发，避免因子/记忆/LLM 叠加。
SEQUENTIAL_FANOUT_JOBS = frozenset({"self_improvement"})


def scheduler_snapshot(store: GatewayStore) -> dict[str, Any]:
    schedule = load_schedule()
    now = datetime.now(BJ_TZ)
    jobs = []
    for spec in current_jobs():
        raw = store.get_state(f"job.last.{spec.name}")
        try:
            last = parse_beijing(raw)
        except ValueError:
            last = None
        value = schedule.get(spec.schedule_key) if spec.schedule_key else None
        times = tuple(str(item) for item in value) if isinstance(value, list) else ((str(value),) if isinstance(value, str) else spec.default_times)
        schedule_text = f"每 {spec.interval_seconds // 60} 分钟 (错峰 +{spec.offset_seconds // 60}m)" if (spec.interval_seconds and spec.offset_seconds) else (f"每 {spec.interval_seconds // 60} 分钟" if spec.interval_seconds else "、".join(times))
        jobs.append({
            "name": spec.name,
            "script": spec.script,
            "last_scheduled_at": last.isoformat() if last else "",
            "schedule": schedule_text,
            "timezone": "Asia/Shanghai",
            "overdue": bool(spec.interval_seconds and last and (now - last).total_seconds() > spec.interval_seconds * 2),
            "offset_seconds": spec.offset_seconds,
        })
    return {"jobs": jobs, "recent_runs": store.job_runs(30)}


class GatewayScheduler:
    def __init__(self, store: GatewayStore, max_workers: int = 5):
        self.store = store
        self.executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="astra-job")
        self.running: dict[str, Future[None]] = {}

    def _last_at(self, name: str) -> datetime | None:
        raw = self.store.get_state(f"job.last.{name}")
        try:
            return parse_beijing(raw)
        except ValueError:
            return None

    def initialize_migration_baseline(self, now: datetime | None = None) -> None:
        now = now or datetime.now(BJ_TZ)
        for spec in current_jobs():
            if not self.store.get_state(f"job.last.{spec.name}"):
                self.store.set_state(f"job.last.{spec.name}", now.isoformat())

    def _scheduled_times(self, spec: JobSpec, schedule: dict[str, Any]) -> tuple[str, ...]:
        if spec.schedule_key.startswith("backup_job:"):
            return spec.default_times
        value = schedule.get(spec.schedule_key)
        # Also check fallback keys if list key not found
        if value is None and spec.schedule_key == "self_improvement_times":
            value = schedule.get("self_improvement_time")
        if isinstance(value, list):
            return tuple(str(item) for item in value)
        if isinstance(value, str):
            return (value,)
        return spec.default_times

    def due(self, spec: JobSpec, now: datetime, schedule: dict[str, Any]) -> bool:
        last = self._last_at(spec.name)
        if spec.interval_seconds:
            if spec.name == "trader":
                slot = int(now.timestamp()) // spec.interval_seconds
                last_slot = int(last.timestamp()) // spec.interval_seconds if last else -1
                return slot > last_slot and int(now.timestamp()) % spec.interval_seconds < 120
            if spec.offset_seconds:
                # Staggered execution aligned to clock with offset to prevent resource collisions
                ts = int(now.timestamp())
                slot = (ts - spec.offset_seconds) // spec.interval_seconds
                last_slot = (int(last.timestamp()) - spec.offset_seconds) // spec.interval_seconds if last else -1
                sec_in_slot = (ts - spec.offset_seconds) % spec.interval_seconds
                return slot > last_slot and sec_in_slot < 30
            return not last or (now - last).total_seconds() >= spec.interval_seconds
        minute = now.strftime("%H:%M")
        if minute not in self._scheduled_times(spec, schedule):
            return False
        return not last or last.date() != now.date() or last.strftime("%H:%M") != minute

    @staticmethod
    def _command(spec: JobSpec) -> list[str]:
        command = [sys.executable, str(SCRIPTS / spec.script), *spec.args]
        if spec.schedule_key.startswith("backup_job:"):
            command.extend(["--job-id", spec.schedule_key.split(":", 1)[1]])
        return command

    def _run_account_target(self, spec: JobSpec, extra_env: dict[str, str]) -> tuple[int, str]:
        """账户级子进程：拉起前复查账户仍可托管，并写 pid 文件供停用/删除时终止。"""
        account_id = str(extra_env.get("ASTRA_ACCOUNT_ID") or "")
        try:
            from astra_backend.trading_accounts import get_account, is_auto_trading

            account = get_account(account_id) if account_id else None
        except Exception:
            account = None
        if not account or not account.get("enabled") or not is_auto_trading(account):
            return 0, f"skipped: account {account_id} not eligible"
        pid_path = Path(extra_env.get("ASTRA_DATA_DIR", "")) / f".job_{spec.name}.pid"
        try:
            pid_path.parent.mkdir(parents=True, exist_ok=True)
            proc = subprocess.Popen(
                self._command(spec),
                cwd=ROOT,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={**os.environ, **extra_env},
            )
        except Exception as exc:
            return 1, f"{type(exc).__name__}: {exc}"
        try:
            pid_path.write_text(str(proc.pid), encoding="utf-8")
        except OSError:
            pass
        try:
            try:
                stdout, stderr = proc.communicate(timeout=spec.timeout_seconds)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                return 124, f"timeout after {spec.timeout_seconds}s"
            detail = stderr if proc.returncode else stdout
            return proc.returncode, detail or ""
        finally:
            try:
                pid_path.unlink(missing_ok=True)
            except OSError:
                pass

    def _run_target(self, spec: JobSpec, extra_env: dict[str, str] | None) -> tuple[int, str]:
        """按给定 env 覆盖跑一次作业，返回 (returncode, 日志尾部)。"""
        if extra_env:
            return self._run_account_target(spec, extra_env)
        command = self._command(spec)
        env = {**os.environ, **extra_env} if extra_env else None
        try:
            result = subprocess.run(
                command,
                cwd=ROOT,
                text=True,
                capture_output=True,
                timeout=spec.timeout_seconds,
                env=env,
            )
            detail = result.stderr if result.returncode else result.stdout
            return result.returncode, detail
        except subprocess.TimeoutExpired as exc:
            return 124, f"timeout after {spec.timeout_seconds}s: {exc}"
        except Exception as exc:
            return 1, f"{type(exc).__name__}: {exc}"

    def _execute(self, spec: JobSpec) -> None:
        run_id = self.store.begin_job(spec.name)
        try:
            if spec.name in ACCOUNT_FANOUT_JOBS:
                targets = trader_targets(spec.name)
                if not targets:
                    self.store.finish_job(run_id, 0, "no eligible accounts")
                    return
                if len(targets) == 1:
                    code, detail = self._run_target(spec, targets[0][1])
                    self.store.finish_job(run_id, code, detail[-2000:])
                    return
                if spec.name in SEQUENTIAL_FANOUT_JOBS:
                    results = [(label, self._run_target(spec, extra)) for label, extra in targets]
                else:
                    with ThreadPoolExecutor(max_workers=len(targets), thread_name_prefix="astra-fanout") as pool:
                        futures = [(label, pool.submit(self._run_target, spec, extra)) for label, extra in targets]
                        results = [(label, future.result()) for label, future in futures]
                failures = [code for _, (code, _) in results if code]
                detail = " | ".join(
                    f"[{label}] rc={code} {text.strip()[-500:]}" for label, (code, text) in results
                )[-2000:]
                self.store.finish_job(run_id, failures[0] if failures else 0, detail)
                return
            code, detail = self._run_target(spec, None)
            self.store.finish_job(run_id, code, detail[-2000:])
        except Exception as exc:
            self.store.finish_job(run_id, 1, f"{type(exc).__name__}: {exc}")

    def tick(self, now: datetime | None = None) -> list[str]:
        now = now or datetime.now(BJ_TZ)
        self.running = {name: future for name, future in self.running.items() if not future.done()}
        schedule = load_schedule()
        launched: list[str] = []
        for spec in current_jobs():
            if spec.name in self.running or not self.due(spec, now, schedule):
                continue
            self.store.set_state(f"job.last.{spec.name}", now.isoformat())
            self.running[spec.name] = self.executor.submit(self._execute, spec)
            launched.append(spec.name)
        return launched

    def status(self) -> dict[str, Any]:
        schedule = load_schedule()
        result = []
        now = datetime.now(BJ_TZ)
        for spec in current_jobs():
            last = self._last_at(spec.name)
            schedule_text = f"每 {spec.interval_seconds // 60} 分钟 (错峰 +{spec.offset_seconds // 60}m)" if (spec.interval_seconds and spec.offset_seconds) else (f"每 {spec.interval_seconds // 60} 分钟" if spec.interval_seconds else "、".join(self._scheduled_times(spec, schedule)))
            result.append({
                "name": spec.name,
                "script": spec.script,
                "running": spec.name in self.running and not self.running[spec.name].done(),
                "last_scheduled_at": last.isoformat() if last else "",
                "schedule": schedule_text,
                "timezone": "Asia/Shanghai",
                "overdue": bool(spec.interval_seconds and last and (now - last).total_seconds() > spec.interval_seconds * 2),
                "offset_seconds": spec.offset_seconds,
            })
        return {"jobs": result, "recent_runs": self.store.job_runs(30)}

    def shutdown(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=False)
