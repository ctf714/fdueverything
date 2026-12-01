# -*- coding: utf-8 -*-
"""
FDU Everything v2.1 - 命令行全功能入口
示例：
  python cli.py status                     # 查看登录态、配置与统计
  python cli.py auth                       # 弹窗扫码登录微信读书
  python cli.py daily                      # 每日全量指纹增量采集（跳过未更新）+ AI总结 + 发布到 site/
  python cli.py crawl --mode tier1         # 仅采集 Tier 1 核心号
  python cli.py summarize                  # 仅对库中待处理/失败推文运行 AI 总结
  python cli.py publish                    # 导出纯净静态契约 site/data/events.json 与 fdu.ics
  python cli.py schedule --time 21:00      # 注册 Windows 每日定时任务
  python cli.py schedule --remove          # 卸载 Windows 每日定时任务
"""
from __future__ import annotations

import argparse
import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from fdu_v2.db import get_settings, get_system_stats, init_db, seed_accounts_from_legacy, update_settings
from fdu_v2.exporter import export_static_site
from fdu_v2.git_publisher import enable_github_actions_pages, get_pages_status, mount_github_action, publish_to_github
from fdu_v2.llm_summarizer import check_llm_status, ingest_manual, process_pending_pipeline
from fdu_v2.scheduler import get_windows_task_status, install_windows_task, remove_windows_task, validate_hhmm
from fdu_v2.weread_auth import check_auth_status, run_qr_login_blocking
from fdu_v2.weread_crawler import crawl_accounts, probe_single_account, select_accounts_for_mode


def _run_crawl_and_publish(
    mode: str,
    start_date: str,
    batch_size: int = 30,
    account: str = "",
    force: bool = False,
    push: bool = True,
) -> None:
    auth = check_auth_status()
    if not auth["ok"]:
        print(f"[!] {auth['message']}")
        print("    请先运行: python cli.py auth")
        sys.exit(1)
    accs = select_accounts_for_mode(mode, batch_size=batch_size, account_name=account)
    print(f"准备增量采集 {len(accs)} 个公众号（起始日期 {start_date}）...")
    cres = crawl_accounts(
        accs,
        start_date=start_date,
        progress_cb=lambda d, t, m: print(" ", m),
        force_refetch=force,
    )
    print("采集完成:", cres)
    lres = process_pending_pipeline(start_date=start_date, progress_cb=lambda m: print(" ", m))
    print("AI 总结完成:", {k: v for k, v in lres.items() if k != "digest"})
    exp = export_static_site(min_date=start_date)
    print("已发布静态契约:", exp["events_json"], f"(事件 {exp['events_count']} 条)")
    if push:
        gres = publish_to_github(progress_cb=lambda m: print(" ", m))
        print("GitHub 自动同步:", gres)
        if not gres.get("ok"):
            sys.exit(2)


