(() => {
  const form = document.querySelector("#alertForm");
  const input = document.querySelector("#alertInput");
  const createButton = document.querySelector("#alertCreate");
  const intervalLabel = document.querySelector("#alertInterval");
  const notifyButton = document.querySelector("#alertNotify");
  const checkAllButton = document.querySelector("#alertCheckAll");
  const markAllButton = document.querySelector("#alertMarkAll");
  const exportButton = document.querySelector("#alertExport");
  const exportLabel = document.querySelector("#alertExportLabel");
  const errorBox = document.querySelector("#alertError");
  const listEl = document.querySelector("#alertList");
  const feedEl = document.querySelector("#alertFeed");
  const badge = document.querySelector("#alertsBadge");
  const mainLanguageSelect = document.querySelector("#languageSelect");

  const LOCALES = { en: "en", zh: "zh-CN", de: "de", fr: "fr" };
  const NOTIFIED_KEY = "doogeeAlertsNotifiedId";
  const SLOW_POLL_MS = 60000;
  const FAST_POLL_MS = 3000;

  const lang = () => DoogeeI18n.loadLanguage();
  const tr = (key, vars) => DoogeeI18n.t(key, lang(), vars);

  // Match level / source / text filters (shared with the Web Search tab).
  // Default to "All words": an alert only lists results whose title actually contains the keyword
  // (the search engines also return loosely related items; pick "Everything" to see those).
  const controls = DoogeeFilters.controls(
    "alert",
    () => {
      updateMoreCount();
      render();
    },
    { defaultMatch: "all" }
  );

  // Everything beyond Match and Source sits behind "More options"; its badge counts active filters there.
  const menu = DoogeeFilters.moreMenu("alert");
  function updateMoreCount() {
    menu.setCount(controls.state.text.trim() ? 1 : 0);
  }

  let alerts = [];
  let items = [];
  let intervalMinutes = 30;
  let serverChecking = [];
  let selectedId = null; // null = all alerts
  let fastPollUntil = 0;
  let pollTimer = null;
  const localChecking = new Map(); // alert id -> when the user kicked off a check

  // —— API ——
  async function api(path, body) {
    const response = await fetch(path, body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const raw = await response.text();
    let data;
    try {
      data = JSON.parse(raw);
    } catch {
      // HTML came back: the running server predates the alerts feature.
      throw new Error(response.status === 404 ? tr("searchRestart") : `HTTP ${response.status}`);
    }
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  // —— Polling ——
  async function refresh() {
    try {
      const [alertData, itemData] = await Promise.all([api("/api/alerts"), api("/api/alerts/items?limit=300")]);
      alerts = alertData.alerts;
      intervalMinutes = alertData.interval_minutes;
      serverChecking = alertData.checking || [];
      items = itemData.items;
      hideError();
      render();
      maybeNotify();
    } catch (error) {
      showError(`${tr("alertLoadError")} ${error.message}`);
    }
    schedule();
  }

  function schedule() {
    clearTimeout(pollTimer);
    const busy = serverChecking.length > 0 || Date.now() < fastPollUntil;
    pollTimer = setTimeout(refresh, busy ? FAST_POLL_MS : SLOW_POLL_MS);
  }

  function kickFastPolling() {
    fastPollUntil = Date.now() + 45000;
    clearTimeout(pollTimer);
    pollTimer = setTimeout(refresh, 1200);
  }

  // —— Actions ——
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const keyword = input.value.trim();
    if (!keyword) return;
    createButton.disabled = true;
    try {
      const { alert } = await api("/api/alerts", { keyword, language: lang() });
      input.value = "";
      localChecking.set(alert.id, Date.now());
      selectedId = alert.id;
      kickFastPolling();
      await refresh();
    } catch (error) {
      showError(error.message);
    } finally {
      createButton.disabled = false;
    }
  });

  checkAllButton.addEventListener("click", async () => {
    alerts.forEach((alert) => localChecking.set(alert.id, Date.now()));
    render();
    try {
      await api("/api/alerts/check", {});
      kickFastPolling();
    } catch (error) {
      showError(error.message);
    }
  });

  // Export exactly what the feed shows after the alert selection and filters, best matches first.
  exportButton.addEventListener("click", async () => {
    const shown = controls.apply(feedBase());
    if (!shown.length) return;
    exportButton.disabled = true;
    try {
      await DoogeeExport.download(
        fetch("/api/alerts/export", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ item_ids: DoogeeFilters.ordered(shown, "none").map((item) => item.id) }),
        }),
        "doogee-alerts.csv"
      );
    } catch (error) {
      showError(`${tr("exportFailed")} ${error.status === 404 ? tr("searchRestart") : error.message}`);
    } finally {
      exportButton.disabled = controls.apply(feedBase()).length === 0;
    }
  });

  markAllButton.addEventListener("click", async () => {
    await markSeen(selectedId === null ? {} : { alert_id: selectedId });
  });

  listEl.addEventListener("click", async (event) => {
    const actionButton = event.target.closest("[data-action]");
    const card = event.target.closest("[data-id]");
    if (!card && !event.target.closest("[data-all]")) return;
    const id = card ? Number(card.dataset.id) : null;

    if (!actionButton) {
      selectedId = id;
      render();
      return;
    }
    const alert = alerts.find((a) => a.id === id);
    try {
      if (actionButton.dataset.action === "check") {
        localChecking.set(id, Date.now());
        render();
        await api("/api/alerts/check", { id });
        kickFastPolling();
      } else if (actionButton.dataset.action === "read") {
        await markSeen({ alert_id: id });
      } else if (actionButton.dataset.action === "delete") {
        if (!window.confirm(tr("alertDeleteConfirm", { keyword: alert?.keyword ?? "" }))) return;
        await api("/api/alerts/delete", { id });
        if (selectedId === id) selectedId = null;
        await refresh();
      }
    } catch (error) {
      showError(error.message);
    }
  });

  feedEl.addEventListener("click", (event) => {
    const link = event.target.closest("a[data-item]");
    if (!link || !link.classList.contains("unread")) return;
    link.classList.remove("unread"); // opening it counts as reading it
    const id = Number(link.dataset.item);
    const item = items.find((entry) => entry.id === id);
    if (item) item.seen = true;
    fetch("/api/alerts/seen", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ item_ids: [id] }),
      keepalive: true,
    }).then(refresh, () => {});
  });

  async function markSeen(body) {
    try {
      await api("/api/alerts/seen", body);
      await refresh();
    } catch (error) {
      showError(error.message);
    }
  }

  // —— Desktop notifications ——
  const notificationsSupported = "Notification" in window;

  notifyButton.addEventListener("click", async () => {
    if (!notificationsSupported || Notification.permission !== "default") return;
    await Notification.requestPermission();
    renderNotifyButton();
  });

  function renderNotifyButton() {
    if (!notificationsSupported) {
      notifyButton.hidden = true;
      return;
    }
    const permission = Notification.permission;
    notifyButton.disabled = permission !== "default";
    notifyButton.textContent = tr(
      permission === "granted" ? "alertNotifyEnabled" : permission === "denied" ? "alertNotifyBlocked" : "alertNotifyOn"
    );
  }

  function maybeNotify() {
    const newestId = items.reduce((max, item) => Math.max(max, item.id), 0);
    let notifiedId = Number(localStorageGet(NOTIFIED_KEY));
    if (!Number.isFinite(notifiedId) || localStorageGet(NOTIFIED_KEY) === null) {
      localStorageSet(NOTIFIED_KEY, String(newestId)); // first run: do not announce existing items
      return;
    }
    const fresh = items.filter((item) => !item.seen && item.id > notifiedId).reverse();
    if (!fresh.length) return;
    localStorageSet(NOTIFIED_KEY, String(newestId));
    if (!notificationsSupported || Notification.permission !== "granted") return;

    const show = (title, body) => {
      const note = new Notification(title, { body, tag: "doogee-alert" + title });
      note.onclick = () => {
        window.focus();
        document.querySelector('.side-tab[data-tab="alerts"]')?.click();
        note.close();
      };
    };
    fresh.slice(0, 3).forEach((item) => show(tr("alertNotifTitle", { keyword: item.keyword }), item.title));
    if (fresh.length > 3) show("DOOGEE", tr("alertNotifMore", { count: fresh.length }));
  }

  // —— Rendering ——
  function render() {
    renderNotifyButton();
    intervalLabel.textContent = tr("alertEvery", { minutes: formatMinutes(intervalMinutes) });

    const unreadTotal = alerts.reduce((sum, alert) => sum + alert.new_count, 0);
    badge.hidden = unreadTotal === 0;
    badge.textContent = unreadTotal > 99 ? "99+" : String(unreadTotal);

    if (selectedId !== null && !alerts.some((alert) => alert.id === selectedId)) selectedId = null;

    if (!alerts.length) {
      listEl.innerHTML = `<p class="muted alert-empty">${esc(tr("alertEmptyAlerts"))}</p>`;
    } else {
      const allCard = `<div class="alert-card all${selectedId === null ? " active" : ""}" data-all="1">
        <button type="button" class="alert-main"><span class="alert-keyword">${esc(tr("alertAllFilter"))}</span>
        ${pill(unreadTotal)}</button></div>`;
      listEl.innerHTML = allCard + alerts.map(alertCard).join("");
    }

    const base = feedBase();
    controls.refreshSources(base); // may drop a source filter that no longer exists
    const visible = controls.apply(base);
    if (visible.length) {
      feedEl.innerHTML = DoogeeFilters.grouped(visible, "none", (list, loose) =>
        list.map((item) => feedItem(item, loose)).join("")
      );
    } else if (base.length) {
      feedEl.innerHTML = `<p class="muted">${esc(tr("noFilterResults"))}</p>`; // the filters hid everything
    } else {
      feedEl.innerHTML = alerts.length
        ? `<p class="muted">${esc(tr("alertEmptyFeed", { minutes: formatMinutes(intervalMinutes) }))}</p>`
        : "";
    }
    markAllButton.hidden = !base.some((item) => !item.seen);
    checkAllButton.disabled = !alerts.length;
    exportButton.disabled = visible.length === 0;
    exportLabel.textContent = tr("exportCsvCount", { count: visible.length });
    const scope = selectedId === null ? tr("alertAllFilter") : alerts.find((a) => a.id === selectedId)?.keyword ?? "";
    exportButton.title = `${tr("exportCsv")} — ${scope}`;
  }

  // The feed after choosing an alert card, before the match/source/text filters.
  function feedBase() {
    return items.filter((item) => selectedId === null || item.alert_id === selectedId);
  }

  function alertCard(alert) {
    const startedAt = localChecking.get(alert.id);
    const checking =
      serverChecking.includes(alert.id) || !alert.last_checked || (startedAt && Date.now() - startedAt < 4000);
    if (!checking && startedAt) localChecking.delete(alert.id);
    const meta = checking
      ? tr("alertChecking")
      : tr("alertCheckedAgo", { time: ago(alert.last_checked) });
    const warning = alert.last_error
      ? `<span class="alert-warn" title="${esc(tr("alertLastError", { error: alert.last_error }))}">!</span>`
      : "";
    return `<div class="alert-card${selectedId === alert.id ? " active" : ""}${checking ? " checking" : ""}" data-id="${alert.id}">
      <button type="button" class="alert-main">
        <span class="alert-keyword">${esc(alert.keyword)}</span>
        <span class="alert-sub">${esc(meta)}${warning}</span>
        ${pill(alert.new_count)}
      </button>
      <div class="alert-actions">
        ${iconButton("check", tr("alertCheck"), '<path d="M21 12a9 9 0 1 1-3-6.7"/><polyline points="21 3 21 9 15 9"/>')}
        ${iconButton("read", tr("alertMarkRead"), '<polyline points="20 6 9 17 4 12"/>')}
        ${iconButton("delete", tr("alertDelete"), '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/>')}
      </div>
    </div>`;
  }

  function pill(count) {
    return count > 0
      ? `<span class="pill new">${esc(tr("alertNew", { count }))}</span>`
      : `<span class="pill">${esc(tr("alertNoNew"))}</span>`;
  }

  function iconButton(action, label, path) {
    return `<button type="button" class="icon-action" data-action="${action}" title="${esc(label)}" aria-label="${esc(label)}">
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>
    </button>`;
  }

  function feedItem(item, loose) {
    const isVideo = item.kind === "video";
    const thumb =
      isVideo && item.thumbnail
        ? `<span class="feed-thumb"><img src="${safeUrl(item.thumbnail)}" alt="" loading="lazy" referrerpolicy="no-referrer" />${
            item.duration ? `<span class="duration">${esc(item.duration)}</span>` : ""
          }</span>`
        : "";
    const meta = [item.source, item.published].filter(Boolean).map(esc).join(" · ");
    return `<a class="feed-item${item.seen ? "" : " unread"}${loose ? " is-loose" : ""}" data-item="${item.id}" href="${safeUrl(item.url)}" target="_blank" rel="noopener noreferrer">
      ${thumb}
      <span class="feed-text">
        <span class="feed-top"><span class="tl-chip ${isVideo ? "video" : "news"}">${esc(tr(isVideo ? "timelineVideo" : "timelineNews"))}</span>
          <span class="feed-keyword">${esc(item.keyword)}</span>${DoogeeFilters.chip(item)}</span>
        <span class="tl-title">${esc(item.title)}</span>
        <span class="tl-meta">${meta ? meta + " · " : ""}${esc(tr("alertFound", { time: ago(item.found_at) }))}</span>
      </span>
    </a>`;
  }

  // —— Helpers ——
  function ago(iso) {
    if (!iso) return "";
    const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000);
    const rtf = new Intl.RelativeTimeFormat(LOCALES[lang()] || "en", { numeric: "auto" });
    const abs = Math.abs(seconds);
    if (abs < 45) return rtf.format(0, "second");
    if (abs < 3600) return rtf.format(Math.round(seconds / 60), "minute");
    if (abs < 86400) return rtf.format(Math.round(seconds / 3600), "hour");
    return rtf.format(Math.round(seconds / 86400), "day");
  }

  function formatMinutes(value) {
    return Number.isInteger(value) ? String(value) : value.toFixed(1);
  }

  function showError(message) {
    errorBox.textContent = message;
    errorBox.classList.remove("hidden");
  }

  function hideError() {
    errorBox.classList.add("hidden");
    errorBox.textContent = "";
  }

  function localStorageGet(key) {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }

  function localStorageSet(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch {
      /* private mode: notifications may repeat after a reload, nothing else breaks */
    }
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

  // —— Wiring ——
  document.addEventListener("doogee:tab", (event) => {
    if (event.detail === "alerts") {
      refresh();
      input.focus();
    }
  });
  mainLanguageSelect?.addEventListener("change", () => setTimeout(render, 0));
  renderNotifyButton();
  refresh(); // runs in the background from page load so the tab badge stays current
})();
