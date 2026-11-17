(() => {
  const chatPanel = document.querySelector("#chatPanel");
  const searchPanel = document.querySelector("#searchPanel");
  const tabs = document.querySelectorAll(".side-tab");
  const form = document.querySelector("#searchForm");
  const input = document.querySelector("#searchInput");
  const clearButton = document.querySelector("#searchClear");
  const button = document.querySelector("#searchButton");
  const errorBox = document.querySelector("#searchStatus");
  const results = document.querySelector("#searchResults");
  const toolbar = document.querySelector("#searchToolbar");
  const summary = document.querySelector("#searchSummary");
  const filterButtons = document.querySelectorAll("[data-filter]");
  const viewButtons = document.querySelectorAll("[data-view]");
  const exportButton = document.querySelector("#searchExport");
  const exportLabel = document.querySelector("#searchExportLabel");
  const periodSelect = document.querySelector("#periodSelect");
  const periodCustom = document.querySelector("#periodCustom");
  const periodFrom = document.querySelector("#periodFrom");
  const periodTo = document.querySelector("#periodTo");
  const languageSelect = document.querySelector("#searchLanguageSelect");
  const mainLanguageSelect = document.querySelector("#languageSelect");

  const LOCALES = { en: "en", zh: "zh-CN", de: "de", fr: "fr" };
  const lang = () => DoogeeI18n.loadLanguage();
  const tr = (key, vars) => DoogeeI18n.t(key, lang(), vars);

  let lastData = null;
  let lastQuery = "";
  let filter = "all"; // result type: all | news | videos
  let view = "list";
  let searchToken = 0;

  // Match level / source / text / sort filters (shared with the Alerts tab).
  const controls = DoogeeFilters.controls(
    "search",
    () => {
      updateMoreCount();
      if (lastData) renderResults();
    },
    { onReset: () => setTypeFilter("all") }
  );

  // Secondary options live behind "More options"; its badge counts the ones currently set.
  const menu = DoogeeFilters.moreMenu("search");
  function updateMoreCount() {
    const active = [
      controls.state.sort !== "best",
      controls.state.text.trim() !== "",
      filter !== "all",
      periodSelect.value !== "any",
    ].filter(Boolean).length;
    menu.setCount(active);
  }

  periodFrom.max = periodTo.max = isoDate(new Date());

  // —— Language: keep in sync with the chat tab's picker ——
  const syncLanguage = () => {
    if (languageSelect) languageSelect.value = lang();
  };
  syncLanguage();
  languageSelect?.addEventListener("change", () => {
    if (!mainLanguageSelect) return;
    mainLanguageSelect.value = languageSelect.value;
    mainLanguageSelect.dispatchEvent(new Event("change"));
    if (lastData) renderResults();
  });
  mainLanguageSelect?.addEventListener("change", () => {
    setTimeout(() => {
      syncLanguage();
      if (lastData) renderResults();
    }, 0);
  });

  // —— Side tabs ——
  const panels = {
    chat: chatPanel,
    search: searchPanel,
    alerts: document.querySelector("#alertsPanel"),
    reviews: document.querySelector("#reviewsPanel"),
    insights: document.querySelector("#insightsPanel"),
    settings: document.querySelector("#settingsPanel"),
  };
  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const name = tab.dataset.tab;
      Object.entries(panels).forEach(([panelName, panel]) => panel?.classList.toggle("hidden", panelName !== name));
      tabs.forEach((other) => {
        const active = other === tab;
        other.classList.toggle("active", active);
        other.setAttribute("aria-pressed", String(active));
      });
      if (name === "search") {
        syncLanguage();
        input.focus();
      }
      document.dispatchEvent(new CustomEvent("doogee:tab", { detail: name }));
    });
  });

  // —— Input helpers ——
  input.addEventListener("input", () => {
    clearButton.hidden = !input.value;
  });
  clearButton.addEventListener("click", () => {
    input.value = "";
    clearButton.hidden = true;
    input.focus();
  });
  document.querySelectorAll("[data-search]").forEach((chip) => {
    chip.addEventListener("click", () => {
      input.value = chip.dataset.search;
      clearButton.hidden = false;
      form.requestSubmit();
    });
  });
  function setTypeFilter(value) {
    filter = value;
    filterButtons.forEach((btn) => btn.classList.toggle("active", btn.dataset.filter === value));
    updateMoreCount();
  }
  filterButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      setTypeFilter(btn.dataset.filter);
      if (lastData) renderResults();
    });
  });
  viewButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      view = btn.dataset.view;
      viewButtons.forEach((other) => other.classList.toggle("active", other === btn));
      if (lastData) renderResults();
    });
  });

  // —— Period: changing it re-runs the current search ——
  periodSelect.addEventListener("change", () => {
    updateMoreCount();
    periodCustom.classList.toggle("hidden", periodSelect.value !== "custom");
    if (periodSelect.value === "custom" && !periodFrom.value && !periodTo.value) return; // wait for dates
    if (lastQuery) runSearch(lastQuery);
  });
  [periodFrom, periodTo].forEach((field) => {
    field.addEventListener("change", () => {
      if (lastQuery && (periodFrom.value || periodTo.value)) runSearch(lastQuery);
    });
  });

  // —— What is on screen: results after the type, match, source and text filters ——
  function visibleResults() {
    const news = filter === "videos" ? [] : controls.apply(lastData.news || []);
    const videos = filter === "news" ? [] : controls.apply(lastData.videos || []);
    return { news, videos, count: news.length + videos.length };
  }

  // —— Export: exactly what the filters leave visible, closest matches first ——
  exportButton.addEventListener("click", async () => {
    if (!lastData) return;
    const shown = visibleResults();
    if (!shown.count) return;
    exportButton.disabled = true;
    try {
      await DoogeeExport.download(
        fetch("/api/export/search", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            query: lastQuery,
            news: DoogeeFilters.ordered(shown.news, controls.state.sort),
            videos: DoogeeFilters.ordered(shown.videos, controls.state.sort),
          }),
        }),
        "doogee-search.csv"
      );
    } catch (error) {
      showError(`${tr("exportFailed")} ${error.status === 404 ? tr("searchRestart") : error.message}`);
    } finally {
      exportButton.disabled = visibleResults().count === 0;
    }
  });

  // —— Search ——
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const query = input.value.trim();
    if (query) runSearch(query);
  });

  async function runSearch(query) {
    const token = ++searchToken; // ignore responses from superseded searches
    button.disabled = true;
    exportButton.disabled = true; // nothing to export until the new results arrive
    hideError();
    toolbar.classList.add("hidden");
    results.innerHTML = skeleton();

    try {
      const params = new URLSearchParams({ q: query, lang: lang(), limit: "30", period: periodSelect.value });
      if (periodSelect.value === "custom") {
        if (periodFrom.value) params.set("from", periodFrom.value);
        if (periodTo.value) params.set("to", periodTo.value);
      }
      const response = await fetch(`/api/websearch?${params}`);
      const raw = await response.text();
      let data;
      try {
        data = JSON.parse(raw);
      } catch {
        // An HTML page came back: the running server predates the search feature.
        throw new Error(response.status === 404 ? tr("searchRestart") : `HTTP ${response.status}`);
      }
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      if (token !== searchToken) return { stale: true };
      lastData = data;
      lastQuery = query;
      DoogeeStore.set("search", { query, data, at: Date.now() });
      controls.clearSourceAndText(); // sources differ per search; the match level and sort carry over
      renderResults();
      return { data };
    } catch (error) {
      if (token !== searchToken) return { stale: true };
      results.innerHTML = "";
      showError(`${tr("searchError")} ${error.message}`);
      return { error: error.message };
    } finally {
      if (token === searchToken) button.disabled = false;
    }
  }

  // Lets the Insights tab run a search in this tab and read the result.
  window.DoogeeSearch = {
    run(query) {
      input.value = query;
      clearButton.hidden = !query;
      return runSearch(query);
    },
  };

  function showError(message) {
    errorBox.textContent = message;
    errorBox.classList.remove("hidden");
  }

  function hideError() {
    errorBox.classList.add("hidden");
    errorBox.textContent = "";
  }

  // —— Rendering ——
  function renderResults() {
    const news = lastData.news || [];
    const videos = lastData.videos || [];
    const errors = lastData.errors || {};

    hideError();
    if (!news.length && !videos.length && Object.keys(errors).length) {
      toolbar.classList.add("hidden");
      exportButton.disabled = true;
      results.innerHTML = "";
      showError(`${tr("searchError")} ${Object.values(errors).join(" | ")}`);
      return;
    }

    toolbar.classList.remove("hidden");
    controls.refreshSources([...news, ...videos]);
    const shown = visibleResults();
    const total = news.length + videos.length;

    exportButton.disabled = shown.count === 0;
    exportLabel.textContent = tr("exportCsvCount", { count: shown.count });
    summary.textContent =
      shown.count === total
        ? tr("searchResultsFor", { count: total, query: lastQuery })
        : tr("searchShownOf", { shown: shown.count, total, query: lastQuery });

    if (view === "timeline") {
      results.innerHTML = renderTimeline(shown.news, shown.videos, errors, total);
      bindTimelineBars();
    } else {
      const parts = [];
      if (filter !== "videos") {
        parts.push(section(tr("searchNews"), newsIcon, shown.news, newsRows, errors.news, news.length));
      }
      if (filter !== "news") {
        parts.push(section(tr("searchVideos"), videoIcon, shown.videos, videoGrid, errors.videos, videos.length));
      }
      results.innerHTML = parts.join("");
    }
    results.scrollTop = 0;
  }

  function section(title, icon, items, renderBody, error, totalInSection) {
    let body;
    if (items.length) {
      body = DoogeeFilters.grouped(items, controls.state.sort, renderBody);
    } else if (totalInSection > 0) {
      body = `<p class="muted">${esc(tr("noFilterResults"))}</p>`; // the filters hid everything
    } else if (error) {
      body = `<p class="muted">${esc(tr("searchSectionError"))} ${esc(error)}</p>`;
    } else {
      body = `<p class="muted">${esc(tr("searchNoResults"))}</p>`;
    }
    return `<section class="result-section">
      <div class="section-head"><h2>${icon}<span>${esc(title)}</span></h2><span class="tag orange">${items.length}</span></div>
      ${body}
    </section>`;
  }

  function newsRows(items, loose) {
    return `<div class="news-list">${items
      .map((item) => {
        const initial = esc((item.source || item.title || "?").trim().charAt(0).toUpperCase());
        const meta = [item.source, item.published].filter(Boolean).map(esc).join(" · ");
        return `<a class="news-row${loose ? " is-loose" : ""}" href="${safeUrl(item.url)}" target="_blank" rel="noopener noreferrer">
          <span class="news-badge" aria-hidden="true">${initial}</span>
          <span class="news-text"><span class="news-title">${esc(item.title)}</span><span class="news-meta">${DoogeeFilters.chip(item)}${meta}</span></span>
          <svg class="news-open" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
        </a>`;
      })
      .join("")}</div>`;
  }

  function videoGrid(items, loose) {
    return `<div class="video-grid">${items
      .map((item) => {
        const meta = [item.views, item.published].filter(Boolean).map(esc).join(" · ");
        const duration = item.duration ? `<span class="duration">${esc(item.duration)}</span>` : "";
        return `<a class="video-tile${loose ? " is-loose" : ""}" href="${safeUrl(item.url)}" target="_blank" rel="noopener noreferrer">
          <span class="thumb"><img src="${safeUrl(item.thumbnail)}" alt="" loading="lazy" referrerpolicy="no-referrer" />${duration}</span>
          <span class="video-title">${esc(item.title)}</span>
          <span class="video-channel">${esc(item.channel)}</span>
          <span class="video-meta">${DoogeeFilters.chip(item)}${meta}</span>
        </a>`;
      })
      .join("")}</div>`;
  }

  // —— Timeline: mentions over time, bucketed by day / month / year ——
  function renderTimeline(news, videos, errors, total) {
    const items = [
      ...news.map((item) => ({ ...item, type: "news" })),
      ...videos.map((item) => ({ ...item, type: "video" })),
    ];

    const dated = items.filter((item) => item.date).sort((a, b) => b.date.localeCompare(a.date));
    const undated = items.filter((item) => !item.date);
    if (!dated.length && !undated.length) {
      const reason = Object.values(errors)[0];
      const message = total > 0 ? tr("noFilterResults") : reason ? `${tr("searchSectionError")} ${reason}` : tr("searchNoResults");
      return `<p class="muted">${esc(message)}</p>`;
    }

    const parts = [];
    if (dated.length) {
      const newest = dated[0].date;
      const oldest = dated[dated.length - 1].date;
      const spanDays = (Date.parse(newest) - Date.parse(oldest)) / 86400000;
      const grain = spanDays <= 31 ? "day" : spanDays <= 800 ? "month" : "year";

      const buckets = new Map(); // key -> items, oldest first (empty buckets kept so gaps show)
      bucketKeys(oldest, newest, grain).forEach((key) => buckets.set(key, []));
      dated.forEach((item) => buckets.get(bucketKey(item.date, grain))?.push(item));

      parts.push(chart(buckets, grain));
      [...buckets.entries()].reverse().forEach(([key, group]) => {
        if (group.length) parts.push(timelineGroup(key, group, grain));
      });
    }
    if (undated.length) {
      parts.push(
        `<section class="tl-group"><h3>${esc(tr("timelineUnknown"))} <span class="tag orange">${undated.length}</span></h3><div class="tl-items">${undated
          .map(timelineItem)
          .join("")}</div></section>`
      );
    }
    if (items.some((item) => item.type === "video")) {
      parts.push(`<p class="tl-note">${esc(tr("timelineApprox"))}</p>`);
    }
    return `<div class="timeline">${parts.join("")}</div>`;
  }

  function chart(buckets, grain) {
    const entries = [...buckets.entries()];
    const counts = entries.map(([, group]) => ({
      news: group.filter((item) => item.type === "news").length,
      videos: group.filter((item) => item.type === "video").length,
    }));
    const peak = Math.max(1, ...counts.map((c) => c.news + c.videos));
    const labelEvery = Math.ceil(entries.length / 8);

    const columns = entries
      .map(([key], index) => {
        const { news, videos } = counts[index];
        const total = news + videos;
        const tip = tr("timelineTip", { label: bucketLabel(key, grain, "long"), news, videos });
        const label = index % labelEvery === 0 || index === entries.length - 1 ? bucketLabel(key, grain, "short") : "";
        return `<button type="button" class="tl-col${total ? "" : " empty"}" data-bucket="${esc(key)}" title="${esc(tip)}" aria-label="${esc(tip)}" ${total ? "" : "disabled"}>
          <span class="tl-count">${total || ""}</span>
          <span class="tl-bar">
            <span class="tl-seg video" style="height:${(videos / peak) * 100}%"></span>
            <span class="tl-seg news" style="height:${(news / peak) * 100}%"></span>
          </span>
          <span class="tl-label">${esc(label)}</span>
        </button>`;
      })
      .join("");

    return `<section class="tl-chart">
      <div class="section-head">
        <h2>${esc(tr("timelineChartTitle"))}</h2>
        <span class="tl-legend"><i class="dot news"></i>${esc(tr("timelineNews"))} <i class="dot video"></i>${esc(tr("timelineVideo"))}</span>
      </div>
      <div class="tl-columns" style="--cols:${entries.length}">${columns}</div>
    </section>`;
  }

  function timelineGroup(key, group, grain) {
    return `<section class="tl-group" id="tl-${esc(key)}">
      <h3>${esc(bucketLabel(key, grain, "long"))} <span class="tag orange">${group.length}</span></h3>
      <div class="tl-items">${group.map(timelineItem).join("")}</div>
    </section>`;
  }

  function timelineItem(item) {
    const isNews = item.type === "news";
    const meta = (isNews ? [item.source, item.published] : [item.channel, item.published])
      .filter(Boolean)
      .map(esc)
      .join(" · ");
    return `<a class="tl-item${DoogeeFilters.isBest(item) ? "" : " is-loose"}" href="${safeUrl(item.url)}" target="_blank" rel="noopener noreferrer">
      <span class="tl-dot ${item.type}" aria-hidden="true"></span>
      <span class="tl-chip ${item.type}">${esc(tr(isNews ? "timelineNews" : "timelineVideo"))}</span>
      <span class="tl-text"><span class="tl-title">${esc(item.title)}</span><span class="tl-meta">${DoogeeFilters.chip(item)}${meta}</span></span>
    </a>`;
  }

  function bindTimelineBars() {
    results.querySelectorAll(".tl-col:not(.empty)").forEach((col) => {
      col.addEventListener("click", () => {
        document.getElementById(`tl-${col.dataset.bucket}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });
  }

  function bucketKey(isoDay, grain) {
    return grain === "day" ? isoDay : grain === "month" ? isoDay.slice(0, 7) : isoDay.slice(0, 4);
  }

  function bucketKeys(oldest, newest, grain) {
    const keys = [];
    const end = bucketKey(newest, grain);
    let [year, month, day] = oldest.split("-").map(Number);
    for (let guard = 0; guard < 400; guard += 1) {
      const key =
        grain === "day"
          ? isoDate(new Date(year, month - 1, day))
          : grain === "month"
            ? `${year}-${String(month).padStart(2, "0")}`
            : String(year);
      keys.push(key);
      if (key >= end) break;
      if (grain === "day") day += 1;
      else if (grain === "month") month += 1;
      else year += 1;
      if (grain === "month" && month > 12) {
        month = 1;
        year += 1;
      }
    }
    return keys;
  }

  function bucketLabel(key, grain, size) {
    const locale = LOCALES[lang()] || "en";
    if (grain === "year") return key;
    const [year, month, day] = key.split("-").map(Number);
    const date = new Date(year, month - 1, day || 1);
    const options =
      grain === "month"
        ? size === "long"
          ? { month: "long", year: "numeric" }
          : { month: "short", year: "2-digit" }
        : size === "long"
          ? { day: "numeric", month: "long", year: "numeric" }
          : { day: "numeric", month: "short" };
    return new Intl.DateTimeFormat(locale, options).format(date);
  }

  function isoDate(date) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  }

  function skeleton() {
    const rows = Array.from({ length: 4 }, () => '<div class="skeleton-row"></div>').join("");
    const tiles = Array.from({ length: 3 }, () => '<div class="skeleton-tile"></div>').join("");
    return `<div class="skeleton"><div class="news-list">${rows}</div><div class="video-grid">${tiles}</div></div>`;
  }

  const newsIcon =
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-2 2zm0 0a2 2 0 0 1-2-2v-9c0-1.1.9-2 2-2h2"/><path d="M18 14h-8M15 18h-5M10 6h8v4h-8z"/></svg>';
  const videoIcon =
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="5 3 19 12 5 21 5 3"/></svg>';

  function safeUrl(value) {
    try {
      const url = new URL(value);
      return url.protocol === "https:" || url.protocol === "http:" ? esc(url.href) : "#";
    } catch {
      return "#";
    }
  }

  function esc(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }
})();
