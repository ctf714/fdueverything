(() => {
  /* 柔和低饱和粉彩体系：用于色点与 macOS Calendar 风格淡底横条 */
  const EVENT_PALETTE = {
    lecture:         { label: "讲座报告", dot: "#2b5aa6", bg: "#edf2fb", ink: "#1e3f78" },
    activity_start:  { label: "校园活动", dot: "#1f7a8c", bg: "#ebf5f7", ink: "#175563" },
    signup_deadline: { label: "报名截止", dot: "#c44545", bg: "#fcf0f0", ink: "#962626" },
    vote_deadline:   { label: "评选截止", dot: "#a83850", bg: "#faeef1", ink: "#7f2238" },
    performance:     { label: "演出剧目", dot: "#676bb5", bg: "#f2f2fa", ink: "#444785" },
    exhibition:      { label: "展览参观", dot: "#3b82a6", bg: "#edf5fa", ink: "#225573" },
    sports:          { label: "体育赛事", dot: "#c2822b", bg: "#fcf4e8", ink: "#825314" },
    recruitment:     { label: "招新招募", dot: "#2d7d65", bg: "#ecf6f2", ink: "#1d5746" },
  };

  const SVG_PIN = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21s-6-5.2-6-10.5a6 6 0 1 1 12 0C18 15.8 12 21 12 21z"/><circle cx="12" cy="10.5" r="2"/></svg>`;
  const SVG_ORG = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="3.6"/><path d="M5 19.5a7 7 0 0 1 14 0"/></svg>`;
  const SVG_DDL = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7.5V12l3 1.8"/></svg>`;

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function todayStr() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  function daysDiff(a, b) {
    return Math.round((new Date(b + "T00:00:00") - new Date(a + "T00:00:00")) / 86400000);
  }

  function paletteFor(key) {
    return EVENT_PALETTE[key] || { label: "活动", dot: "#2b5aa6", bg: "#edf2fb", ink: "#1e3f78" };
  }

  function formatCampus(campus) {
    if (!campus) return "";
    return ["邯郸", "江湾", "枫林", "张江"].includes(campus) ? `${campus}校区` : campus;
  }

  function shortDate(dateStr) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(dateStr || "");
    return m ? `${parseInt(m[2], 10)}月${parseInt(m[3], 10)}日` : (dateStr || "");
  }

  function effectiveDeadline(e) {
    if (e.deadline) return e.deadline;
    if (e.event_type === "signup_deadline" || e.event_type === "vote_deadline") return e.start_date || "";
    return "";
  }

  /* ==========================================================================
     可扩展排序策略注册表（默认按推送发布顺序；后续新增推荐算法只需在此注册一项）
     ========================================================================== */
  const SORT_STRATEGIES = {
    published: {
      label: "推送发布时间",
      compare(a, b) {
        const pa = a.published_at || "";
        const pb = b.published_at || "";
        if (pb !== pa) return pb.localeCompare(pa); // 最新推送优先
        return (b.id || 0) - (a.id || 0);
      },
    },
    start_date: {
      label: "活动开始时间",
      compare(a, b) {
        const sa = `${a.start_date || "9999-99-99"} ${a.start_time || "99:99"}`;
        const sb = `${b.start_date || "9999-99-99"} ${b.start_time || "99:99"}`;
        if (sa !== sb) return sa.localeCompare(sb);
        return (b.id || 0) - (a.id || 0);
      },
    },
    deadline: {
      label: "活动截止时间",
      compare(a, b) {
        const today = todayStr();
        const da = effectiveDeadline(a);
        const db = effectiveDeadline(b);
        const aActive = Boolean(da && da.slice(0, 10) >= today);
        const bActive = Boolean(db && db.slice(0, 10) >= today);
        if (aActive !== bActive) return aActive ? -1 : 1; // 生效中 DDL 排最前
        if (aActive && bActive && da !== db) return da.localeCompare(db);
        const aHas = Boolean(da);
        const bHas = Boolean(db);
        if (aHas !== bHas) return aHas ? -1 : 1;
        if (aHas && bHas && da !== db) return db.localeCompare(da);
        return (a.start_date || "").localeCompare(b.start_date || "");
      },
    },
  };

  // 预留给后续推荐算法扩展的全局钩子
  window.FDU_SORT_STRATEGIES = SORT_STRATEGIES;

  const state = {
    generatedAt: "",
    digest: null,
    events: [],
    search: "",
    timeScope: "upcoming",
    campus: "",
    category: "",
    selectedType: "all",
    sortBy: "published", // 默认按推送发布时间排序
    calDate: new Date(),
    // 近期综述小弹窗状态
    digestOpen: false,
    digestAutoTimer: null,
    digestHideTimer: null,
  };

  // ── 近期综述小弹窗（开屏展示 6 秒后平滑收起，鼠标悬停暂停倒计时） ──

  function openDigestPopover(autoCollapse = false) {
    const pop = $("digestPopover");
    const btn = $("digestToggleBtn");
    const prog = $("popoverProgress");
    const bar = $("popoverProgressBar");

    clearTimeout(state.digestAutoTimer);
    clearTimeout(state.digestHideTimer);

    pop.classList.remove("hidden");
    requestAnimationFrame(() => pop.classList.add("is-open"));
    btn.setAttribute("aria-expanded", "true");
    state.digestOpen = true;

    bar.classList.remove("running");
    if (autoCollapse) {
      prog.classList.remove("hidden");
      void bar.offsetWidth; // 重置动画
      bar.classList.add("running");
      state.digestAutoTimer = setTimeout(() => {
        if (state.digestOpen && !pop.matches(":hover")) {
          closeDigestPopover();
        }
      }, 6000);
    } else {
      prog.classList.add("hidden");
    }
  }

  function closeDigestPopover() {
    const pop = $("digestPopover");
    const btn = $("digestToggleBtn");
    clearTimeout(state.digestAutoTimer);
    clearTimeout(state.digestHideTimer);
    pop.classList.remove("is-open");
    btn.setAttribute("aria-expanded", "false");
    state.digestOpen = false;
    state.digestHideTimer = setTimeout(() => {
      if (!state.digestOpen) pop.classList.add("hidden");
    }, 240);
  }

  // ── 加载静态契约 ./data/events.json ──

  async function loadContract() {
    try {
      const resp = await fetch("./data/events.json?t=" + Date.now());
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const data = await resp.json();
      state.generatedAt = data.generated_at || "";
      state.digest = data.digest || null;
      state.events = data.events || [];
      $("updatedAtText").textContent = state.generatedAt ? `更新于 ${state.generatedAt.slice(5, 16)}` : "";
    } catch (_) {
      $("digestOverview").textContent = "未能加载 ./data/events.json，请通过静态服务器访问或先从后台发布事件数据。";
    }

    initSortSelect();
    initCategorySelect();
    renderTypeTabs();
    renderDigest();
    renderDDLTicker();
    renderEventGrid();
    renderCalendar();

    // 开屏展示近期综述小弹窗，随后自动收起
    setTimeout(() => openDigestPopover(true), 220);
  }

  function initSortSelect() {
    const sel = $("sortSelect");
    sel.innerHTML = Object.entries(SORT_STRATEGIES)
      .map(([k, cfg]) => `<option value="${esc(k)}">${esc(cfg.label)}</option>`)
      .join("");
    sel.value = state.sortBy;
  }

  function getUpcomingDDLs() {
    const today = todayStr();
    return state.events
      .map((e) => {
        const raw = effectiveDeadline(e);
        const ddlDate = raw ? raw.slice(0, 10) : "";
        return { event: e, ddlDate, ddlDisplay: raw };
      })
      .filter((x) => x.ddlDate && x.ddlDate >= today)
      .sort((a, b) => a.ddlDate.localeCompare(b.ddlDate));
  }

  function renderDigest() {
    const dg = state.digest || {};
    $("digestOverview").textContent = dg.overview || `共收录 ${state.events.length} 条校园事件。`;
    $("digestHighlights").innerHTML = (dg.highlights || [])
      .slice(0, 4)
      .map((h) => `<li>${esc(h)}</li>`)
      .join("");

    const today = todayStr();
    const upcoming = state.events.filter(
      (e) => e.start_date >= today || (e.end_date && e.end_date >= today) || (e.deadline && e.deadline.slice(0, 10) >= today)
    );
    $("kpiTotal").textContent = state.events.length;
    $("kpiUpcoming").textContent = upcoming.length;
    $("kpiDeadlines").textContent = getUpcomingDDLs().length;
  }

  // ── 淡红背景一行横向无缝轮播 DDL 条（看板与月历视图共用） ──

  function renderDDLTicker() {
    const ddls = getUpcomingDDLs();
    const ticker = $("ddlTicker");
    if (!ddls.length) {
      ticker.classList.add("hidden");
      return;
    }
    ticker.classList.remove("hidden");
    $("ddlCountBadge").textContent = String(ddls.length);

    const today = todayStr();
    const makeItemsHtml = () => ddls.map(({ event, ddlDate, ddlDisplay }) => {
      const diff = daysDiff(today, ddlDate);
      const badgeText = diff === 0 ? "今日截止" : diff === 1 ? "明日截止" : `剩 ${diff} 天`;
      const shortDdl = ddlDisplay.length > 5 ? ddlDisplay.slice(5) : ddlDisplay;
      return `
        <button type="button" class="ddl-ticker-item" data-id="${event.id}">
          <span class="ddl-t-tag ${diff <= 2 ? "urgent" : ""}">${badgeText}</span>
          <span class="ddl-t-title">${esc(event.title)}</span>
          <span class="ddl-t-date">${esc(shortDdl)}</span>
        </button><span class="ddl-t-sep" aria-hidden="true"></span>
      `;
    }).join("");

    // 复制一份实现首尾无缝平滑循环滚动
    const track = $("ddlTickerTrack");
    const onePass = makeItemsHtml();
    track.innerHTML = onePass + onePass;
    const duration = Math.max(24, Math.round(ddls.length * 4.2));
    track.style.setProperty("--ticker-duration", `${duration}s`);

    track.querySelectorAll(".ddl-ticker-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ev = state.events.find((x) => String(x.id) === btn.dataset.id);
        if (ev) openDetail(ev);
      });
    });
  }

  function openAllDdlModal() {
    const ddls = getUpcomingDDLs();
    const today = todayStr();
    $("detailModalTitle").textContent = `全部临近截止（${ddls.length} 项）`;
    $("detailModalBody").innerHTML = ddls.map(({ event, ddlDate, ddlDisplay }) => {
      const diff = daysDiff(today, ddlDate);
      const badge = diff === 0 ? "今日截止" : diff === 1 ? "明日截止" : `剩 ${diff} 天`;
      return `
        <div class="day-sheet-item" data-id="${event.id}">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px">
            <span class="ddl-t-tag ${diff <= 2 ? "urgent" : ""}">${badge}</span>
            <span style="font-size:12px;color:#86868b">截止 ${esc(ddlDisplay)}</span>
          </div>
          <div style="font-weight:600;font-size:14px;color:#1d1d1f;margin-bottom:2px">${esc(event.title)}</div>
          <div style="font-size:12px;color:#6e6e73">${esc(event.source_name)}</div>
        </div>
      `;
    }).join("") || `<div style="color:#86868b;text-align:center;padding:24px 0">近期暂无待截止事项</div>`;

    $("detailModalBody").querySelectorAll(".day-sheet-item").forEach((el) => {
      el.addEventListener("click", () => {
        const ev = state.events.find((x) => String(x.id) === el.dataset.id);
        if (ev) openDetail(ev);
      });
    });
    $("detailModal").classList.remove("hidden");
  }

  function initCategorySelect() {
    const cats = [...new Set(state.events.map((e) => e.source_category).filter(Boolean))];
    $("categorySelect").innerHTML = `<option value="">全部来源</option>` +
      cats.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
  }

  function renderTypeTabs() {
    const box = $("typeChips");
    const items = [["all", { label: "全部类型", dot: null }], ...Object.entries(EVENT_PALETTE)];
    box.innerHTML = items.map(([k, cfg]) => {
      const active = state.selectedType === k;
      const dotHtml = cfg.dot ? `<span class="type-dot" style="background:${cfg.dot}"></span>` : "";
      return `<button type="button" class="type-tab ${active ? "active" : ""}" data-type="${k}">${dotHtml}${cfg.label}</button>`;
    }).join("");

    box.querySelectorAll(".type-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.selectedType = btn.dataset.type;
        renderTypeTabs();
        renderEventGrid();
        renderCalendar();
      });
    });
  }

  function getFiltered(ignoreTimeScope = false) {
    const q = state.search.trim().toLowerCase();
    const today = todayStr();
    const d7 = new Date(); d7.setDate(d7.getDate() + 7);
    const weekEnd = d7.toISOString().slice(0, 10);

    return state.events.filter((e) => {
      if (state.selectedType !== "all" && e.event_type !== state.selectedType) return false;
      if (state.campus && (e.campus || "") !== state.campus) return false;
      if (state.category && (e.source_category || "") !== state.category) return false;

      if (!ignoreTimeScope) {
        if (state.timeScope === "upcoming") {
          if (e.start_date < today && !(e.end_date && e.end_date >= today) && !(e.deadline && e.deadline.slice(0, 10) >= today)) return false;
        } else if (state.timeScope === "ddl") {
          const ddl = effectiveDeadline(e);
          if (!ddl || ddl.slice(0, 10) < today) return false;
        } else if (state.timeScope === "week") {
          if (e.start_date < today || e.start_date > weekEnd) return false;
        }
      }

      if (q) {
        const hay = [e.title, e.summary, e.source_name, e.location, e.campus, e.audience, ...(e.highlights || [])].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function sortEvents(list) {
    const strategy = SORT_STRATEGIES[state.sortBy] || SORT_STRATEGIES.published;
    return [...list].sort(strategy.compare);
  }

  function updateResetVisibility() {
    const dirty = Boolean(state.search || state.campus || state.category || state.selectedType !== "all" || state.timeScope !== "upcoming");
    $("resetFiltersBtn").classList.toggle("hidden", !dirty);
  }

  function renderEventGrid() {
    const list = sortEvents(getFiltered(false));
    updateResetVisibility();
    $("resultCountText").textContent = `${list.length} 条`;
    const grid = $("eventGrid");

    if (!list.length) {
      grid.innerHTML = `<div class="empty-state">当前筛选条件下暂无事件</div>`;
      return;
    }

    grid.innerHTML = list.map((e) => {
      const p = paletteFor(e.event_type);
      const dateStr = e.end_date && e.end_date !== e.start_date
        ? `${shortDate(e.start_date)} – ${shortDate(e.end_date)}`
        : `${shortDate(e.start_date)}${e.start_time ? " " + e.start_time : ""}`;
      const topRightMeta = state.sortBy === "published" && e.published_at
        ? `${dateStr} · 推送 ${shortDate(e.published_at)}`
        : dateStr;
      const hlHtml = (e.highlights || []).slice(0, 2).map((h) => `<li>${esc(h)}</li>`).join("");
      const loc = formatCampus(e.campus) || e.location || "";
      const hasUrl = e.article_url && !e.article_url.startsWith("manual://");

      return `
        <article class="event-card" data-id="${e.id}">
          <div class="card-top">
            <span class="card-type"><span class="type-dot" style="background:${p.dot}"></span>${esc(p.label)}</span>
            <span class="card-date">${esc(topRightMeta)}</span>
          </div>
          <h3 class="card-title">${esc(e.title)}</h3>
          ${e.summary ? `<p class="card-summary">${esc(e.summary)}</p>` : ""}
          ${hlHtml ? `<ul class="card-highlights">${hlHtml}</ul>` : ""}
          ${e.deadline ? `<div class="card-ddl">${SVG_DDL}<span>截止 ${esc(e.deadline)}</span></div>` : ""}
          <div class="card-footer">
            <div class="card-meta-left">
              <span class="meta-inline">${SVG_ORG}${esc(e.source_name)}</span>
              ${loc ? `<span class="meta-inline">${SVG_PIN}${esc(loc)}</span>` : ""}
            </div>
            ${hasUrl
              ? `<a class="ext-link" href="${esc(e.article_url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">原文 ↗</a>`
              : `<span style="flex-shrink:0">详情</span>`}
          </div>
        </article>
      `;
    }).join("");

    grid.querySelectorAll(".event-card").forEach((el) => {
      el.addEventListener("click", () => {
        const ev = state.events.find((x) => String(x.id) === el.dataset.id);
        if (ev) openDetail(ev);
      });
    });
  }

  function openDetail(e) {
    const p = paletteFor(e.event_type);
    $("detailModalTitle").textContent = e.title;
    const dateRange = e.end_date && e.end_date !== e.start_date
      ? `${e.start_date} – ${e.end_date}`
      : `${e.start_date}${e.start_time ? " " + e.start_time : ""}${e.end_time ? "–" + e.end_time : ""}`;

    const sourcesHtml = (e.sources || []).map((s) => `
      <div class="detail-src-row">
        <div><strong>${esc(s.name)}</strong> <span style="color:#86868b">· 推送于 ${esc(s.published_at || "-")}</span></div>
        ${s.title ? `<div style="margin-top:3px;color:#424245">${esc(s.title)}</div>` : ""}
        ${s.url && !s.url.startsWith("manual://")
          ? `<a class="ext-link" style="display:inline-block;margin-top:4px" href="${esc(s.url)}" target="_blank" rel="noopener">阅读原文 ↗</a>`
          : ""}
      </div>
    `).join("");

    $("detailModalBody").innerHTML = `
      <div class="detail-meta-row">
        <span class="detail-type-chip" style="background:${p.bg};color:${p.ink}">
          <span class="type-dot" style="background:${p.dot}"></span>${esc(p.label)}
        </span>
        <span>${esc(dateRange)}</span>
        ${e.campus ? `<span>${esc(formatCampus(e.campus))}</span>` : ""}
        ${e.location ? `<span>${esc(e.location)}</span>` : ""}
        ${e.audience ? `<span>面向：${esc(e.audience)}</span>` : ""}
        ${e.deadline ? `<span class="detail-ddl-text">截止 ${esc(e.deadline)}</span>` : ""}
      </div>
      <p class="detail-summary">${esc(e.summary || "暂无摘要")}</p>
      ${(e.highlights || []).length ? `
        <div class="detail-subhead">关键要点</div>
        <ul class="detail-list">
          ${e.highlights.map((h) => `<li>${esc(h)}</li>`).join("")}
        </ul>
      ` : ""}
      <div class="detail-subhead">来源</div>
      <div>${sourcesHtml || `<div class="detail-src-row">${esc(e.source_name)}</div>`}</div>
    `;
    $("detailModal").classList.remove("hidden");
  }

  function openDayList(dateKey, dayEvents) {
    $("detailModalTitle").textContent = `${shortDate(dateKey)} 全部事件（${dayEvents.length}）`;
    $("detailModalBody").innerHTML = dayEvents.map((e) => {
      const p = paletteFor(e.event_type);
      const span = e.end_date && e.end_date !== e.start_date
        ? `${shortDate(e.start_date)} – ${shortDate(e.end_date)}`
        : `${shortDate(e.start_date)}${e.start_time ? " " + e.start_time : ""}`;
      return `
        <div class="day-sheet-item" data-id="${e.id}">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px">
            <span class="card-type"><span class="type-dot" style="background:${p.dot}"></span>${esc(p.label)}</span>
            <span style="font-size:12px;color:#86868b">${esc(span)}</span>
          </div>
          <div style="font-weight:600;font-size:14px;color:#1d1d1f;margin-bottom:3px">${esc(e.title)}</div>
          <div style="font-size:12.5px;color:#6e6e73">${esc((e.summary || "").slice(0, 88))}</div>
        </div>
      `;
    }).join("");

    $("detailModalBody").querySelectorAll(".day-sheet-item").forEach((el) => {
      el.addEventListener("click", () => {
        const ev = state.events.find((x) => String(x.id) === el.dataset.id);
        if (ev) openDetail(ev);
      });
    });
    $("detailModal").classList.remove("hidden");
  }

  // ── macOS Calendar 7 列严格对齐 + 柔和粉彩跨天连条 ──

  function renderCalendar() {
    const year = state.calDate.getFullYear();
    const month = state.calDate.getMonth();
    $("calTitle").textContent = `${year}年 ${month + 1}月`;

    const first = new Date(year, month, 1);
    const startW = (first.getDay() + 6) % 7;
    const startCell = new Date(year, month, 1 - startW);
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const numWeeks = Math.ceil((startW + daysInMonth) / 7);

    const events = getFiltered(true);
    const today = todayStr();
    const MAX_LANES = 5;
    const fmtDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

    const dayEventsMap = new Map();
    const weeksHtml = [];

    for (let w = 0; w < numWeeks; w++) {
      const weekDays = [];
      for (let c = 0; c < 7; c++) {
        const d = new Date(startCell);
        d.setDate(startCell.getDate() + w * 7 + c);
        weekDays.push({
          key: fmtDate(d),
          dayNum: d.getDate(),
          isOther: d.getMonth() !== month,
          isToday: fmtDate(d) === today,
        });
      }

      const wStartKey = weekDays[0].key;
      const wEndKey = weekDays[6].key;
      const segs = [];

      for (const e of events) {
        const sKey = e.start_date;
        const eKey = (e.end_date && e.end_date >= sKey) ? e.end_date : sKey;
        if (eKey < wStartKey || sKey > wEndKey) continue;

        const colStart = sKey <= wStartKey ? 0 : Math.max(0, Math.min(6, daysDiff(wStartKey, sKey)));
        const colEnd = eKey >= wEndKey ? 6 : Math.max(colStart, Math.min(6, daysDiff(wStartKey, eKey)));
        const totalDays = Math.max(1, daysDiff(sKey, eKey) + 1);
        segs.push({
          event: e,
          colStart,
          colEnd,
          span: colEnd - colStart + 1,
          totalDays,
          contLeft: sKey < wStartKey,
          contRight: eKey > wEndKey,
          isMulti: totalDays > 1,
        });

        for (let c = colStart; c <= colEnd; c++) {
          const dk = weekDays[c].key;
          if (!dayEventsMap.has(dk)) dayEventsMap.set(dk, []);
          dayEventsMap.get(dk).push(e);
        }
      }

      // 优先展示当天独有（单日）活动，其次短周期跨天活动，最后长期持续活动，避免被长期活动占满整周
      segs.sort((a, b) =>
        (a.totalDays - b.totalDays) ||
        (a.span - b.span) ||
        (a.colStart - b.colStart) ||
        (a.event.start_time || "99:99").localeCompare(b.event.start_time || "99:99") ||
        a.event.title.localeCompare(b.event.title)
      );

      const laneOccupied = [];
      const placed = [];
      const overflowByCol = [0, 0, 0, 0, 0, 0, 0];

      for (const seg of segs) {
        let assigned = -1;
        for (let l = 0; l < MAX_LANES; l++) {
          if (!laneOccupied[l]) laneOccupied[l] = [false, false, false, false, false, false, false];
          let free = true;
          for (let c = seg.colStart; c <= seg.colEnd; c++) {
            if (laneOccupied[l][c]) { free = false; break; }
          }
          if (free) {
            for (let c = seg.colStart; c <= seg.colEnd; c++) laneOccupied[l][c] = true;
            assigned = l;
            break;
          }
        }
        if (assigned >= 0) {
          placed.push({ ...seg, lane: assigned });
        } else {
          for (let c = seg.colStart; c <= seg.colEnd; c++) overflowByCol[c]++;
        }
      }

      const bgHtml = weekDays.map((d) =>
        `<div class="cal-bg-cell ${d.isOther ? "other-month" : ""} ${d.isToday ? "is-today" : ""}"></div>`
      ).join("");

      const daysHeadHtml = weekDays.map((d) =>
        `<div class="cal-day-head ${d.isOther ? "other-month" : ""} ${d.isToday ? "is-today" : ""}">
          <span class="cal-day-num">${d.dayNum}</span>
        </div>`
      ).join("");

      const barsHtml = placed.map((p) => {
        const pal = paletteFor(p.event.event_type);
        const cls = [
          "cal-bar",
          p.contLeft ? "cont-left" : "",
          p.contRight ? "cont-right" : "",
          (!p.isMulti && weekDays[p.colStart].isOther) ? "is-muted" : "",
        ].filter(Boolean).join(" ");
        const prefix = p.contLeft ? "‹ " : (p.event.start_time ? `${p.event.start_time} ` : "");
        const suffix = p.contRight ? " ›" : "";
        const leftBorder = p.contLeft ? "" : `border-left-color:${pal.dot};`;
        const style = `grid-column:${p.colStart + 1} / ${p.colEnd + 2};grid-row:${p.lane + 1};background:${pal.bg};color:${pal.ink};${leftBorder}`;
        return `<div class="${cls}" style="${style}" data-id="${p.event.id}" title="${esc(p.event.title)} (${esc(p.event.start_date)}${p.event.end_date ? " ~ " + esc(p.event.end_date) : ""})">${esc(prefix + p.event.title + suffix)}</div>`;
      }).join("");

      const moreRow = Math.max(laneOccupied.length, 0) + 1;
      const moreHtml = overflowByCol.map((cnt, c) => {
        if (!cnt) return "";
        return `<button type="button" class="cal-more-btn" style="grid-column:${c + 1} / ${c + 2};grid-row:${moreRow};" data-day="${weekDays[c].key}">+${cnt} 更多</button>`;
      }).join("");

      weeksHtml.push(`
        <div class="cal-week">
          <div class="cal-week-bg">${bgHtml}</div>
          <div class="cal-week-days">${daysHeadHtml}</div>
          <div class="cal-week-lanes">${barsHtml}${moreHtml}</div>
        </div>
      `);
    }

    $("calGrid").innerHTML = weeksHtml.join("");
    $("calGrid").querySelectorAll(".cal-bar").forEach((el) => {
      el.addEventListener("click", () => {
        const ev = state.events.find((x) => String(x.id) === el.dataset.id);
        if (ev) openDetail(ev);
      });
    });
    $("calGrid").querySelectorAll(".cal-more-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const rawList = dayEventsMap.get(btn.dataset.day) || [];
        const durOf = (ev) => {
          const s = ev.start_date;
          const en = (ev.end_date && ev.end_date >= s) ? ev.end_date : s;
          return Math.max(1, daysDiff(s, en) + 1);
        };
        const list = [...rawList].sort((a, b) =>
          (durOf(a) - durOf(b)) ||
          (a.start_time || "99:99").localeCompare(b.start_time || "99:99") ||
          a.title.localeCompare(b.title)
        );
        if (list.length) openDayList(btn.dataset.day, list);
      });
    });
  }

  function bind() {
    // 近期综述弹窗触发与交互
    $("digestToggleBtn").addEventListener("click", (e) => {
      e.stopPropagation();
      if (state.digestOpen) closeDigestPopover();
      else openDigestPopover(false);
    });
    $("closeDigestBtn").addEventListener("click", () => closeDigestPopover());
    $("digestPopover").addEventListener("mouseenter", () => clearTimeout(state.digestAutoTimer));
    $("digestPopover").addEventListener("mouseleave", () => {
      if (state.digestOpen && !$("popoverProgress").classList.contains("hidden")) {
        state.digestAutoTimer = setTimeout(() => closeDigestPopover(), 2200);
      }
    });
    document.addEventListener("click", (e) => {
      if (state.digestOpen && !$("brandWrap").contains(e.target)) {
        closeDigestPopover();
      }
    });

    // 视图切换
    document.querySelectorAll(".nav-seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".nav-seg-btn").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
        btn.classList.add("active");
        $(`view-${btn.dataset.view}`).classList.add("active");
        if (btn.dataset.view === "calendar") renderCalendar();
      });
    });

    // 临近截止全部弹窗
    $("openAllDdlBtn").addEventListener("click", openAllDdlModal);

    // 排序选择
    $("sortSelect").addEventListener("change", (e) => {
      state.sortBy = e.target.value;
      renderEventGrid();
    });

    // 详情弹窗关闭
    $("closeDetailBtn").addEventListener("click", () => $("detailModal").classList.add("hidden"));
    $("detailModal").addEventListener("click", (e) => { if (e.target === $("detailModal")) $("detailModal").classList.add("hidden"); });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        $("detailModal").classList.add("hidden");
        if (state.digestOpen) closeDigestPopover();
      }
    });

    // 搜索与筛选
    $("searchInput").addEventListener("input", (e) => {
      state.search = e.target.value;
      $("clearSearchBtn").classList.toggle("hidden", !state.search);
      renderEventGrid(); renderCalendar();
    });
    $("clearSearchBtn").addEventListener("click", () => {
      state.search = ""; $("searchInput").value = ""; $("clearSearchBtn").classList.add("hidden");
      renderEventGrid(); renderCalendar();
    });

    $("timeScopeGroup").querySelectorAll(".seg-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("timeScopeGroup").querySelectorAll(".seg-item").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.timeScope = btn.dataset.scope;
        renderEventGrid(); renderCalendar();
      });
    });

    $("campusSelect").addEventListener("change", (e) => { state.campus = e.target.value; renderEventGrid(); renderCalendar(); });
    $("categorySelect").addEventListener("change", (e) => { state.category = e.target.value; renderEventGrid(); renderCalendar(); });

    $("resetFiltersBtn").addEventListener("click", () => {
      state.search = ""; state.campus = ""; state.category = "";
      state.selectedType = "all"; state.timeScope = "upcoming";
      $("searchInput").value = ""; $("clearSearchBtn").classList.add("hidden");
      $("campusSelect").value = ""; $("categorySelect").value = "";
      $("timeScopeGroup").querySelectorAll(".seg-item").forEach((b) => b.classList.toggle("active", b.dataset.scope === "upcoming"));
      renderTypeTabs(); renderEventGrid(); renderCalendar();
    });

    // 日历翻月
    $("calPrevBtn").addEventListener("click", () => { state.calDate.setMonth(state.calDate.getMonth() - 1); renderCalendar(); });
    $("calNextBtn").addEventListener("click", () => { state.calDate.setMonth(state.calDate.getMonth() + 1); renderCalendar(); });
    $("calTodayBtn").addEventListener("click", () => { state.calDate = new Date(); renderCalendar(); });
  }

  document.addEventListener("DOMContentLoaded", () => { bind(); loadContract(); });
})();