def main() -> None:
    init_db()
    seed_accounts_from_legacy()
    settings = get_settings()

    parser = argparse.ArgumentParser(description="FDU Everything v2.1 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="检查系统统计、设置、微信读书登录态与 DeepSeek")
    sub.add_parser("auth", help="打开本机浏览器扫码登录微信读书")

    p_probe = sub.add_parser("probe", help="单号探测微信读书拉取效果")
    p_probe.add_argument("--account", default="复旦大学")

    p_daily = sub.add_parser("daily", help="每日全量指纹增量采集 + AI总结 + 发布到 site/ + 自动推送 GitHub")
    p_daily.add_argument("--start-date", default=settings["start_date"])
    p_daily.add_argument("--force", action="store_true", help="忽略指纹强制重抓")
    p_daily.add_argument("--no-push", action="store_true", help="仅导出本地 site/，跳过推送 GitHub")

    p_crawl = sub.add_parser("crawl", help="按模式增量采集公众号并总结发布")
    p_crawl.add_argument("--mode", choices=["daily", "tier1", "tier2_batch", "single", "all"], default="daily")
    p_crawl.add_argument("--account", default="")
    p_crawl.add_argument("--start-date", default=settings["start_date"])
    p_crawl.add_argument("--batch-size", type=int, default=30)
    p_crawl.add_argument("--force", action="store_true")
    p_crawl.add_argument("--no-push", action="store_true", help="仅导出本地 site/，跳过推送 GitHub")

    p_sum = sub.add_parser("summarize", help="对库中待处理/失败推文运行 AI 总结")
    p_sum.add_argument("--start-date", default=settings["start_date"])
    p_sum.add_argument("--push", action="store_true", help="总结并导出后同步推送 GitHub")

    p_ing = sub.add_parser("ingest", help="手动录入单篇推文链接或文本")
    p_ing.add_argument("--url", default="")
    p_ing.add_argument("--text", default="")
    p_ing.add_argument("--account", default="手动新增推文")

    p_pub = sub.add_parser("publish", help="导出静态事件契约 site/data/events.json 与 fdu.ics")
    p_pub.add_argument("--push", action="store_true", help="导出后自动提交并推送 GitHub 更新线上站点")
    p_exp = sub.add_parser("export", help="publish 别名")
    p_exp.add_argument("--push", action="store_true", help="导出后自动提交并推送 GitHub 更新线上站点")

    p_dep = sub.add_parser("deploy", help="提交推送最新 site/data/* 到 GitHub 并更新线上 Pages")
    p_dep.add_argument("--enable-actions", action="store_true", help="将 GitHub Pages 切换为 GitHub Actions 构建模式")
    p_dep.add_argument("--mount-action", action="store_true", help="推送 .github/workflows/deploy-pages.yml 并启用 Actions 自动部署")

    p_sch = sub.add_parser("schedule", help="配置或查询 Windows 每日定时任务")
    p_sch.add_argument("--time", default="", help="设定每日运行时间 HH:MM（如 21:00）")
    p_sch.add_argument("--remove", action="store_true", help="卸载 Windows 定时任务")

    args = parser.parse_args()

    if args.cmd == "status":
        print("=== 系统统计 ===", get_system_stats())
        print("=== 系统设置 ===", get_settings())
        print("=== Windows定时 ===", get_windows_task_status())
        print("=== GitHub Pages ===", get_pages_status())
        print("=== 微信读书登录态 ===", check_auth_status())
        print("=== DeepSeek ===", check_llm_status())
    elif args.cmd == "auth":
        print("微信读书扫码结果:", run_qr_login_blocking(timeout_sec=180))
    elif args.cmd == "probe":
        print("探测结果:", probe_single_account(args.account))
    elif args.cmd == "daily":
        should_push = (not args.no_push) and bool(settings.get("auto_push_github", True))
        _run_crawl_and_publish("daily", start_date=args.start_date, force=args.force, push=should_push)
    elif args.cmd == "crawl":
        should_push = (not args.no_push) and bool(settings.get("auto_push_github", True))
        _run_crawl_and_publish(
            args.mode,
            start_date=args.start_date,
            batch_size=args.batch_size,
            account=args.account,
            force=args.force,
            push=should_push,
        )
    elif args.cmd == "summarize":
        lres = process_pending_pipeline(start_date=args.start_date, progress_cb=lambda m: print(" ", m))
        print("AI 总结完成:", {k: v for k, v in lres.items() if k != "digest"})
        export_static_site(min_date=args.start_date)
        if args.push:
            print("GitHub 自动同步:", publish_to_github(progress_cb=lambda m: print(" ", m)))
    elif args.cmd == "ingest":
        res = ingest_manual(raw_text=args.text, url=args.url, account_name=args.account)
        print("速录结果:", {k: v for k, v in res.items() if k != "digest"})
        if res.get("ok"):
            export_static_site()
    elif args.cmd in ("publish", "export"):
        print("发布完成:", export_static_site())
        if args.push:
            print("GitHub 自动同步:", publish_to_github(progress_cb=lambda m: print(" ", m)))
    elif args.cmd == "deploy":
        if args.mount_action:
            mres = mount_github_action()
            print("挂载 GitHub Action:", mres)
            if not mres.get("ok"):
                sys.exit(2)
        elif args.enable_actions:
            print("切换 GitHub Actions:", enable_github_actions_pages())
        res = publish_to_github(progress_cb=lambda m: print(" ", m))
        print("部署结果:", res)
        if not res.get("ok"):
            sys.exit(2)
    elif args.cmd == "schedule":
        if args.remove:
            print(remove_windows_task())
        elif args.time:
            hhmm = validate_hhmm(args.time)
            update_settings({"daily_schedule_time": hhmm})
            print(install_windows_task(hhmm))
        else:
            print(get_windows_task_status())


if __name__ == "__main__":
    main()
