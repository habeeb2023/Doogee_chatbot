const chat = document.querySelector("#chat");
const welcome = document.querySelector("#welcome");
const form = document.querySelector("#askForm");
const input = document.querySelector("#questionInput");
const sendButton = document.querySelector("#sendButton");
const statusLine = document.querySelector("#status");
const recommendations = document.querySelector("#recommendations");
const recommendationBody = document.querySelector("#recommendationBody");
const toggleRecommendations = document.querySelector("#toggleRecommendations");
const sourcesBox = document.querySelector("#sources");
const imagesBox = document.querySelector("#images");
const confidence = document.querySelector("#confidence");
const latency = document.querySelector("#latency");
const meterFill = document.querySelector("#meterFill");
const settingsOpen = document.querySelector("#settingsOpen");
const settingsClose = document.querySelector("#settingsClose");
const settingsOverlay = document.querySelector("#settingsOverlay");
const settingsSave = document.querySelector("#settingsSave");
const settingsReset = document.querySelector("#settingsReset");
const settingModel = document.querySelector("#settingModel");
const settingCustomModel = document.querySelector("#settingCustomModel");
const settingTemperature = document.querySelector("#settingTemperature");
const temperatureValue = document.querySelector("#temperatureValue");
const settingTopP = document.querySelector("#settingTopP");
const topPValue = document.querySelector("#topPValue");
const settingRetrievalLimit = document.querySelector("#settingRetrievalLimit");
const settingContextSize = document.querySelector("#settingContextSize");
const languageSelect = document.querySelector("#languageSelect");
const settingLanguage = document.querySelector("#settingLanguage");

let recommendationsCollapsed = false;
let conversationHistory = [];
let lastProducts = [];
let assistantLanguage = DoogeeI18n.loadLanguage();
let assistantSettings = loadSettings();
let serverApiVersion = null;

applyLanguage(assistantLanguage);
applySettingsToForm();
checkServerHealth();

languageSelect?.addEventListener("change", () => {
  setLanguage(languageSelect.value);
});

settingLanguage?.addEventListener("change", () => {
  setLanguage(settingLanguage.value);
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (!question) return;

  hideWelcome();
  appendMessage("user", question);
  input.value = "";
  setLoading(true);
  showTyping();

  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        language: assistantLanguage,
        limit: 4,
        source_type: null,
        history: conversationHistory.slice(-8),
        context_products: lastProducts,
        settings: assistantSettings,
      }),
    });
    const data = await response.json();
    if (!response.ok) {
      const failure = new Error(data.message || data.error || "Request failed.");
      failure.fix = data.fix || "";
      throw failure;
    }
    removeTyping();
    appendMessage("bot", data.answer, resolveInlineImages(data));
    renderRecommendations(data.products || [], data.handler);
    renderSources(data.sources || []);
    updateConfidence(data);
    rememberTurn(question, data);
  } catch (error) {
    removeTyping();
    appendMessage("bot", `${DoogeeI18n.t("errorPrefix", assistantLanguage)} ${error.message}`);
    if (error.fix) {
      const bubbles = document.querySelectorAll(".message.bot .bubble");
      const bubble = bubbles[bubbles.length - 1];
      if (bubble) {
        const label = document.createElement("p");
        label.textContent = "To fix it, run this in a terminal:";
        const code = document.createElement("pre");
        code.textContent = error.fix;
        code.style.cssText = "background:#111;color:#eee;padding:8px 10px;border-radius:6px;overflow-x:auto;user-select:all;white-space:pre-wrap;";
        bubble.append(label, code);
      }
    }
  } finally {
    setLoading(false);
  }
});

document.querySelectorAll("[data-question]").forEach((button) => {
  button.addEventListener("click", () => {
    input.value = button.dataset.question;
    form.requestSubmit();
  });
});

settingsOpen.addEventListener("click", () => {
  applySettingsToForm();
  settingsOverlay.classList.remove("hidden");
});

settingsClose.addEventListener("click", closeSettings);
settingsOverlay.addEventListener("click", (event) => {
  if (event.target === settingsOverlay) closeSettings();
});

settingTemperature.addEventListener("input", () => {
  temperatureValue.textContent = settingTemperature.value;
});

settingTopP.addEventListener("input", () => {
  topPValue.textContent = settingTopP.value;
});

