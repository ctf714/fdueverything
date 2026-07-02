# 微信公众平台 API 参数获取指南

> 本指南教你如何在浏览器中手动获取 `token`、`cookie`、`fakeid` 三个参数，
> 填入 `backend/wechat_config.json` 后即可自动获取公众号历史文章。

---

## 前置条件

- 一个**微信公众号管理员账号**（个人公众号即可）
- Chrome / Edge 浏览器

---

## 第一步：登录微信公众平台

1. 打开 [https://mp.weixin.qq.com](https://mp.weixin.qq.com)
2. 用你的公众号管理员微信扫码登录
3. 登录成功后进入公众号后台首页

---

## 第二步：获取 token

在浏览器地址栏中找到 `token=` 参数：

1. 登录后，点击左侧菜单 **"素材管理"**（或任意页面）
2. 查看地址栏 URL，类似：
   ```
   https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit&token=1234567890&lang=zh_CN
   ```
3. 复制 `token=` 后面的数字（如 `1234567890`）
4. 填入 `wechat_config.json` 的 `"token"` 字段

---

## 第三步：获取 Cookie

1. 在公众号后台任意页面，按 `F12` 打开开发者工具
2. 切换到 **"Application"（应用程序）** 标签
3. 左侧选择 **Cookies → https://mp.weixin.qq.com**
4. 在右侧找到所有 Cookie，复制完整字符串

   也可以在 **"Network"（网络）** 标签中：
   - 刷新页面
   - 点击任意一个请求
   - 在 Request Headers 中找到 `Cookie:` 一行
   - 复制整段 Cookie 值

5. 填入 `wechat_config.json` 的 `"cookie"` 字段

---

## 第四步：获取 fakeid（每个目标公众号各一个）

fakeid 是微信后台对每个公众号的唯一标识，用于查询该公众号的文章列表。

### 方法 1：通过"超链接"功能（推荐）

1. 在公众号后台，点击左侧 **"素材管理"**
2. 点击右上角 **"新建图文消息"**
3. 在编辑器工具栏中点击 **"超链接"** 图标（🔗）
4. 在弹出的对话框中，切换到 **"查找文章"** 标签
5. 搜索目标公众号名称，如 **"复旦大学"**
6. 选中该公众号（会显示其头像和名称）
7. **不要点击确定**，此时按 `F12` 打开开发者工具
8. 切换到 **"Network"（网络）** 标签
9. 清空网络日志（点击 🚫 图标）
10. 重新搜索一次（输入公众号名并回车）
11. 在请求列表中找到 `cgi-bin/searchbiz` 或 `cgi-bin/appmsg` 开头的请求
12. 点击该请求，查看 **Response**（响应），找到 `"fakeid"` 字段
13. 复制 fakeid 的值（一串数字）
14. 填入 `wechat_config.json` 的 `"fakeid_map"` 中对应公众号

### 方法 2：从素材管理页面抓取

当你已经在素材管理中给某个公众号的文章加了超链接后：

1. 在 Network 标签中搜索 `appmsg`，找到文章列表请求
2. 查看请求 URL 中的 `fakeid=xxx` 参数

---

## 第五步：验证配置

修改 `main.py` 临时启用测试：

```python
# 在 main.py 中临时添加：
if __name__ == '__main__':
    from backend.wechat_api_spider import get_account_articles
    articles = get_account_articles('复旦大学', max_pages=2)
    for a in articles:
        print(f"{a['publish_date']} {a['title']}")
```

然后运行：
```bash
python main.py
```

若成功打印出文章列表，说明配置正确，已可以正常使用。

---

## 注意事项

| 项目 | 说明 |
|------|------|
| **Cookie 有效期** | 约 4 天，过期后需重新登录获取 |
| **Token 有效期** | 与登录会话一致，过期需重新获取 |
| **fakeid** | 每个公众号的 fakeid 是固定的，只需获取一次 |
| **请求频率** | 自动控制 1-3 秒随机延迟，不要手动调快 |
| **数据量** | 每页 5 篇，默认爬 3 页（15 篇），可按需调整 `max_pages` |

---

## 常见问题

### Q: 搜不到目标公众号的 fakeid？
A: 尝试多搜几次，或换一个在"超链接"功能中能搜到的公众号别名。如果该公众号未在微信公众平台注册或已注销，则无法获取。

### Q: 返回 302 跳转或 {"err_msg": "..."} ？
A: Cookie/Token 已过期，请重新登录获取。

### Q: 提示"系统错误"？
A: 通常是请求频率过高，等待几分钟后重试。脚本已内置随机延迟。
