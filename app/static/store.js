// Shared, persisted results: the Web Search and Reviews tabs publish here, the Insights tab reads.
window.DoogeeStore = (() => {
  const KEY = "doogeeInsightsStore.v1";
  const data = { search: null, reviews: null };
  const listeners = new Set();

  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "{}");
    if (saved && typeof saved === "object") Object.assign(data, saved);
  } catch {
    /* storage unavailable or corrupt: start empty */
  }

  function persist() {
    try {
      localStorage.setItem(KEY, JSON.stringify(data));
    } catch {
      /* quota or private mode: the in-memory copy still works for this session */
    }
  }

  return {
    get: (name) => data[name] || null,
    set(name, value) {
      data[name] = value;
      persist();
      listeners.forEach((fn) => fn(name));
    },
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
  };
})();