settingsSave.addEventListener("click", () => {
  assistantSettings = {
    temperature: Number(settingTemperature.value),
    top_p: Number(settingTopP.value),
    retrieval_limit: Number(settingRetrievalLimit.value),
    max_context_chars: Number(settingContextSize.value),
    language: settingLanguage ? settingLanguage.value : assistantLanguage,
    chat_model: DoogeeI18n.modelForLanguage(settingLanguage ? settingLanguage.value : assistantLanguage),
  };
  setLanguage(assistantSettings.language);
  localStorage.setItem("doogeeAssistantSettings", JSON.stringify(assistantSettings));
  statusLine.textContent = DoogeeI18n.t("statusSaved", assistantLanguage, {
    model: assistantSettings.chat_model,
    temperature: assistantSettings.temperature,
  });
  closeSettings();
});

settingsReset.addEventListener("click", () => {
  assistantSettings = defaultSettings();
  localStorage.setItem("doogeeAssistantSettings", JSON.stringify(assistantSettings));
  setLanguage(assistantSettings.language);
  applySettingsToForm();
});

toggleRecommendations.addEventListener("click", () => {
  recommendationsCollapsed = !recommendationsCollapsed;
  recommendations.classList.toggle("collapsed", recommendationsCollapsed);
  toggleRecommendations.textContent = recommendationsCollapsed
    ? DoogeeI18n.t("show", assistantLanguage)
    : DoogeeI18n.t("hide", assistantLanguage);
});

function resolveInlineImages(data) {
  const payloadImages = (data.images || []).filter(Boolean);
  const productImages = (data.products || []).map((product) => product.image).filter(Boolean);
  const sourceImages = (data.sources || []).flatMap((source) => source.images || []).filter(Boolean);

  if (data.handler === "picture" || data.show_images) {
    if (payloadImages.length) {
      return payloadImages;
    }
    if (productImages.length) {
      return productImages;
    }
    return sourceImages;
  }

  if (payloadImages.length) {
    return payloadImages;
  }
  return [];
}

async function checkServerHealth() {
  try {
    const response = await fetch("/api/health", { cache: "no-store" });
    if (!response.ok) {
      throw new Error("health check failed");
    }
    const health = await response.json();
    serverApiVersion = health.api_version || null;
    if (health.picture_routing) {
      statusLine.textContent = DoogeeI18n.t("statusConnected", assistantLanguage);
      statusLine.classList.remove("warning");
      return;
    }
    throw new Error("outdated server");
  } catch {
    statusLine.textContent = DoogeeI18n.t("statusOutdated", assistantLanguage);
    statusLine.classList.add("warning");
  }
}

function hideWelcome() {
  welcome?.classList.add("hidden");
}

function showTyping() {
  removeTyping();
  const row = document.createElement("div");
  row.className = "typing";
  row.id = "typingIndicator";
  row.innerHTML = `
    <div class="avatar">D</div>
    <div class="bubble"><span></span><span></span><span></span></div>
  `;
  chat.appendChild(row);
  chat.scrollTop = chat.scrollHeight;
}

function removeTyping() {
  document.querySelector("#typingIndicator")?.remove();
}

// Turn plain bot text into paragraphs and real <ul>/<ol> lists. Built with DOM
// nodes and textContent only, so model output can never inject HTML.
function appendInline(el, text) {
  text.split(/(\*\*[^*\n]+\*\*)/).forEach((part) => {
    if (!part) return;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      const strong = document.createElement("strong");
      strong.textContent = part.slice(2, -2);
      el.appendChild(strong);
    } else {
      el.appendChild(document.createTextNode(part));
    }
  });
}

