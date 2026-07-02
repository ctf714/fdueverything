# FDU Everything - 复旦公众号活动日历

跟踪复旦大学各微信公众号发布的活动日程，本地爬取文章 + DeepSeek AI 提取时间事件，通过 GitHub Pages 以日历形式展示。

## 功能特性

- **日历视图** — 月/周/日三种视图，跨天活动横条展示
- **AI 智能提取** — DeepSeek API 从文章中提取活动时间、时间段
- **两阶段流水线** — 正则预过滤 + 批量 AI 提取，节省 90%+ API 调用
- **4 类事件颜色区分** — 活动开始（绿）/ 报名截止（橙）/ 投票截止（红）/ 讲座（紫）
- **多维度筛选** — 按公众号分类和事件类型筛选
- **自动同步** — 爬取完成后 git commit + push 到仓库

## 架构

```
┌─────────────────────────────────────────────────────┐
│  本地 / 服务器（Python 后端）                          │
│                                                     │
│  main.py  ──→  微信公众平台 API 爬取文章              │
│                  ↓                                   │
│           Preview 流水线：                            │
│             正则过滤 → 批量 DeepSeek 提取 → 入库      │
│                  ↓                                   │
│          export_to_json() → frontend/events.json     │
│                  ↓                                   │
│          git_sync() → commit + push                  │
└──────────────────────┬──────────────────────────────┘
                       │  git push
┌──────────────────────▼──────────────────────────────┐
│  GitHub Pages（纯静态托管）                            │
│                                                     │
│  frontend/                                           │
│    index.html + app.js + style.css                   │
│    └─ 读 events.json → FullCalendar 日历渲染         │
└─────────────────────────────────────────────────────┘
```

> **数据处理全部在本地完成，仓库只托管前端静态文件和数据 JSON。**

## 快速开始

### 1. 安装依赖

```bash
pip install -r backend/requirements.txt
```

### 2. 配置 API Key

```bash
cp backend/.env.example backend/.env
# 编辑 backend/.env，填入 DEEPSEEK_API_KEY
```

### 3. 配置微信公众平台（必需）

创建 `backend/wechat_config.json`，格式如下：

```json
{
  "token": "你的微信API token",
  "cookie": "你的登录cookie",
  "fakeid_map": {
    "复旦大学": "ozxxxxxxxxxxx",
    "复旦学生会": "ozyyyyyyyyyy"
  }
}
```

> ⚠️ **`wechat_config.json` 是核心配置文件，包含全部公众号的 fakeid 映射，绝对不可删除或清空。已通过 `.gitignore` 排除，不会入库。**

### 4. 运行

```bash
# 常规爬取（所有已启用公众号）
python main.py

# 新增公众号并立即爬取
python main.py --add-account "复旦大学某某书院"

# 指定起始日期和页数
python main.py --start-date 2026-06-01 --max-pages 5

# 使用 Preview 流水线重新爬取
python re_crawl.py

# 恢复 / 重建账号数据库
python recover_all.py
```

运行完成后自动生成 `frontend/events.json` 并推送到仓库。

### 5. 本地预览

```bash
python backend/server.py
# 打开 http://127.0.0.1:8000
```

Flask 服务器提供前端页面 + 公众号管理 API（添加/查看/导出）。

## 定时运行

```bash
# Linux/macOS crontab — 每 6 小时
0 */6 * * * cd /path/to/fdueverything && python main.py >> logs/cron.log 2>&1

# Windows 任务计划程序
# 操作：启动程序 → pythonw.exe main.py
# 起始于：E:\fdueverything
```

## 部署到 GitHub Pages

1. 仓库 **Settings → Pages** → Source 选 `main` 分支，目录选 `/frontend`（或 `/ (root)`）
2. 确保 `frontend/events.json` 已通过 `python main.py` 生成并推送
3. 后续每次运行 `main.py` 会自动更新数据

## 项目结构

