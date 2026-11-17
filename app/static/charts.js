// Small dependency-free SVG chart kit. Every chart is a self-contained SVG string (explicit colours and
// sizes, no CSS variables), so the same markup works on screen and when rasterised for the PDF report.
window.DoogeeCharts = (() => {
  const W = 640;
  const H = 300;
  const FONT = "Arial, Helvetica, sans-serif";
  const INK = "#1e293b";
  const MUTED = "#64748b";
  const GRID = "#e2e8f0";

  const PALETTE = ["#3b5bdb", "#e8590c", "#0ca678", "#ae3ec9", "#f59f00", "#1098ad", "#d6336c", "#74b816"];
  const SENTIMENT = { positive: "#16a34a", neutral: "#f59e0b", negative: "#ef4444" };

  const esc = (value) =>
    String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  const clip = (text, max) => (String(text).length > max ? `${String(text).slice(0, max - 1)}…` : String(text));
  const num = (n) => (Math.round(n * 10) / 10).toString();

  function frame(title, body) {
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)}" font-family="${FONT}">
<rect width="${W}" height="${H}" rx="14" fill="#ffffff"/>
<text x="20" y="28" font-size="18" font-weight="700" fill="${INK}">${esc(title)}</text>
${body}
</svg>`;
  }

  function legend(entries, x, y) {
    let cursor = x;
    return entries
      .map(({ name, color }) => {
        const label = clip(name, 18);
        const node = `<rect x="${cursor}" y="${y - 9}" width="10" height="10" rx="3" fill="${color}"/><text x="${cursor + 15}" y="${y}" font-size="13" fill="${MUTED}">${esc(label)}</text>`;
        cursor += 30 + label.length * 7.4;
        return node;
      })
      .join("");
  }

  // Donut with the total in the middle and a legend on the right.
  function donut(title, slices, centerLabel = "") {
    const data = slices.filter((s) => s.value > 0);
    const total = data.reduce((sum, s) => sum + s.value, 0);
    if (!total) return "";
    const cx = 170;
    const cy = 168;
    const radius = 95;
    const inner = 58;
    let angle = -Math.PI / 2;
    const arcs = data
      .map((slice) => {
        const sweep = (slice.value / total) * Math.PI * 2;
        if (data.length === 1) {
          return `<circle cx="${cx}" cy="${cy}" r="${(radius + inner) / 2}" fill="none" stroke="${slice.color}" stroke-width="${radius - inner}"/>`;
        }
        const a0 = angle;
        const a1 = angle + sweep;
        angle = a1;
        const large = sweep > Math.PI ? 1 : 0;
        const p = (r, a) => `${num(cx + r * Math.cos(a))} ${num(cy + r * Math.sin(a))}`;
        return `<path d="M ${p(radius, a0)} A ${radius} ${radius} 0 ${large} 1 ${p(radius, a1)} L ${p(inner, a1)} A ${inner} ${inner} 0 ${large} 0 ${p(inner, a0)} Z" fill="${slice.color}" stroke="#ffffff" stroke-width="2"/>`;
      })
      .join("");
    const rows = data
      .map((slice, index) => {
        const y = 80 + index * 26;
        const pct = Math.round((slice.value / total) * 100);
        return `<rect x="340" y="${y - 11}" width="12" height="12" rx="3" fill="${slice.color}"/><text x="360" y="${y}" font-size="13" fill="${INK}">${esc(clip(slice.label, 26))}</text><text x="620" y="${y}" font-size="13" font-weight="700" text-anchor="end" fill="${INK}">${slice.value} · ${pct}%</text>`;
      })
      .join("");
    const center = `<text x="${cx}" y="${cy + 4}" font-size="26" font-weight="700" text-anchor="middle" fill="${INK}">${total}</text><text x="${cx}" y="${cy + 22}" font-size="13" text-anchor="middle" fill="${MUTED}">${esc(centerLabel)}</text>`;
    return frame(title, arcs + center + rows);
  }

  // Vertical columns, optionally stacked, over categories (time buckets, ratings...).
  function columns(title, categories, series, { stacked = true } = {}) {
    if (!categories.length) return "";
    const totals = categories.map((_, i) => (stacked ? series.reduce((sum, s) => sum + (s.values[i] || 0), 0) : Math.max(...series.map((s) => s.values[i] || 0))));
    const peak = Math.max(...totals, 0);
    if (!peak) return "";
    const left = 44;
    const right = 20;
    const top = 62;
    const bottom = 46;
    const plotW = W - left - right;
    const plotH = H - top - bottom;
    const step = plotW / categories.length;
    const barW = Math.min(46, step * (stacked ? 0.68 : 0.8 / series.length));
    const ticks = peak < 4 ? Math.max(1, Math.ceil(peak)) : 4; // whole-number ticks for small counts
    const grid = Array.from({ length: ticks + 1 }, (_, i) => {
      const value = (peak / ticks) * i;
      const y = top + plotH - (value / peak) * plotH;
      return `<line x1="${left}" y1="${num(y)}" x2="${W - right}" y2="${num(y)}" stroke="${GRID}"/><text x="${left - 6}" y="${num(y + 4)}" font-size="12" text-anchor="end" fill="${MUTED}">${Math.round(value)}</text>`;
    }).join("");
    const labelEvery = Math.ceil(categories.length / 10);
    const bars = categories
      .map((category, i) => {
        const cx = left + step * i + step / 2;
        let y = top + plotH;
        let html = "";
        if (stacked) {
          series.forEach((s) => {
            const value = s.values[i] || 0;
            if (!value) return;
            const h = (value / peak) * plotH;
            y -= h;
            html += `<rect x="${num(cx - barW / 2)}" y="${num(y)}" width="${num(barW)}" height="${num(h)}" rx="2" fill="${s.color}"><title>${esc(s.name)}: ${value}</title></rect>`;
          });
        } else {
          series.forEach((s, k) => {
            const value = s.values[i] || 0;
            const h = (value / peak) * plotH;
            const x = cx - (barW * series.length) / 2 + k * barW;
            html += `<rect x="${num(x)}" y="${num(top + plotH - h)}" width="${num(barW - 2)}" height="${num(h)}" rx="2" fill="${s.color}"><title>${esc(s.name)}: ${value}</title></rect>`;
          });
        }
        if (totals[i]) html += `<text x="${num(cx)}" y="${num(top + plotH - (totals[i] / peak) * plotH - 5)}" font-size="12" font-weight="700" text-anchor="middle" fill="${INK}">${num(totals[i])}</text>`;
        if (i % labelEvery === 0 || (i === categories.length - 1 && i % labelEvery >= Math.ceil(labelEvery * 0.6))) {
          html += `<text x="${num(cx)}" y="${H - 22}" font-size="12" text-anchor="middle" fill="${MUTED}">${esc(clip(category, 9))}</text>`;
        }
        return html;
      })
      .join("");
    const entries = series.length > 1 ? legend(series.map((s) => ({ name: s.name, color: s.color })), 20, 48) : "";
    return frame(title, entries + grid + bars);
  }

  // Horizontal bars (rank lists: sources, channels, keywords).
  function hbars(title, items, color = PALETTE[0]) {
    const rows = items.filter((i) => i.value > 0).slice(0, 8);
    if (!rows.length) return "";
    const peak = Math.max(...rows.map((r) => r.value));
    const labelW = 150;
    const rowH = Math.min(30, (H - 70) / rows.length);
    const body = rows
      .map((row, i) => {
        const y = 52 + i * rowH;
        const width = Math.max(3, (row.value / peak) * (W - labelW - 90));
        return `<text x="${labelW - 8}" y="${num(y + rowH * 0.6)}" font-size="13.5" text-anchor="end" fill="${INK}">${esc(clip(row.label, 22))}</text><rect x="${labelW}" y="${num(y + 3)}" width="${num(width)}" height="${num(rowH - 8)}" rx="4" fill="${row.color || PALETTE[i % PALETTE.length] || color}"/><text x="${num(labelW + width + 6)}" y="${num(y + rowH * 0.6)}" font-size="13.5" font-weight="700" fill="${INK}">${esc(row.text ?? row.value)}</text>`;
      })
      .join("");
    return frame(title, body);
  }

  // One stacked horizontal bar per row (e.g. sentiment per site or per topic).
  function stackedRows(title, rows, parts) {
    const data = rows.filter((r) => parts.some((p) => (r[p.key] || 0) > 0)).slice(0, 8);
    if (!data.length) return "";
    const labelW = 150;
    const peak = Math.max(...data.map((r) => parts.reduce((sum, p) => sum + (r[p.key] || 0), 0)));
    const rowH = Math.min(30, (H - 84) / data.length);
    const body = data
      .map((row, i) => {
        const y = 62 + i * rowH;
        let x = labelW;
        const total = parts.reduce((sum, p) => sum + (row[p.key] || 0), 0);
        const segments = parts
          .map((p) => {
            const value = row[p.key] || 0;
            if (!value) return "";
            const width = (value / peak) * (W - labelW - 70);
            const node = `<rect x="${num(x)}" y="${num(y + 3)}" width="${num(width)}" height="${num(rowH - 8)}" fill="${p.color}"><title>${esc(p.name)}: ${value}</title></rect>`;
            x += width;
            return node;
          })
          .join("");
        return `<text x="${labelW - 8}" y="${num(y + rowH * 0.6)}" font-size="13.5" text-anchor="end" fill="${INK}">${esc(clip(row.label, 22))}</text>${segments}<text x="${num(x + 6)}" y="${num(y + rowH * 0.6)}" font-size="13.5" font-weight="700" fill="${INK}">${total}</text>`;
      })
      .join("");
    return frame(title, legend(parts.map((p) => ({ name: p.name, color: p.color })), 20, 48) + body);
  }

  // Line over categories (e.g. average rating per month), values may be null for gaps.
  function line(title, categories, values, { color = PALETTE[0], max, min = 0, format = (v) => num(v) } = {}) {
    const points = values.map((v, i) => (v == null ? null : { v, i })).filter(Boolean);
    if (points.length < 1) return "";
    const top = 54;
    const bottom = 46;
    const left = 44;
    const right = 24;
    const plotW = W - left - right;
    const plotH = H - top - bottom;
    const hi = max ?? Math.max(...points.map((p) => p.v));
    const range = hi - min || 1;
    const x = (i) => left + (categories.length === 1 ? plotW / 2 : (plotW * i) / (categories.length - 1));
    const y = (v) => top + plotH - ((v - min) / range) * plotH;
    const grid = Array.from({ length: 5 }, (_, k) => {
      const value = min + (range / 4) * k;
      return `<line x1="${left}" y1="${num(y(value))}" x2="${W - right}" y2="${num(y(value))}" stroke="${GRID}"/><text x="${left - 6}" y="${num(y(value) + 4)}" font-size="12" text-anchor="end" fill="${MUTED}">${esc(format(value))}</text>`;
    }).join("");
    const path = points.map((p, k) => `${k ? "L" : "M"} ${num(x(p.i))} ${num(y(p.v))}`).join(" ");
    const dots = points.map((p) => `<circle cx="${num(x(p.i))}" cy="${num(y(p.v))}" r="4" fill="${color}" stroke="#ffffff" stroke-width="2"><title>${esc(categories[p.i])}: ${esc(format(p.v))}</title></circle>`).join("");
    const labelEvery = Math.ceil(categories.length / 10);
    const labels = categories.map((c, i) => (i % labelEvery === 0 || (i === categories.length - 1 && i % labelEvery >= Math.ceil(labelEvery * 0.6)) ? `<text x="${num(x(i))}" y="${H - 22}" font-size="12" text-anchor="middle" fill="${MUTED}">${esc(clip(c, 9))}</text>` : "")).join("");
    return frame(title, `${grid}<path d="${path}" fill="none" stroke="${color}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>${dots}${labels}`);
  }

  // SVG string -> JPEG data URL (white background) for the PDF report.
  function toJpeg(svg, scale = 2) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml;charset=utf-8" }));
      const image = new Image();
      image.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = W * scale;
        canvas.height = H * scale;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        resolve(canvas.toDataURL("image/jpeg", 0.92));
      };
      image.onerror = () => {
        URL.revokeObjectURL(url);
        reject(new Error("Could not draw a chart for the PDF."));
      };
      image.src = url;
    });
  }

  return { PALETTE, SENTIMENT, donut, columns, hbars, stackedRows, line, toJpeg };
})();
