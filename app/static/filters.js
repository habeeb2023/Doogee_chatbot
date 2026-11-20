// Shared by the Web Search and Alerts tabs: rank results by how closely their name matches the
// keyword (best matches first, a divider, then loosely related), and filter them.
window.DoogeeFilters = (() => {
  const BEST = new Set(["exact", "all"]);
  const CHIP_KEYS = { exact: "chipExact", all: "chipAll", partial: "chipPartial", none: "chipNone" };
  const lang = () => DoogeeI18n.loadLanguage();
  const tr = (key, vars) => DoogeeI18n.t(key, lang(), vars);

  const isBest = (item) => BEST.has(item.match);

  function passesMatch(item, level) {
    if (level === "exact") return item.match === "exact";
    if (level === "all") return isBest(item);
    return true;
  }

  const sourceOf = (item) => item.channel || item.source || "";
  const dateOf = (item) => item.date || item.found_at || "";

  function plain(value) {
    return String(value ?? "")
      .normalize("NFKD")
      .replace(/[̀-ͯ]/g, "")
      .toLowerCase();
  }

  function textMatches(item, text) {
    const words = plain(text).trim().split(/\s+/).filter(Boolean);
    if (!words.length) return true;
    const haystack = plain(`${item.title} ${sourceOf(item)} ${item.text || ""} ${item.place || ""} ${item.author || ""}`);
    return words.every((word) => haystack.includes(word));
  }

  // Sort modes: "best" (score), "newest", "oldest", or "none" (keep the order given).
  function sortItems(items, mode) {
    const order = new Map(items.map((item, index) => [item, index]));
    const byDate = (direction) => (a, b) => {
      const da = dateOf(a);
      const db = dateOf(b);
      if (!da || !db) return !da && !db ? 0 : !da ? 1 : -1; // undated items go last
      return direction * da.localeCompare(db);
    };
    const compare =
      mode === "best" ? (a, b) => (b.score || 0) - (a.score || 0)
        : mode === "newest" ? byDate(-1)
          : mode === "oldest" ? byDate(1)
            : () => 0;
    return [...items].sort((a, b) => compare(a, b) || order.get(a) - order.get(b));
  }

  function partition(items, mode) {
    const sorted = sortItems(items, mode);
    return { best: sorted.filter(isBest), loose: sorted.filter((item) => !isBest(item)) };
  }

  function esc(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function chip(item) {
    const match = CHIP_KEYS[item.match] ? item.match : "none";
    return `<span class="match-chip ${match}" title="${esc(tr("matchLabel"))}: ${esc(item.score ?? 0)}/100">${esc(tr(CHIP_KEYS[match]))}</span>`;
  }

  // Best matches first, then a dividing line, then the loosely related results beneath.
  function grouped(items, mode, renderBody) {
    const { best, loose } = partition(items, mode);
    let html = "";
    if (best.length) {
      if (loose.length) {
        html += `<div class="match-subhead">${esc(tr("bestMatchesTitle"))} <span class="tag orange">${best.length}</span></div>`;
      }
      html += renderBody(best, false);
    } else if (loose.length) {
      html += `<p class="match-none">${esc(tr("looseNone"))}</p>`;
    }
    if (loose.length) {
      if (best.length) {
        html += `<div class="match-divider" role="separator"><span>${esc(tr("looseTitle"))} <span class="tag">${loose.length}</span></span><em>${esc(tr("looseHint"))}</em></div>`;
      }
      html += renderBody(loose, true);
    }
    return html;
  }

  // Same ordering as `grouped`, flattened: used for export so the file matches what is on screen.
  function ordered(items, mode) {
    const { best, loose } = partition(items, mode);
    return [...best, ...loose];
  }

  function fillSources(select, items, current) {
    const counts = new Map();
    items.forEach((item) => {
      const name = sourceOf(item);
      if (name) counts.set(name, (counts.get(name) || 0) + 1);
    });
    const entries = [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    select.innerHTML =
      `<option value="">${esc(tr("allSources"))}</option>` +
      entries.map(([name, count]) => `<option value="${esc(name)}">${esc(name)} (${count})</option>`).join("");
    const valid = current && counts.has(current) ? current : "";
    select.value = valid;
    return valid;
  }

  // The "More options" button that reveals/hides a panel of secondary controls
  // (`#<prefix>MoreToggle` opens `#<prefix>More`). Collapsed by default; the badge counts active hidden options.
  function moreMenu(prefix) {
    const toggle = document.querySelector(`#${prefix}MoreToggle`);
    const panel = document.querySelector(`#${prefix}More`);
    const badge = toggle.querySelector(".more-count");
    const setOpen = (open) => {
      panel.classList.toggle("hidden", !open);
      toggle.classList.toggle("open", open);
      toggle.setAttribute("aria-expanded", String(open));
    };
    toggle.addEventListener("click", () => setOpen(panel.classList.contains("hidden")));
    // Escape closes it again when focus is inside the panel or on the button.
    [toggle, panel].forEach((node) =>
      node.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !panel.classList.contains("hidden")) {
          setOpen(false);
          toggle.focus();
        }
      })
    );
    return {
      setCount(count) {
        badge.hidden = count === 0;
        badge.textContent = String(count);
      },
    };
  }

  // Wires one filter bar (`#<prefix>Match`, `#<prefix>Source`, `#<prefix>Sort`, `#<prefix>Text`, `#<prefix>Reset`).
  function controls(prefix, onChange, options = {}) {
    const matchSelect = document.querySelector(`#${prefix}Match`);
    const sourceSelect = document.querySelector(`#${prefix}Source`);
    const sortSelect = document.querySelector(`#${prefix}Sort`);
    const textInput = document.querySelector(`#${prefix}Text`);
    const resetButton = document.querySelector(`#${prefix}Reset`);
    const defaultSort = sortSelect ? "best" : "none";
    const defaultMatch = options.defaultMatch || "everything";
    const state = { match: defaultMatch, source: "", text: "", sort: defaultSort };
    matchSelect.value = defaultMatch;

    matchSelect.addEventListener("change", () => {
      state.match = matchSelect.value;
      onChange();
    });
    sourceSelect.addEventListener("change", () => {
      state.source = sourceSelect.value;
      onChange();
    });
    sortSelect?.addEventListener("change", () => {
      state.sort = sortSelect.value;
      onChange();
    });
    textInput.addEventListener("input", () => {
      state.text = textInput.value;
      onChange();
    });
    resetButton.addEventListener("click", () => {
      Object.assign(state, { match: defaultMatch, source: "", text: "", sort: defaultSort });
      textInput.value = "";
      if (sortSelect) sortSelect.value = defaultSort;
      sourceSelect.value = "";
      matchSelect.value = defaultMatch;
      options.onReset?.();
      onChange();
    });

    return {
      state,
      apply: (items) =>
        items.filter(
          (item) =>
            passesMatch(item, state.match) &&
            (!state.source || sourceOf(item) === state.source) &&
            textMatches(item, state.text)
        ),
      refreshSources(items) {
        state.source = fillSources(sourceSelect, items, state.source);
      },
      clearSourceAndText() {
        state.source = "";
        state.text = "";
        textInput.value = "";
      },
      isFiltering: () => state.match !== defaultMatch || Boolean(state.source) || Boolean(state.text.trim()),
    };
  }

  return { isBest, sourceOf, chip, grouped, ordered, partition, controls, moreMenu };
})();
