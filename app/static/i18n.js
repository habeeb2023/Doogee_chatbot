const SUPPORTED_LANGUAGES = ["en", "zh", "de", "fr"];

const LANGUAGE_CHAT_MODELS = {
  zh: "deepseek-r1",
  en: "llama3.2",
  de: "llama3.2",
  fr: "llama3.2",
};

const DEFAULT_CHAT_MODEL = "llama3.2";

const TRANSLATIONS = {
  en: {
    pageTitle: "DOOGEE Assistant",
    logoSub: "Rugged Product Expert",
    online: "Online",
    settingsLabel: "Settings",
    welcomeTitle: "How can I help you today?",
    welcomeText:
      "Ask about rugged phones, battery life, waterproof ratings, 5G models, or get a personalized recommendation.",
    topPicks: "Top picks for you",
    hide: "Hide",
    show: "Show",
    quickBattery: "Biggest battery",
    quickOutdoor: "Outdoor use",
    quick5g: "5G phones",
    quickTravel: "Best for travel",
    quickBatteryQ: "Which Doogee phone has the biggest battery?",
    quickOutdoorQ: "Best Doogee phone for outdoor adventures?",
    quick5gQ: "Doogee phones with 5G support?",
    quickTravelQ: "Which Doogee phone is best for travel?",
    inputPlaceholder: "Ask anything about DOOGEE…",
    sendLabel: "Send",
    statusDefault: "Powered by official DOOGEE sources.",
    statusConnected: "Connected to DOOGEE assistant.",
    statusOutdated:
      "Server may be outdated — close other tabs and run .\\scripts\\restart_server.ps1, then use http://127.0.0.1:8000",
    statusLoading: "Checking DOOGEE products and preparing a thoughtful answer…",
    statusSaved: "Settings saved. Model: {model}, temperature: {temperature}.",
    errorPrefix: "I could not answer that yet.",
    settingsTitle: "Settings",
    settingsSubtitle: "Local Ollama model and answer style.",
    settingsClose: "Close settings",
    languageLabel: "Language",
    languageEn: "English",
    languageZh: "简体中文",
    languageDe: "Deutsch",
    languageFr: "Français",
    modelLabel: "LLM model",
    modelLlama: "llama3.2 — faster default",
    modelQwen7b: "qwen2.5:7b — best for Chinese",
    modelQwen3b: "qwen2.5:3b — lighter Qwen",
    modelDeepseek: "deepseek-r1 — deeper reasoning",
    customModelLabel: "Custom model name",
    customModelPlaceholder: "Optional, e.g. qwen2.5:7b",
    temperatureLabel: "Temperature",
    temperatureHint: "Lower is stricter. Higher is more creative.",
    topPLabel: "Top-p",
    retrievalLabel: "Retrieval results",
    retrieval3: "3 — faster",
    retrieval4: "4 — balanced",
    retrieval6: "6 — broader",
    retrieval8: "8 — widest",
    contextLabel: "Context size",
    context500: "Small — fastest",
    context700: "Medium",
    context1000: "Large",
    context1400: "Extra large",
    reset: "Reset",
    save: "Save",
    productAlt: "DOOGEE product",
    productImageAlt: "DOOGEE product image",
  },
  zh: {
    pageTitle: "DOOGEE 智能助手",
    logoSub: "三防产品专家",
    online: "在线",
    settingsLabel: "设置",
    welcomeTitle: "今天我能帮您什么？",
    welcomeText: "您可以咨询三防手机、电池续航、防水等级、5G 机型，或获取个性化推荐。",
    topPicks: "为您推荐",
    hide: "收起",
    show: "展开",
    quickBattery: "最大电池",
    quickOutdoor: "户外使用",
    quick5g: "5G 手机",
    quickTravel: "旅行首选",
    quickBatteryQ: "哪款 Doogee 手机电池最大？",
    quickOutdoorQ: "最适合户外探险的 Doogee 手机是哪款？",
    quick5gQ: "Doogee 有哪些支持 5G 的手机？",
    quickTravelQ: "哪款 Doogee 手机最适合旅行？",
    inputPlaceholder: "询问任何关于 DOOGEE 的问题…",
    sendLabel: "发送",
    statusDefault: "基于 DOOGEE 官方资料。",
    statusConnected: "已连接到 DOOGEE 助手。",
    statusOutdated:
      "服务器可能已过期 — 请关闭其他标签页并运行 .\\scripts\\restart_server.ps1，然后访问 http://127.0.0.1:8000",
    statusLoading: "正在查询 DOOGEE 产品并准备回答…",
    statusSaved: "设置已保存。模型：{model}，温度：{temperature}。",
    errorPrefix: "暂时无法回答这个问题。",
    settingsTitle: "设置",
    settingsSubtitle: "本地 Ollama 模型与回答风格。",
    settingsClose: "关闭设置",
    languageLabel: "语言",
    languageEn: "English",
    languageZh: "简体中文",
    languageDe: "Deutsch",
    languageFr: "Français",
    modelLabel: "LLM 模型",
    modelLlama: "llama3.2 — 更快默认",
    modelQwen7b: "qwen2.5:7b — 中文推荐",
    modelQwen3b: "qwen2.5:3b — 轻量 Qwen",
    modelDeepseek: "deepseek-r1 — 深度推理",
    customModelLabel: "自定义模型名称",
    customModelPlaceholder: "可选，例如 qwen2.5:7b",
    temperatureLabel: "温度",
    temperatureHint: "越低越严谨，越高越有创意。",
    topPLabel: "Top-p",
    retrievalLabel: "检索结果数量",
    retrieval3: "3 — 更快",
    retrieval4: "4 — 均衡",
    retrieval6: "6 — 更广",
    retrieval8: "8 — 最广",
    contextLabel: "上下文大小",
    context500: "小 — 最快",
    context700: "中",
    context1000: "大",
    context1400: "特大",
    reset: "重置",
    save: "保存",
    productAlt: "DOOGEE 产品",
    productImageAlt: "DOOGEE 产品图片",
  },
  de: {
    pageTitle: "DOOGEE Assistent",
    logoSub: "Robust-Produktexperte",
    online: "Online",
    settingsLabel: "Einstellungen",
    welcomeTitle: "Wie kann ich Ihnen heute helfen?",
    welcomeText:
      "Fragen Sie zu robusten Handys, Akkulaufzeit, Wasserschutz, 5G-Modellen oder erhalten Sie eine persönliche Empfehlung.",
    topPicks: "Top-Empfehlungen für Sie",
    hide: "Ausblenden",
    show: "Anzeigen",
    quickBattery: "Größter Akku",
    quickOutdoor: "Outdoor-Einsatz",
    quick5g: "5G-Handys",
    quickTravel: "Ideal für Reisen",
    quickBatteryQ: "Welches Doogee-Handy hat den größten Akku?",
    quickOutdoorQ: "Bestes Doogee-Handy für Outdoor-Abenteuer?",
    quick5gQ: "Welche Doogee-Handys unterstützen 5G?",
    quickTravelQ: "Welches Doogee-Handy eignet sich am besten für Reisen?",
    inputPlaceholder: "Fragen Sie alles über DOOGEE…",
    sendLabel: "Senden",
    statusDefault: "Basierend auf offiziellen DOOGEE-Quellen.",
    statusConnected: "Mit dem DOOGEE-Assistenten verbunden.",
    statusOutdated:
      "Server möglicherweise veraltet — schließen Sie andere Tabs und führen Sie .\\scripts\\restart_server.ps1 aus, dann http://127.0.0.1:8000",
    statusLoading: "DOOGEE-Produkte werden geprüft und eine Antwort vorbereitet…",
    statusSaved: "Einstellungen gespeichert. Modell: {model}, Temperatur: {temperature}.",
    errorPrefix: "Das konnte ich noch nicht beantworten.",
    settingsTitle: "Einstellungen",
    settingsSubtitle: "Lokales Ollama-Modell und Antwortstil.",
    settingsClose: "Einstellungen schließen",
    languageLabel: "Sprache",
    languageEn: "English",
    languageZh: "简体中文",
    languageDe: "Deutsch",
    languageFr: "Français",
    modelLabel: "LLM-Modell",
    modelLlama: "llama3.2 — schneller Standard",
    modelQwen7b: "qwen2.5:7b — ideal für Chinesisch",
    modelQwen3b: "qwen2.5:3b — leichtes Qwen",
    modelDeepseek: "deepseek-r1 — tiefere Analyse",
    customModelLabel: "Benutzerdefinierter Modellname",
    customModelPlaceholder: "Optional, z. B. qwen2.5:7b",
    temperatureLabel: "Temperatur",
    temperatureHint: "Niedriger = strenger. Höher = kreativer.",
    topPLabel: "Top-p",
    retrievalLabel: "Suchergebnisse",
    retrieval3: "3 — schneller",
    retrieval4: "4 — ausgewogen",
    retrieval6: "6 — breiter",
    retrieval8: "8 — am breitesten",
    contextLabel: "Kontextgröße",
    context500: "Klein — am schnellsten",
    context700: "Mittel",
    context1000: "Groß",
    context1400: "Extra groß",
    reset: "Zurücksetzen",
    save: "Speichern",
    productAlt: "DOOGEE-Produkt",
    productImageAlt: "DOOGEE-Produktbild",
  },
  fr: {
    pageTitle: "Assistant DOOGEE",
    logoSub: "Expert produits robustes",
    online: "En ligne",
    settingsLabel: "Paramètres",
    welcomeTitle: "Comment puis-je vous aider aujourd'hui ?",
    welcomeText:
      "Posez vos questions sur les téléphones robustes, l'autonomie, l'étanchéité, le 5G ou obtenez une recommandation personnalisée.",
    topPicks: "Meilleures suggestions",
    hide: "Masquer",
    show: "Afficher",
    quickBattery: "Plus grande batterie",
    quickOutdoor: "Usage outdoor",
    quick5g: "Téléphones 5G",
    quickTravel: "Idéal pour voyager",
    quickBatteryQ: "Quel téléphone Doogee a la plus grande batterie ?",
    quickOutdoorQ: "Meilleur téléphone Doogee pour l'aventure en plein air ?",
    quick5gQ: "Quels téléphones Doogee supportent la 5G ?",
    quickTravelQ: "Quel téléphone Doogee est le meilleur pour voyager ?",
    inputPlaceholder: "Posez une question sur DOOGEE…",
    sendLabel: "Envoyer",
    statusDefault: "Basé sur les sources officielles DOOGEE.",
    statusConnected: "Connecté à l'assistant DOOGEE.",
    statusOutdated:
      "Le serveur est peut-être obsolète — fermez les autres onglets et exécutez .\\scripts\\restart_server.ps1, puis http://127.0.0.1:8000",
    statusLoading: "Vérification des produits DOOGEE et préparation de la réponse…",
    statusSaved: "Paramètres enregistrés. Modèle : {model}, température : {temperature}.",
    errorPrefix: "Je n'ai pas pu répondre pour le moment.",
    settingsTitle: "Paramètres",
    settingsSubtitle: "Modèle Ollama local et style de réponse.",
    settingsClose: "Fermer les paramètres",
    languageLabel: "Langue",
    languageEn: "English",
    languageZh: "简体中文",
    languageDe: "Deutsch",
    languageFr: "Français",
    modelLabel: "Modèle LLM",
    modelLlama: "llama3.2 — plus rapide",
    modelQwen7b: "qwen2.5:7b — idéal pour le chinois",
    modelQwen3b: "qwen2.5:3b — Qwen léger",
    modelDeepseek: "deepseek-r1 — raisonnement approfondi",
    customModelLabel: "Nom de modèle personnalisé",
    customModelPlaceholder: "Optionnel, ex. qwen2.5:7b",
    temperatureLabel: "Température",
    temperatureHint: "Plus bas = plus strict. Plus haut = plus créatif.",
    topPLabel: "Top-p",
    retrievalLabel: "Résultats de recherche",
    retrieval3: "3 — plus rapide",
    retrieval4: "4 — équilibré",
    retrieval6: "6 — plus large",
    retrieval8: "8 — le plus large",
    contextLabel: "Taille du contexte",
    context500: "Petit — le plus rapide",
    context700: "Moyen",
    context1000: "Grand",
    context1400: "Très grand",
    reset: "Réinitialiser",
    save: "Enregistrer",
    productAlt: "Produit DOOGEE",
    productImageAlt: "Image produit DOOGEE",
  },
};

