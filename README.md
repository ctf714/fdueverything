# FDU Everything (v2.1) — 复旦校园事件总结看板

跟踪复旦大学 191 个微信公众号发布的校园活动、讲座、演出、赛事与报名截止（DDL），通过 **微信读书通道指纹增量采集 + DeepSeek AI 结构化总结**，输出纯净静态事件看板与标准 `.ics` 日历订阅。

> **v2.1 核心理念：前后端彻底分离**
> - **前端（`site/`）**：零外部 CDN 依赖的纯静态事件看板，只读消费 `site/data/events.json`，可直接托管到任意静态网站平台。
> - **后端（`fdu_v2/` + `admin/`）**：私有本地运行（CLI + `127.0.0.1:8081` 管理后台），负责登录认证、定时采集、公众号/推文/事件 CRUD、AI 总结与静态发布。

---

## 核心特性

- **极简纯静态看板（`site/`）**
  - **AI 近期校园综述**：顶部自动汇总近期活动热点与重要时间节点。
  - **DDL 倒计时预警**：自动筛选未过期的报名/评选/提交截止日期并按紧迫度排序。
  - **事件总结卡片流**：每条事件展示一句话摘要、关键要点、时间/地点/校区、来源与原文链接，支持关键词、时间范围、8 类事件、校区与来源分类筛选。
  - **跨天连条月历视图**：7 列等宽对齐，长期/跨天活动自动合并为连续横条，支持点击查看当日全部活动与 `.ics` 日历导出。
- **微信读书通道 + 指纹增量跳过**
  - 复用本地 191 个复旦公众号映射（`fakeid` 自动解码为微信读书 `MP_WXS_<biz>`）。
  - 每次先发 ~1KB 封面请求比对 `last_review_id` 与最新标题，**无新推文直接跳过**，不重复下载正文，也不重复消耗 DeepSeek Token。
- **独立本地管理控制台（`admin/`）**
  - **登录认证**：一键弹出本机浏览器扫码登录 `weread.qq.com`，也支持直接粘贴浏览器 DevTools → Application → Cookies 表格导入，并支持 `wr_rt` 自动续期。
  - **每日自动定时**：后台可随时修改每日运行时间与限速参数，支持**进程内定时开关**与**一键注册/卸载 Windows 任务计划程序**。
  - **完整后台 CRUD**：公众号增删改查（删除自动写入永久排除名单）、手动新增推文（贴单篇链接或纯文本即时 AI 总结）、失败推文单篇重跑、事件手工增删改与上下架保护、一键发布至 `site/`。

---

## 架构概览

```text
┌────────────────────────────────────────────────────────────────┐
│  私有本地后端（fdu_v2/ + admin/，运行于 127.0.0.1:8081）          │
│                                                                │
│  管理后台 Web / CLI (cli.py) / Windows 定时任务                  │
│      ├─ 登录认证：微信读书扫码 / Cookie 导入 / 自动续期           │
│      ├─ 指纹增量采集：/web/mp/cover 比对 → 有新推文才拉全文       │
│      ├─ DeepSeek 总结：标题预筛 → 批量抽取总结 → 周期综述         │
│      ├─ 完整 CRUD：公众号 / 推文 / 事件 / 定时设置                │
│      └─ SQLite 主库（data/fdu_v2.db，本地忽略不入库）             │
└───────────────────────────────┬────────────────────────────────┘
                                │ 唯一交互契约（只传事件数据）
                                ▼
                    site/data/events.json
                    site/data/fdu.ics
                                │
┌───────────────────────────────▼────────────────────────────────┐
│  纯静态前端看板（site/，预览于 127.0.0.1:8080）                   │
│                                                                │
│  index.html + styles.css + app.js（零外部 CDN、零后端 API）       │
│  → 可直接部署至 Cloudflare Pages / 腾讯云 EdgeOne Pages / Nginx  │
└────────────────────────────────────────────────────────────────┘
```

---

## 快速开始

### 1. 安装依赖

需要 Python 3.8+（推荐使用本机已安装的 Chrome 或 Edge 用于一键扫码）：

```bash
pip install -r requirements_v2.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑根目录 `.env`，填入有效的 DeepSeek API Key：

```env
DEEPSEEK_API_KEY=sk-your-deepseek-key
DEEPSEEK_API_BASE=https://api.deepseek.com/v1
DEEPSEEK_MODEL=deepseek-chat
```

### 3. 一键启动

双击 `start.bat`，或在终端执行：

```bash
python start.py
```

启动后将同时开放两个本地地址：
- **纯静态事件看板预览**：`http://127.0.0.1:8080`（仅托管 `site/` 目录）
- **独立本地管理后台**：`http://127.0.0.1:8081`

也可分别独立启动：

```bash
python start_site.py   # 仅预览纯静态看板 (:8080)
python start_admin.py  # 仅启动本地管理后台 (:8081)
```

### 4. 登录微信读书并运行采集

1. 打开管理后台 `http://127.0.0.1:8081` → 切到 **「🔐 登录认证」**。
2. 点击 **「📱 打开浏览器扫码登录微信读书」** 扫码（建议用小号），或自行登录 `https://weread.qq.com/` 后复制 DevTools → Application → Cookies 表格粘贴导入。
3. 切到 **「⚡ 采集与定时」**，点击 **「⚡ 一键每日增量采集」**，完成后会自动更新 `site/data/events.json` 与 `site/data/fdu.ics`，刷新 `:8080` 看板即可查看最新事件总结。

