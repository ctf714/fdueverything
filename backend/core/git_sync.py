"""
Git 同步工具：将 events.json 自动提交并推送到 GitHub 仓库。
用于本地/服务器处理后同步数据到仓库，前端通过 GitHub Pages 访问。
"""
import subprocess
import os
import sys

# 仓库根目录（backend/ 的父目录）
REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

# 要同步的文件（相对于仓库根目录）
SYNC_FILES = ['frontend/events.json']


def _run_git(args, cwd=None):
    """执行 git 命令，返回 (returncode, stdout, stderr)"""
    cwd = cwd or REPO_DIR
    try:
        result = subprocess.run(
            ['git'] + args,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except FileNotFoundError:
        return -1, '', 'git 命令不可用，请确保已安装 Git'
    except subprocess.TimeoutExpired:
        return -1, '', 'git 命令超时'
    except Exception as e:
        return -1, '', str(e)


def has_changes():
    """检查是否有未暂存的更改"""
    for f in SYNC_FILES:
        rc, out, err = _run_git(['diff', '--quiet', f])
        if rc != 0:
            return True
    return False


def sync(log=True):
    """
    将 events.json 提交并推送到远程仓库。
    只有文件有变更时才执行提交。
    返回 (ok: bool, message: str)
    """
    # 1. 添加文件到暂存区
    for f in SYNC_FILES:
        filepath = os.path.join(REPO_DIR, f)
        if not os.path.exists(filepath):
            if log:
                print(f'[GitSync] [!] {f} 不存在，跳过')
            return False, f'{f} 文件不存在'

    rc, out, err = _run_git(['add'] + SYNC_FILES)
    if rc != 0:
        if log:
            print(f'[GitSync] git add 失败: {err}')
        return False, f'git add 失败: {err}'

    # 2. 检查是否有暂存变更
    rc, out, err = _run_git(['diff', '--staged', '--quiet'])
    if rc == 0:
        if log:
            print('[GitSync] 无变更，跳过提交')
        return True, '无变更，跳过'

    # 3. 提交
    rc, out, err = _run_git([
        'commit', '-m', 'sync: 更新活动日历数据 [auto]'
    ])
    if rc != 0:
        if log:
            print(f'[GitSync] git commit 失败: {err}')
        return False, f'git commit 失败: {err}'
    if log:
        print(f'[GitSync] [OK] 已提交: {out}')

    # 4. 推送
    rc, out, err = _run_git(['push'])
    if rc != 0:
        if log:
            print(f'[GitSync] git push 失败: {err}')
            print(f'[GitSync] [!] 数据已提交但推送失败，请手动推送或检查网络')
        return False, f'git push 失败: {err}'
    if log:
        print(f'[GitSync] [OK] 已推送到远程仓库')

    return True, '同步成功'


if __name__ == '__main__':
    ok, msg = sync()
    print(f'结果: {"成功" if ok else "失败"} — {msg}')
