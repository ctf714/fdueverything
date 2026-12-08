# -*- coding: utf-8 -*-
"""
FDU Everything v2.1 - GitHub 自动同步与 Pages 部署模块
职责：
1. 仅暂存并提交纯净静态契约文件（site/data/events.json 与 site/data/fdu.ics），绝不触碰 .env、data/ 或无关工作区修改
2. 自动绕过本机失效代理推送至 origin/<branch>（直连失败时自动回退系统默认代理配置）
3. 自动感知 GitHub Pages 构建模式：
   - build_type == "workflow"（已挂载 GitHub Actions）：推送 site/** 后由 .github/workflows/deploy-pages.yml 自动构建部署
   - build_type == "legacy"（gh-pages 分支模式）：自动 subtree split site/ 推送至 origin/gh-pages 并触发 Pages 构建
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from fdu_v2.config import ROOT_DIR, SITE_DATA_DIR

DATA_FILES = ("site/data/events.json", "site/data/fdu.ics")
WORKFLOW_REL_PATH = ".github/workflows/deploy-pages.yml"
_TEMP_GH_PAGES_BRANCH = "_fdu_gh_pages_auto_deploy"


def _clean_env() -> Dict[str, str]:
    env = dict(os.environ)
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(k, None)
    return env


def _run_cmd(
    cmd: List[str],
    *,
    clean_proxy: bool = True,
    timeout: int = 120,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=ROOT_DIR,
        env=_clean_env() if clean_proxy else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _run_git(
    args: List[str],
    *,
    remote_op: bool = False,
    timeout: int = 120,
) -> subprocess.CompletedProcess:
    if remote_op:
        r = _run_cmd(["git", "-c", "http.proxy=", "-c", "https.proxy=", *args], clean_proxy=True, timeout=timeout)
        if r.returncode == 0:
            return r
        # 若直连因网络问题失败，回退系统代理重试一次
        err_l = (r.stderr or "").lower()
        if any(tok in err_l for tok in ("could not resolve", "failed to connect", "timed out", "connection reset", "unable to access")):
            r2 = _run_cmd(["git", *args], clean_proxy=False, timeout=timeout)
            if r2.returncode == 0:
                return r2
        return r
    return _run_cmd(["git", *args], clean_proxy=True, timeout=timeout)


def _get_current_branch() -> str:
    r = _run_git(["rev-parse", "--abbrev-ref", "HEAD"])
    return (r.stdout or "").strip() if r.returncode == 0 else "main"


def _get_repo_slug(remote: str = "origin") -> str:
    r = _run_git(["remote", "get-url", remote])
    if r.returncode != 0:
        return ""
    url = (r.stdout or "").strip()
    m = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$", url)
    return m.group(1) if m else ""


def _read_events_count() -> int:
    path = os.path.join(SITE_DATA_DIR, "events.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return len(data.get("events") or [])
    except Exception:
        return 0


def get_pages_status(remote: str = "origin") -> Dict[str, Any]:
    """查询 GitHub Pages 构建模式、线上地址与 workflow 挂载状态"""
    repo = _get_repo_slug(remote)
    workflow_exists_local = os.path.exists(os.path.join(ROOT_DIR, WORKFLOW_REL_PATH))
    info: Dict[str, Any] = {
        "repo": repo,
        "branch": _get_current_branch(),
        "build_type": "unknown",
        "status": "unknown",
        "html_url": f"https://{repo.split('/')[0]}.github.io/{repo.split('/')[1]}/" if "/" in repo else "",
        "workflow_local": workflow_exists_local,
        "workflow_remote": False,
        "has_workflow_scope": False,
    }
    if not repo:
        return info

    # 检查 gh auth scopes
    try:
        ra = _run_cmd(["gh", "auth", "status"], clean_proxy=True, timeout=15)
        txt = (ra.stdout or "") + "\n" + (ra.stderr or "")
        info["has_workflow_scope"] = "'workflow'" in txt or '"workflow"' in txt
    except Exception:
        pass

    # 检查 Pages 配置
    try:
        rp = _run_cmd(["gh", "api", f"repos/{repo}/pages"], clean_proxy=True, timeout=15)
        if rp.returncode == 0:
            pdata = json.loads(rp.stdout)
            info["build_type"] = pdata.get("build_type") or "legacy"
            info["status"] = pdata.get("status") or ""
            info["html_url"] = pdata.get("html_url") or info["html_url"]
    except Exception:
        pass

    # 检查远端是否已挂载 workflow 文件
    try:
        rw = _run_cmd(
            ["gh", "api", f"repos/{repo}/contents/{WORKFLOW_REL_PATH}?ref={info['branch']}"],
            clean_proxy=True,
            timeout=15,
        )
        info["workflow_remote"] = rw.returncode == 0
    except Exception:
        pass

    return info


def enable_github_actions_pages(remote: str = "origin") -> Dict[str, Any]:
    """将 GitHub Pages 切换为 GitHub Actions 构建模式（build_type=workflow）"""
    repo = _get_repo_slug(remote)
    if not repo:
        return {"ok": False, "message": "未检测到 GitHub 远程仓库"}
    try:
        r = _run_cmd(
            ["gh", "api", "-X", "PUT", f"repos/{repo}/pages", "-f", "build_type=workflow"],
            clean_proxy=True,
            timeout=20,
        )
        if r.returncode == 0:
            return {"ok": True, "message": "GitHub Pages 已切换为 GitHub Actions 自动部署模式"}
        return {"ok": False, "message": f"切换 Pages 模式失败: {(r.stderr or r.stdout).strip()}"}
    except Exception as e:
        return {"ok": False, "message": f"调用 gh 失败: {e}"}


def mount_github_action(remote: str = "origin", branch: str = "") -> Dict[str, Any]:
    """
    提交并推送 .github/workflows/deploy-pages.yml，并将 GitHub Pages 切换为 GitHub Actions 模式。
    需要本地 Git/gh 令牌具备 workflow 权限（可执行 `gh auth refresh -h github.com -s workflow` 授权）。
    """
    cur_branch = (branch or _get_current_branch() or "main").strip()
    wf_abs = os.path.join(ROOT_DIR, WORKFLOW_REL_PATH)
    if not os.path.exists(wf_abs):
        return {"ok": False, "message": f"未找到工作流文件 {WORKFLOW_REL_PATH}"}

    status = get_pages_status(remote=remote)
    repo = status.get("repo", "")

    st = _run_git(["status", "--porcelain", "--", WORKFLOW_REL_PATH])
    if (st.stdout or "").strip():
        add_r = _run_git(["add", "--", WORKFLOW_REL_PATH])
        if add_r.returncode != 0:
            return {"ok": False, "message": f"暂存工作流失败: {(add_r.stderr or add_r.stdout).strip()}"}
        rc = _run_git(
            ["commit", "--only", "-m", "ci: 挂载 GitHub Actions 自动部署 Pages 工作流", "--", WORKFLOW_REL_PATH]
        )
        if rc.returncode != 0 and "nothing to commit" not in (rc.stderr or rc.stdout).lower():
            return {"ok": False, "message": f"提交工作流失败: {(rc.stderr or rc.stdout).strip()}"}

    rp = _run_git(["push", remote, cur_branch], remote_op=True, timeout=120)
    if rp.returncode != 0:
        err = (rp.stderr or rp.stdout).strip()
        if "workflow" in err.lower():
            return {
                "ok": False,
                "need_workflow_scope": True,
                "message": "当前 Git/GitHub 令牌缺少 workflow 权限。请先执行: gh auth refresh -h github.com -s workflow 并在浏览器确认授权，再重跑 python cli.py deploy --mount-action",
            }
        return {"ok": False, "message": f"推送工作流失败: {err}"}

    sw = enable_github_actions_pages(remote=remote)
    if not sw.get("ok"):
        return sw

    if repo:
        try:
            _run_cmd(
                [
                    "gh", "api", "-X", "POST",
                    f"repos/{repo}/environments/github-pages/deployment-branch-policies",
                    "-f", f"name={cur_branch}", "-f", "type=branch",
                ],
                clean_proxy=True,
                timeout=20,
            )
        except Exception:
            pass
        try:
            _run_cmd(
                ["gh", "workflow", "run", "deploy-pages.yml", "--ref", cur_branch],
                clean_proxy=True,
                timeout=20,
            )
        except Exception:
            pass

    return {
        "ok": True,
        "message": f"已挂载 GitHub Actions 工作流（{WORKFLOW_REL_PATH}）并切换 Pages 为 Actions 自动部署模式",
        "pages_url": status.get("html_url", ""),
    }


def _sync_gh_pages_subtree(remote: str, repo: str, log: Callable[[str], None]) -> Tuple[bool, str]:
    """兼容模式：当 GitHub Pages 仍为 gh-pages 分支时，自动推送 site/ 子树并触发构建"""
    _run_git(["branch", "-D", _TEMP_GH_PAGES_BRANCH])
    log("正在切分 site/ 子树并同步至 origin/gh-pages...")
    rs = _run_git(["subtree", "split", "--prefix=site", "-b", _TEMP_GH_PAGES_BRANCH], timeout=120)
    if rs.returncode != 0:
        return False, f"subtree split 失败: {(rs.stderr or rs.stdout).strip()}"
    try:
        rp = _run_git(["push", "-f", remote, f"{_TEMP_GH_PAGES_BRANCH}:gh-pages"], remote_op=True, timeout=120)
        if rp.returncode != 0:
            return False, f"推送 gh-pages 失败: {(rp.stderr or rp.stdout).strip()}"
        if repo:
            try:
                _run_cmd(["gh", "api", "-X", "POST", f"repos/{repo}/pages/builds"], clean_proxy=True, timeout=20)
            except Exception:
                pass
        return True, "已同步 site/ 至 gh-pages 并触发 GitHub Pages 构建"
    finally:
        _run_git(["branch", "-D", _TEMP_GH_PAGES_BRANCH])


def publish_to_github(
    remote: str = "origin",
    branch: str = "",
    sync_gh_pages_if_legacy: bool = True,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    安全提交并推送 site/data/events.json 与 site/data/fdu.ics 到 GitHub，
    并自动触发 GitHub Actions 或 gh-pages 部署更新线上看板。
    """
    log = progress_cb or (lambda _m: None)
    cur_branch = (branch or _get_current_branch() or "main").strip()
    pages_info = get_pages_status(remote=remote)
    repo = pages_info.get("repo", "")

    # 1. 仅检查数据契约文件变更（绝不误提交其他工作区修改）
    existing_data_files = [p for p in DATA_FILES if os.path.exists(os.path.join(ROOT_DIR, p))]
    if not existing_data_files:
        return {"ok": False, "message": "未找到 site/data/events.json，请先执行导出发布"}

    st = _run_git(["status", "--porcelain", "--", *existing_data_files])
    if st.returncode != 0:
        return {"ok": False, "message": f"Git 状态检查失败: {(st.stderr or st.stdout).strip()}"}

    committed = False
    commit_sha = ""
    if (st.stdout or "").strip():
        cnt = _read_events_count()
        now_tag = datetime.now().strftime("%Y-%m-%d %H:%M")
        msg = f"chore(data): 自动同步校园事件数据 ({now_tag}, {cnt}条)"
        log(f"检测到数据更新，正在提交 {', '.join(existing_data_files)}...")
        # 使用 --only 仅提交指定的两个数据文件，完全隔离其他暂存/未暂存文件
        rc = _run_git(["commit", "--only", "-m", msg, "--", *existing_data_files])
        if rc.returncode != 0:
            err = (rc.stderr or rc.stdout).strip()
            if "nothing to commit" not in err.lower():
                return {"ok": False, "message": f"Git 提交失败: {err}"}
        else:
            committed = True
            commit_sha = (_run_git(["rev-parse", "--short", "HEAD"]).stdout or "").strip()

    # 2. 检查是否需要推送至远端分支
    ahead_cnt = 0
    ra = _run_git(["rev-list", "--count", f"{remote}/{cur_branch}..HEAD"])
    if ra.returncode == 0:
        try:
            ahead_cnt = int((ra.stdout or "0").strip())
        except ValueError:
            ahead_cnt = 1 if committed else 0
    else:
        ahead_cnt = 1 if committed else 0

    pushed = False
    if committed or ahead_cnt > 0:
        log(f"正在推送至 {remote}/{cur_branch}...")
        rp = _run_git(["push", remote, cur_branch], remote_op=True, timeout=120)
        if rp.returncode != 0:
            return {
                "ok": False,
                "committed": committed,
                "commit_sha": commit_sha,
                "pushed": False,
                "message": f"推送 {remote}/{cur_branch} 失败: {(rp.stderr or rp.stdout).strip()}",
            }
        pushed = True

    # 3. 根据 Pages 构建模式完成线上部署
    build_type = pages_info.get("build_type", "unknown")
    deploy_mode = "none"
    deploy_note = ""

    if build_type == "workflow":
        deploy_mode = "github_actions"
        if pushed:
            deploy_note = "已触发 GitHub Actions 自动构建并部署 Pages"
        else:
            deploy_note = "数据与远端一致，无需重复触发 Action"
    elif sync_gh_pages_if_legacy and (pushed or committed):
        deploy_mode = "gh_pages_subtree"
        ok_sub, sub_msg = _sync_gh_pages_subtree(remote, repo, log)
        if not ok_sub:
            return {
                "ok": False,
                "committed": committed,
                "commit_sha": commit_sha,
                "pushed": pushed,
                "deploy_mode": deploy_mode,
                "message": f"已推送 {cur_branch}，但 {sub_msg}",
            }
        deploy_note = sub_msg
    else:
        deploy_note = "数据无变更，线上已是最新"

    summary = (
        f"GitHub 同步成功（分支 {cur_branch}"
        + (f" @{commit_sha}" if commit_sha else "")
        + f" · {deploy_note}）"
    )
    log(summary)
    return {
        "ok": True,
        "committed": committed,
        "commit_sha": commit_sha,
        "pushed": pushed,
        "branch": cur_branch,
        "deploy_mode": deploy_mode,
        "pages_url": pages_info.get("html_url", ""),
        "message": summary,
    }
