# FDU Everything (v2.1.1) — 复旦校园事件全景聚合看板

> **让复旦人不再在 191 个公众号的红点迷雾中错过任何一场好讲座、好演出与重要截止日期。**

- **在线体验入口（GitHub Pages）**：https://ctf714.github.io/fdueverything/
- **开源代码仓库（主分支 `main`）**：https://github.com/ctf714/fdueverything
- **AI 使用说明文档**：[docs/AI_USAGE.md](docs/AI_USAGE.md)

---

## 一、作品简介与核心特性

复旦大学拥有覆盖校级部门、院系研究、五大书院、学生社团与讲座平台的数百个微信公众号，但校园活动通知天然碎片化、缺少统一日历视图，也极易在高频推送中遗漏关键报名截止时间（DDL）。

**FDU Everything (v2.1.1)** 是一套面向复旦大学全体师生的 **AI 驱动校园事件聚合、结构化摘要与日历订阅系统**。系统采用 **“前后端物理分离 + 静态契约驱动 + 无人值守定时流水线”** 架构：

### 1. 纯静态阅读看板（`site/`，零外部 CDN 依赖）
- **校徽下方「近期综述」开屏弹窗**：采用正版复旦大学校徽矢量标识（`#0E419C`）与 Apple HIG Quiet Modern 视觉语言；开屏自动展开 AI 生成的近期全景综述与核心指标，6 秒后平滑自动收起（悬停暂停），点击校徽可随时展开。
- **淡红「临近截止」横向轮播条（双视图共享）**：置于搜索筛选区上方并在月历视图中持续保留，按紧迫度实时轮播未过期的报名/评选/提交 DDL，悬停暂停、点击直达详情，右侧支持一键展开全部 DDL 清单。
- **多维检索与可扩展事件排序**：支持关键词即时检索、时间范围（即将发生 / 仅看 DDL / 近 7 天 / 全部）、8 类活动标签、五大校区（邯郸 / 江湾 / 枫林 / 张江 / 线上）及来源分类组合筛选；支持按 **推送发布时间（默认）**、**活动开始时间**、**活动截止时间** 排序，底层通过 `window.FDU_SORT_STRATEGIES` 注册表解耦，便于后续无缝接入个性化推荐算法。
- **macOS Calendar 风格跨天连条月历 & `.ics` 一键订阅**：7 列等宽像素对齐，跨天/多周活动自动合并为柔和粉彩连续横条，点击单日可展开完整日程，右上角提供标准 RFC 5545 `.ics` 文件，可直接导入 Apple 日历 / Outlook / Google Calendar。

### 2. 低耗指纹增量采集 + DeepSeek 两阶段结构化引擎（`fdu_v2/`）
- **覆盖 191 个复旦校园公众号**：涵盖学校部门（51）、院系研究（46）、学生社团（28）、综合其他（24）、学术出版（16）、就业校友（15）、书院（6）与讲座平台（5），并划分 29 个 Tier 1 核心高频号。
- **~1KB 封面指纹秒级跳过**：通过微信读书公众号同步通道比对 `last_review_id` 与最新标题，连续 7 天实测平均 **72.9%** 的未更新账号被直接跳过，不重复抓取正文。
- **DeepSeek 两阶段降本流水线**：Stage 1 标题智能预筛过滤 **56.5%**（329/582 篇）非活动推文，Stage 2 批量结构化提取时间/地点/校区/DDL/摘要/要点，并基于指纹自动合并多号转发、保留多源原文溯源。

### 3. 独立本地管理后台 & 无人值守 CI/CD 闭环（`admin/` + `.github/workflows/`）
- **独立运维后台（`127.0.0.1:8081`）**：支持一键弹窗扫码登录微信读书（及 DevTools Cookie 表格导入与 `wr_rt` 自动续期）、公众号/推文/事件全量 CRUD、单篇链接/纯文本即时 AI 速录、定时策略配置与一键发布。
- **每日 21:00 全自动闭环**：通过 Windows 任务计划程序静默执行 `增量采集 → AI 总结 → 导出 site/data/ → 仅提交纯净数据文件至 main → 触发 GitHub Actions 双阶段自动构建部署`，已在真实校园环境中连续多日零人工干预稳定运行，单次全量增量同步约 8 分钟、云端部署约 25 秒。