function renderRichText(container, text) {
  const lines = String(text || "").replace(/\r\n/g, "\n").split("\n");
  const itemPattern = /^\s*(?:([-*•])|(\d+)[.)])\s+(.*)$/;
  let paragraph = [];
  let list = null;

  const flushParagraph = () => {
    if (!paragraph.length) return;
    const p = document.createElement("p");
    appendInline(p, paragraph.join("\n"));
    container.appendChild(p);
    paragraph = [];
  };
  const flushList = () => {
    if (!list) return;
    const el = document.createElement(list.ordered ? "ol" : "ul");
    el.className = "message-list";
    if (list.ordered && list.start > 1) el.start = list.start;
    list.items.forEach((item) => {
      const li = document.createElement("li");
      appendInline(li, item);
      el.appendChild(li);
    });
    container.appendChild(el);
    list = null;
  };

  lines.forEach((line) => {
    const match = line.match(itemPattern);
    if (match) {
      flushParagraph();
      const ordered = Boolean(match[2]);
      if (list && list.ordered !== ordered) flushList();
      if (!list) list = { ordered, start: ordered ? Number(match[2]) : 1, items: [] };
      list.items.push(match[3]);
    } else if (!line.trim()) {
      flushParagraph(); // a blank line keeps an open list going
    } else if (list && /^\s+\S/.test(line)) {
      list.items[list.items.length - 1] += `\n${line.trim()}`;
    } else {
      flushList();
      paragraph.push(line);
    }
  });
  flushParagraph();
  flushList();
}

function appendMessage(role, text, images = []) {
  const article = document.createElement("article");
  article.className = `message ${role}`;

  if (role === "bot") {
    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = "D";
    article.appendChild(avatar);
  }

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  if (role === "bot") {
    renderRichText(bubble, text);
  } else {
    const textNode = document.createElement("p");
    textNode.textContent = text;
    bubble.appendChild(textNode);
  }

  if (role === "bot" && images.length) {
    const gallery = document.createElement("div");
    gallery.className = "message-images";
    images.slice(0, 4).forEach((url) => {
      const img = document.createElement("img");
      img.src = url;
      img.alt = DoogeeI18n.t("productAlt", assistantLanguage);
      img.loading = "lazy";
      gallery.appendChild(img);
    });
    bubble.appendChild(gallery);
  }

  article.appendChild(bubble);
  chat.appendChild(article);
  chat.scrollTop = chat.scrollHeight;
}

function setLoading(isLoading) {
  sendButton.disabled = isLoading;
  statusLine.classList.toggle("loading", isLoading);
  statusLine.textContent = isLoading
    ? DoogeeI18n.t("statusLoading", assistantLanguage)
    : DoogeeI18n.t("statusDefault", assistantLanguage);
}

function renderRecommendations(products, handler = "") {
  recommendationBody.innerHTML = "";
  lastProducts = products || [];
  if (!products.length || handler === "picture") {
    recommendations.classList.add("hidden");
    return;
  }

  recommendations.classList.remove("hidden");
  recommendations.classList.toggle("collapsed", recommendationsCollapsed);
  toggleRecommendations.textContent = recommendationsCollapsed
    ? DoogeeI18n.t("show", assistantLanguage)
    : DoogeeI18n.t("hide", assistantLanguage);

  products.forEach((product, index) => {
    const card = document.createElement("a");
    card.className = "product-card";
    card.href = product.url;
    card.target = "_blank";
    card.rel = "noreferrer";

    const image = product.image
      ? `<img src="${escapeHtml(product.image)}" alt="${escapeHtml(shortTitle(product.title))}" loading="lazy" />`
      : "";
    const tags = (product.tags || [])
      .slice(0, 4)
      .map((tag) => `<span class="tag ${index === 0 ? "orange" : ""}">${prettyTag(tag)}</span>`)
      .join("");

    card.innerHTML = `
      <div class="thumb">${image}</div>
      <div>
        <h3>${escapeHtml(shortTitle(product.title))}</h3>
        <div class="tag-row">${tags}</div>
      </div>
    `;
    recommendationBody.appendChild(card);
  });
}

function renderSources(sources) {
  if (!sourcesBox) return;
  sourcesBox.innerHTML = "";
  if (!sources.length) return;

  sources.slice(0, 5).forEach((source) => {
    const row = document.createElement("div");
    row.className = "source";
    row.innerHTML = `<a href="${escapeHtml(source.url)}" target="_blank" rel="noreferrer">${escapeHtml(source.title)}</a>`;
    sourcesBox.appendChild(row);
  });
}

function renderImages(images) {
  if (!imagesBox) return;
  imagesBox.innerHTML = "";
  if (!images.length) return;

  images.slice(0, 4).forEach((url) => {
    const img = document.createElement("img");
    img.src = url;
    img.alt = DoogeeI18n.t("productImageAlt", assistantLanguage);
    img.loading = "lazy";
    imagesBox.appendChild(img);
  });
}

