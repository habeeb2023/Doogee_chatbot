// Insights tab: one keyword, everything collected, graphs, AI analysis, sort/filter, combined PDF report.
(() => {
  const $ = (selector) => document.querySelector(selector);
  const lang = () => DoogeeI18n.loadLanguage();
  const tr = (key, vars) => DoogeeI18n.t(key, lang(), vars);
  const C = DoogeeCharts;
  const SENT = C.SENTIMENT;
  const SENT_KEYS = ["positive", "neutral", "negative"];

  const form = $("#insForm");
  const input = $("#insInput");
  const runButton = $("#insRun");
  const statusBox = $("#insStatus");
  const body = $("#insBody");
  const subtabs = document.querySelectorAll("[data-ins]");
  const languageSelect = $("#insLanguageSelect");
  const mainLanguageSelect = $("#languageSelect");

  let alertItems = [];
  const analyses = {}; // view name -> last AI analysis
  let running = false;

  const esc = (value) =>
    String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  const t = (key, extra = "") => `<span data-i18n="${key}"${extra}>${esc(tr(key))}</span>`;
  const safeUrl = (value) => {
    try {
      const url = new URL(value);
      return url.protocol === "https:" || url.protocol === "http:" ? esc(url.href) : "#";
    } catch {
      return "#";
    }
  };
  const dayOf = (item) => String(item.date || item.found_at || "").slice(0, 10);
  const monthOf = (item) => dayOf(item).slice(0, 7);
  const pct = (part, whole) => (whole ? `${Math.round((100 * part) / whole)}%` : "–");

  // —— Data access ——
  const searchPayload = () => DoogeeStore.get("search");
  const reviewsPayload = () => DoogeeStore.get("reviews");
  const searchItems = () => {
    const data = searchPayload()?.data;
    return data ? [...(data.news || []).map((i) => ({ ...i, type: "news" })), ...(data.videos || []).map((i) => ({ ...i, type: "video" }))] : [];
  };
  const reviewItems = () => reviewsPayload()?.data?.reviews || [];
  const currentQuery = () => searchPayload()?.query || reviewsPayload()?.query || "";

  // —— Aggregations ——
  function countBy(items, keyFn) {
    const map = new Map();
    items.forEach((item) => {
      const key = keyFn(item);
      if (key) map.set(key, (map.get(key) || 0) + 1);
    });
    return [...map.entries()].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])));
  }
  const sortedMonths = (items) => [...new Set(items.map(monthOf).filter(Boolean))].sort();
  function filledMonths(items) {
    const months = sortedMonths(items);
    if (months.length < 2) return months;
    const out = [];
    let [year, month] = months[0].split("-").map(Number);
    const [endY, endM] = months[months.length - 1].split("-").map(Number);
    for (let guard = 0; guard < 120 && (year < endY || (year === endY && month <= endM)); guard += 1) {
      out.push(`${year}-${String(month).padStart(2, "0")}`);
      month += 1;
      if (month > 12) {
        month = 1;
        year += 1;
      }
    }
    return out;
  }
  const ratingOf = (item) => (item.rating === "" || item.rating == null || Number.isNaN(Number(item.rating)) ? null : Number(item.rating));

  // —— KPI + chart sets: shared by the views and the report ——
  const kpiSets = {
    search(items) {
      const news = items.filter((i) => i.type === "news").length;
      const best = items.filter(DoogeeFilters.isBest).length;
      const dates = items.map(dayOf).filter(Boolean).sort();
      return [
        [tr("insResults"), items.length],
        [tr("searchNews"), news],
        [tr("searchVideos"), items.length - news],
        [tr("insBestShare"), pct(best, items.length)],
        [tr("insSources"), new Set(items.map(DoogeeFilters.sourceOf).filter(Boolean)).size],
        [tr("insSpan"), dates.length ? `${dates[0].slice(0, 7)} → ${dates[dates.length - 1].slice(0, 7)}` : "–"],
      ];
    },
    reviews(items) {
      const rated = items.map(ratingOf).filter((r) => r != null);
      const avg = rated.length ? (rated.reduce((a, b) => a + b, 0) / rated.length).toFixed(2) : "–";
      const count = (s) => items.filter((i) => i.sentiment === s).length;
      return [
        [tr("insReviews"), items.length],
        [tr("insWithText"), items.filter((i) => i.text).length],
        [tr("insAvgRating"), avg],
        [tr("sentPositive"), pct(count("positive"), items.length)],
        [tr("sentNegative"), pct(count("negative"), items.length)],
        [tr("insSites"), new Set(items.map(DoogeeFilters.sourceOf).filter(Boolean)).size],
      ];
    },
    alerts(items) {
      return [
        [tr("insItems"), items.length],
        [tr("insUnread"), items.filter((i) => !i.seen).length],
        [tr("insKeywords"), new Set(items.map((i) => i.keyword)).size],
        [tr("insSources"), new Set(items.map(DoogeeFilters.sourceOf).filter(Boolean)).size],
      ];
    },
  };

  const chartSets = {
    search(items) {
      const news = items.filter((i) => i.type === "news").length;
      const months = filledMonths(items);
      const monthly = (type) => months.map((m) => items.filter((i) => i.type === type && monthOf(i) === m).length);
      const match = ["exact", "all", "partial", "none"].map((key, index) => ({
        label: tr({ exact: "chipExact", all: "chipAll", partial: "chipPartial", none: "chipNone" }[key]),
        value: items.filter((i) => (i.match || "none") === key).length,
        color: ["#3b5bdb", "#4dabf7", "#f59f00", "#adb5bd"][index],
      }));
      return [
        { title: tr("insChartMix"), svg: C.donut(tr("insChartMix"), [{ label: tr("searchNews"), value: news, color: C.PALETTE[0] }, { label: tr("searchVideos"), value: items.length - news, color: C.PALETTE[1] }], tr("insResults")) },
        { title: tr("insChartTime"), svg: C.columns(tr("insChartTime"), months, [{ name: tr("searchNews"), color: C.PALETTE[0], values: monthly("news") }, { name: tr("searchVideos"), color: C.PALETTE[1], values: monthly("video") }]) },
        { title: tr("insChartSources"), svg: C.hbars(tr("insChartSources"), countBy(items, DoogeeFilters.sourceOf).map(([label, value]) => ({ label, value }))) },
        { title: tr("insChartMatch"), svg: C.donut(tr("insChartMatch"), match, tr("insResults")) },
      ];
    },
    reviews(items) {
      const months = filledMonths(items);
      const bySent = (s) => months.map((m) => items.filter((i) => i.sentiment === s && monthOf(i) === m).length);
      const stars = [1, 2, 3, 4, 5];
      const ratingSeries = SENT_KEYS.map((s) => ({
        name: tr(`sent${s[0].toUpperCase()}${s.slice(1)}`),
        color: SENT[s],
        values: stars.map((star) => items.filter((i) => ratingOf(i) != null && Math.round(ratingOf(i)) === star && i.sentiment === s).length),
      }));
      const sites = countBy(items, DoogeeFilters.sourceOf).map(([name]) => {
        const rows = items.filter((i) => DoogeeFilters.sourceOf(i) === name);
        return { label: name, positive: rows.filter((i) => i.sentiment === "positive").length, neutral: rows.filter((i) => i.sentiment === "neutral").length, negative: rows.filter((i) => i.sentiment === "negative").length };
      });
      const topicNames = countBy(items.flatMap((i) => (i.topics || []).map((topic) => ({ topic }))), (x) => x.topic).map(([name]) => name);
      const topics = topicNames.map((name) => {
        const rows = items.filter((i) => (i.topics || []).includes(name));
        return { label: name, positive: rows.filter((i) => i.sentiment === "positive").length, neutral: rows.filter((i) => i.sentiment === "neutral").length, negative: rows.filter((i) => i.sentiment === "negative").length };
      });
      const parts = SENT_KEYS.map((s) => ({ key: s, name: tr(`sent${s[0].toUpperCase()}${s.slice(1)}`), color: SENT[s] }));
      return [
        { title: tr("insChartSentiment"), svg: C.donut(tr("insChartSentiment"), parts.map((p) => ({ label: p.name, value: items.filter((i) => i.sentiment === p.key).length, color: p.color })), tr("insReviews")) },
        { title: tr("insChartRatings"), svg: items.some((i) => ratingOf(i) != null) ? C.columns(tr("insChartRatings"), stars.map((s) => `${s}★`), ratingSeries) : "" },
        { title: tr("insChartBySite"), svg: C.stackedRows(tr("insChartBySite"), sites, parts) },
        { title: tr("insChartTopics"), svg: C.stackedRows(tr("insChartTopics"), topics, parts) },
        { title: tr("insChartReviewTime"), svg: C.columns(tr("insChartReviewTime"), months, parts.map((p) => ({ name: p.name, color: p.color, values: bySent(p.key) }))) },
      ];
    },
    alerts(items) {
      const months = filledMonths(items);
      const kinds = ["news", "video"];
      return [
        { title: tr("insChartKeywords"), svg: C.hbars(tr("insChartKeywords"), countBy(items, (i) => i.keyword).map(([label, value]) => ({ label, value }))) },
        { title: tr("insChartTime"), svg: C.columns(tr("insChartTime"), months, kinds.map((kind, k) => ({ name: tr(kind === "news" ? "searchNews" : "searchVideos"), color: C.PALETTE[k], values: months.map((m) => items.filter((i) => i.kind === kind && monthOf(i) === m).length) }))) },
        { title: tr("insChartSources"), svg: C.hbars(tr("insChartSources"), countBy(items, DoogeeFilters.sourceOf).map(([label, value]) => ({ label, value }))) },
        { title: tr("insChartReadState"), svg: C.donut(tr("insChartReadState"), [{ label: tr("insUnread"), value: items.filter((i) => !i.seen).length, color: C.PALETTE[1] }, { label: tr("insRead"), value: items.filter((i) => i.seen).length, color: C.PALETTE[2] }], tr("insItems")) },
      ];
    },
  };

  // —— Sorting ——
  function sortItems(items, mode) {
    const order = new Map(items.map((item, index) => [item, index]));
    const byDate = (dir) => (a, b) => {
      const da = dayOf(a);
      const db = dayOf(b);
      if (!da || !db) return !da && !db ? 0 : !da ? 1 : -1;
      return dir * da.localeCompare(db);
    };
    const byRating = (dir) => (a, b) => {
      const ra = ratingOf(a);
      const rb = ratingOf(b);
      if (ra == null || rb == null) return ra == null && rb == null ? 0 : ra == null ? 1 : -1;
      return dir * (ra - rb);
    };
    const compare = {
      best: (a, b) => (b.score || 0) - (a.score || 0),
      newest: byDate(-1),
      oldest: byDate(1),
      high: byRating(-1),
      low: byRating(1),
    }[mode] || (() => 0);
    return [...items].sort((a, b) => compare(a, b) || order.get(a) - order.get(b));
  }

  // —— View definitions ——
  const dateExtras = (p) => [
    { id: "From", label: "periodFrom", kind: "date" },
    { id: "To", label: "periodTo", kind: "date" },
  ];
  const inDates = (item, from, to) => {
    const day = dayOf(item);
    if (!from && !to) return true;
    if (!day) return false;
    return (!from || day >= from) && (!to || day <= to);
  };

  const views = {
    search: {
      prefix: "insS",
      items: searchItems,
      sorts: ["best", "newest", "oldest"],
      extras: [
        { id: "Type", label: "insType", kind: "select", options: [["all", "searchFilterAll"], ["news", "searchNews"], ["video", "searchVideos"]] },
        ...dateExtras(),
      ],
      keep: (item, ex) => (ex.Type === "all" || item.type === ex.Type) && inDates(item, ex.From, ex.To),
      row: (item) => {
        const meta = [DoogeeFilters.sourceOf(item), item.published].filter(Boolean).map(esc).join(" · ");
        return `<a class="ins-row" href="${safeUrl(item.url)}" target="_blank" rel="noopener noreferrer">
          <span class="ins-badge ${item.type}">${esc(tr(item.type === "news" ? "searchNews" : "searchVideos"))}</span>
          <span class="ins-row-text"><span class="ins-row-title">${esc(item.title)}</span><span class="ins-row-meta">${DoogeeFilters.chip(item)}${meta}</span></span></a>`;
      },
    },
    reviews: {
      prefix: "insR",
      items: reviewItems,
      sorts: ["best", "newest", "oldest", "high", "low"],
      extras: [
        { id: "Sent", label: "insSentiment", kind: "select", options: [["all", "insAny"], ["positive", "sentPositive"], ["neutral", "sentNeutral"], ["negative", "sentNegative"]] },
        { id: "Topic", label: "insTopic", kind: "select", dynamic: true, options: [["all", "insAny"]] },
        { id: "Has", label: "insContent", kind: "select", options: [["all", "insAny"], ["text", "insWithText"], ["page", "insLinksOnly"]] },
        { id: "Rating", label: "ratingLabel", kind: "select", options: [["any", "ratingAny"], ["4", "ratingHigh"], ["3", "ratingMid"], ["low", "ratingLow"]] },
        ...dateExtras(),
      ],
      keep: (item, ex) => {
        if (ex.Sent !== "all" && item.sentiment !== ex.Sent) return false;
        if (ex.Topic !== "all" && !(item.topics || []).includes(ex.Topic)) return false;
        if (ex.Has === "text" && !item.text) return false;
        if (ex.Has === "page" && item.text) return false;
        if (ex.Rating !== "any") {
          const r = ratingOf(item);
          if (r == null || (ex.Rating === "low" ? r > 2 : r < Number(ex.Rating))) return false;
        }
        return inDates(item, ex.From, ex.To);
      },
      row: (item) => {
        const rating = ratingOf(item);
        const stars = rating == null ? "" : `<span class="rating-stars">${"★".repeat(Math.round(rating))}${"☆".repeat(5 - Math.round(rating))} <b>${esc(rating)}</b></span>`;
        const meta = [DoogeeFilters.sourceOf(item), item.author, item.published].filter(Boolean).map(esc).join(" · ");
        const text = item.text ? `<span class="ins-row-body">${esc(item.text.length > 260 ? `${item.text.slice(0, 259)}…` : item.text)}</span>` : "";
        return `<a class="ins-row" href="${safeUrl(item.url)}" target="_blank" rel="noopener noreferrer">
          <span class="ins-badge ${esc(item.sentiment || "neutral")}">${esc(tr(`sent${(item.sentiment || "neutral")[0].toUpperCase()}${(item.sentiment || "neutral").slice(1)}`))}</span>
          <span class="ins-row-text"><span class="ins-row-title">${esc(item.title)}</span>${text}<span class="ins-row-meta">${DoogeeFilters.chip(item)}${stars}${meta}</span></span></a>`;
      },
    },
    alerts: {
      prefix: "insA",
      items: () => alertItems,
      sorts: ["newest", "oldest", "best"],
      extras: [
        { id: "Keyword", label: "insKeyword", kind: "select", dynamic: true, options: [["all", "insAny"]] },
        { id: "Kind", label: "insType", kind: "select", options: [["all", "searchFilterAll"], ["news", "searchNews"], ["video", "searchVideos"]] },
        { id: "Status", label: "insStatus", kind: "select", options: [["all", "insAny"], ["unread", "insUnread"], ["read", "insRead"]] },
        ...dateExtras(),
      ],
      keep: (item, ex) =>
        (ex.Keyword === "all" || item.keyword === ex.Keyword) &&
        (ex.Kind === "all" || item.kind === ex.Kind) &&
        (ex.Status === "all" || (ex.Status === "unread" ? !item.seen : item.seen)) &&
        inDates(item, ex.From, ex.To),
      row: (item) => {
        const meta = [DoogeeFilters.sourceOf(item), item.keyword, dayOf(item)].filter(Boolean).map(esc).join(" · ");
        return `<a class="ins-row${item.seen ? "" : " is-new"}" href="${safeUrl(item.url)}" target="_blank" rel="noopener noreferrer">
          <span class="ins-badge ${item.kind === "video" ? "video" : "news"}">${esc(tr(item.kind === "video" ? "searchVideos" : "searchNews"))}</span>
          <span class="ins-row-text"><span class="ins-row-title">${esc(item.title)}</span><span class="ins-row-meta">${DoogeeFilters.chip(item)}${meta}</span></span></a>`;
      },
    },
  };

  const SORT_LABELS = { best: "sortBest", newest: "sortNewest", oldest: "sortOldest", high: "insSortHigh", low: "insSortLow" };
  const SLIDERS =
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/></svg>';
  const DOWNLOAD =
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>';

  function viewHtml(name, view) {
    const p = view.prefix;
    const extras = view.extras
      .map((extra) => {
        if (extra.kind === "date") {
          return `<label class="period-field ins-date"><span>${t(extra.label)}</span><input type="date" id="${p}${extra.id}" /></label>`;
        }
        const options = extra.options.map(([value, label]) => `<option value="${esc(value)}" data-i18n="${label}">${esc(tr(label))}</option>`).join("");
        return `<label class="filter-group"><span class="filter-label">${t(extra.label)}</span><select id="${p}${extra.id}">${options}</select></label>`;
      })
      .join("");
    const sorts = view.sorts.map((s) => `<option value="${s}" data-i18n="${SORT_LABELS[s]}">${esc(tr(SORT_LABELS[s]))}</option>`).join("");
    return `<section class="ins-view hidden" id="${p}View" data-view="${name}">
      <div class="options-bar">
        <label class="filter-group"><span class="filter-label">${t("matchLabel")}</span>
          <select id="${p}Match"><option value="everything" data-i18n="matchEverything">${esc(tr("matchEverything"))}</option><option value="all" data-i18n="matchAll">${esc(tr("matchAll"))}</option><option value="exact" data-i18n="matchExact">${esc(tr("matchExact"))}</option></select></label>
        <label class="filter-group"><span class="filter-label">${t("sourceLabel")}</span>
          <select id="${p}Source"><option value="" data-i18n="allSources">${esc(tr("allSources"))}</option></select></label>
        <button id="${p}MoreToggle" type="button" class="more-toggle" aria-expanded="false" aria-controls="${p}More">${SLIDERS}<span data-i18n="moreOptions">${esc(tr("moreOptions"))}</span><span class="more-count" hidden>0</span>
          <svg class="chevron" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="6 9 12 15 18 9"/></svg></button>
      </div>
      <div id="${p}More" class="more-panel hidden">
        <div class="more-grid">${extras}
          <label class="filter-group"><span class="filter-label">${t("sortLabel")}</span><select id="${p}Sort">${sorts}</select></label>
          <input id="${p}Text" type="search" class="filter-text" autocomplete="off" data-i18n-placeholder="filterTextPlaceholder" placeholder="${esc(tr("filterTextPlaceholder"))}" />
        </div>
        <div class="more-actions">
          <button id="${p}Reset" type="button" class="text-btn" data-i18n="resetFilters">${esc(tr("resetFilters"))}</button>
          <button id="${p}Export" type="button" class="export-btn" disabled>${DOWNLOAD}<span id="${p}ExportLabel">${esc(tr("exportCsv"))}</span></button>
        </div>
      </div>
      <div class="ins-kpis" id="${p}Kpis"></div>
      <div class="ins-charts" id="${p}Charts"></div>
      <div class="ins-ai card" id="${p}Ai"></div>
      <div class="ins-data">
        <div class="section-head"><h2>${t("insData")}</h2><span class="tag orange" id="${p}Count">0</span></div>
        <div id="${p}Table" class="ins-table"></div>
        <button id="${p}Rows" type="button" class="text-btn ins-more-rows hidden">${t("insShowMore")}</button>
      </div>
    </section>`;
  }

  const reportHtml = `<section class="ins-view hidden" id="insReportView" data-view="report">
      <div class="ins-report-bar card">
        <div class="ins-report-text"><strong>${t("insReportTitle")}</strong><span>${t("insReportHint")}</span></div>
        <label class="ins-check"><input type="checkbox" id="insReportFilters" /> <span data-i18n="insReportUseFilters">${esc(tr("insReportUseFilters"))}</span></label>
        <div class="ins-report-actions">
          <button id="insReportAi" type="button" class="text-btn">${t("insGenerateOverview")}</button>
          <button id="insReportPdf" type="button" class="export-btn">${DOWNLOAD}<span data-i18n="insDownloadPdf">${esc(tr("insDownloadPdf"))}</span></button>
        </div>
        <div id="insReportMsg" class="ins-msg" role="status"></div>
      </div>
      <div class="ins-kpis" id="insReportKpis"></div>
      <div class="ins-ai card" id="insReportAi"></div>
      <div id="insReportSections"></div>
    </section>`;

  body.innerHTML = Object.entries(views).map(([name, view]) => viewHtml(name, view)).join("") + reportHtml;

  // —— Wire each data view ——
  Object.entries(views).forEach(([name, view]) => {
    const p = view.prefix;
    view.limit = 40;
    view.menu = DoogeeFilters.moreMenu(p);
    view.controls = DoogeeFilters.controls(p, () => rerender(name), { onReset: () => resetExtras(view) });
    view.controls.state.sort = $(`#${p}Sort`).value;
    view.extras.forEach((extra) => $(`#${p}${extra.id}`).addEventListener("change", () => rerender(name)));
    $(`#${p}Rows`).addEventListener("click", () => {
      view.limit += 40;
      renderTable(name);
    });
    $(`#${p}Export`).addEventListener("click", () => exportView(name));
  });

  function extrasOf(view) {
    const out = {};
    view.extras.forEach((extra) => {
      out[extra.id] = $(`#${view.prefix}${extra.id}`).value;
    });
    return out;
  }
  function resetExtras(view) {
    view.extras.forEach((extra) => {
      const node = $(`#${view.prefix}${extra.id}`);
      node.value = extra.kind === "date" ? "" : node.options[0].value;
    });
  }
  function activeCount(view) {
    const ex = extrasOf(view);
    const defaults = view.extras.map((e) => (e.kind === "date" ? "" : $(`#${view.prefix}${e.id}`).options[0].value));
    const changed = view.extras.filter((e, i) => ex[e.id] !== defaults[i]).length;
    return changed + (view.controls.state.sort !== view.sorts[0] ? 1 : 0) + (view.controls.state.text.trim() ? 1 : 0);
  }

  function visible(name) {
    const view = views[name];
    const all = view.items();
    const ex = extrasOf(view);
    const shown = sortItems(view.controls.apply(all).filter((item) => view.keep(item, ex)), view.controls.state.sort);
    return { all, shown };
  }

  function fillDynamic(name, all) {
    const view = views[name];
    const fill = (extraId, values) => {
      const node = $(`#${view.prefix}${extraId}`);
      if (!node) return;
      const current = node.value;
      node.innerHTML = `<option value="all">${esc(tr("insAny"))}</option>` + values.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
      node.value = values.includes(current) ? current : "all";
    };
    if (name === "reviews") fill("Topic", countBy(all.flatMap((i) => (i.topics || []).map((topic) => ({ topic }))), (x) => x.topic).map(([topic]) => topic));
    if (name === "alerts") fill("Keyword", countBy(all, (i) => i.keyword).map(([keyword]) => keyword));
  }

  // —— Rendering ——
  const kpiHtml = (rows) => rows.map(([label, value]) => `<div class="ins-kpi"><strong>${esc(value)}</strong><span>${esc(label)}</span></div>`).join("");
  const chartsHtml = (charts) => charts.filter((c) => c.svg).map((c) => `<figure class="ins-chart">${c.svg}</figure>`).join("");

  function rerender(name) {
    const view = views[name];
    const { all, shown } = visible(name);
    fillDynamic(name, all);
    view.controls.refreshSources(all);
    view.menu.setCount(activeCount(view));
    const p = view.prefix;
    const empty = !all.length;
    if (empty) {
      $(`#${p}Kpis`).innerHTML = "";
      $(`#${p}Charts`).innerHTML = `<div class="ins-empty">${esc(tr(name === "alerts" ? "insNoAlerts" : "insNoData"))}</div>`;
      $(`#${p}Ai`).classList.add("hidden");
      $(`#${p}Table`).innerHTML = "";
      $(`#${p}Count`).textContent = "0";
      $(`#${p}Rows`).classList.add("hidden");
      $(`#${p}Export`).disabled = true;
      return;
    }
    $(`#${p}Ai`).classList.remove("hidden");
    $(`#${p}Kpis`).innerHTML = kpiHtml(kpiSets[name](shown));
    $(`#${p}Charts`).innerHTML = shown.length ? chartsHtml(chartSets[name](shown)) : `<div class="ins-empty">${esc(tr("noFilterResults"))}</div>`;
    $(`#${p}Count`).textContent = shown.length === all.length ? String(all.length) : `${shown.length} / ${all.length}`;
    $(`#${p}ExportLabel`).textContent = tr("exportCsvCount", { count: shown.length });
    $(`#${p}Export`).disabled = shown.length === 0;
    renderAi(name);
    view.limit = 40;
    renderTable(name);
  }

  function renderTable(name) {
    const view = views[name];
    const { shown } = visible(name);
    const p = view.prefix;
    $(`#${p}Table`).innerHTML = shown.slice(0, view.limit).map(view.row).join("") || `<p class="muted">${esc(tr("noFilterResults"))}</p>`;
    $(`#${p}Rows`).classList.toggle("hidden", shown.length <= view.limit);
  }

  // —— AI analysis ——
  function aiBodyHtml(analysis) {
    const list = (key, titleKey) =>
      analysis[key]?.length ? `<h4>${esc(tr(titleKey))}</h4><ul>${analysis[key].map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
    const note =
      analysis.source === "rules"
        ? `<p class="ins-warn">${esc(tr("insAiFallback"))} ${esc(analysis.error || "")}</p>`
        : analysis.model
          ? `<p class="ins-model">${esc(tr("insAiModel", { model: analysis.model }))}</p>`
          : "";
    return `${note}${analysis.summary ? `<p class="ins-summary">${esc(analysis.summary)}</p>` : ""}${list("highlights", "insHighlights")}${list("concerns", "insConcerns")}${list("suggestions", "insSuggestions")}`;
  }

  function renderAi(name) {
    const node = $(name === "report" ? "#insReportAi" : `#${views[name].prefix}Ai`);
    const analysis = analyses[name];
    node.innerHTML = `<div class="ins-ai-head"><strong>${t("insAiTitle")}</strong>
      <button type="button" class="text-btn" data-ai="${name}">${esc(tr(analysis ? "insAiAgain" : "insAiRun"))}</button></div>
      <div class="ins-ai-body">${analysis ? aiBodyHtml(analysis) : `<p class="muted">${esc(tr("insAiIdle"))}</p>`}</div>`;
    node.querySelector("[data-ai]").addEventListener("click", () => runAnalysis(name));
  }

  function payloadFor(name, useFilters = true) {
    const group = (scope) => (useFilters ? visible(scope).shown : views[scope].items());
    const search = group("search");
    const data = { query: currentQuery(), language: lang() };
    if (name === "search" || name === "report") {
      if (search.length) data.search = { news: search.filter((i) => i.type === "news"), videos: search.filter((i) => i.type === "video") };
    }
    if (name === "reviews" || name === "report") data.reviews = group("reviews");
    if (name === "alerts" || name === "report") data.alerts = group("alerts");
    return data;
  }

  async function runAnalysis(name, { useFilters = true } = {}) {
    const node = $(name === "report" ? "#insReportAi" : `#${views[name].prefix}Ai`);
    const bodyNode = node.querySelector(".ins-ai-body");
    node.querySelector("[data-ai]").disabled = true;
    bodyNode.innerHTML = `<p class="muted ins-working"><span class="ins-spinner"></span>${esc(tr("insAiWorking"))}</p>`;
    try {
      const response = await fetch("/api/insights/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scope: name, ...payloadFor(name, useFilters) }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || (response.status === 404 ? tr("searchRestart") : `HTTP ${response.status}`));
      analyses[name] = result.analysis;
    } catch (error) {
      analyses[name] = { source: "rules", summary: "", highlights: [], concerns: [], suggestions: [], error: error.message };
    }
    renderAi(name);
    return analyses[name];
  }

  // —— Export (CSV) of what the filters leave ——
  async function exportView(name) {
    const { shown } = visible(name);
    if (!shown.length) return;
    const button = $(`#${views[name].prefix}Export`);
    button.disabled = true;
    const post = (url, payload) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    try {
      if (name === "search") {
        await DoogeeExport.download(post("/api/export/search", { query: currentQuery(), news: shown.filter((i) => i.type === "news"), videos: shown.filter((i) => i.type === "video") }), "doogee-search.csv");
      } else if (name === "reviews") {
        await DoogeeExport.download(post("/api/export/reviews", { query: currentQuery(), reviews: shown }), "doogee-reviews.csv");
      } else {
        await DoogeeExport.download(post("/api/alerts/export", { item_ids: shown.map((i) => i.id) }), "doogee-alerts.csv");
      }
    } catch (error) {
      setStatus(`${tr("exportFailed")} ${error.message}`, "error");
    } finally {
      button.disabled = false;
    }
  }

  // —— Report ——
  const useReportFilters = () => $("#insReportFilters").checked;
  function reportGroups() {
    const use = useReportFilters();
    const pick = (name) => (use ? visible(name).shown : views[name].items());
    return { search: pick("search"), reviews: pick("reviews"), alerts: pick("alerts") };
  }

  function renderReport() {
    const groups = reportGroups();
    const sections = [
      ["search", "insTabSearch"],
      ["reviews", "insTabReviews"],
      ["alerts", "insTabAlerts"],
    ].filter(([name]) => groups[name].length);
    const facts = [
      [tr("insKeyword"), currentQuery() || "–"],
      ...(groups.search.length ? [[tr("insTabSearch"), groups.search.length]] : []),
      ...(groups.reviews.length ? [[tr("insTabReviews"), groups.reviews.length]] : []),
      ...(groups.alerts.length ? [[tr("insTabAlerts"), groups.alerts.length]] : []),
    ];
    $("#insReportKpis").innerHTML = kpiHtml(facts);
    renderAi("report");
    $("#insReportSections").innerHTML = sections.length
      ? sections
          .map(([name, label]) => `<section class="ins-report-section"><div class="section-head"><h2>${esc(tr(label))}</h2></div><div class="ins-kpis">${kpiHtml(kpiSets[name](groups[name]))}</div><div class="ins-charts">${chartsHtml(chartSets[name](groups[name]))}</div></section>`)
          .join("")
      : `<div class="ins-empty">${esc(tr("insNoData"))}</div>`;
  }

  $("#insReportFilters").addEventListener("change", renderReport);
  $("#insReportAi").addEventListener("click", () => runAnalysis("report", { useFilters: useReportFilters() }));

  function reportMessage(text, kind = "") {
    const node = $("#insReportMsg");
    node.textContent = text;
    node.className = `ins-msg${kind ? ` ${kind}` : ""}`;
  }

  $("#insReportPdf").addEventListener("click", async () => {
    const button = $("#insReportPdf");
    const groups = reportGroups();
    if (!groups.search.length && !groups.reviews.length && !groups.alerts.length) {
      reportMessage(tr("insNoData"), "error");
      return;
    }
    button.disabled = true;
    try {
      if (!analyses.report) {
        reportMessage(tr("insAiWorking"));
        await runAnalysis("report", { useFilters: useReportFilters() });
      }
      reportMessage(tr("insPdfBuilding"));
      const sections = [];
      for (const [name, label] of [["search", "insTabSearch"], ["reviews", "insTabReviews"], ["alerts", "insTabAlerts"]]) {
        if (!groups[name].length) continue;
        const images = [];
        for (const chart of chartSets[name](groups[name])) {
          if (chart.svg) images.push(await C.toJpeg(chart.svg));
        }
        sections.push({
          title: tr(label).replace(/[^\x20-\xFF]/g, "?"),
          facts: kpiSets[name](groups[name]),
          images,
          analysis: analyses[name] || null,
        });
      }
      await DoogeeExport.download(
        fetch("/api/insights/report", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            title: "Doogee Insights Report",
            query: currentQuery(),
            facts: [
              ...(groups.search.length ? [["Web results", groups.search.length]] : []),
              ...(groups.reviews.length ? [["Reviews", groups.reviews.length]] : []),
              ...(groups.alerts.length ? [["Alert items", groups.alerts.length]] : []),
            ],
            overall: analyses.report || null,
            sections,
          }),
        }),
        "doogee-insights-report.pdf"
      );
      reportMessage(tr("insPdfDone"), "ok");
    } catch (error) {
      reportMessage(`${tr("insPdfFailed")} ${error.status === 404 ? tr("searchRestart") : error.message}`, "error");
    } finally {
      button.disabled = false;
    }
  });

  // —— Sub-tabs ——
  let activeView = "search";
  function showView(name) {
    activeView = name;
    subtabs.forEach((tab) => {
      const active = tab.dataset.ins === name;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", String(active));
    });
    body.querySelectorAll(".ins-view").forEach((view) => view.classList.toggle("hidden", view.dataset.view !== name));
    if (name === "report") renderReport();
    else rerender(name);
    if (name === "alerts") refreshAlerts().then(() => activeView === "alerts" && rerender("alerts"));
  }
  subtabs.forEach((tab) => tab.addEventListener("click", () => showView(tab.dataset.ins)));

  // —— Run everything ——
  function setStatus(text, kind = "") {
    statusBox.textContent = text;
    statusBox.className = `ins-status${kind ? ` ${kind}` : ""}${text ? "" : " hidden"}`;
  }

  async function refreshAlerts() {
    try {
      const response = await fetch("/api/alerts/items?limit=300");
      if (response.ok) alertItems = (await response.json()).items || [];
    } catch {
      /* alerts are optional here */
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const query = input.value.trim();
    if (!query || running) return;
    running = true;
    runButton.disabled = true;
    setStatus(tr("insRunning"));
    Object.keys(analyses).forEach((key) => delete analyses[key]);
    const [search, reviews] = await Promise.all([DoogeeSearch.run(query), DoogeeReviews.run(query), refreshAlerts()]);
    const part = (label, result, count) => (result?.error ? `${label}: ${result.error}` : `${label}: ${count}`);
    const failures = Object.entries(reviewsPayload()?.data?.errors || {}).map(([site, text]) => `${site}: ${text}`);
    const missing = reviewsPayload()?.data?.setup || [];
    const problems = [search, reviews].some((r) => r?.error);
    setStatus(
      [`${part(tr("tabSearch"), search, searchItems().length)} · ${part(tr("tabReviews"), reviews, reviewItems().length)}`, ...failures.map((f) => `⚠ ${f}`), ...(missing.length ? [tr("reviewsSetupHint", { sites: missing.join(", ") })] : [])].join("\n"),
      problems ? "error" : failures.length ? "warn" : "ok"
    );
    running = false;
    runButton.disabled = false;
    showView(activeView);
  });

  // —— Language, tab activation, store updates ——
  languageSelect?.addEventListener("change", () => {
    if (!mainLanguageSelect) return;
    mainLanguageSelect.value = languageSelect.value;
    mainLanguageSelect.dispatchEvent(new Event("change"));
  });
  const syncLanguage = () => {
    if (languageSelect) languageSelect.value = lang();
  };
  mainLanguageSelect?.addEventListener("change", () => {
    setTimeout(() => {
      syncLanguage();
      showView(activeView);
    }, 0);
  });
  document.addEventListener("doogee:tab", (event) => {
    if (event.detail !== "insights") return;
    syncLanguage();
    const stored = currentQuery();
    if (stored && !input.value) input.value = stored;
    showView(activeView);
    refreshAlerts().then(() => activeView === "alerts" && rerender("alerts"));
  });
  DoogeeStore.subscribe(() => {
    if (!running && !$("#insightsPanel").classList.contains("hidden")) showView(activeView);
  });

  syncLanguage();
  setStatus("");
  showView("search");
  body.querySelectorAll(".ins-view").forEach((view) => view.classList.toggle("hidden", view.dataset.view !== activeView));
})();
