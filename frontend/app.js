/* ============================================================
   FDU Everything - Vue 应用主逻辑
   数据来源：events.json（由后端脚本生成并同步到仓库）
   ============================================================ */

const { createApp, ref, computed, watch, onMounted, onBeforeUnmount, nextTick } = Vue;

const APP = createApp({
  setup() {
    const EVENT_TYPES = window.APP_CONFIG.EVENT_TYPES;

    // ---- 状态 ----
    const loading = ref(false);
    const lastUpdated = ref('');
    const accounts = ref([]);
    const allEvents = ref([]);
    const selectedAccounts = ref([]);
    const selectedEventTypes = ref(['activity_start', 'signup_deadline', 'vote_deadline', 'lecture']);
    const showEventModal = ref(false);
    const selectedEvent = ref(null);
    const sidebarOpen = ref(true);
    const isMobile = ref(window.innerWidth <= 1024);
    const calendarApi = ref(null);

    // ---- CalendarKit 状态 ----
    const ckView = ref('month');
    const ckCurrentDate = ref(new Date());
    const ckTimeline = ref(null);
    const ckDayRefs = ref({});
    const ckDividerEl = ref(null);       // 固定分隔竖线容器
    const ckTodayOverlayEl = ref(null);   // 今天高亮覆盖层
    const ckNowLineTop = ref(0);
    const ckShowNowLine = ref(false);
    const ckNowTimer = ref(null);

    const ckDayNames = ['周日','周一','周二','周三','周四','周五','周六'];
    const ckHours = [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23];

    // 从CSS自定义属性读取小时高度（响应式：桌面64px, 移动50px）
    function ckHourHeight() {
      const style = getComputedStyle(document.documentElement);
      const val = style.getPropertyValue('--ck-hour-height').trim();
      const px = parseInt(val);
      return (!isNaN(px) && px > 0) ? px : 64;
    }

    // ---- 分类折叠状态 ----
    const collapsedCategories = ref({});

    // ---- 加载 events.json ----
    async function loadData() {
      loading.value = true;
      try {
        const resp = await fetch('events.json?' + Date.now());
        const data = await resp.json();
        accounts.value = data.accounts || [];
        allEvents.value = data.events || [];
        lastUpdated.value = data.last_updated || '';
        // 默认全选公众号
        if (selectedAccounts.value.length === 0) {
          selectedAccounts.value = accounts.value.map(a => a.id);
        }
      } catch (e) {
        console.error('加载数据失败：', e);
      } finally {
        loading.value = false;
      }
    }

    // ---- 刷新数据 ----
    async function refreshData() {
      await loadData();
      if (ckView.value === 'month' && calendarApi.value) {
        calendarApi.value.refetchEvents();
      }
    }

    // ---- 分类折叠 ----
    function toggleCategory(category) {
      collapsedCategories.value = {
        ...collapsedCategories.value,
        [category]: !collapsedCategories.value[category],
      };
    }

    // ---- 从 article_url 提取 __biz 构造公众号主页链接 ----
    function extractBizFromUrl(url) {
      if (!url) return null;
      const m = url.match(/__biz=([^&]+)/);
      return m ? m[1] : null;
    }

    function getAccountPageUrl(name) {
      // 1. 优先用数据库中的 account_url
      const acc = accounts.value.find(a => a.name === name);
      if (acc && acc.account_url) return acc.account_url;
      // 2. 用 fakeid 构造公众号主页
      if (acc && acc.fakeid) {
        return 'https://mp.weixin.qq.com/mp/profile_ext?action=home&fakeid=' + acc.fakeid + '#wechat_redirect';
      }
      // 3. 从该账号的任意文章 URL 中提取 __biz，构造公众号主页
      const bizEvents = allEvents.value.filter(e => e.account_name === name && e.article_url);
      for (const e of bizEvents) {
        const biz = extractBizFromUrl(e.article_url);
        if (biz) {
          return 'https://mp.weixin.qq.com/mp/profile_ext?action=home&__biz=' + biz + '#wechat_redirect';
        }
      }
      // 4. 最终回退：不再用搜狗
      return '#';
    }

    function getAccountUrl(acc) {
      if (acc.account_url) return acc.account_url;
      // 用 fakeid 构造微信公众号主页
      if (acc.fakeid) {
        return 'https://mp.weixin.qq.com/mp/profile_ext?action=home&fakeid=' + acc.fakeid + '#wechat_redirect';
      }
      // 从 events 中提取 __biz
      const bizEvents = allEvents.value.filter(e => e.account_name === acc.name && e.article_url);
      for (const e of bizEvents) {
        const biz = extractBizFromUrl(e.article_url);
        if (biz) {
          return 'https://mp.weixin.qq.com/mp/profile_ext?action=home&__biz=' + biz + '#wechat_redirect';
        }
      }
      // 无链接信息，返回 # 避免跳转搜狗
      return '#';
    }

    function getArticleUrl(acc) {
      // 点击公众号名时优先跳转到最新文章
      const accEvents = allEvents.value.filter(e => e.account_name === acc.name && e.article_url);
      if (accEvents.length > 0) {
        return accEvents[0].article_url;
      }
      return getAccountUrl(acc);
    }

    // ---- 全选/全不选 ----
    function selectAllAccounts() {
      selectedAccounts.value = accounts.value.map(a => a.id);
    }
    function deselectAllAccounts() {
      selectedAccounts.value = [];
    }
    function toggleAllAccounts() {
      if (selectedAccounts.value.length === accounts.value.length) {
        deselectAllAccounts();
      } else {
        selectAllAccounts();
      }
    }
    function selectAllCategory(catAccounts) {
      const catIds = new Set(catAccounts.map(a => a.id));
      const currentSet = new Set(selectedAccounts.value);
      for (const id of catIds) { currentSet.add(id); }
      selectedAccounts.value = Array.from(currentSet);
    }
    function deselectAllCategory(catAccounts) {
      const catIds = new Set(catAccounts.map(a => a.id));
      selectedAccounts.value = selectedAccounts.value.filter(id => !catIds.has(id));
    }
    function toggleCategorySelection(catAccounts) {
      const catIds = new Set(catAccounts.map(a => a.id));
      const selectedInCat = selectedAccounts.value.filter(id => catIds.has(id));
      if (selectedInCat.length === catIds.size) {
        deselectAllCategory(catAccounts);
      } else {
        selectAllCategory(catAccounts);
      }
    }
    function selectAllEventTypes() {
      selectedEventTypes.value = Object.keys(EVENT_TYPES);
    }
    function deselectAllEventTypes() {
      selectedEventTypes.value = [];
    }
    function toggleAllEventTypes() {
      if (selectedEventTypes.value.length === Object.keys(EVENT_TYPES).length) {
        deselectAllEventTypes();
      } else {
        selectAllEventTypes();
      }
    }

    // ---- 分类级选中状态（用于复选框 indeterminate） ----
    function categorySelectState(catAccounts) {
      const catIds = new Set(catAccounts.map(a => a.id));
      const selInCat = selectedAccounts.value.filter(id => catIds.has(id));
      if (selInCat.length === 0) return 'none';
      if (selInCat.length === catIds.size) return 'all';
      return 'partial';
    }
    const allAccountsSelected = computed(() => {
      return selectedAccounts.value.length > 0 && selectedAccounts.value.length === accounts.value.length;
    });
    const allEventTypesSelected = computed(() => {
      return selectedEventTypes.value.length === Object.keys(EVENT_TYPES).length;
    });

    // ---- 筛选后的事件列表 ----
    const filteredEvents = computed(() => {
      const selectedIds = new Set(selectedAccounts.value);
      const selectedTypes = new Set(selectedEventTypes.value);
      return allEvents.value.filter(e => {
        // 通过 account_name 匹配 account id
        const acc = accounts.value.find(a => a.name === e.account_name);
        const accId = acc ? acc.id : null;
        return (accId && selectedIds.has(accId)) && selectedTypes.has(e.event_type);
      });
    });

    // ---- 按分类分组的公众号 ----
    const ACCOUNT_CATEGORY_ORDER = [
      '学院/系/研究院',
      '学校部门/直属单位',
      '学生组织/社团',
      '书院',
      '学术与学科',
      '信息系统/服务平台',
      '校友与职业发展',
      '媒体与出版',
      '图书馆/博物馆',
      '志愿公益',
      '国际交流',
      '勤工助学/学生服务',
    ];
    const groupedAccounts = computed(() => {
      const groups = {};
      // 按指定顺序初始化
      ACCOUNT_CATEGORY_ORDER.forEach(cat => { groups[cat] = []; });
      // 未分类
      groups['其他'] = [];

      for (const acc of accounts.value) {
        const cat = acc.category && ACCOUNT_CATEGORY_ORDER.includes(acc.category)
          ? acc.category : '其他';
        if (!groups[cat]) groups[cat] = [];
        groups[cat].push(acc);
      }

      // 移除空组
      const result = {};
      for (const cat of ACCOUNT_CATEGORY_ORDER) {
        if (groups[cat] && groups[cat].length > 0) result[cat] = groups[cat];
      }
      if (groups['其他'] && groups['其他'].length > 0) result['其他'] = groups['其他'];
      return result;
    });

    // ---- 事件类型标签 ----
    function eventTypeLabel(type) {
      return EVENT_TYPES[type]?.label || type;
    }

    // ============================================================
    //  CalendarKit 视图逻辑
    // ============================================================

    // 可见日期（日视图: 1天, 周视图: 7天 Mon-Sun）
    const ckDays = computed(() => {
      const d = new Date(ckCurrentDate.value);
      const days = [];
      if (ckView.value === 'day') {
        days.push(new Date(d));
      } else {
        const dow = d.getDay();
        const mon = new Date(d);
        mon.setDate(d.getDate() - (dow === 0 ? 6 : dow - 1));
        for (let i = 0; i < 7; i++) {
          const day = new Date(mon);
          day.setDate(mon.getDate() + i);
          days.push(day);
        }
      }
      return days;
    });

    function dateKey(d) {
      return d.getFullYear() + '-' +
        String(d.getMonth()+1).padStart(2,'0') + '-' +
        String(d.getDate()).padStart(2,'0');
    }

    function isCkToday(d) {
      const t = new Date();
      return d.getFullYear() === t.getFullYear() &&
             d.getMonth() === t.getMonth() &&
             d.getDate() === t.getDate();
    }

    // 日期标题
    const ckDateTitle = computed(() => {
      if (ckView.value === 'month') {
        const d = ckCurrentDate.value;
        return d.getFullYear() + '年' + (d.getMonth() + 1) + '月';
      }
      const days = ckDays.value;
      if (!days.length) return '';
      const first = days[0];
      const last = days[days.length - 1];
      const y = first.getFullYear();
      const m1 = first.getMonth() + 1;
      const d1 = first.getDate();
      if (ckView.value === 'day') {
        return y + '年' + m1 + '月' + d1 + '日 ' + ckDayNames[first.getDay()];
      }
      const m2 = last.getMonth() + 1;
      const d2 = last.getDate();
      if (m1 === m2) {
        return y + '年' + m1 + '月' + d1 + '日 – ' + d2 + '日';
      }
      return y + '年' + m1 + '月' + d1 + '日 – ' + m2 + '月' + d2 + '日';
    });

    // 当前时间红线样式
    function updateCkNowLine() {
      const now = new Date();
      const h = now.getHours();
      const m = now.getMinutes();
      const hh = ckHourHeight();
      ckNowLineTop.value = h * hh + (m / 60) * hh;
      ckShowNowLine.value = true;
    }
    const ckNowLineStyle = computed(() => ({
      top: ckNowLineTop.value + 'px',
    }));

    // 所有可显示事件（按 visible days 过滤）
    const ckFilteredEvents = computed(() => {
      const daySet = new Set(ckDays.value.map(dateKey));
      const selectedIds = new Set(selectedAccounts.value);
      const selectedTypes = new Set(selectedEventTypes.value);
      return allEvents.value.filter(e => {
        const acc = accounts.value.find(a => a.name === e.account_name);
        const accId = acc ? acc.id : null;
        if (!accId || !selectedIds.has(accId) || !selectedTypes.has(e.event_type)) return false;
        const s = e.start || '';
        const dk = s.length >= 10 ? s.substring(0, 10) : '';
        return daySet.has(dk);
      });
    });

    // 全天事件（没有具体时间的）
    const ckAllDayEvents = computed(() => {
      return ckFilteredEvents.value.filter(e => {
        const s = e.start || '';
        return s.length === 10; // only date, no time
      });
    });

    // 有时间的事件（需要放在时间轴上的）
    const ckTimedEvents = computed(() => {
      return ckFilteredEvents.value.filter(e => {
        const s = e.start || '';
        return s.length > 10; // has time component
      });
    });

    // 获取某天的事件
    function getCkDayEvents(day) {
      const dk = dateKey(day);
      return ckTimedEvents.value.filter(e => {
        const s = e.start || '';
        return s.substring(0, 10) === dk;
      }).sort((a, b) => {
        const sa = a.start || '';
        const sb = b.start || '';
        return sa.localeCompare(sb);
      });
    }

    // 获取某天的全天事件
    function getCkDayAllDayEvents(day) {
      const dk = dateKey(day);
      return ckAllDayEvents.value.filter(e => {
        const s = e.start || '';
        return s.substring(0, 10) === dk;
      });
    }

    // 最大全天事件数（用于时间列垂直对齐）
    const ckMaxAllDayCount = computed(() => {
      let max = 0;
      for (const day of ckDays.value) {
        max = Math.max(max, getCkDayAllDayEvents(day).length);
      }
      return max;
    });

    // 事件卡片位置/高度
    function parseTimeToMinutes(timeStr) {
      if (!timeStr || timeStr.length < 5) return 0;
      const parts = timeStr.substring(0, 5).split(':');
      return parseInt(parts[0]) * 60 + parseInt(parts[1]);
    }

    function ckEventCardStyle(evt) {
      const start = evt.start || '';
      const end = evt.end || '';
      let startMin = 0; // default 00:00
      let endMin = 60;  // default 01:00
      if (start.length > 10) {
        const tm = start.substring(11, 16);
        startMin = parseTimeToMinutes(tm);
      }
      if (end && end.length > 10) {
        endMin = parseTimeToMinutes(end.substring(11, 16));
      } else {
        endMin = startMin + 60;
      }
      const hh = ckHourHeight();
      const topPx = (startMin / 60) * hh;
      const heightPx = Math.max(24, ((endMin - startMin) / 60) * hh);
      // 从事件颜色生成半透明背景色（Apple 风格）
      const color = evt.color || '#007AFF';
      return {
        top: topPx + 'px',
        height: heightPx + 'px',
        '--evt-color': color,
        '--evt-bg': hexToRgba(color, 0.18),
      };
    }

    // 十六进制颜色 → rgba（用于半透明背景）
    function hexToRgba(hex, alpha) {
      hex = hex.replace('#', '');
      if (hex.length === 3) hex = hex[0]+hex[0]+hex[1]+hex[1]+hex[2]+hex[2];
      const r = parseInt(hex.substring(0, 2), 16);
      const g = parseInt(hex.substring(2, 4), 16);
      const b = parseInt(hex.substring(4, 6), 16);
      return 'rgba(' + r + ',' + g + ',' + b + ',' + alpha + ')';
    }

    // 事件时间标签
    function ckEventTimeLabel(evt) {
      const start = evt.start || '';
      const end = evt.end || '';
      let s = '';
      let e = '';
      if (start.length > 10) s = start.substring(11, 16);
      if (end && end.length > 10) e = end.substring(11, 16);
      if (s && e) return s + ' – ' + e;
      if (s) return s;
      return '全天';
    }

    // 点击事件
    function openCkEvent(evt) {
      const startStr = evt.start || evt.end || '';
      const endStr = evt.end || '';
      let startDate = null;
      let endDate = null;
      try {
        if (startStr.length >= 10) startDate = new Date(startStr.substring(0, 10));
        if (endStr.length >= 10) endDate = new Date(endStr.substring(0, 10));
      } catch(e) {}
      selectedEvent.value = {
        id: evt.id,
        title: evt.title,
        start: startDate || evt.start,
        end: endDate || evt.end || null,
        extendedProps: {
          event_type: evt.event_type || '',
          event_desc: evt.event_desc || '',
          article_title: evt.article_title || '',
          article_url: evt.article_url || '',
          account_name: evt.account_name || '',
          account_color: evt.account_color || evt.color || '',
          extract_method: evt.extract_method || '',
        },
      };
      showEventModal.value = true;
    }

    // 导航（统一CK视图与FullCalendar月视图）
    function ckPrev() {
      const d = new Date(ckCurrentDate.value);
      if (ckView.value === 'day') d.setDate(d.getDate() - 1);
      else if (ckView.value === 'week') d.setDate(d.getDate() - 7);
      else d.setMonth(d.getMonth() - 1);
      ckCurrentDate.value = d;
      if (ckView.value === 'month' && calendarApi.value) {
        calendarApi.value.gotoDate(d);
      }
    }
    function ckNext() {
      const d = new Date(ckCurrentDate.value);
      if (ckView.value === 'day') d.setDate(d.getDate() + 1);
      else if (ckView.value === 'week') d.setDate(d.getDate() + 7);
      else d.setMonth(d.getMonth() + 1);
      ckCurrentDate.value = d;
      if (ckView.value === 'month' && calendarApi.value) {
        calendarApi.value.gotoDate(d);
      }
    }
    function ckGoToday() {
      ckCurrentDate.value = new Date();
      if (ckView.value === 'month' && calendarApi.value) {
        calendarApi.value.today();
      }
    }
    function setCkView(v) { ckView.value = v; }

    // 视图切换时管理 FullCalendar
    watch(ckView, (newView, oldView) => {
      nextTick(() => {
        if (newView === 'month') {
          initCalendar();
          cleanupCkDividerListener();
        } else if (oldView === 'month' && calendarApi.value) {
          calendarApi.value.destroy();
          calendarApi.value = null;
        }
        if (newView !== 'month') {
          updateCkNowLine();
          scrollCkToNow();
          setupCkDividerListener();
        }
      });
    });

    // 日期/视图变化时重新计算覆盖层
    watch([ckDays, ckView], () => {
      if (ckView.value !== 'month') {
        nextTick(() => { updateCkDivider(); });
      }
    }, { flush: 'post' });

    function scrollCkToNow() {
      nextTick(() => {
        const wrapper = ckTimeline.value;
        if (wrapper) {
          const scrollEl = wrapper.querySelector('.ck-timeline-scroll');
          if (scrollEl) {
            const now = new Date();
            const h = now.getHours();
            const scrollTop = h * ckHourHeight() - 100;
            scrollEl.scrollTop = Math.max(0, scrollTop);
          }
        }
      });
    }

    // 更新固定覆盖层：所有竖线 + 今天高亮
    // 核心原则：移除了所有原始 CSS border-right，完全由本函数绘制竖线
    // 覆盖范围从 wrapper 顶端到底端，贯穿标题行+全天栏+时间轴
    let dividerResizeObserver = null;

    function updateCkDivider() {
      const divider = ckDividerEl.value;
      const todayOverlay = ckTodayOverlayEl.value;
      if (!divider || !todayOverlay) return;

      const wrapper = ckTimeline.value;
      if (!wrapper) return;

      const wr = wrapper.getBoundingClientRect();

      // 清空
      divider.innerHTML = '';
      todayOverlay.innerHTML = '';
      todayOverlay.style.background = '';
      todayOverlay.style.left = '';
      todayOverlay.style.width = '';
      todayOverlay.style.right = '';

      // 覆盖层撑满整个 wrapper（从顶部到底部）
      divider.style.top = '0';
      divider.style.left = '0';
      divider.style.right = '0';
      divider.style.height = '100%';

      todayOverlay.style.top = '0';
      todayOverlay.style.height = '100%';

      // ---- 收集关键 DOM 元素用于测量 ----
      const alldayBar = wrapper.querySelector('.ck-allday-bar');
      const alldayLabel = alldayBar ? alldayBar.querySelector('.ck-allday-label') : null;
      const alldayCells = alldayBar ? alldayBar.querySelectorAll('.ck-allday-day-cell') : [];
      const dayHeaders = wrapper.querySelector('.ck-day-headers');
      const timeGutter = dayHeaders ? dayHeaders.querySelector('.ck-time-gutter') : null;
      const headerCells = dayHeaders ? dayHeaders.querySelectorAll('.ck-day-header-cell') : [];
      const scrollEl = wrapper.querySelector('.ck-timeline-scroll');
      const timeCol = scrollEl ? scrollEl.querySelector('.ck-time-column') : null;
      const daysGrid = scrollEl ? scrollEl.querySelector('.ck-days-grid') : null;
      const dayCols = daysGrid ? daysGrid.querySelectorAll('.ck-day-column') : [];

      // ---- 确定第一条粗线位置（时间列/标签列右边缘） ----
      // 优先级：alldayLabel > timeGutter > timeCol
      let refForThickLine = alldayLabel || timeGutter || timeCol;
      if (!refForThickLine) return;
      const thickLineX = refForThickLine.getBoundingClientRect().right - wr.left;

      if (ckView.value === 'week') {
        // ===== 周视图 =====

        // 第1条竖线：时间列右侧（粗）
        addLine(divider, thickLineX, '100%', '');

        // 后续竖线：每列之间（细）— 用全天栏单元格或标题行单元格测量
        // 优先用 alldayDayCell（因为它们和时间轴 day-column 一一对应）
        const refCells = alldayCells.length > 0 ? alldayCells : headerCells;
        if (refCells.length > 0) {
          for (let i = 0; i < refCells.length - 1; i++) {
            const cellRight = refCells[i].getBoundingClientRect().right - wr.left;
            addLine(divider, cellRight, '100%', 'thin');
          }
        }

        // 今天高亮 — 与竖线共用同一组 refCells 测量，确保完美对齐
        for (let di = 0; di < ckDays.value.length; di++) {
          if (isCkToday(ckDays.value[di]) && refCells[di]) {
            const rc = refCells[di].getBoundingClientRect();
            todayOverlay.style.left = (rc.left - wr.left) + 'px';
            todayOverlay.style.width = rc.width + 'px';
            todayOverlay.style.background = 'rgba(0, 122, 255, 0.02)';
            break;
          }
        }
      } else {
        // ===== 日视图：仅时间列右侧一条粗线 =====
        addLine(divider, thickLineX, '100%', '');

        // 日视图今天高亮 — 整个天列区域（从粗线右边到wrapper右边界）
        if (ckDays.value.length > 0 && isCkToday(ckDays.value[0])) {
          todayOverlay.style.left = thickLineX + 'px';
          todayOverlay.style.right = '0';
          todayOverlay.style.width = '';
          todayOverlay.style.background = 'rgba(0, 122, 255, 0.02)';
        } else {
          todayOverlay.style.background = '';
        }
      }
    }

    function addLine(container, leftPx, height, extraClass) {
      const line = document.createElement('div');
      line.className = 'divider-line' + (extraClass ? ' ' + extraClass : '');
      line.style.left = leftPx + 'px';
      line.style.height = height + (height === '100%' ? '' : 'px');
      container.appendChild(line);
    }

    function setupCkDividerListener() {
      cleanupCkDividerListener();
      nextTick(() => {
        const wrapper = ckTimeline.value;
        if (!wrapper) return;
        const scrollEl = wrapper.querySelector('.ck-timeline-scroll');
        if (!scrollEl) return;

        // 初始定位
        updateCkDivider();

        // 用 ResizeObserver 监听尺寸变化（更可靠）
        dividerResizeObserver = new ResizeObserver(() => { updateCkDivider(); });
        dividerResizeObserver.observe(scrollEl);
        dividerResizeObserver.observe(wrapper);

        // 窗口 resize 时也更新
        window.addEventListener('resize', updateCkDivider);
      });
    }

    function cleanupCkDividerListener() {
      if (dividerResizeObserver) {
        dividerResizeObserver.disconnect();
        dividerResizeObserver = null;
      }
      window.removeEventListener('resize', updateCkDivider);
    }

    // ---- 日期格式化（兼容 Date 对象和字符串） ----
    function formatDate(dateVal) {
      if (!dateVal) return '';
      let y, m, d;
      if (dateVal instanceof Date && !isNaN(dateVal)) {
        y = dateVal.getFullYear();
        m = dateVal.getMonth() + 1;
        d = dateVal.getDate();
      } else if (typeof dateVal === 'string') {
        const parts = dateVal.split('-');
        if (parts.length === 3) {
          y = parseInt(parts[0]);
          m = parseInt(parts[1]);
          d = parseInt(parts[2]);
        } else {
          return dateVal;
        }
      } else {
        return String(dateVal);
      }
      return `${y}年${m}月${d}日`;
    }

    // ---- 格式化时间范围（含具体时间） ----
    function formatDateRangeFull(startVal, endVal) {
      if (!endVal) return formatDate(startVal);
      let sy, sm, sd, ey, em, ed;
      let sh, smin, eh, emin;
      let hasTime = false;

      // 解析 start
      if (startVal instanceof Date && !isNaN(startVal)) {
        sy = startVal.getFullYear();
        sm = startVal.getMonth() + 1;
        sd = startVal.getDate();
        sh = startVal.getHours();
        smin = startVal.getMinutes();
        if (sh > 0 || smin > 0) hasTime = true;
      } else if (typeof startVal === 'string') {
        if (startVal.includes('T')) {
          const [datePart, timePart] = startVal.split('T');
          const dp = datePart.split('-');
          sy = parseInt(dp[0]); sm = parseInt(dp[1]); sd = parseInt(dp[2]);
          const tp = timePart.split(':');
          sh = parseInt(tp[0]); smin = parseInt(tp[1]);
          hasTime = true;
        } else {
          const p = startVal.split('-');
          sy = parseInt(p[0]); sm = parseInt(p[1]); sd = parseInt(p[2]);
        }
      } else { return formatDate(startVal); }

      // 解析 end
      if (endVal instanceof Date && !isNaN(endVal)) {
        ey = endVal.getFullYear();
        em = endVal.getMonth() + 1;
        ed = endVal.getDate();
        eh = endVal.getHours();
        emin = endVal.getMinutes();
        if (eh > 0 || emin > 0) hasTime = true;
      } else if (typeof endVal === 'string') {
        if (endVal.includes('T')) {
          const [datePart, timePart] = endVal.split('T');
          const dp = datePart.split('-');
          ey = parseInt(dp[0]); em = parseInt(dp[1]); ed = parseInt(dp[2]);
          const tp = timePart.split(':');
          eh = parseInt(tp[0]); emin = parseInt(tp[1]);
          hasTime = true;
        } else {
          const p = endVal.split('-');
          ey = parseInt(p[0]); em = parseInt(p[1]); ed = parseInt(p[2]);
        }
      } else { return formatDate(startVal); }

      const pad = (n) => String(n).padStart(2, '0');

      if (sy === ey && sm === em && sd === ed) {
        // 同一天
        if (hasTime && sh !== undefined) {
          return `${sy}年${sm}月${sd}日 ${pad(sh)}:${pad(smin)} – ${pad(eh)}:${pad(emin)}`;
        }
        return `${sy}年${sm}月${sd}日`;
      }
      // 跨天
      let result = `${sy}年${sm}月${sd}日`;
      if (hasTime && sh !== undefined) {
        result += ` ${pad(sh)}:${pad(smin)}`;
      }
      result += ` – `;
      if (sy === ey) {
        result += `${em}月${ed}日`;
      } else {
        result += `${ey}年${em}月${ed}日`;
      }
      if (hasTime && eh !== undefined) {
        result += ` ${pad(eh)}:${pad(emin)}`;
      }
      return result;
    }

    // ---- 初始化 FullCalendar（仅月视图） ----
    function initCalendar() {
      if (ckView.value !== 'month') return;
      nextTick(() => {
        const calendarEl = document.getElementById('calendar');
        if (!calendarEl || calendarEl.offsetParent === null) return;

        if (calendarApi.value) {
          calendarApi.value.destroy();
        }

        const calendar = new FullCalendar.Calendar(calendarEl, {
          initialView: 'dayGridMonth',
          initialDate: ckCurrentDate.value,
          headerToolbar: false,
          height: 'auto',
          locale: 'zh-cn',
          firstDay: 1,
          dayHeaderContent: function(arg) {
            // 月视图：去掉星期名中的"周"，只保留单字
            const map = { '周日': '日', '周一': '一', '周二': '二', '周三': '三', '周四': '四', '周五': '五', '周六': '六' };
            return map[arg.text] || arg.text;
          },
          dayCellContent: function(arg) {
            // 月视图：去掉日期数字后的"日"字，只保留数字
            return arg.date.getDate();
          },
          events: function(info, success) {
            const inRange = filteredEvents.value.map(e => {
              const eventObj = {
                id: String(e.id),
                title: e.title,
                start: e.start,
                backgroundColor: e.color,
                borderColor: e.color,
                textColor: '#fff',
                extendedProps: {
                  event_type: e.event_type,
                  event_desc: e.event_desc,
                  article_title: e.article_title,
                  article_url: e.article_url,
                  account_name: e.account_name,
                  account_color: e.account_color,
                  extract_method: e.extract_method,
                },
              };
              if (e.end) eventObj.end = e.end;
              return eventObj;
            });
            success(inRange);
          },
          eventContent: function(info) {
            const ev = info.event;
            const title = ev.title;
            const color = ev.backgroundColor || '#007AFF';
            // 统一 Apple 风格：半透明背景 + 左侧色条 + 深色文字
            return { html: '<div class="fc-event-apple" style="background:' + hexToRgba(color, 0.15) + ';border-left-color:' + color + '">' +
              '<span class="fc-apple-title">' + escapeHtml(title) + '</span>' +
              '</div>' };
          },
          eventClick: function(info) {
            const e = info.event;
            const ep = e.extendedProps || {};
            selectedEvent.value = {
              id: e.id,
              title: e.title,
              start: e.start,
              end: e.end || null,
              extendedProps: {
                event_type: ep.event_type || '',
                event_desc: ep.event_desc || '',
                article_title: ep.article_title || '',
                article_url: ep.article_url || '',
                account_name: ep.account_name || '',
                account_color: ep.account_color || '',
                extract_method: ep.extract_method || '',
              },
            };
            showEventModal.value = true;
          },
          datesSet: function(info) {
            // 同步FullCalendar的日期变化回CK工具栏
            if (ckView.value === 'month') {
              ckCurrentDate.value = info.view.currentStart;
            }
          },
          eventDisplay: 'auto',
          dayMaxEvents: 3,
          moreLinkText: '+{0}',
          moreLinkClick: 'day',
        });

        calendar.render();
        calendarApi.value = calendar;
      });
    }

    // HTML 转义工具函数
    function escapeHtml(str) {
      const div = document.createElement('div');
      div.textContent = str;
      return div.innerHTML;
    }

    // 补零工具函数（用于时间显示）
    function pad2(n) {
      return String(n).padStart(2, '0');
    }

    // ---- 监听筛选变化 ----
    watch([selectedAccounts, selectedEventTypes], () => {
      if (ckView.value === 'month' && calendarApi.value) {
        calendarApi.value.refetchEvents();
      }
    });

    // ---- 响应式 ----
    function handleResize() {
      isMobile.value = window.innerWidth <= 1024;
      sidebarOpen.value = !isMobile.value;
    }

    onMounted(async () => {
      handleResize();
      window.addEventListener('resize', handleResize);
      await loadData();
      initCalendar();
      // 启动当前时间红线更新
      updateCkNowLine();
      ckNowTimer.value = setInterval(updateCkNowLine, 60000);
    });

    onBeforeUnmount(() => {
      if (ckNowTimer.value) {
        clearInterval(ckNowTimer.value);
        ckNowTimer.value = null;
      }
      cleanupCkDividerListener();
    });

    return {
      EVENT_TYPES,
      loading, lastUpdated,
      accounts, selectedAccounts, selectedEventTypes,
      showEventModal, selectedEvent,
      sidebarOpen, isMobile,
      refreshData, eventTypeLabel, formatDate, formatDateRangeFull,
      groupedAccounts,
      collapsedCategories, toggleCategory,
      getAccountUrl, getAccountPageUrl, getArticleUrl,
      selectAllAccounts, deselectAllAccounts, toggleAllAccounts,
      selectAllCategory, deselectAllCategory, toggleCategorySelection,
      selectAllEventTypes, deselectAllEventTypes, toggleAllEventTypes,
      categorySelectState, allAccountsSelected, allEventTypesSelected,
      // CalendarKit
      ckView, ckDays, ckDateTitle, ckDayNames, ckHours,
      ckAllDayEvents, ckTimedEvents, ckNowLineStyle, ckShowNowLine,
      setCkView, ckPrev, ckNext, ckGoToday,
      getCkDayEvents, getCkDayAllDayEvents, ckEventCardStyle, ckEventTimeLabel, openCkEvent,
      ckMaxAllDayCount, isCkToday, ckTimeline, ckDayRefs, ckDividerEl, ckTodayOverlayEl,
      hexToRgba,
    };
  },
});

APP.mount('#app');