```
fdueverything/
├── main.py                        # 主脚本：爬虫 + AI 提取 + 导出 + git 同步
├── re_crawl.py                    # Preview 流水线重新爬取
├── recover_all.py                 # 账号数据库恢复工具
│
├── backend/
│   ├── server.py                  # Flask 本地服务器 + 管理 API
│   ├── wechat_config.json         # ⚠️ 微信 API 凭据 + fakeid_map（不可删除）
│   ├── requirements.txt           # Python 依赖
│   ├── core/                      # 核心业务模块
│   │   ├── spider.py              # 文章爬取入口（调用微信 API）
│   │   ├── wechat_api_spider.py   # 微信公众平台 API 实现
│   │   ├── deepseek_client.py     # DeepSeek API 封装
│   │   ├── preview_extractor.py   # 两阶段流水线（正则过滤→批量AI提取）
│   │   ├── regex_extractor.py     # 正文正则截取与关键词扫描
│   │   ├── ocr_extractor.py       # 图片 OCR 文字提取（PaddleOCR）
│   │   ├── db.py                  # SQLite 数据库（账号 / 事件 / URL去重）
│   │   ├── config.py              # 全局配置
│   │   ├── prompts.py             # Prompt 模板 + 事件类型定义
│   │   ├── health_check.py        # 接口健康检查
│   │   └── git_sync.py            # 自动 git commit + push
│   └── scripts/                   # 管理工具
│       ├── accounts/              # 公众号搜索 / 批量添加 / 分类
│       └── data/                  # 数据导出 / 清洗
│
├── frontend/                      # 前端（GitHub Pages 静态托管）
│   ├── index.html                 # 主页面
│   ├── config.js                  # 事件类型配置
│   ├── app.js                     # Vue 3 应用逻辑
│   ├── style.css                  # Apple 风格主题
│   └── events.json                # 数据文件（后端生成，git 同步）
│
├── scripts/                       # 辅助脚本
│   ├── check_current.py           # 当前事件状态查看
│   └── check_db.py                # 数据库统计检查
│
├── import_data/                   # 导入数据
│   └── sample.csv                 # CSV 导入模板
├── docs/                          # 项目文档
└── data/                          # 运行时数据（本地生成，不入库）
    └── fdu.db                     # SQLite 数据库
```

## 事件类型

| 类型 | 标识 | 颜色 | 说明 |
|------|------|------|------|
| 活动开始 | `activity_start` | 🟢 `#10B981` | 比赛、演出、展览等开始时间 |
| 报名截止 | `signup_deadline` | 🟠 `#F59E0B` | 活动报名截止时间 |
| 投票截止 | `vote_deadline` | 🔴 `#EF4444` | 投票/评选截止时间 |
| 讲座报告 | `lecture` | 🟣 `#8B5CF6` | 讲座、论坛、学术报告 |

## 公众号分类

系统根据公众号名称关键词自动推断分类（`db.py._auto_category()`），支持 4 类：

| 分类 | 匹配规则 |
|------|----------|
| 书院 | 名称含"书院" |
| 学院 | 名称含"学院/研究院/研究中心/学系"等 |
| 学校部门单位 | 名称含"党委/团委/教务处/图书馆/校友"等 |
| 学生组织 | 名称含"学生/社团/剧社/志愿"等 |

每个账号的颜色独立存储（`accounts.color` 字段），添加时自动分配或手动指定。

## 技术栈

| 层 | 技术 |
|----|------|
| 前端 | Vue 3 (CDN) + Tailwind CSS + FullCalendar.js |
| 后端 | Python 3 + Flask |
| 爬虫 | 微信公众平台 API + BeautifulSoup |
| AI | DeepSeek API（两阶段流水线优化） |
| OCR | PaddleOCR（可选，处理图片类文章） |
| 数据库 | SQLite（WAL模式） |
| 同步 | Git auto commit + push |
| 托管 | GitHub Pages（纯静态） |

## 重要注意事项

- **`wechat_config.json`** 包含全部公众号的 fakeid 映射，丢失后无法恢复。数据库 (`data/fdu.db`) 可通过 `recover_all.py` 从配置文件重建。
- 清空数据时只清除 `events` 和 `processed_urls` 表，保留 `accounts` 表。
- DeepSeek API 有调用频率限制，两阶段流水线已做批量合并优化，避免逐篇调用。
