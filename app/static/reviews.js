// Reviews tab: review pages from Trustpilot, Yelp, Google Play, Amazon, Reddit and Best Buy.
// Uses the same match / site / text / sort filters as the Web Search and Alerts tabs.
(() => {
  const $ = (id) => document.querySelector(id);
  const form = $("#reviewsForm");
  const input = $("#reviewsInput");
  const clearButton = $("#reviewsClear");
  const button = $("#reviewsButton");
  const errorBox = $("#reviewsStatus");
  const results = $("#reviewsResults");
  const toolbar = $("#reviewsToolbar");
  const summary = $("#reviewsSummary");
  const exportButton = $("#reviewsExport");
  const exportLabel = $("#reviewsExportLabel");
  const periodSelect = $("#reviewsPeriod");
  const periodCustom = $("#reviewsPeriodCustom");
  const periodFrom = $("#reviewsFrom");
  const periodTo = $("#reviewsTo");
  const ratingSelect = $("#reviewsRating");
  const languageSelect = $("#reviewsLanguageSelect");
  const mainLanguageSelect = $("#languageSelect");

  const lang = () => DoogeeI18n.loadLanguage();
  const tr = (key, vars) => DoogeeI18n.t(key, lang(), vars);

  let lastData = null;
  let lastQuery = "";
  let searchToken = 0;

  const controls = DoogeeFilters.controls(
    "reviews",
    () => {
      updateMoreCount();
      if (lastData) render();
    },
    {
      onReset: () => {
        ratingSelect.value = "any";
      },
    }
  );
  const menu = DoogeeFilters.moreMenu("reviews");

  function updateMoreCount() {
    const active = [
      controls.state.sort !== "best",
      controls.state.text.trim() !== "",
      ratingSelect.value !== "any",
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
    if (lastData) render();
  });
  mainLanguageSelect?.addEventListener("change", () => {
    setTimeout(() => {
      syncLanguage();
      if (lastData) render();
    }, 0);
  });
  document.addEventListener("doogee:tab", (event) => {
    if (event.detail === "reviews") {
      syncLanguage();
      input.focus();
    }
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
  document.querySelectorAll("[data-review]").forEach((chip) => {
    chip.addEventListener("click", () => {
      input.value = chip.dataset.review;
      clearButton.hidden = false;
      form.requestSubmit();
    });
  });

  // —— Rating filter (client side) ——
  ratingSelect.addEventListener("change", () => {
    updateMoreCount();
    if (lastData) render();
  });
  function passesRating(item) {
    const mode = ratingSelect.value;
    if (mode === "any") return true;
    const rating = Number(item.rating);
    if (item.rating === "" || item.rating == null || Number.isNaN(rating)) return false; // unrated can't match
    return mode === "low" ? rating <= 2 : rating >= Number(mode);
  }

  // —— Period: re-runs the current search ——
  periodSelect.addEventListener("change", () => {
    updateMoreCount();
    periodCustom.classList.toggle("hidden", periodSelect.value !== "custom");
    if (periodSelect.value === "custom" && !periodFrom.value && !periodTo.value) return;
    if (lastQuery) runSearch(lastQuery);
  });
  [periodFrom, periodTo].forEach((field) => {
    field.addEventListener("change", () => {
      if (lastQuery && (periodFrom.value || periodTo.value)) runSearch(lastQuery);
    });
  });

  // What is on screen: the match, site and text filters, then the rating filter.
  const visible = () => controls.apply(lastData?.reviews || []).filter(passesRating);

  // —— Export: exactly what the filters leave visible, in on-screen order ——
  exportButton.addEventListener("click", async () => {
    if (!lastData) return;
    const shown = visible();
    if (!shown.length) return;
    exportButton.disabled = true;
    try {
      await DoogeeExport.download(
        fetch("/api/export/reviews", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: lastQuery, reviews: DoogeeFilters.ordered(shown, controls.state.sort) }),
        }),
        "doogee-reviews.csv"
      );
    } catch (error) {
      showError(`${tr("exportFailed")} ${error.status === 404 ? tr("searchRestart") : error.message}`);
    } finally {
      exportButton.disabled = visible().length === 0;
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
    exportButton.disabled = true;
    hideError();
    toolbar.classList.add("hidden");
    results.innerHTML = skeleton();

    try {
      const params = new URLSearchParams({ q: query, lang: lang(), limit: "10", period: periodSelect.value });
      if (periodSelect.value === "custom") {
        if (periodFrom.value) params.set("from", periodFrom.value);
        if (periodTo.value) params.set("to", periodTo.value);
      }
      const response = await fetch(`/api/reviews?${params}`);
      const raw = await response.text();
      let data;
      try {
        data = JSON.parse(raw);
      } catch {
        throw new Error(response.status === 404 ? tr("searchRestart") : `HTTP ${response.status}`);
      }
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      if (token !== searchToken) return { stale: true };
      lastData = data;
      lastQuery = query;
      DoogeeStore.set("reviews", { query, data, at: Date.now() });
      controls.clearSourceAndText(); // sites differ per search; match level, sort and rating carry over
      render();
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

  // Lets the Insights tab run a review search in this tab and read the result.
  window.DoogeeReviews = {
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
  function render() {
    const all = lastData.reviews || [];
    const errors = lastData.errors || {};
    hideError();

    if (!all.length && Object.keys(errors).length) {
      toolbar.classList.add("hidden");
      exportButton.disabled = true;
      results.innerHTML = "";
      showError(`${tr("searchError")} ${Object.entries(errors).map(([site, msg]) => `${site}: ${msg}`).join(" | ")}`);
      return;
    }

    toolbar.classList.remove("hidden");
    controls.refreshSources(all);
    const shown = visible();

    exportButton.disabled = shown.length === 0;
    exportLabel.textContent = tr("exportCsvCount", { count: shown.length });
    summary.textContent =
      shown.length === all.length
        ? tr("reviewsResultsFor", { count: all.length, query: lastQuery })
        : tr("reviewsShownOf", { shown: shown.length, total: all.length, query: lastQuery });

    let body;
    if (shown.length) {
      body = DoogeeFilters.grouped(shown, controls.state.sort, rows);
    } else {
      body = `<p class="muted">${esc(tr(all.length ? "noFilterResults" : "reviewsNone"))}</p>`;
    }
    const setup = (lastData.setup || []).length
      ? `<p class="muted review-setup">${esc(tr("reviewsSetupHint", { sites: lastData.setup.join(", ") }))} <button type="button" class="text-btn" data-open-settings>${esc(tr("tabSettings"))}</button></p>`
      : "";
    const failed = Object.keys(errors).length
      ? `<p class="muted">${esc(tr("reviewsSiteError"))} ${esc(Object.keys(errors).join(", "))}</p>`
      : "";
    results.innerHTML = `<section class="result-section">${body}${failed}${setup}<p class="tl-note">${esc(tr("reviewsNote"))}</p></section>`;
    results.querySelector("[data-open-settings]")?.addEventListener("click", () => document.querySelector('[data-tab="settings"]')?.click());
    results.scrollTop = 0;
  }

  function rows(items, loose) {
    return `<div class="news-list">${items
      .map((item) => {
        const initial = esc((item.source || "?").trim().charAt(0).toUpperCase());
        const meta = [item.source, item.author, item.published].filter(Boolean).map(esc).join(" · ");
        const snippet = item.text ? `<span class="review-text">${esc(item.text.length > 240 ? `${item.text.slice(0, 239)}…` : item.text)}</span>` : "";
        return `<a class="news-row${loose ? " is-loose" : ""}" href="${safeUrl(item.url)}" target="_blank" rel="noopener noreferrer">
          <span class="news-badge" aria-hidden="true">${initial}</span>
          <span class="news-text"><span class="news-title">${esc(item.title)}</span>${snippet}<span class="news-meta">${DoogeeFilters.chip(item)}${stars(item.rating)}${meta}</span></span>
          <svg class="news-open" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
        </a>`;
      })
      .join("")}</div>`;
  }

  function stars(rating) {
    if (rating === "" || rating == null || Number.isNaN(Number(rating))) return "";
    const value = Number(rating);
    const filled = Math.round(value);
    return `<span class="rating-stars" title="${esc(value)} / 5" aria-label="${esc(value)} / 5">${"★".repeat(filled)}${"☆".repeat(5 - filled)} <b>${esc(value)}</b></span>`;
  }

  function skeleton() {
    return `<div class="skeleton"><div class="news-list">${Array.from({ length: 6 }, () => '<div class="skeleton-row"></div>').join("")}</div></div>`;
  }

  function isoDate(date) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  }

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
