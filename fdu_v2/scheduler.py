# -*- coding: utf-8 -*-
"""
FDU Everything v2.1 - 每日定时调度模块
同时支持：
1. 管理后台进程内定时线程（实时读取 settings.daily_schedule_time 与 schedule_enabled，后台改时间即刻生效）
2. Windows 任务计划程序 (schtasks) 一键注册/更新/删除，实现无人值守静默运行 python cli.py daily
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict

from fdu_v2.config import DATA_DIR, ROOT_DIR
from fdu_v2.db import get_settings

WINDOWS_TASK_NAME = "FDU_Everything_v2_DailySync"
DAILY_RUNNER_BAT = os.path.join(DATA_DIR, "run_daily_sync.bat")
DAILY_SYNC_LOG = os.path.join(DATA_DIR, "daily_sync.log")
_SCHEDULER_STARTED = False
_LAST_TRIGGERED_DATE = ""


def validate_hhmm(time_str: str) -> str:
    t = (time_str or "").strip()
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", t):
        raise ValueError("时间格式必须为 HH:MM（24小时制，例如 21:00 或 08:30）")
    return t


def start_in_process_scheduler(trigger_daily_fn: Callable[[], None]) -> None:
    """启动后台守护线程：每 25 秒检查是否到达每日设定采集时间"""
    global _SCHEDULER_STARTED
    if _SCHEDULER_STARTED:
        return
    _SCHEDULER_STARTED = True

    def _loop() -> None:
        global _LAST_TRIGGERED_DATE
        while True:
            try:
                cfg = get_settings()
                if cfg.get("schedule_enabled"):
                    target_hm = (cfg.get("daily_schedule_time") or "21:00").strip()
                    now = datetime.now()
                    today = now.strftime("%Y-%m-%d")
                    cur_hm = now.strftime("%H:%M")
                    if cur_hm == target_hm and _LAST_TRIGGERED_DATE != today and cfg.get("last_sync_date") != today:
                        _LAST_TRIGGERED_DATE = today
                        trigger_daily_fn()
            except Exception:
                pass
            time.sleep(25)

    t = threading.Thread(target=_loop, daemon=True, name="fdu-daily-scheduler")
    t.start()


def get_windows_task_status() -> Dict[str, Any]:
    """查询 Windows 任务计划程序中是否已安装每日同步任务"""
    if sys.platform != "win32":
        return {"supported": False, "installed": False, "message": "非 Windows 环境"}
    try:
        r = subprocess.run(
            ["schtasks", "/Query", "/TN", WINDOWS_TASK_NAME, "/FO", "LIST"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if r.returncode == 0:
            return {
                "supported": True,
                "installed": True,
                "task_name": WINDOWS_TASK_NAME,
                "detail": r.stdout.strip()[:400],
            }
        return {"supported": True, "installed": False, "task_name": WINDOWS_TASK_NAME, "detail": ""}
    except Exception as e:
        return {"supported": True, "installed": False, "error": str(e)}


def _write_daily_runner_bat() -> str:
    """生成无人值守批处理脚本（置于 gitignored 的 data/ 目录），统一记录日志并执行采集+自动推送"""
    os.makedirs(DATA_DIR, exist_ok=True)
    cli_path = os.path.join(ROOT_DIR, "cli.py")
    py_exe = sys.executable
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        f'cd /d "{ROOT_DIR}"',
        "set HTTP_PROXY=",
        "set HTTPS_PROXY=",
        "set ALL_PROXY=",
        f'echo ================================================== >> "{DAILY_SYNC_LOG}"',
        f'echo [%date% %time%] FDU Everything daily sync start >> "{DAILY_SYNC_LOG}"',
        f'"{py_exe}" "{cli_path}" daily >> "{DAILY_SYNC_LOG}" 2>&1',
        f'echo [%date% %time%] FDU Everything daily sync exit=%errorlevel% >> "{DAILY_SYNC_LOG}"',
        "",
    ]
    with open(DAILY_RUNNER_BAT, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(lines))
    return DAILY_RUNNER_BAT


def install_windows_task(time_hhmm: str) -> Dict[str, Any]:
    """注册或更新 Windows 每日定时任务（静默运行采集 -> AI总结 -> 导出 -> 自动推送 GitHub & 更新 Pages）"""
    if sys.platform != "win32":
        return {"ok": False, "message": "仅支持 Windows 任务计划程序"}
    hhmm = validate_hhmm(time_hhmm)
    bat_path = _write_daily_runner_bat()
    tr_cmd = f'cmd /c "{bat_path}"'
    try:
        r = subprocess.run(
            [
                "schtasks", "/Create", "/F",
                "/SC", "DAILY",
                "/ST", hhmm,
                "/TN", WINDOWS_TASK_NAME,
                "/TR", tr_cmd,
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if r.returncode == 0:
            return {
                "ok": True,
                "message": f"已注册 Windows 每日定时任务（每天 {hhmm} 自动增量采集、更新静态看板并推送 GitHub）",
                "runner_bat": bat_path,
                "log_path": DAILY_SYNC_LOG,
            }
        return {"ok": False, "message": f"注册失败: {(r.stderr or r.stdout).strip()}"}
    except Exception as e:
        return {"ok": False, "message": f"调用 schtasks 失败: {e}"}


def remove_windows_task() -> Dict[str, Any]:
    if sys.platform != "win32":
        return {"ok": False, "message": "仅支持 Windows"}
    try:
        r = subprocess.run(
            ["schtasks", "/Delete", "/F", "/TN", WINDOWS_TASK_NAME],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if r.returncode == 0:
            return {"ok": True, "message": "已卸载 Windows 定时任务"}
        return {"ok": False, "message": (r.stderr or r.stdout).strip() or "任务不存在"}
    except Exception as e:
        return {"ok": False, "message": str(e)}
