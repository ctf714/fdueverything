(() => {
  const $ = (id) => document.getElementById(id);
  const state = {
    overview: null,
    accounts: [],
    articles: [],
    events: [],
    eventTypes: {},
    categories: [],
    pollTimer: null,
    qrTimer: null,
  };

  function esc(s) {
    return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  let toastT = null;
  function toast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(toastT);
    toastT = setTimeout(() => el.classList.add("hidden"), 3200);
  }

  async function api(url, opts = {}) {
    const r = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...opts,
    });
    const d = await r.json().catch(() => ({}));
    return { ok: r.ok, status: r.status, data: d };
  }

  // ── 加载各板块 ──

  async function loadOverview() {
    const { data } = await api("/admin/api/overview");
    state.overview = data;
    state.eventTypes = data.event_types || {};
    state.categories = data.categories || [];

    const st = data.stats || {};
    $("kAcc").textContent = `${st.accounts_enabled || 0} / ${st.accounts_total || 0}`;
    $("kArt").textContent = st.articles_total || 0;
    $("kEvt").textContent = st.events_total || 0;
    $("kSync").textContent = st.last_sync_at || "尚未同步";
    $("cntAccounts").textContent = st.accounts_total || 0;
    $("cntArticles").textContent = st.articles_total || 0;
    $("cntEvents").textContent = st.events_total || 0;
    if (data.site_url) $("openSiteLink").href = data.site_url;

    // 填充设置
    const cfg = data.settings || {};
    $("setDailyTime").value = cfg.daily_schedule_time || "21:00";
    $("setDelayMin").value = cfg.crawl_delay_min || 1.6;
    $("setDelayMax").value = cfg.crawl_delay_max || 3.0;
    $("setScheduleEnabled").checked = Boolean(cfg.schedule_enabled);
    if ($("setAutoPushGithub")) $("setAutoPushGithub").checked = cfg.auto_push_github !== false;

    const wt = data.windows_task || {};
    const pg = data.pages_status || {};
    const modeLabel = pg.build_type === "workflow" ? "GitHub Actions 自动部署" : "gh-pages 分支同步";
    $("winTaskStatus").textContent = wt.installed
      ? `✅ 已安装 Windows 定时任务（${wt.task_name}），每天 ${cfg.daily_schedule_time} 自动采集并推送 GitHub（当前线上模式：${modeLabel}）`
      : "未注册 Windows 定时任务（可点击上方按钮一键安装，或使用内置定时开关）";

    // 填充认证状态
    const a = data.auth || {};
    const authBadge = a.ok ? `<span class="badge b-ok">已登录</span>` : `<span class="badge b-warn">未登录/过期</span>`;
    $("dashAuthMini").innerHTML = `${authBadge} ${esc(a.message || "")}`;
    $("authStatusBox").innerHTML = `${authBadge} <b>${esc(a.message || "")}</b> ${a.updated_at ? `<span class="muted">（更新于 ${esc(a.updated_at)}）</span>` : ""}`;

    // 下拉选项
    const catOpts = state.categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    $("newAccCategory").innerHTML = catOpts;
    $("artCat").innerHTML = catOpts;
    $("eType").innerHTML = Object.entries(state.eventTypes)
      .map(([k, v]) => `<option value="${k}">${v.icon} ${v.label}</option>`)
      .join("");

    // 运行历史
    $("runsBody").innerHTML = (data.runs || []).map((r) => `
      <tr>
        <td class="muted">${esc(r.started_at)}</td>
        <td><code>${esc(r.mode)}</code></td>
        <td><span class="badge ${r.status === "done" ? "b-ok" : r.status === "running" ? "b-warn" : "b-err"}">${esc(r.status)}</span></td>
        <td>${r.accounts_done}/${r.accounts_total}（跳过 ${r.accounts_unchanged || 0}）</td>
        <td>${r.articles_new}</td>
        <td>${r.events_added}</td>
        <td class="muted">${esc((r.message || "").slice(0, 90))}</td>
      </tr>
    `).join("") || `<tr><td colspan="7" class="muted">暂无运行记录</td></tr>`;

    if (data.job && data.job.running) {
      showJob(data.job);
      pollJob();
    }
  }

  async function loadAccounts() {
    const { data } = await api("/admin/api/accounts");
    state.accounts = data.accounts || [];
    $("cntAccounts").textContent = state.accounts.length;
    renderAccounts();
  }

  function renderAccounts() {
    const q = ($("accSearch").value || "").trim().toLowerCase();
    const tf = $("accTierFilter").value;
    const rows = state.accounts.filter((a) => {
      if (tf && String(a.tier) !== tf) return false;
      if (q && !(a.name.toLowerCase().includes(q) || (a.category || "").toLowerCase().includes(q))) return false;
      return true;
    });
    $("accBody").innerHTML = rows.map((a) => `
      <tr>
        <td><b>${esc(a.name)}</b></td>
        <td><span class="badge b-gray">${esc(a.category)}</span></td>
        <td><span class="badge ${a.tier === 1 ? "b-warn" : "b-gray"}">Tier ${a.tier}</span></td>
        <td><span class="badge ${a.enabled ? "b-ok" : "b-err"}">${a.enabled ? "启用" : "停用"}</span></td>
        <td class="muted">
          ${esc(a.last_article_date || "无记录")}
          ${a.last_article_title ? `<div style="font-size:11.5px;">${esc(a.last_article_title.slice(0, 32))}</div>` : ""}
        </td>
        <td style="white-space:nowrap;">
          <button class="btn btn-secondary btn-sm" data-acc-tier="${a.id}" data-val="${a.tier === 1 ? 2 : 1}">改 Tier${a.tier === 1 ? 2 : 1}</button>
          <button class="btn btn-secondary btn-sm" data-acc-en="${a.id}" data-val="${a.enabled ? 0 : 1}">${a.enabled ? "停用" : "启用"}</button>
          <button class="btn btn-ghost btn-sm" data-acc-crawl="${esc(a.name)}">单采</button>
          <button class="btn btn-danger btn-sm" data-acc-del="${a.id}" data-name="${esc(a.name)}">删除</button>
        </td>
      </tr>
    `).join("");

    $("accBody").querySelectorAll("[data-acc-tier]").forEach((b) => {
      b.onclick = async () => {
        await api(`/admin/api/accounts/${b.dataset.accTier}`, { method: "PATCH", body: JSON.stringify({ tier: Number(b.dataset.val) }) });
        toast("已更新层级"); loadAccounts(); loadOverview();
      };
    });
    $("accBody").querySelectorAll("[data-acc-en]").forEach((b) => {
      b.onclick = async () => {
        await api(`/admin/api/accounts/${b.dataset.accEn}`, { method: "PATCH", body: JSON.stringify({ enabled: b.dataset.val === "1" }) });
        toast("已更新启停状态"); loadAccounts(); loadOverview();
      };
    });
    $("accBody").querySelectorAll("[data-acc-crawl]").forEach((b) => {
      b.onclick = () => triggerCrawl({ mode: "single", account_name: b.dataset.accCrawl });
    });
    $("accBody").querySelectorAll("[data-acc-del]").forEach((b) => {
      b.onclick = async () => {
        if (!confirm(`确认永久删除公众号「${b.dataset.name}」？`)) return;
        await api(`/admin/api/accounts/${b.dataset.accDel}`, { method: "DELETE" });
        toast(`已删除 ${b.dataset.name}`); loadAccounts(); loadOverview();
      };
    });
  }

  async function loadArticles() {
    const st = $("artStatusFilter").value;
    const q = encodeURIComponent($("artSearch").value || "");
    const { data } = await api(`/admin/api/articles?status=${st}&search=${q}`);
    state.articles = data.articles || [];
    $("artBody").innerHTML = state.articles.map((a) => `
      <tr>
        <td class="muted" style="white-space:nowrap;">${esc(a.published_at)}</td>
        <td><b>${esc(a.account_name)}</b></td>
        <td>
          ${esc(a.title)}
          ${a.url && !a.url.startsWith("manual://") ? ` <a href="${esc(a.url)}" target="_blank" style="color:#2563eb;font-size:12px;">原文↗</a>` : ""}
        </td>
        <td><span class="badge ${a.status === "extracted" ? "b-ok" : a.status === "failed" ? "b-err" : "b-gray"}">${esc(a.status)}</span></td>
        <td style="white-space:nowrap;">
          <button class="btn btn-secondary btn-sm" data-art-retry="${a.id}">重跑提取</button>
          <button class="btn btn-danger btn-sm" data-art-del="${a.id}">删除</button>
        </td>
      </tr>
    `).join("") || `<tr><td colspan="5" class="muted">暂无推文</td></tr>`;

    $("artBody").querySelectorAll("[data-art-retry]").forEach((b) => {
      b.onclick = async () => {
        b.disabled = true;
        toast("正在调用 DeepSeek 重新提取...");
        const { data } = await api(`/admin/api/articles/${b.dataset.artRetry}/retry`, { method: "POST" });
        toast(data.message || "重跑完成");
        loadArticles(); loadEvents(); loadOverview();
      };
    });
    $("artBody").querySelectorAll("[data-art-del]").forEach((b) => {
      b.onclick = async () => {
        if (!confirm("删除此推文记录？")) return;
        await api(`/admin/api/articles/${b.dataset.artDel}`, { method: "DELETE" });
        toast("已删除推文"); loadArticles(); loadOverview();
      };
    });
  }

  async function loadEvents() {
    const { data } = await api("/admin/api/events");
    state.events = data.events || [];
    $("cntEvents").textContent = state.events.length;
    renderEvents();
  }

  function renderEvents() {
    const q = ($("evtSearch").value || "").trim().toLowerCase();
    const list = state.events.filter((e) => !q || [e.title, e.summary, e.account_name, e.location].join(" ").toLowerCase().includes(q));
    $("evtBody").innerHTML = list.map((e) => {
      const cfg = state.eventTypes[e.event_type] || { label: e.event_type, icon: "📌" };
      return `
        <tr>
          <td style="white-space:nowrap;">
            <b>${esc(e.start_date)}</b>
            ${e.deadline ? `<div class="muted" style="color:#b45309;">DDL ${esc(e.deadline)}</div>` : ""}
          </td>
          <td>${cfg.icon} ${esc(cfg.label)}</td>
          <td>
            <b>${esc(e.title)}</b>
            <div class="muted" style="margin-top:2px;">${esc((e.summary || "").slice(0, 90))}</div>
          </td>
          <td class="muted">${esc(e.account_name)}</td>
          <td><span class="badge ${e.published ? "b-ok" : "b-gray"}">${e.published ? "已发布" : "已下架"}</span></td>
          <td style="white-space:nowrap;">
            <button class="btn btn-secondary btn-sm" data-ev-edit="${e.id}">编辑</button>
            <button class="btn btn-secondary btn-sm" data-ev-pub="${e.id}" data-val="${e.published ? 0 : 1}">${e.published ? "下架" : "发布"}</button>
            <button class="btn btn-danger btn-sm" data-ev-del="${e.id}">删除</button>
          </td>
        </tr>
      `;
    }).join("") || `<tr><td colspan="6" class="muted">暂无事件</td></tr>`;

    $("evtBody").querySelectorAll("[data-ev-edit]").forEach((b) => {
      b.onclick = () => openEventModal(state.events.find((x) => String(x.id) === b.dataset.evEdit));
    });
    $("evtBody").querySelectorAll("[data-ev-pub]").forEach((b) => {
      b.onclick = async () => {
        await api(`/admin/api/events/${b.dataset.evPub}`, { method: "PATCH", body: JSON.stringify({ published: b.dataset.val === "1" }) });
        toast("已更新发布状态并同步静态看板"); loadEvents(); loadOverview();
      };
    });
    $("evtBody").querySelectorAll("[data-ev-del]").forEach((b) => {
      b.onclick = async () => {
        if (!confirm("确定删除此事件？")) return;
        await api(`/admin/api/events/${b.dataset.evDel}`, { method: "DELETE" });
        toast("已删除并更新静态看板"); loadEvents(); loadOverview();
      };
    });
  }

  function openEventModal(ev = null) {
    $("evtModalTitle").textContent = ev ? "编辑事件" : "手动新增事件";
    $("editEvtId").value = ev ? ev.id : "";
    $("eTitle").value = ev ? ev.title : "";
    $("eType").value = ev ? ev.event_type : "activity_start";
    $("eStartDate").value = ev ? ev.start_date : new Date().toISOString().slice(0, 10);
    $("eEndDate").value = ev ? (ev.end_date || "") : "";
    $("eStartTime").value = ev ? (ev.start_time || "") : "";
    $("eEndTime").value = ev ? (ev.end_time || "") : "";
    $("eDeadline").value = ev ? (ev.deadline || "") : "";
    $("eCampus").value = ev ? (ev.campus || "") : "";
    $("eLocation").value = ev ? (ev.location || "") : "";
    $("eAudience").value = ev ? (ev.audience || "") : "";
    $("eAccount").value = ev ? (ev.account_name || "") : "人工录入";
    $("eUrl").value = ev ? (ev.article_url || "") : "";
    $("eSummary").value = ev ? (ev.summary || "") : "";
    $("eHighlights").value = ev ? (ev.highlights || []).join("\n") : "";
    $("evtModal").classList.remove("hidden");
  }

  // ── 后台任务轮询 ──

  function showJob(j) {
    $("jobBar").classList.remove("hidden");
    $("jobMsg").textContent = j.message || "任务运行中...";
    const pct = j.total > 0 ? Math.min(95, Math.max(8, Math.round((j.done / j.total) * 100))) : 30;
    $("jobFill").style.width = j.running ? `${pct}%` : "100%";
  }

  function pollJob() {
    clearInterval(state.pollTimer);
    state.pollTimer = setInterval(async () => {
      const { data } = await api("/admin/api/job/status");
      const j = data.job || {};
      showJob(j);
      if (!j.running) {
        clearInterval(state.pollTimer);
        toast(j.message || "采集完成");
        loadOverview(); loadAccounts(); loadArticles(); loadEvents();
        setTimeout(() => $("jobBar").classList.add("hidden"), 5000);
      }
    }, 2000);
  }

  async function triggerCrawl(payload) {
    const { ok, data } = await api("/admin/api/crawl/start", { method: "POST", body: JSON.stringify(payload) });
    if (!ok) {
      toast(data.message || "启动失败");
      return;
    }
    showJob(data.job);
    pollJob();
    toast("后台指纹增量采集已启动");
  }

  // ── 绑定交互 ──

  function bind() {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.onclick = () => {
        document.querySelectorAll(".tab-btn").forEach((x) => x.classList.remove("active"));
        document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
        b.classList.add("active");
        $(`tab-${b.dataset.tab}`).classList.add("active");
        if (b.dataset.tab === "accounts") loadAccounts();
        if (b.dataset.tab === "articles") loadArticles();
        if (b.dataset.tab === "events") loadEvents();
      };
    });

    $("quickPublishBtn").onclick = async () => {
      const { data } = await api("/admin/api/publish", { method: "POST", body: JSON.stringify({}) });
      toast(data.message || "已发布");
    };

    $("btnDailyCrawl").onclick = () => triggerCrawl({ mode: "daily" });
    $("btnTier1Crawl").onclick = () => triggerCrawl({ mode: "tier1" });
    $("btnSummarizeOnly").onclick = () => triggerCrawl({ mode: "summarize_only" });

    $("saveSettingsBtn").onclick = async () => {
      const { ok, data } = await api("/admin/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          daily_schedule_time: $("setDailyTime").value,
          crawl_delay_min: Number($("setDelayMin").value) || 1.6,
          crawl_delay_max: Number($("setDelayMax").value) || 3.0,
          schedule_enabled: $("setScheduleEnabled").checked,
          auto_push_github: $("setAutoPushGithub") ? $("setAutoPushGithub").checked : true,
        }),
      });
      toast(ok ? "设置已保存" : (data.message || "保存失败"));
      if (ok) loadOverview();
    };

    $("installWinTaskBtn").onclick = async () => {
      const { data } = await api("/admin/api/schedule/windows/install", {
        method: "POST",
        body: JSON.stringify({ daily_schedule_time: $("setDailyTime").value }),
      });
      toast(data.message || "完成"); loadOverview();
    };
    $("removeWinTaskBtn").onclick = async () => {
      const { data } = await api("/admin/api/schedule/windows/remove", { method: "POST" });
      toast(data.message || "完成"); loadOverview();
    };

    // 认证
    $("qrLoginBtn").onclick = async () => {
      $("qrLoginBtn").disabled = true;
      $("qrStatusMsg").textContent = "正在打开微信读书 (weread.qq.com)...";
      await api("/admin/api/auth/qr", { method: "POST" });
      clearInterval(state.qrTimer);
      state.qrTimer = setInterval(async () => {
        const { data } = await api("/admin/api/auth/status");
        const ls = data.login_state || {};
        $("qrStatusMsg").textContent = ls.message || "";
        if (ls.status === "success" || ls.status === "failed") {
          clearInterval(state.qrTimer);
          $("qrLoginBtn").disabled = false;
          loadOverview();
          toast(ls.message);
        }
      }, 1500);
    };

    $("probeBtn").onclick = async () => {
      $("probeBtn").disabled = true;
      $("probeMsg").textContent = "测试中...";
      const { ok, data } = await api("/admin/api/auth/probe", { method: "POST", body: JSON.stringify({ account_name: "复旦大学" }) });
      $("probeMsg").textContent = data.message || "";
      $("probeMsg").className = "msg " + (ok ? "ok" : "err");
      $("probeBtn").disabled = false;
    };

    $("authImportBtn").onclick = async () => {
      const { ok, data } = await api("/admin/api/auth/import", {
        method: "POST",
        body: JSON.stringify({ raw_text: $("authImportText").value }),
      });
      $("authImportMsg").textContent = data.message || "";
      $("authImportMsg").className = "msg " + (ok ? "ok" : "err");
      if (ok) loadOverview();
    };

    // 公众号
    $("addAccBtn").onclick = async () => {
      const { ok, data } = await api("/admin/api/accounts", {
        method: "POST",
        body: JSON.stringify({
          name: $("newAccName").value,
          fakeid: $("newAccFakeid").value,
          category: $("newAccCategory").value,
          tier: Number($("newAccTier").value),
        }),
      });
      toast(ok ? "已新增公众号" : (data.message || "添加失败"));
      if (ok) { $("newAccName").value = ""; $("newAccFakeid").value = ""; loadAccounts(); loadOverview(); }
    };
    $("accSearch").oninput = renderAccounts;
    $("accTierFilter").onchange = renderAccounts;

    // 推文
    $("addArtBtn").onclick = async () => {
      $("addArtBtn").disabled = true;
      $("addArtMsg").textContent = "DeepSeek 正在提取并总结...";
      const { ok, data } = await api("/admin/api/articles", {
        method: "POST",
        body: JSON.stringify({
          url: $("artUrl").value,
          text: $("artText").value,
          account_name: $("artAcc").value || "手动新增推文",
          category: $("artCat").value,
        }),
      });
      $("addArtMsg").textContent = data.message || "";
      $("addArtMsg").className = "msg " + (ok ? "ok" : "err");
      $("addArtBtn").disabled = false;
      if (ok) { $("artUrl").value = ""; $("artText").value = ""; loadArticles(); loadEvents(); loadOverview(); }
    };
    $("reloadArtBtn").onclick = loadArticles;
    $("artStatusFilter").onchange = loadArticles;
    $("artSearch").oninput = () => { clearTimeout(state._as); state._as = setTimeout(loadArticles, 250); };

    // 事件
    $("evtSearch").oninput = renderEvents;
    $("openNewEventBtn").onclick = () => openEventModal(null);
    $("closeEvtModal").onclick = () => $("evtModal").classList.add("hidden");
    $("cancelEvtBtn").onclick = () => $("evtModal").classList.add("hidden");
    $("rebuildDigestBtn").onclick = async () => {
      toast("正在重新生成 AI 综述...");
      await api("/admin/api/digest/rebuild", { method: "POST" });
      toast("AI 综述已更新并同步至静态看板");
    };
    $("saveEvtBtn").onclick = async () => {
      const id = $("editEvtId").value;
      const payload = {
        title: $("eTitle").value,
        event_type: $("eType").value,
        start_date: $("eStartDate").value,
        end_date: $("eEndDate").value,
        start_time: $("eStartTime").value,
        end_time: $("eEndTime").value,
        deadline: $("eDeadline").value,
        campus: $("eCampus").value,
        location: $("eLocation").value,
        audience: $("eAudience").value,
        account_name: $("eAccount").value,
        article_url: $("eUrl").value,
        summary: $("eSummary").value,
        highlights: $("eHighlights").value,
      };
      const { ok, data } = id
        ? await api(`/admin/api/events/${id}`, { method: "PATCH", body: JSON.stringify(payload) })
        : await api("/admin/api/events", { method: "POST", body: JSON.stringify(payload) });
      if (ok) {
        $("evtModal").classList.add("hidden");
        toast(id ? "已保存修改并同步静态看板" : "已新增事件并同步静态看板");
        loadEvents(); loadOverview();
      } else {
        toast(data.message || "保存失败");
      }
    };
  }

  document.addEventListener("DOMContentLoaded", () => {
    bind();
    loadOverview();
  });
})();
