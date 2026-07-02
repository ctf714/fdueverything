# FDU Everything - 复旦公众号活动日历

跟踪复旦大学各公众号发布的活动日程，本地爬取文章 + DeepSeek AI 提取活动时间，数据同步到仓库后通过 GitHub Pages 展示。

## 架构

```
本地/服务器（Python 后端）
  ├─ 爬取微信公众号文章全文
  ├─ DeepSeek API 提取活动时间
  ├─ 输出 events.json
  └─ git commit + push → 同步到仓库

GitHub Pages（静态托管）
  └─ 前端读 events.json → 日历展示
```

**数据处理在本地完成，仓库只托管前端 + 数据文件。**

## 功能特性

-  **日历视图**：月/周/日三种视图切换，支持时间段和多天展示
-  **AI 智能提取**：使用 DeepSeek API 从文章中提取活动时间、时间段
-  **颜色区分**：活动开始（绿）、报名截止（橙）、投票截止（红）
-  **多维度筛选**：按公众号分类（书院/学院/部门/学生组织）和事件类型筛选
-  **多天横条**：跨天活动在月视图中显示为横跨色条

## 本地运行

### 1. 配置环境

```bash
# 安装依赖
pip install -r backend/requirements.txt

# 配置 API Key
cp backend/.env.example backend/.env
# 编辑 backend/.env，填入 DEEPSEEK_API_KEY
```

### 2. 配置微信 API（可选，推荐）

复制 `backend/wechat_config.json.example` 为 `backend/wechat_config.json`，填入 `token`、`cookie`、`fakeid_map`。

不配置也能运行（会自动回退到搜狗搜索）。

### 3. 运行

```bash
# 常规爬取（所有已启用公众号）
python main.py

# 添加新公众号并立即爬取
python main.py --add-account "复旦大学某某书院"

# 指定起始日期
python main.py --start-date 2026-06-01 --max-pages 5

# 重新爬取（Preview 流水线）
python re_crawl.py
```

运行完成后会自动将 `frontend/events.json` 提交并推送到 GitHub 仓库。

### 4. 本地预览（Flask 服务器）

```bash
python backend/server.py
# 打开 http://127.0.0.1:8000
```

## 部署 GitHub Pages

1. 仓库 Settings → Pages → Source 选择 `main` 分支 + `/frontend` 目录（或 `/ (root)`）
2. 确保 `frontend/events.json` 已通过 `python main.py` 生成
3. 运行 `python main.py` 或 `python re_crawl.py` 会自动同步数据到仓库

### 定时运行（本地 crontab / 任务计划程序）

```bash
# Linux/macOS - 每 6 小时运行一次
0 */6 * * * cd /path/to/fdueverything && python main.py >> logs/cron.log 2>&1

# Windows - 任务计划程序 → 创建基本任务
# 操作：启动程序 → python main.py
# 起始于：E:\fdueverything
```

## 项目结构

```
fdueverything/
├── main.py                  # 主脚本（爬虫 + AI 提取 + 输出 JSON + git sync）
├── re_crawl.py              # 重新爬取（Preview 流水线）
├── check_current.py         # 查看当前数据库事件状态
├── backend/
│   ├── server.py            # Flask 本地服务器 + API
│   ├── git_sync.py          # Git 同步工具（自动 commit + push）
│   ├── db.py                # SQLite 数据库模块
│   ├── config.py            # 配置文件
│   ├── spider.py            # 微信公众号爬虫（搜狗回退）
│   ├── wechat_api_spider.py # 微信公众平台 API 爬虫
│   ├── deepseek_client.py   # DeepSeek API 封装
│   ├── regex_extractor.py   # 正则提取备用
│   ├── prompts.py           # AI Prompt 模板
│   ├── preview_extractor.py # Preview 流水线
│   ├── ocr_extractor.py     # OCR 提取模块
│   ├── wechat_config.json   # ⚠️ 微信 API 配置（含全部 fakeid_map，**绝对不可删除**）
│   └── requirements.txt     # Python 依赖
├── frontend/
│   ├── index.html           # 主页面
│   ├── config.js            # 前端配置
│   ├── app.js               # Vue 应用逻辑
│   ├── style.css            # Apple 风格主题
│   └── events.json          # 数据文件（后端生成 + git sync）
└── import_data/
    └── sample.csv           # 示例 CSV 导入模板
```

## 重要注意事项

> **⚠️ 绝对禁止删除或清空 `backend/wechat_config.json`**
>
> 该文件包含：
> - `token` / `cookie`：微信公众平台 API 认证凭据
> - `fakeid_map`：**全部 198 个公众号的 fakeid 映射表**
>
> 数据库（`data/fdu.db`）可以随时重建（从 wechat_config.json 恢复），但 **wechat_config.json 一旦丢失将无法恢复所有公众号的 fakeid**。
>
> 清空数据库时请务必只清除 `events` 和 `processed_urls` 表，保留 `accounts` 表；或使用 `migrate_fakeids_from_config()` 从 wechat_config.json 恢复。

## 技术栈

- **前端**：Vue 3（CDN）+ Tailwind CSS + FullCalendar.js
- **后端**：Python（爬虫 + AI 提取 + git sync）
- **AI**：DeepSeek API
- **数据同步**：自动 git commit + push
- **托管**：GitHub Pages（纯静态）