---

## 二、系统架构

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  私有本地采集与管理端（fdu_v2/ + admin/，运行于 127.0.0.1:8081）          │
│                                                                         │
│  管理后台 Web / CLI (cli.py) / Windows 每日 21:00 定时任务                │
│      ├─ 登录管理：微信读书扫码 / Cookie 表格导入 / wr_rt 自动续期          │
│      ├─ 指纹增量采集：/web/mp/cover 比对 → 无更新秒跳过（~72.9% 跳过率）  │
│      ├─ DeepSeek AI：标题预筛(过滤56.5%) → 结构化抽取 → 去重合并 → 综述  │
│      ├─ 运维 CRUD：公众号 / 推文 / 事件 / 人工编辑保护                    │
│      ├─ SQLite 主库：data/fdu_v2.db（本地 .gitignore 隔离，绝不入库）     │
│      └─ 安全发布器：git_publisher.py 仅提交 site/data/* 并推送 main       │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │ 唯一数据契约（纯只读公开数据）
                                    ▼
                     site/data/events.json (Schema v2.1.1)
                     site/data/fdu.ics     (RFC 5545)
                                    │
                       GitHub Actions (build → deploy)
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  纯静态公开前端（site/，托管于 GitHub Pages / 本地预览 127.0.0.1:8080）   │
│                                                                         │
│  index.html + styles.css + app.js + assets/fudan-crest.svg              │
│  零后端 API、零数据库暴露、零外部 CDN、桌面/移动端自适应                  │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 三、运行环境

| 类别 | 要求 | 说明 |
|---|---|---|
| **操作系统** | Windows 10 / 11（推荐，完整支持定时任务）；macOS / Linux 亦可运行核心采集与站点 | Windows 任务计划程序通过 `schtasks` 一键注册 |
| **Python 版本** | Python **3.8+**（已于 Python 3.8.6 实测通过） | 建议开启 UTF-8 终端输出 |
| **浏览器** | Microsoft Edge 或 Google Chrome | 仅在使用 Playwright 一键扫码登录微信读书时需要 |
| **外部服务** | DeepSeek API Key（`deepseek-chat`） | 用于标题预筛、事件结构化提取与综述生成 |
| **可选工具** | Git + GitHub CLI (`gh`) | 仅在开启“采集后自动推送 GitHub & 触发 Pages 部署”时需要 |
| **默认本地端口** | `127.0.0.1:8080`（纯静态看板预览）、`127.0.0.1:8081`（本地管理后台） | 可通过 `.env` 自定义 |

> **仅体验前端看板**：直接访问线上地址 https://ctf714.github.io/fdueverything/ ，或在本地执行 `python start_site.py` 后访问 `http://127.0.0.1:8080`，**无需任何 API Key 或微信读书登录**即可浏览仓库内自带的最新真实数据。

---

## 四、依赖安装与环境配置

### 1. 克隆仓库并安装 Python 依赖

```bash
git clone https://github.com/ctf714/fdueverything.git
cd fdueverything
pip install -r requirements_v2.txt
```

核心依赖清单（[requirements_v2.txt](requirements_v2.txt)）：`flask`、`requests`、`beautifulsoup4`、`lxml`、`python-dotenv`、`pyyaml`、`playwright`（可选，用于弹窗扫码登录）。

### 2. 配置 `.env` 环境变量

复制模板并填入密钥：

```bash
# Linux / macOS / Git Bash
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

编辑项目根目录 `.env`：

```env
# DeepSeek API 配置（必填，用于 AI 筛选与结构化摘要）
DEEPSEEK_API_KEY=sk-your-deepseek-api-key
DEEPSEEK_API_BASE=https://api.deepseek.com/v1
DEEPSEEK_MODEL=deepseek-chat

# 可选：事件采集起始日期与本地服务端口
FDU_START_DATE=2026-11-20
FDU_HOST=127.0.0.1
FDU_SITE_PORT=8080
FDU_ADMIN_HOST=127.0.0.1
FDU_ADMIN_PORT=8081
```

---

## 五、启动方式

### 方式 A：一键同时启动静态看板与管理后台（推荐）

Windows 用户可直接双击根目录 `start.bat`，或在终端执行：

```bash
python start.py
```

启动完成后同时打开两个本地入口：
- **纯静态事件看板预览**：`http://127.0.0.1:8080`（仅静态托管 `site/`）
- **独立本地管理后台**：`http://127.0.0.1:8081`

### 方式 B：前后端分别独立启动

```bash
python start_site.py    # 仅启动纯静态前端预览 (:8080)，无需密钥
python start_admin.py   # 仅启动私有后端管理台 (:8081)
```

### 方式 C：命令行工具（CLI）直接运维

```bash
# 1. 查看系统统计、定时任务、GitHub Pages、微信读书登录态与 DeepSeek 连通性
python cli.py status

# 2. 打开本机浏览器扫码登录微信读书
python cli.py auth

# 3. 单号连通性测试（默认探测「复旦大学」）
python cli.py probe --account 复旦大学

# 4. 每日全量指纹增量采集 + AI 摘要 + 导出 site/ + 自动推送 GitHub
python cli.py daily
python cli.py daily --no-push          # 仅更新本地 site/，不推送 GitHub

# 5. 按模式采集（仅核心号 / 单号）
python cli.py crawl --mode tier1
python cli.py crawl --mode single --account 复旦大学

# 6. 对待处理/失败推文重跑 AI 总结
python cli.py summarize

# 7. 手动速录单篇推文链接或纯文本并即时 AI 提取发布
python cli.py ingest --url "https://mp.weixin.qq.com/s/..." --account "复旦剧社"
python cli.py ingest --text "活动通知正文..." --account "手动录入"

# 8. 导出静态数据契约（可附加 --push 同步推送上线）
python cli.py publish
python cli.py publish --push

# 9. 提交推送最新 site/data/* 至 GitHub 并更新线上站点
python cli.py deploy
python cli.py deploy --mount-action    # 首次挂载 GitHub Actions 并切换 Pages 构建源

# 10. 注册 / 卸载 Windows 每日定时任务（默认 21:00）
python cli.py schedule --time 21:00
python cli.py schedule --remove
```

---

## 六、标准操作流程

### 1. 终端用户（复旦师生）使用流程
1. 打开在线看板 https://ctf714.github.io/fdueverything/ 。
2. 页面开屏自动在左上角复旦校徽下方弹出 **「近期综述」**，6 秒后自动收起（鼠标悬停可细读，点击校徽可随时重开）。
3. 顶部淡红 **「临近截止」** 横向轮播条展示所有待截止报名/评选，点击任意一条查看详情，或点击右侧 **「全部」** 浏览完整倒计时清单。
4. 在筛选栏通过关键词、时间范围、校区、来源与 8 类事件标签精确定位活动，并通过右侧排序器按「推送发布时间 / 活动开始时间 / 活动截止时间」重排。
5. 切换顶部 **「月历」** 视图以跨天连条方式纵览整月安排，或点击右上角 **「订阅日历」** 下载 `fdu_events.ics` 导入手机/电脑系统日历。

### 2. 运维者（本地采集与自动同步）操作流程
1. **首次授权**：访问 `http://127.0.0.1:8081` → 进入 **「登录认证」** → 点击 **「打开浏览器扫码登录微信读书」**（或登录 `weread.qq.com` 后粘贴 DevTools Cookies 表格导入）。
2. **首次全量/日常增量采集**：进入 **「采集与定时」** → 点击 **「一键每日增量采集」**，系统自动完成 191 个公众号的指纹比对、新推文拉取、DeepSeek 两阶段提取、综述重建与静态契约导出。
3. **人工干预与补录**：在 **「公众号 / 推文 / 事件」** 标签页可随时增删监控账号、粘贴零散通知即时 AI 提炼、手动修正事件字段（人工编辑的事件受保护，不会被后续自动同步覆盖）。
4. **开启每日无人值守同步**：设置每日时间（如 `21:00`）、勾选「采集发布后自动提交推送 GitHub」，点击 **「注册 Windows 每日定时任务」** 即可实现无人值守每日更新。运行日志自动追加至 `data/daily_sync.log`。

---

## 七、项目目录结构

```text
fdueverything/
├── .github/
│   └── workflows/
│       └── deploy-pages.yml     # GitHub Actions 双阶段 (build → deploy) 自动部署 Pages
├── site/                        # 【纯静态公开前端】零外部 CDN，直接托管于 GitHub Pages
│   ├── index.html               # 主界面（校徽综述弹窗 + 共享 DDL 轮播条 + 看板 + 月历）
│   ├── styles.css               # Apple HIG Quiet Modern 样式与响应式适配
│   ├── app.js                   # 纯静态交互逻辑与可扩展排序策略注册表
│   ├── assets/fudan-crest.svg   # 正版复旦大学校徽矢量 SVG
│   ├── .nojekyll                # 禁用 Jekyll，保证纯静态高速发布
│   └── data/
│       ├── events.json          # 前后端唯一公开数据契约（Schema v2.1.1）
│       └── fdu.ics              # 标准 RFC 5545 日历订阅文件
├── admin/                       # 【独立本地管理后台 UI】(:8081)
│   ├── index.html
│   ├── admin.css
│   └── admin.js
├── fdu_v2/                      # 【后端核心引擎】
│   ├── __init__.py              # 版本号定义 (2.1.1)
│   ├── config.py                # 路径、8 类事件定义、Tier 1 账号与默认设置
│   ├── db.py                    # SQLite 存储层（settings / accounts / articles / events / digests）
│   ├── weread_auth.py           # 微信读书扫码 / Cookie 表格解析 / wr_rt 自动续期
│   ├── weread_crawler.py        # last_review_id 指纹增量采集器
│   ├── llm_summarizer.py        # DeepSeek 两阶段预筛、结构化抽取与综述生成
│   ├── exporter.py              # 静态契约导出器（events.json + fdu.ics）
│   ├── git_publisher.py         # 安全隔离提交 site/data/* 并自动触发 Actions/Pages
│   ├── scheduler.py             # 进程内定时 + Windows schtasks 任务集成
│   └── admin_server.py          # 本地私有管理后台 REST API 服务
├── docs/
│   └── AI_USAGE.md              # AI 技术与工具使用说明（产品内引擎 + 研发辅助）
├── cli.py                       # 命令行全功能入口
├── start.py / start.bat         # 一键同时启动静态看板 (:8080) + 管理后台 (:8081)
├── start_site.py                # 仅启动纯静态前端预览 (:8080)
├── start_admin.py               # 仅启动独立管理后台 (:8081)
├── requirements_v2.txt          # Python 依赖清单
├── .env.example                 # 环境变量模板
├── data/                        # 本地运行库与认证文件（.gitignore 严格排除）
└── backend/ & frontend/         # v1 早期原型归档目录
```

---

## 八、事件分类体系（8 类）

| 类型标识 | 中文名称 | 典型覆盖范围 |
|---|---|---|
| `lecture` | 讲座报告 | 学术讲座、名家论坛、研讨沙龙、技能培训 |
| `activity_start` | 校园活动 | 文化节、工作坊、竞赛开幕、非遗体验、校园市集 |
| `signup_deadline` | 报名截止 | 赛事报名、项目申报、医保缴费、问卷提交 DDL |
| `vote_deadline` | 评选截止 | 线上投票、评优推选、作品征集截止 |
| `performance` | 演出剧目 | 话剧、音乐剧、音乐会、电影放映、相辉堂演出 |
| `exhibition` | 展览参观 | 博物馆临展、艺术展、实验室开放日 |
| `sports` | 体育赛事 | 院系球赛、夜跑、户外徒步、运动会 |
| `recruitment` | 招新招募 | 社团招新、志愿者招募、助研/实践项目与岗位招聘 |

---

## 九、安全与隐私合规说明

- **严禁敏感信息入库**：`.env`、`**/.env`、`/data/`、`backend/wechat_config.json` 与日志均已加入 `.gitignore`；自动同步模块 `git_publisher.py` 采用 `git commit --only -- site/data/events.json site/data/fdu.ics`，从机制上杜绝任何密钥、Cookie 或本地数据库泄露风险。
- **数据来源透明可溯源**：前端所有事件均源自复旦大学各官方院系、部门及学生组织公开发布的公众号推文，每条卡片及详情页均保留原始公众号名称与原文直达链接。
- **采集通道说明**：微信读书 `/web/mp/cover` 通道每次获取各账号最新 1 篇头条推送并配合随机延时限流（1.6–3.0 秒），温和低侵入；如遇次条或零散群通知，可通过管理后台「推文速录」秒级补全。