function updateConfidence(data) {
  if (!confidence || !latency || !meterFill) return;
  const sourceCount = data.sources?.length || 0;
  const score = Math.min(96, 72 + sourceCount * 5);
  confidence.textContent = `${score}%`;
  const model = data.settings?.chat_model || assistantSettings.chat_model;
  const handler = data.handler || "unknown";
  const version = data.api_version || serverApiVersion || "?";
  latency.textContent = `${(data.elapsed_ms / 1000).toFixed(1)}s · ${model} · ${handler} · ${version}`;
  meterFill.style.width = `${score}%`;
}

function closeSettings() {
  settingsOverlay.classList.add("hidden");
}

function setLanguage(lang, options = {}) {
  assistantLanguage = DoogeeI18n.normalizeLanguage(lang);
  DoogeeI18n.saveLanguage(assistantLanguage);
  applyLanguage(assistantLanguage);
  assistantSettings = {
    ...assistantSettings,
    language: assistantLanguage,
    chat_model: DoogeeI18n.modelForLanguage(assistantLanguage),
  };
  applySettingsToForm();
  if (options.persistSettings !== false) {
    localStorage.setItem("doogeeAssistantSettings", JSON.stringify(assistantSettings));
  }
}

function applyLanguage(lang) {
  DoogeeI18n.applyTranslations(lang);
  if (languageSelect) languageSelect.value = lang;
  if (settingLanguage) settingLanguage.value = lang;
  if (toggleRecommendations && !recommendations.classList.contains("hidden")) {
    toggleRecommendations.textContent = recommendationsCollapsed
      ? DoogeeI18n.t("show", lang)
      : DoogeeI18n.t("hide", lang);
  }
  if (!statusLine.classList.contains("loading") && !statusLine.classList.contains("warning")) {
    statusLine.textContent = DoogeeI18n.t("statusDefault", lang);
  }
}

function defaultSettings() {
  const language = "en";
  return {
    chat_model: DoogeeI18n.modelForLanguage(language),
    temperature: 0.2,
    top_p: 0.9,
    retrieval_limit: 3,
    max_context_chars: 500,
    language,
  };
}

function loadSettings() {
  try {
    const settings = { ...defaultSettings(), ...JSON.parse(localStorage.getItem("doogeeAssistantSettings") || "{}") };
    assistantLanguage = DoogeeI18n.normalizeLanguage(settings.language || DoogeeI18n.loadLanguage());
    settings.language = assistantLanguage;
    settings.chat_model = DoogeeI18n.modelForLanguage(assistantLanguage);
    return settings;
  } catch {
    return defaultSettings();
  }
}

function applySettingsToForm() {
  const mappedModel = DoogeeI18n.modelForLanguage(assistantLanguage);
  assistantSettings.chat_model = mappedModel;
  const knownModel = [...settingModel.options].some((option) => option.value === mappedModel);
  settingModel.value = knownModel ? mappedModel : "llama3.2";
  settingCustomModel.value = "";
  settingTemperature.value = assistantSettings.temperature;
  temperatureValue.textContent = assistantSettings.temperature;
  settingTopP.value = assistantSettings.top_p;
  topPValue.textContent = assistantSettings.top_p;
  settingRetrievalLimit.value = assistantSettings.retrieval_limit;
  settingContextSize.value = assistantSettings.max_context_chars;
  if (settingLanguage) settingLanguage.value = assistantLanguage;
}

function readSettingsFromForm() {
  const language = settingLanguage ? settingLanguage.value : assistantLanguage;
  const customModel = settingCustomModel.value.trim();
  return {
    chat_model: customModel || DoogeeI18n.modelForLanguage(language),
    temperature: Number(settingTemperature.value),
    top_p: Number(settingTopP.value),
    retrieval_limit: Number(settingRetrievalLimit.value),
    max_context_chars: Number(settingContextSize.value),
    language,
  };
}

function rememberTurn(question, data) {
  conversationHistory.push({
    role: "user",
    content: question,
  });
  conversationHistory.push({
    role: "assistant",
    content: data.answer,
    products: data.products || [],
  });
  conversationHistory = conversationHistory.slice(-10);
  if (data.products?.length) {
    lastProducts = data.products;
  }
}

function prettyTag(tag) {
  return escapeHtml(String(tag).replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase()));
}

function shortTitle(title) {
  return String(title).replace(/^DOOGEE\s+/i, "").slice(0, 64);
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
