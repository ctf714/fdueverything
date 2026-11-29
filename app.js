(() => {
  const DEFAULT_EVENT_TYPES = {
    lecture:         { label: "讲座报告", icon: "📚", color: "#7C3AED" },
    activity_start:  { label: "校园活动", icon: "🎉", color: "#10B981" },
    signup_deadline: { label: "报名截止", icon: "⏰", color: "#F59E0B" },
    vote_deadline:   { label: "评选截止", icon: "🗳️", color: "#EF4444" },
    performance:     { label: "演出剧目", icon: "🎭", color: "#EC4899" },
    exhibition:      { label: "展览参观", icon: "🖼️", color: "#06B6D4" },
    sports:          { label: "体育赛事", icon: "⚽", color: "#F97316" },
    recruitment:     { label: "招新招募", icon: "🔍", color: "#14B8A6" },
  };

  const state = {
    startDate: "2026-11-20",
    generatedAt: "",
    digest: null,
    eventTypes: DEFAULT_EVENT_TYPES,
    events: [],
    search: "",
    timeScope: "upcoming",
    campus: "",
    category: "",
    selectedTypes: new Set(Object.keys(DEFAULT_EVENT_TYPES)),
    calDate: new Date(),
  };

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

  async function loadContract() {
    try {
      const resp = await fetch("./data/events.json?t=" + Date.now());
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const data = await resp.json();
      state.startDate = data.start_date || "2026-11-20";
      state.generatedAt = data.generated_at || "";
      state.digest = data.digest || null;
      state.eventTypes = data.event_types || DEFAULT_EVENT_TYPES;
      state.events = data.events || [];
      state.selectedTypes = new Set(Object.keys(state.eventTypes));

      $("brandSub").textContent = "复旦校园事件总结看板";
      $("updatedAtText").textContent = state.generatedAt ? `更新于 ${state.generatedAt}` : "";
      $("kpiTotalLabel").textContent = "收录总事件";
    } catch (err) {
      $("digestOverview").textContent = "未能加载 ./data/events.json（请通过 HTTP 静态服务器访问本页面，或先在后端导出事件数据）。";
    }

    initCategorySelect();
    renderTypeChips();
    renderDigest();
    renderDDLStrip();
    renderEventGrid();
    renderCalendar();
  }

  function getUpcomingDDLs() {
    const today = todayStr();
    return state.events
      .map((e) => {
        const ddlDate = e.deadline ? e.deadline.slice(0, 10) : (
          e.event_type === "signup_deadline" || e.event_type === "vote_deadline" ? e.start_date : ""
        );
        return { event: e, ddlDate, ddlDisplay: e.deadline || e.start_date };
      })
      .filter((x) => x.ddlDate && x.ddlDate >= today)
      .sort((a, b) => a.ddlDate.localeCompare(b.ddlDate));
  }

  function renderDigest() {
    const dg = state.digest || {};
    $("digestOverview").textContent = dg.overview || `共收录 ${state.events.length} 条校园事件。`;
    $("digestHighlights").innerHTML = (dg.highlights || [])
      .map((h) => `<li>✨ ${esc(h)}</li>`)
      .join("");

    const today = todayStr();
    const upcoming = state.events.filter(
      (e) => e.start_date >= today || (e.end_date && e.end_date >= today) || (e.deadline && e.deadline.slice(0, 10) >= today)
    );
    $("kpiTotal").textContent = state.events.length;
    $("kpiUpcoming").textContent = upcoming.length;
    $("kpiDeadlines").textContent = getUpcomingDDLs().length;
  }

  function renderDDLStrip() {
    const ddls = getUpcomingDDLs();
    const sec = $("ddlSection");
    if (!ddls.length) { sec.classList.add("hidden"); return; }
    sec.classList.remove("hidden");
    $("ddlCountText").textContent = `共 ${ddls.length} 项待截止`;
    const today = todayStr();

    $("ddlStrip").innerHTML = ddls.slice(0, 8).map(({ event, ddlDate, ddlDisplay }) => {
      const diff = daysDiff(today, ddlDate);
      const badgeText = diff === 0 ? "今天截止" : diff === 1 ? "明天截止" : `剩 ${diff} 天`;
      return `
        <div class="ddl-item" data-id="${event.id}">
          <div class="ddl-top">
            <span class="ddl-badge ${diff <= 2 ? "urgent" : ""}">${badgeText}</span>
            <span class="ddl-meta">${esc(ddlDisplay)}</span>
          </div>
          <div class="ddl-name">${esc(event.title)}</div>
          <div class="ddl-meta">${esc(event.source_name)}</div>
        </div>
      `;
    }).join("");

    $("ddlStrip").querySelectorAll(".ddl-item").forEach((el) => {
      el.addEventListener("click", () => {
        const ev = state.events.find((x) => String(x.id) === el.dataset.id);
        if (ev) openDetail(ev);
      });
    });
  }

  function initCategorySelect() {
    const cats = [...new Set(state.events.map((e) => e.source_category).filter(Boolean))];
    $("categorySelect").innerHTML = `<option value="">全部来源分类</option>` +
      cats.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
  }

  function renderTypeChips() {
    const box = $("typeChips");
    box.innerHTML = Object.entries(state.eventTypes).map(([k, cfg]) => {
      const active = state.selectedTypes.has(k);
      const st = active ? `background:${cfg.color};border-color:${cfg.color};` : "";
      return `<button class="type-chip ${active ? "active" : ""}" data-type="${k}" style="${st}">${cfg.icon} ${cfg.label}</button>`;
    }).join("");

    box.querySelectorAll(".type-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const k = btn.dataset.type;
        if (state.selectedTypes.has(k)) {
          if (state.selectedTypes.size > 1) state.selectedTypes.delete(k);
        } else {
          state.selectedTypes.add(k);
        }
        renderTypeChips();
        renderEventGrid();
        renderCalendar();
      });
    });
  }

  function getFiltered() {
    const q = state.search.trim().toLowerCase();
    const today = todayStr();
    const d7 = new Date(); d7.setDate(d7.getDate() + 7);
    const weekEnd = d7.toISOString().slice(0, 10);

    return state.events.filter((e) => {
      if (!state.selectedTypes.has(e.event_type)) return false;
      if (state.campus && (e.campus || "") !== state.campus) return false;
      if (state.category && (e.source_category || "") !== state.category) return false;

      if (state.timeScope === "upcoming") {
        if (e.start_date < today && !(e.end_date && e.end_date >= today) && !(e.deadline && e.deadline.slice(0, 10) >= today)) return false;
      } else if (state.timeScope === "ddl") {
        const hasDdl = (e.deadline && e.deadline.slice(0, 10) >= today) ||
          ((e.event_type === "signup_deadline" || e.event_type === "vote_deadline") && e.start_date >= today);
        if (!hasDdl) return false;
      } else if (state.timeScope === "week") {
        if (e.start_date < today || e.start_date > weekEnd) return false;
      }

      if (q) {
        const hay = [e.title, e.summary, e.source_name, e.location, e.campus, e.audience, ...(e.highlights || [])].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function renderEventGrid() {
    const list = getFiltered();
    $("resultCountText").textContent = `共 ${list.length} 条`;
    const grid = $("eventGrid");
    if (!list.length) {
      grid.innerHTML = `<div class="empty-state">当前筛选条件下暂无事件</div>`;
      return;
    }

    grid.innerHTML = list.map((e) => {
      const cfg = state.eventTypes[e.event_type] || { label: "活动", icon: "📌", color: "#2563EB" };
      const dateStr = e.end_date && e.end_date !== e.start_date
        ? `${e.start_date} ~ ${e.end_date}`
        : `${e.start_date}${e.start_time ? " " + e.start_time : ""}`;
      const hlHtml = (e.highlights || []).slice(0, 3).map((h) => `<li>${esc(h)}</li>`).join("");
      const srcCount = (e.sources || []).length;
      return `
        <article class="event-card" data-id="${e.id}">
          <div class="card-top">
            <span class="type-badge" style="background:${cfg.color}">${cfg.icon} ${cfg.label}</span>
            <span class="date-pill">🗓️ ${esc(dateStr)}</span>
          </div>
          <h3 class="card-title">${esc(e.title)}</h3>
          ${e.summary ? `<div class="card-summary">${esc(e.summary)}</div>` : ""}
          ${hlHtml ? `<ul class="card-highlights">${hlHtml}</ul>` : ""}
          <div class="card-meta-tags">
            ${e.campus ? `<span class="meta-tag">📍 ${esc(e.campus)}</span>` : ""}
            ${e.location ? `<span class="meta-tag">${esc(e.location)}</span>` : ""}
            ${e.audience ? `<span class="meta-tag">👥 ${esc(e.audience)}</span>` : ""}
            ${e.deadline ? `<span class="meta-tag ddl-tag">⏰ 截止 ${esc(e.deadline)}</span>` : ""}
          </div>
          <div class="card-footer">
            <span class="source-chip">📎 ${esc(e.source_name)}${srcCount > 1 ? ` 等 ${srcCount} 来源` : ""}</span>
            ${e.article_url && !e.article_url.startsWith("manual://")
              ? `<a class="ext-link" href="${esc(e.article_url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">查看原文 ↗</a>`
              : `<span class="muted">详情 →</span>`}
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
    const cfg = state.eventTypes[e.event_type] || { label: "活动", icon: "📌", color: "#2563EB" };
    $("detailModalTitle").textContent = e.title;
    const sourcesHtml = (e.sources || []).map((s) => `
      <div style="padding:8px 0;border-bottom:1px solid #f1f5f9;">
        <b>${esc(s.name)}</b> <span class="muted">（${esc(s.published_at || "-")}）</span>
        <div style="font-size:13px;margin-top:2px;">${esc(s.title || "")}</div>
        ${s.url && !s.url.startsWith("manual://")
          ? `<a class="ext-link" href="${esc(s.url)}" target="_blank" rel="noopener">打开原始推文 ↗</a>`
          : ""}
      </div>
    `).join("");

    $("detailModalBody").innerHTML = `
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
        <span class="type-badge" style="background:${cfg.color}">${cfg.icon} ${cfg.label}</span>
        <span class="date-pill">🗓️ ${esc(e.start_date)}${e.end_date ? " ~ " + esc(e.end_date) : ""} ${esc(e.start_time || "")}${e.end_time ? "-" + esc(e.end_time) : ""}</span>
        ${e.deadline ? `<span class="meta-tag ddl-tag">⏰ 截止：${esc(e.deadline)}</span>` : ""}
      </div>
      <div class="card-summary" style="margin-bottom:14px;">${esc(e.summary || "暂无摘要")}</div>
      ${(e.highlights || []).length ? `
        <h4 style="font-size:13px;margin-bottom:6px;">关键要点</h4>
        <ul class="card-highlights" style="margin-bottom:14px;">
          ${e.highlights.map((h) => `<li>${esc(h)}</li>`).join("")}
        </ul>
      ` : ""}
      <div class="card-meta-tags" style="margin-bottom:14px;">
        ${e.campus ? `<span class="meta-tag">📍 校区：${esc(e.campus)}</span>` : ""}
        ${e.location ? `<span class="meta-tag">🏛️ 地点：${esc(e.location)}</span>` : ""}
        ${e.audience ? `<span class="meta-tag">👥 对象：${esc(e.audience)}</span>` : ""}
      </div>
      <h4 style="font-size:13px;margin-bottom:4px;">来源</h4>
      <div>${sourcesHtml || `<div class="muted">${esc(e.source_name)}</div>`}</div>
    `;
    $("detailModal").classList.remove("hidden");
  }

  function openDayList(dateKey, dayEvents) {
    $("detailModalTitle").textContent = `${dateKey} 当日全部事件（${dayEvents.length} 条）`;
    $("detailModalBody").innerHTML = dayEvents.map((e) => {
      const cfg = state.eventTypes[e.event_type] || { label: "活动", icon: "📌", color: "#2563EB" };
      const span = e.end_date && e.end_date !== e.start_date ? `${e.start_date} ~ ${e.end_date}` : `${e.start_date}${e.start_time ? " " + e.start_time : ""}`;
      return `
        <div class="day-list-item" data-id="${e.id}" style="padding:10px 12px;border:1px solid #e2e8f0;border-radius:10px;margin-bottom:8px;cursor:pointer;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px;">
            <span class="type-badge" style="background:${cfg.color}">${cfg.icon} ${cfg.label}</span>
            <span class="muted">${esc(span)}</span>
          </div>
          <div style="font-weight:700;font-size:14px;margin-bottom:3px;">${esc(e.title)}</div>
          <div class="muted">${esc((e.summary || "").slice(0, 90))}</div>
        </div>
      `;
    }).join("");
    $("detailModalBody").querySelectorAll(".day-list-item").forEach((el) => {
      el.addEventListener("click", () => {
        const ev = state.events.find((x) => String(x.id) === el.dataset.id);
        if (ev) openDetail(ev);
      });
    });
    $("detailModal").classList.remove("hidden");
  }

  function renderCalendar() {
    const year = state.calDate.getFullYear();
    const month = state.calDate.getMonth();
    $("calTitle").textContent = `${year}年${month + 1}月`;

    const first = new Date(year, month, 1);
    const startW = (first.getDay() + 6) % 7; // 周一=0
    const startCell = new Date(year, month, 1 - startW);

    // 动态计算当月需要 5 周还是 6 周
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const numWeeks = Math.ceil((startW + daysInMonth) / 7);

    // 日历视图不受“即将发生”时间范围截断，保留当前类型/校区/分类/关键词筛选
    const q = state.search.trim().toLowerCase();
    const events = state.events.filter((e) => {
      if (!state.selectedTypes.has(e.event_type)) return false;
      if (state.campus && (e.campus || "") !== state.campus) return false;
      if (state.category && (e.source_category || "") !== state.category) return false;
      if (q) {
        const hay = [e.title, e.summary, e.source_name, e.location, e.campus, e.audience, ...(e.highlights || [])].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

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
          date: d,
          key: fmtDate(d),
          dayNum: d.getDate(),
          isOther: d.getMonth() !== month,
          isToday: fmtDate(d) === today,
        });
      }

      const wStartKey = weekDays[0].key;
      const wEndKey = weekDays[6].key;

      // 收集落在本周的事件并裁剪到 [0..6]
      const segs = [];
      for (const e of events) {
        const sKey = e.start_date;
        const eKey = (e.end_date && e.end_date >= sKey) ? e.end_date : sKey;
        if (eKey < wStartKey || sKey > wEndKey) continue;

        const colStart = sKey <= wStartKey ? 0 : Math.max(0, Math.min(6, daysDiff(wStartKey, sKey)));
        const colEnd = eKey >= wEndKey ? 6 : Math.max(colStart, Math.min(6, daysDiff(wStartKey, eKey)));
        segs.push({
          event: e,
          colStart,
          colEnd,
          span: colEnd - colStart + 1,
          contLeft: sKey < wStartKey,
          contRight: eKey > wEndKey,
          isMulti: eKey > sKey,
        });

        for (let c = colStart; c <= colEnd; c++) {
          const dk = weekDays[c].key;
          if (!dayEventsMap.has(dk)) dayEventsMap.set(dk, []);
          dayEventsMap.get(dk).push(e);
        }
      }

      // 排序：跨天长的优先排在上方轨道，保证连续横条整齐对齐
      segs.sort((a, b) => (b.span - a.span) || (a.colStart - b.colStart) || a.event.title.localeCompare(b.event.title));

      // 贪心分配水平轨道 (lane)
      const laneOccupied = []; // laneOccupied[lane] = [bool x 7]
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
        const cfg = state.eventTypes[p.event.event_type] || { color: "#2563EB", icon: "" };
        const cls = [
          "cal-bar",
          p.contLeft ? "cont-left" : "",
          p.contRight ? "cont-right" : "",
          (!p.isMulti && weekDays[p.colStart].isOther) ? "is-muted" : "",
        ].filter(Boolean).join(" ");
        const prefix = p.contLeft ? "◂ " : (p.event.start_time ? `${p.event.start_time} ` : "");
        const suffix = p.contRight ? " ▸" : "";
        const style = `grid-column:${p.colStart + 1} / ${p.colEnd + 2};grid-row:${p.lane + 1};background:${cfg.color};`;
        return `<div class="${cls}" style="${style}" data-id="${p.event.id}" title="${esc(p.event.title)} (${esc(p.event.start_date)}${p.event.end_date ? " ~ " + esc(p.event.end_date) : ""})">${esc(prefix + p.event.title + suffix)}</div>`;
      }).join("");

      const usedRows = Math.max(laneOccupied.length, 0);
      const moreRow = usedRows + 1;
      const moreHtml = overflowByCol.map((cnt, c) => {
        if (!cnt) return "";
        const dk = weekDays[c].key;
        return `<button class="cal-more-btn" style="grid-column:${c + 1} / ${c + 2};grid-row:${moreRow};" data-day="${dk}">+${cnt} 更多</button>`;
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
        const dk = btn.dataset.day;
        const list = dayEventsMap.get(dk) || [];
        if (list.length) openDayList(dk, list);
      });
    });
  }

  function bind() {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
        btn.classList.add("active");
        $(`view-${btn.dataset.view}`).classList.add("active");
      });
    });

    $("closeDetailBtn").addEventListener("click", () => $("detailModal").classList.add("hidden"));
    $("detailModal").addEventListener("click", (e) => { if (e.target === $("detailModal")) $("detailModal").classList.add("hidden"); });

    $("searchInput").addEventListener("input", (e) => {
      state.search = e.target.value;
      $("clearSearchBtn").classList.toggle("hidden", !state.search);
      renderEventGrid();
      renderCalendar();
    });
    $("clearSearchBtn").addEventListener("click", () => {
      state.search = ""; $("searchInput").value = ""; $("clearSearchBtn").classList.add("hidden");
      renderEventGrid(); renderCalendar();
    });

    $("timeScopeGroup").querySelectorAll(".seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("timeScopeGroup").querySelectorAll(".seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.timeScope = btn.dataset.scope;
        renderEventGrid(); renderCalendar();
      });
    });

    $("campusSelect").addEventListener("change", (e) => { state.campus = e.target.value; renderEventGrid(); renderCalendar(); });
    $("categorySelect").addEventListener("change", (e) => { state.category = e.target.value; renderEventGrid(); renderCalendar(); });

    $("calPrevBtn").addEventListener("click", () => { state.calDate.setMonth(state.calDate.getMonth() - 1); renderCalendar(); });
    $("calNextBtn").addEventListener("click", () => { state.calDate.setMonth(state.calDate.getMonth() + 1); renderCalendar(); });
    $("calTodayBtn").addEventListener("click", () => { state.calDate = new Date(); renderCalendar(); });
  }

  document.addEventListener("DOMContentLoaded", () => { bind(); loadContract(); });
})();