---

## 命令行工具（CLI）

所有核心能力均可通过 `cli.py` 运行（适合脚本调用或定时任务）：

```bash
# 查看系统统计、定时配置、微信读书登录态与 DeepSeek 状态
python cli.py status

# 弹窗扫码登录微信读书
python cli.py auth

# 单号探测微信读书通道（默认测试「复旦大学」）
python cli.py probe --account 复旦大学

# 每日全量指纹增量采集 + DeepSeek 总结 + 导出到 site/
python cli.py daily

# 仅采集 Tier 1 核心高频公众号
python cli.py crawl --mode tier1

# 仅对库中待处理/失败推文重跑 AI 总结
python cli.py summarize

# 手动录入单篇推文链接或纯文本并立即总结发布
python cli.py ingest --url "https://mp.weixin.qq.com/s/..." --account "复旦剧社"
python cli.py ingest --text "活动通知正文..." --account "手动录入"

# 仅重新导出 site/data/events.json 与 site/data/fdu.ics
python cli.py publish

# 注册 / 卸载 Windows 每日定时任务（静默运行 cli.py daily）
python cli.py schedule --time 21:00
python cli.py schedule --remove
```

---

## 项目结构

```text
fdueverything/
├── site/                        # 【纯静态前端看板】可直接整体部署
│   ├── index.html               # 看板主页面（事件流 + 月历视图）
│   ├── styles.css               # 样式（7 列对齐 + 跨天连续横条）
│   ├── app.js                   # 纯静态逻辑（仅 fetch ./data/events.json）
│   └── data/
│       ├── events.json          # 前后端唯一契约文件（Schema v2.1）
│       └── fdu.ics              # 标准日历订阅文件
│
├── admin/                       # 【独立本地管理后台前端】(:8081)
│   ├── index.html
│   ├── admin.css
│   └── admin.js
│
├── fdu_v2/                      # 【后端核心引擎】
│   ├── config.py                # 路径、事件类型与默认分层配置
│   ├── db.py                    # SQLite 存储层（settings / accounts / articles / events / digests）
│   ├── weread_auth.py           # 微信读书扫码 / Cookie 表格解析 / 自动续期
│   ├── weread_crawler.py        # last_review_id 指纹增量采集器
│   ├── llm_summarizer.py        # DeepSeek 标题预筛、事件总结与周期综述
│   ├── scheduler.py             # 进程内定时 + Windows schtasks 集成
│   ├── exporter.py              # 静态契约导出器（site/data/events.json + fdu.ics）
│   └── admin_server.py          # 本地后端管理 REST API 服务
│
├── cli.py                       # 命令行全功能入口
├── start.py / start.bat         # 一键同时启动静态看板 (:8080) + 管理后台 (:8081)
├── start_site.py                # 仅启动纯静态看板预览 (:8080)
├── start_admin.py               # 仅启动独立本地管理后台 (:8081)
├── requirements_v2.txt          # Python 依赖清单
├── .env.example                 # 环境变量模板
├── data/                        # 本地运行数据（.gitignore 排除：fdu_v2.db、weread_auth.json）
└── backend/ & frontend/         # v1 历史归档代码（保留参考）
```

---

## 事件类型（8 类）

| 标识 | 名称 | 颜色 | 说明 |
|---|---|---|---|
| `lecture` | 📚 讲座报告 | `#7C3AED` | 学术讲座、论坛、沙龙、培训 |
| `activity_start` | 🎉 校园活动 | `#10B981` | 校园活动、工作坊、比赛、市集 |
| `signup_deadline` | ⏰ 报名截止 | `#F59E0B` | 报名、提交、申请、缴费截止 |
| `vote_deadline` | 🗳️ 评选截止 | `#EF4444` | 投票、评选截止 |
| `performance` | 🎭 演出剧目 | `#EC4899` | 话剧、音乐剧、音乐会、放映 |
| `exhibition` | 🖼️ 展览参观 | `#06B6D4` | 博物馆展览、艺术展、开放日 |
| `sports` | ⚽ 体育赛事 | `#F97316` | 球赛、夜跑、体育活动 |
| `recruitment` | 🔍 招新招募 | `#14B8A6` | 社团招新、志愿者/项目/岗位招募 |

---

## 静态网站部署

`site/` 是完全自包含的静态目录，**不需要任何后端服务器**：

- **Cloudflare Pages / 腾讯云 EdgeOne Pages**：绑定仓库 `v2` 分支，将发布目录（Output / Root Directory）设为 `site`，无需构建命令即可上线。
- **任意静态服务器 / Nginx**：直接将 `site/` 目录设为站点根目录。
- 每次本地增量采集完成后会自动更新 `site/data/events.json` 与 `site/data/fdu.ics`，提交推送或上传 `site/` 目录即可刷新线上数据。

---

## 运维与安全注意事项

- **严禁提交密钥与运行库**：`.env`、`**/.env`、`/data/`、`backend/wechat_config.json` 均已加入 `.gitignore`，切勿强行入库。
- **通道能力说明**：微信读书 `/web/mp/cover` 通道每次获取各公众号最新 1 篇头条推送，建议开启每日定时增量更新；遇到次条或微信群零散通知，可在管理后台「📰 推文」中粘贴链接或正文秒级补充。
- **登录态有效期**：微信读书 `wr_skey` 到期时系统会自动用 `wr_rt` 尝试续期；若长期未登导致续期失败，在管理后台重新扫码或粘贴 Cookies 表格即可恢复。