function modelForLanguage(lang) {
  const language = normalizeLanguage(lang);
  return LANGUAGE_CHAT_MODELS[language] || DEFAULT_CHAT_MODEL;
}

function normalizeLanguage(value) {
  return SUPPORTED_LANGUAGES.includes(value) ? value : "en";
}

function t(key, lang = "en", vars = {}) {
  const language = normalizeLanguage(lang);
  let text = TRANSLATIONS[language]?.[key] || TRANSLATIONS.en[key] || key;
  Object.entries(vars).forEach(([name, value]) => {
    text = text.replace(`{${name}}`, String(value));
  });
  return text;
}

function loadLanguage() {
  try {
    return normalizeLanguage(localStorage.getItem("doogeeAssistantLanguage") || "en");
  } catch {
    return "en";
  }
}

function saveLanguage(lang) {
  localStorage.setItem("doogeeAssistantLanguage", normalizeLanguage(lang));
}

function applyTranslations(lang) {
  const language = normalizeLanguage(lang);
  document.documentElement.lang =
    language === "zh" ? "zh-Hans" : language === "de" ? "de" : language === "fr" ? "fr" : "en";
  document.title = t("pageTitle", language);

  document.querySelectorAll("[data-i18n]").forEach((node) => {
    const key = node.dataset.i18n;
    node.textContent = t(key, language);
  });

  document.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
    const key = node.dataset.i18nPlaceholder;
    node.placeholder = t(key, language);
  });

  document.querySelectorAll("[data-i18n-question]").forEach((node) => {
    const key = node.dataset.i18nQuestion;
    node.dataset.question = t(key, language);
  });

  document.querySelectorAll("[data-i18n-label]").forEach((node) => {
    const key = node.dataset.i18nLabel;
    node.setAttribute("aria-label", t(key, language));
  });

  const languageSelect = document.querySelector("#languageSelect");
  if (languageSelect) {
    languageSelect.value = language;
  }

  return language;
}

window.DoogeeI18n = {
  SUPPORTED_LANGUAGES,
  LANGUAGE_CHAT_MODELS,
  DEFAULT_CHAT_MODEL,
  modelForLanguage,
  t,
  loadLanguage,
  saveLanguage,
  applyTranslations,
  normalizeLanguage,
};
