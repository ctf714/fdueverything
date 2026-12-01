# -*- coding: utf-8 -*-
"""
FDU Everything v2.1 - 独立本地后端管理服务 (127.0.0.1:8081)
与纯静态前端 site/ 物理分离，提供完整后台运维与 CRUD API：
- 登录认证（微信读书扫码 / Cookie 表格导入 / 探测）
- 时间与定时设置（start_date / daily_schedule_time / 内置定时 / Windows 任务计划程序）
- 公众号增删改查（含永久排除名单与指纹状态）
- 推文增删与重试（支持手动贴链接或文本并立即 AI 提取）
- 事件增删改与上下架（保护人工编辑不被自动覆盖）
- 一键指纹增量采集 & 发布到 site/data/events.json
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Dict

from flask import Flask, jsonify, request, send_from_directory

from fdu_v2.config import (
    ADMIN_DIR,
    ADMIN_HOST,
    ADMIN_PORT,
    CATEGORY_COLORS,
    EVENT_TYPES,
    SITE_HOST,
    SITE_PORT,
)
from fdu_v2.db import (
    create_account,
    create_crawl_run,
    create_manual_event,
    delete_account,
    delete_article,
    delete_event,
    get_article_by_id,
    get_digest,
    get_settings,
    get_system_stats,
    init_db,
    list_accounts,
    list_articles,
    list_crawl_runs,
    list_events,
    seed_accounts_from_legacy,
    set_article_status,
    update_account,
    update_crawl_run,
    update_event,
    update_settings,
)
from fdu_v2.exporter import export_static_site
from fdu_v2.git_publisher import get_pages_status, publish_to_github
from fdu_v2.llm_summarizer import (
    check_llm_status,
    extract_events_from_articles,
    generate_digest,
    ingest_manual,
    process_pending_pipeline,
)
from fdu_v2.scheduler import (
    get_windows_task_status,
    install_windows_task,
    remove_windows_task,
    start_in_process_scheduler,
    validate_hhmm,
)
from fdu_v2.weread_auth import (
    check_auth_status,
    get_login_state,
    import_auth_from_text,
    start_qr_login_async,
)
from fdu_v2.weread_crawler import crawl_accounts, probe_single_account, select_accounts_for_mode

admin_app = Flask(__name__, static_folder=None)

_JOB_LOCK = threading.Lock()
_JOB_STATE: Dict[str, Any] = {
    "running": False,
    "run_id": None,
    "mode": "",
    "stage": "idle",
    "message": "",
    "done": 0,
    "total": 0,
    "unchanged": 0,
    "new_articles": 0,
    "result": None,
    "updated_at": "",
}


def _set_job(**kwargs: Any) -> None:
    for k, v in kwargs.items():
        if v is not None and k in _JOB_STATE:
            _JOB_STATE[k] = v
    _JOB_STATE["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _run_pipeline_worker(
    mode: str,
    start_date: str,
    batch_size: int,
    account_name: str,
    force_refetch: bool,
) -> None:
    run_id = create_crawl_run(mode=mode)
    _JOB_STATE["run_id"] = run_id
    _JOB_STATE["mode"] = mode

    try:
        crawl_res = {
            "accounts_total": 0,
            "accounts_done": 0,
            "accounts_unchanged": 0,
            "articles_new": 0,
            "stopped_reason": "",
        }

        if mode != "summarize_only":
            accounts = select_accounts_for_mode(mode=mode, batch_size=batch_size, account_name=account_name)
            if not accounts:
                _set_job(running=False, stage="error", message="未找到符合条件的公众号")
                update_crawl_run(run_id, status="failed", message="未找到符合条件的公众号", finished=True)
                return

            _set_job(
                running=True,
                stage="crawling",
                message=f"开始增量采集 {len(accounts)} 个公众号（起始日期 {start_date}）...",
                done=0,
                total=len(accounts),
                unchanged=0,
                new_articles=0,
            )
            update_crawl_run(run_id, accounts_total=len(accounts), message="增量采集中")

            def _on_crawl(done_cnt: int, total_cnt: int, msg: str) -> None:
                _set_job(stage="crawling", message=msg, done=done_cnt, total=total_cnt)

            crawl_res = crawl_accounts(
                accounts=accounts,
                start_date=start_date,
                progress_cb=_on_crawl,
                force_refetch=force_refetch,
            )
            update_crawl_run(
                run_id,
                accounts_done=crawl_res["accounts_done"],
                accounts_unchanged=crawl_res["accounts_unchanged"],
                articles_new=crawl_res["articles_new"],
            )

        _set_job(
            stage="summarizing",
            unchanged=crawl_res["accounts_unchanged"],
            new_articles=crawl_res["articles_new"],
            message="正在调用 DeepSeek 筛选并总结新推文...",
        )
        llm_res = process_pending_pipeline(
            start_date=start_date,
            progress_cb=lambda m: _set_job(stage="summarizing", message=m),
        )

        _set_job(stage="publishing", message="正在导出静态契约 site/data/events.json 与 fdu.ics...")
        exp = export_static_site(min_date=start_date)

        git_res = None
        if get_settings().get("auto_push_github", True):
            _set_job(stage="pushing", message="正在自动推送 site/data/* 至 GitHub 并更新线上站点...")
            git_res = publish_to_github(progress_cb=lambda m: _set_job(stage="pushing", message=m))

        summary_msg = (
            f"完成：扫描 {crawl_res['accounts_done']}/{crawl_res['accounts_total']} 号"
            f"（指纹跳过未更新 {crawl_res['accounts_unchanged']} 号），"
            f"新推文 {crawl_res['articles_new']} 篇，新增事件 {llm_res['events_added']} 条，"
            f"已发布 {exp['events_count']} 条至静态看板"
        )
        if git_res is not None:
            summary_msg += f" | {git_res.get('message', '')}"
        if crawl_res.get("stopped_reason"):
            summary_msg = f"采集提前中止（{crawl_res['stopped_reason']}）| " + summary_msg

        update_crawl_run(
            run_id,
            status="partial" if crawl_res.get("stopped_reason") else "done",
            message=summary_msg,
            accounts_done=crawl_res["accounts_done"],
            accounts_unchanged=crawl_res["accounts_unchanged"],
            articles_new=crawl_res["articles_new"],
            events_added=llm_res["events_added"],
            finished=True,
        )
        _set_job(
            running=False,
            stage="done",
            message=summary_msg,
            result={"crawl": crawl_res, "llm": {k: v for k, v in llm_res.items() if k != "digest"}, "github": git_res},
        )
    except Exception as e:
        err = f"任务异常: {e}"
        update_crawl_run(run_id, status="failed", message=err, finished=True)
        _set_job(running=False, stage="error", message=err)


def start_crawl_job(
    mode: str = "daily",
    start_date: str = "",
    batch_size: int = 30,
    account_name: str = "",
    force_refetch: bool = False,
) -> Dict[str, Any]:
    with _JOB_LOCK:
        if _JOB_STATE["running"]:
            return {"ok": False, "status_code": 409, "message": "已有采集/总结任务正在运行中", "job": dict(_JOB_STATE)}

        eff_date = (start_date or get_settings()["start_date"]).strip()
        if mode != "summarize_only":
            auth = check_auth_status()
            if not auth["ok"]:
                return {"ok": False, "status_code": 400, "need_auth": True, "message": auth["message"], "auth": auth}

        _set_job(running=True, stage="starting", message="任务已启动...", done=0, total=0, unchanged=0, new_articles=0, result=None)
        t = threading.Thread(
            target=_run_pipeline_worker,
            args=(mode, eff_date, batch_size, account_name, force_refetch),
            daemon=True,
        )
        t.start()
        return {"ok": True, "status_code": 200, "message": "后台任务已启动", "job": dict(_JOB_STATE)}


# ── 管理后台静态文件 ──

@admin_app.route("/")
def admin_index():
    return send_from_directory(ADMIN_DIR, "index.html")


@admin_app.route("/<path:filename>")
def admin_static(filename: str):
    return send_from_directory(ADMIN_DIR, filename)


# ── 总览 & 系统设置 & 定时调度 ──

@admin_app.route("/admin/api/overview", methods=["GET"])
def api_overview():
    return jsonify(
        {
            "stats": get_system_stats(),
            "settings": get_settings(),
            "auth": check_auth_status(),
            "login_state": get_login_state(),
            "job": dict(_JOB_STATE),
            "runs": list_crawl_runs(10),
            "windows_task": get_windows_task_status(),
            "pages_status": get_pages_status(),
            "event_types": EVENT_TYPES,
            "categories": list(CATEGORY_COLORS.keys()),
            "site_url": f"http://{SITE_HOST}:{SITE_PORT}",
        }
    )


@admin_app.route("/admin/api/health", methods=["GET"])
def api_health():
    return jsonify({"auth": check_auth_status(), "llm": check_llm_status(), "stats": get_system_stats()})


@admin_app.route("/admin/api/settings", methods=["GET", "PUT"])
def api_settings():
    if request.method == "GET":
        return jsonify({"ok": True, "settings": get_settings(), "windows_task": get_windows_task_status()})
    body = request.get_json(silent=True) or {}
    if body.get("daily_schedule_time"):
        try:
            body["daily_schedule_time"] = validate_hhmm(body["daily_schedule_time"])
        except ValueError as e:
            return jsonify({"ok": False, "message": str(e)}), 400
    saved = update_settings(body)
    # 若已安装 Windows 定时任务，顺手同步更新其触发时间
    win_status = get_windows_task_status()
    if win_status.get("installed") and body.get("daily_schedule_time"):
        install_windows_task(saved["daily_schedule_time"])
    return jsonify({"ok": True, "settings": saved, "windows_task": get_windows_task_status()})


@admin_app.route("/admin/api/schedule/windows/install", methods=["POST"])
def api_win_schedule_install():
    body = request.get_json(silent=True) or {}
    hhmm = body.get("daily_schedule_time") or get_settings()["daily_schedule_time"]
    try:
        hhmm = validate_hhmm(hhmm)
    except ValueError as e:
        return jsonify({"ok": False, "message": str(e)}), 400
    update_settings({"daily_schedule_time": hhmm})
    res = install_windows_task(hhmm)
    return jsonify({**res, "windows_task": get_windows_task_status()}), (200 if res["ok"] else 400)


@admin_app.route("/admin/api/schedule/windows/remove", methods=["POST"])
def api_win_schedule_remove():
    res = remove_windows_task()
    return jsonify({**res, "windows_task": get_windows_task_status()}), (200 if res["ok"] else 400)


# ── 登录认证 ──

@admin_app.route("/admin/api/auth/status", methods=["GET"])
def api_auth_status():
    return jsonify({"auth": check_auth_status(), "login_state": get_login_state()})


@admin_app.route("/admin/api/auth/qr", methods=["POST"])
def api_auth_qr():
    return jsonify(start_qr_login_async(timeout_sec=180))


@admin_app.route("/admin/api/auth/import", methods=["POST"])
def api_auth_import():
    body = request.get_json(silent=True) or {}
    res = import_auth_from_text(body.get("raw_text") or "")
    return jsonify(res), (200 if res.get("ok") else 400)


@admin_app.route("/admin/api/auth/probe", methods=["POST"])
def api_auth_probe():
    body = request.get_json(silent=True) or {}
    res = probe_single_account(account_name=(body.get("account_name") or "复旦大学").strip())
    return jsonify(res), (200 if res.get("ok") else 400)


# ── 采集 & 发布 ──

@admin_app.route("/admin/api/crawl/start", methods=["POST"])
def api_crawl_start():
    body = request.get_json(silent=True) or {}
    res = start_crawl_job(
        mode=(body.get("mode") or "daily").strip(),
        start_date=(body.get("start_date") or "").strip(),
        batch_size=int(body.get("batch_size") or 30),
        account_name=(body.get("account_name") or "").strip(),
        force_refetch=bool(body.get("force_refetch", False)),
    )
    code = res.pop("status_code", 200)
    return jsonify(res), code


@admin_app.route("/admin/api/job/status", methods=["GET"])
def api_job_status():
    return jsonify({"job": dict(_JOB_STATE), "login_state": get_login_state()})


@admin_app.route("/admin/api/publish", methods=["POST"])
def api_publish():
    body = request.get_json(silent=True) or {}
    if body.get("rebuild_digest"):
        generate_digest()
    info = export_static_site()
    should_push = body.get("push_github")
    if should_push is None:
        should_push = bool(get_settings().get("auto_push_github", True))
    git_res = publish_to_github() if should_push else None
    msg = f"已发布 {info['events_count']} 条事件至静态看板 site/data/events.json"
    if git_res is not None:
        msg += f" · {git_res.get('message', '')}"
    return jsonify({"ok": True if (git_res is None or git_res.get("ok")) else False, "message": msg, "github": git_res, **info})


# ── 公众号 CRUD ──

@admin_app.route("/admin/api/accounts", methods=["GET", "POST"])
def api_accounts():
    if request.method == "GET":
        return jsonify({"accounts": list_accounts(enabled_only=False)})
    body = request.get_json(silent=True) or {}
    try:
        acc = create_account(
            name=body.get("name") or "",
            fakeid=body.get("fakeid") or "",
            category=body.get("category") or "综合其他",
            tier=int(body.get("tier") or 2),
            notes=body.get("notes") or "",
        )
        return jsonify({"ok": True, "account": acc})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 400


@admin_app.route("/admin/api/accounts/<int:account_id>", methods=["PATCH", "DELETE"])
def api_account_item(account_id: int):
    if request.method == "DELETE":
        ok = delete_account(account_id, permanent_exclude=True)
        return jsonify({"ok": ok})
    body = request.get_json(silent=True) or {}
    acc = update_account(account_id, body)
    return jsonify({"ok": acc is not None, "account": acc})


# ── 推文 CRUD（含手动增加推文链接/文本与单篇重试） ──

@admin_app.route("/admin/api/articles", methods=["GET", "POST"])
def api_articles():
    if request.method == "GET":
        status = (request.args.get("status") or "").strip()
        search = (request.args.get("search") or "").strip()
        return jsonify({"articles": list_articles(status=status, search=search, limit=150)})
    body = request.get_json(silent=True) or {}
    res = ingest_manual(
        raw_text=body.get("text") or "",
        url=body.get("url") or "",
        account_name=body.get("account_name") or "手动新增推文",
        account_category=body.get("category") or "综合其他",
        title_hint=body.get("title") or "",
    )
    if res.get("ok"):
        export_static_site()
    return jsonify(res), (200 if res.get("ok") else 400)


@admin_app.route("/admin/api/articles/<int:article_id>/retry", methods=["POST"])
def api_article_retry(article_id: int):
    art = get_article_by_id(article_id)
    if not art:
        return jsonify({"ok": False, "message": "推文不存在"}), 404
    set_article_status(article_id, "pending", "")
    res = extract_events_from_articles([art], start_date=get_settings()["start_date"])
    generate_digest()
    export_static_site()
    return jsonify({"ok": res["failed"] == 0, "message": f"重跑完成：新增 {res['events_added']}，合并 {res['events_merged']}", **res})


@admin_app.route("/admin/api/articles/<int:article_id>", methods=["DELETE"])
def api_article_delete(article_id: int):
    return jsonify({"ok": delete_article(article_id)})


# ── 事件 CRUD（手动增删改 + 上下架 + 重建综述） ──

@admin_app.route("/admin/api/events", methods=["GET", "POST"])
def api_events():
    if request.method == "GET":
        return jsonify({"events": list_events(published_only=False)})
    body = request.get_json(silent=True) or {}
    try:
        ev = create_manual_event(body)
        generate_digest()
        export_static_site()
        return jsonify({"ok": True, "event": ev})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 400


@admin_app.route("/admin/api/events/<int:event_id>", methods=["PATCH", "DELETE"])
def api_event_item(event_id: int):
    if request.method == "DELETE":
        ok = delete_event(event_id)
        if ok:
            generate_digest()
            export_static_site()
        return jsonify({"ok": ok})
    body = request.get_json(silent=True) or {}
    ev = update_event(event_id, body)
    if not ev:
        return jsonify({"ok": False, "message": "事件不存在"}), 404
    export_static_site()
    return jsonify({"ok": True, "event": ev})


@admin_app.route("/admin/api/digest/rebuild", methods=["POST"])
def api_digest_rebuild():
    dg = generate_digest()
    export_static_site()
    return jsonify({"ok": True, "digest": dg})


def create_admin_app() -> Flask:
    init_db()
    seed_accounts_from_legacy()
    if not get_digest("latest"):
        generate_digest()
    export_static_site()
    start_in_process_scheduler(lambda: start_crawl_job(mode="daily"))
    return admin_app


def run_admin_server(host: str = ADMIN_HOST, port: int = ADMIN_PORT) -> None:
    create_admin_app()
    admin_app.run(host=host, port=port, debug=False, threaded=True)
