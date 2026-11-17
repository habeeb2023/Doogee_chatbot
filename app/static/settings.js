// Settings tab: which LLM each feature uses, and the review-source API keys.
(() => {
  const $ = (selector) => document.querySelector(selector);
  const lang = () => DoogeeI18n.loadLanguage();
  const tr = (key, vars) => DoogeeI18n.t(key, lang(), vars);
  const body = $("#settingsBody");
  const message = $("#settingsMsg");
  const languageSelect = $("#settingsLanguageSelect");
  const mainLanguageSelect = $("#languageSelect");
  let state = null;

  const esc = (value) =>
    String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");

  const FEATURE_KEYS = {
    chat: "setFeatureChat",
    search: "setFeatureSearch",
    reviews: "setFeatureReviews",
    alerts: "setFeatureAlerts",
    report: "setFeatureReport",
  };

  const SOURCES = [
    {
      title: "Google Places",
      help: "setHelpGoogle",
      fields: [{ key: "google_places", label: "setKeyGoogle" }],
    },
    {
      title: "Yelp Fusion",
      help: "setHelpYelp",
      fields: [{ key: "yelp", label: "setKeyYelp" }],
      location: true,
    },
    {
      title: "Reddit",
      help: "setHelpReddit",
      fields: [
        { key: "reddit_client_id", label: "setKeyRedditId" },
        { key: "reddit_client_secret", label: "setKeyRedditSecret" },
      ],
    },
  ];

  function modelOptions(current) {
    const models = [...state.available_models];
    if (current && !models.includes(current)) models.unshift(current); // keep a saved choice that is no longer installed visible
    return models;
  }

  function render() {
    const rows = Object.keys(state.features)
      .map((feature) => {
        const current = state.models[feature] || "";
        const auto = feature === "chat" ? tr("setAutoChat") : tr("setAuto", { model: state.default_model });
        const options = modelOptions(current).map((m) => `<option value="${esc(m)}"${m === current ? " selected" : ""}>${esc(m)}</option>`).join("");
        return `<label class="set-row"><span class="set-row-label">${esc(tr(FEATURE_KEYS[feature] || feature))}</span>
          <select data-model="${esc(feature)}"><option value=""${current ? "" : " selected"}>${esc(auto)}</option>${options}</select></label>`;
      })
      .join("");

    const sources = SOURCES.map((source) => {
      const fields = source.fields
        .map((field) => {
          const info = state.keys[field.key] || {};
          const placeholder = info.saved ? `${info.hint || "••••"} ${tr("setKeepHint")}` : tr("setPasteHint");
          return `<label class="set-field"><span>${esc(tr(field.label))}</span>
            <span class="set-key"><input type="password" autocomplete="off" spellcheck="false" data-key="${field.key}" placeholder="${esc(placeholder)}" />
            <em class="set-badge ${info.saved ? "saved" : ""}">${esc(tr(info.saved ? "setSaved" : "setNotSet"))}</em>
            ${info.saved ? `<button type="button" class="text-btn" data-clear="${field.key}">${esc(tr("setRemove"))}</button>` : ""}</span></label>`;
        })
        .join("");
      const location = source.location
        ? `<label class="set-field"><span>${esc(tr("setYelpLocation"))}</span><input type="text" id="setYelpLocation" value="${esc(state.yelp_location)}" maxlength="120" /></label>`
        : "";
      return `<div class="set-card"><h3>${esc(source.title)}</h3><p class="muted">${esc(tr(source.help))}</p>${fields}${location}</div>`;
    }).join("");

    const ollama = state.ollama_error ? `<p class="search-error">${esc(state.ollama_error)}</p>` : "";
    body.innerHTML = `
      <section class="set-section"><div class="section-head"><h2>${esc(tr("setModelsTitle"))}</h2></div>
        <p class="muted">${esc(tr("setModelsHint"))}</p>${ollama}<div class="set-rows">${rows}</div></section>
      <section class="set-section"><div class="section-head"><h2>${esc(tr("setKeysTitle"))}</h2></div>
        <p class="muted">${esc(tr("setKeysHint"))}</p><div class="set-cards">${sources}</div></section>
      <div class="set-actions"><button type="button" id="setSave" class="search-submit">${esc(tr("setSave"))}</button></div>`;

    body.querySelectorAll("[data-clear]").forEach((button) =>
      button.addEventListener("click", () => save({ clear_keys: [button.dataset.clear] }, tr("setRemoved")))
    );
    $("#setSave").addEventListener("click", () => {
      const models = {};
      body.querySelectorAll("[data-model]").forEach((select) => (models[select.dataset.model] = select.value));
      const keys = {};
      body.querySelectorAll("[data-key]").forEach((field) => {
        if (field.value.trim()) keys[field.dataset.key] = field.value.trim();
      });
      const payload = { models, keys };
      const location = $("#setYelpLocation");
      if (location) payload.yelp_location = location.value;
      save(payload, tr("setSavedMsg"));
    });
  }

  function say(text, kind = "") {
    message.textContent = text;
    message.className = `ins-msg${kind ? ` ${kind}` : ""}`;
  }

  async function load() {
    say("");
    try {
      const response = await fetch("/api/settings");
      const raw = await response.text();
      let data;
      try {
        data = JSON.parse(raw);
      } catch {
        throw new Error(response.status === 404 ? tr("searchRestart") : `HTTP ${response.status}`);
      }
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      state = data;
      render();
    } catch (error) {
      say(`${tr("setLoadFailed")} ${error.message}`, "error");
    }
  }

  async function save(payload, okMessage) {
    say(tr("setSaving"));
    try {
      const response = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      state = data;
      render();
      say(okMessage, "ok");
    } catch (error) {
      say(`${tr("setSaveFailed")} ${error.message}`, "error");
    }
  }

  languageSelect?.addEventListener("change", () => {
    if (!mainLanguageSelect) return;
    mainLanguageSelect.value = languageSelect.value;
    mainLanguageSelect.dispatchEvent(new Event("change"));
  });
  mainLanguageSelect?.addEventListener("change", () =>
    setTimeout(() => {
      if (languageSelect) languageSelect.value = lang();
      if (state) render();
    }, 0)
  );
  document.addEventListener("doogee:tab", (event) => {
    if (event.detail !== "settings") return;
    if (languageSelect) languageSelect.value = lang();
    load();
  });
})();
