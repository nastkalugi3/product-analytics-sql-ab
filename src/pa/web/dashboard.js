// Draws the month charts and switches the month. All numbers, texts and tones
// arrive ready in DATA (built and tested in pa/dashboard.py); nothing is
// calculated here except pixel positions.
"use strict";
const { months: M, colors: C, high_late: HIGH } = DATA;
const $ = (s) => document.querySelector(s);
const esc = (s) =>
  String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
let sel = M.length - 1;
let metric = "gmv";

// rounded top, square baseline
const column = (x, y, w, h) => {
  const r = Math.min(4, w / 3, h);
  return h <= 0 ? "" :
    `M${x},${y + h}v${r - h}q0,${-r} ${r},${-r}h${w - 2 * r}q${r},0 ${r},${r}v${h - r}z`;
};
const svgOpen = (w, h, label, fluid) =>
  `<svg ${fluid ? 'class="fluid"' : `width="${w}" height="${h}"`}` +
  ` viewBox="0 0 ${w} ${h}" role="group" aria-label="${esc(label)}">`;
const monthGroup = (i, tip) =>
  `<g class="month" data-m="${i}" data-tip="${esc(tip)}" tabindex="0" role="button"` +
  ` aria-pressed="${i === sel}" aria-label="${esc(tip.replace(/\n/g, ", "))}">`;
const deltas = (v) =>
  [v.prev, v.year].map((d) => `<span class="delta ${d.tone}">${esc(d.text)}</span>`);

// Month columns on the dark plate; the tick is the same month a year before.
function salesChart(box) {
  const w = box.clientWidth, h = 178, top = 24, base = h - 22, slot = w / M.length;
  const bw = Math.min(26, slot * 0.6), max = Math.max(...M.map((m) => m[metric].value));
  const y = (v) => base - ((base - top) * v) / max;
  let out = svgOpen(w, h, DATA.names[metric] + " by month");
  M.forEach((m, i) => {
    const v = m[metric], x = i * slot + (slot - bw) / 2, ago = v.year_value;
    out += monthGroup(i, `${m.label}\n${DATA.names[metric]}: ${v.text}` +
      (ago == null ? "" : `\nYear before: ${v.year_text}`) + (m.note ? `\n${m.note}` : ""));
    out += `<rect class="hit" x="${i * slot}" width="${slot}" height="${h}" fill="transparent"/>`;
    out += `<path d="${column(x, y(v.value), bw, base - y(v.value))}" fill="${i === sel ? "#fff" : C.plum_light}"/>`;
    if (ago != null)
      out += `<rect x="${x - 2}" y="${y(ago) - 1}" width="${bw + 4}" height="2" fill="${C.amber}"/>`;
    if (i === sel)
      out += `<text class="lb" x="${Math.max(20, Math.min(x + bw / 2, w - 20))}" y="${y(v.value) - 7}" text-anchor="middle">${v.short}</text>`;
    else if (m.tag && w > 600 && Math.abs(i - sel) > 1)
      out += `<text class="ax" x="${x + bw / 2}" y="${y(v.value) - 7}" text-anchor="middle">${esc(m.tag)}</text>`;
    out += `<text class="ax ${i === sel ? "on" : ""}" x="${x + bw / 2}" y="${h - 5}" text-anchor="middle">${w > 600 ? m.tick : m.tick[0]}</text></g>`;
  });
  box.innerHTML = out + "</svg>";
}

// Small trend in a KPI tile: columns for counts, a line for levels.
function spark(key) {
  const w = 112, h = 48, slot = w / M.length, v = M.map((m) => m[key].value);
  const max = Math.max(...v), min = Math.min(...v), span = max - min || 1;
  let out = svgOpen(w, h, DATA.names[key] + ", trend by month", true);
  if (key === "aov" || key === "avg_review") {
    const p = v.map((d, i) => [6 + ((w - 12) * i) / Math.max(1, v.length - 1),
      h - 6 - ((h - 12) * (d - min)) / span]);
    out += `<path d="M${p.map((q) => q.join()).join("L")}" fill="none" stroke="${C.line_grey}" stroke-width="2" stroke-linejoin="round"/>`;
    out += `<circle cx="${p[sel][0]}" cy="${p[sel][1]}" r="5" fill="${C.plum}" stroke="#fff" stroke-width="2"/>`;
  } else {
    v.forEach((d, i) => {
      const bh = (h * d) / max;
      out += `<path d="${column(i * slot + 1, h - bh, slot - 2, bh)}" fill="${i !== sel ? C.grey : key === "late_share" ? C.late : C.plum}"/>`;
    });
  }
  return out + "</svg>";
}

// Two aligned panels on one time axis: late share and average review.
function linkChart(box) {
  const w = box.clientWidth, h = 330, left = 38, narrow = w < 640;
  const slot = (w - left) / M.length, X = (i) => left + slot * (i + 0.5);
  const bw = Math.min(24, slot * 0.6), P1 = [34, 152], P2 = [204, 296];
  const top = Math.ceil(Math.max(...M.map((m) => m.late_share.value)) * 10) / 10;
  const rv = M.map((m) => m.avg_review.value).filter((v) => v != null);
  const lo = Math.floor(Math.min(...rv) * 5 - 0.5) / 5, hi = Math.ceil(Math.max(...rv) * 5) / 5;
  const y1 = (v) => P1[1] - ((P1[1] - P1[0]) * v) / (top || 0.1);
  const y2 = (v) => P2[1] - ((P2[1] - P2[0]) * (v - lo)) / (hi - lo || 1);
  const grid = (y, t) =>
    `<line x1="${left}" x2="${w}" y1="${y}" y2="${y}" stroke="${C.line}"/>` +
    `<text class="ax" x="${left - 7}" y="${y + 4}" text-anchor="end">${t}</text>`;
  let out = svgOpen(w, h, "Late deliveries and average review by month");
  for (const v of [0, top / 2, top]) out += grid(y1(v), Math.round(100 * v) + "%");
  for (const v of [lo, (lo + hi) / 2, hi]) out += grid(y2(v), v.toFixed(1));
  M.forEach((m, i) => {
    if (m.late_share.value > HIGH)
      out += `<rect x="${X(i) - slot / 2 + 1}" y="26" width="${slot - 2}" height="${P2[1] - 18}" rx="6" fill="${C.late_wash}"/>`;
  });
  // after the highlight bands, so the bands do not cover the text
  out += `<text class="lb" x="${left}" y="14">Late deliveries, % of delivered</text>`;
  out += `<text class="lb" x="${left}" y="184">Average review${narrow ? "" : ", 1–5"} (axis starts at ${lo.toFixed(1)})</text>`;
  const pts = M.map((m, i) => (m.avg_review.value == null ? null : `${X(i)},${y2(m.avg_review.value)}`));
  out += `<path d="M${pts.filter(Boolean).join("L")}" fill="none" stroke="${C.plum}" stroke-width="2" stroke-linejoin="round"/>`;
  const worst = rv.indexOf(Math.min(...rv));
  M.forEach((m, i) => {
    const late = m.late_share, rev = m.avg_review, bad = late.value > HIGH;
    const col = bad ? C.late : C.plum;
    out += monthGroup(i, `${m.label}\nLate: ${late.text} (${m.late_orders} orders)\nAverage review: ${rev.text}`);
    out += `<rect class="hit" x="${X(i) - slot / 2}" y="20" width="${slot}" height="${h - 20}" fill="transparent"/>`;
    out += `<path d="${column(X(i) - bw / 2, y1(late.value), bw, P1[1] - y1(late.value))}" fill="${bad ? C.late : i === sel ? C.plum : C.grey}"/>`;
    if (rev.value != null)
      out += `<circle cx="${X(i)}" cy="${y2(rev.value)}" r="${i === sel || bad ? 6 : 4}" fill="${col}" stroke="#fff" stroke-width="2"/>`;
    if (bad) {
      out += `<text class="lb" x="${X(i)}" y="${y1(late.value) - 7}" text-anchor="middle">${narrow ? Math.round(100 * late.value) : late.text}</text>`;
      if (!narrow || i === worst)
        out += `<text class="lb" x="${X(i)}" y="${y2(rev.value) + 21}" text-anchor="middle">${rev.text}</text>`;
    }
    out += `<text class="ax ${i === sel ? "on" : ""}" x="${X(i)}" y="${h - 5}" text-anchor="middle">${narrow ? m.tick[0] : m.tick}</text></g>`;
  });
  box.innerHTML = out + "</svg>";
}

function draw() {
  const m = M[sel];
  $("#sales-lab").textContent = `${DATA.names[metric]}, ${m.label}`;
  $("#sales-val").textContent = m[metric].text;
  $("#sales-delta").innerHTML = deltas(m[metric]).join("");
  $("#late-lab").textContent = `Late deliveries, ${m.label}`;
  $("#late-val").textContent = m.late_share.text;
  $("#late-delta").innerHTML = deltas(m.late_share).join("");
  const rest = ["gmv", "orders", "aov"].filter((k) => k !== metric);
  $("#kpis").innerHTML = ["late_share", "avg_review", ...rest].map((k) => {
    const count = k === "late_share";
    const val = count ? `${m.late_orders} <small>orders</small>` : m[k].text;
    const under = count
      ? `<span class="delta">of ${m.delivered_orders} delivered</span>` : deltas(m[k])[0];
    const name = count ? "Orders delivered late" : DATA.names[k];
    return `<div class="tile kpi"><h2>${name}</h2><div class="in"><div>` +
      `<div class="val">${val}</div>${under}</div>${spark(k)}</div></div>`;
  }).join("");
  salesChart($("#sales-chart"));
  linkChart($("#link-chart"));
}

function pick(target) {
  const g = target.closest("[data-m]");
  if (!g) return false;
  const box = g.closest(".chart").id;
  sel = +g.dataset.m;
  draw();
  // the chart was redrawn, so put the keyboard focus back on the same month
  document.querySelector(`#${box} [data-m="${sel}"]`).focus({ preventScroll: true });
  return true;
}
document.querySelectorAll(".chart").forEach((box) => {
  box.addEventListener("click", (e) => pick(e.target));
  box.addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && pick(e.target)) e.preventDefault();
  });
});
$("#metric").addEventListener("click", (e) => {
  const key = e.target.dataset.metric;
  if (!key) return;
  metric = key;
  document.querySelectorAll("#metric button").forEach((b) =>
    b.setAttribute("aria-pressed", String(b === e.target)));
  draw();
});

// one tooltip for every element with data-tip: hover, tap or keyboard focus
const tip = $("#tip");
function showTip(e) {
  const t = e.target.closest && e.target.closest("[data-tip]");
  if (!t) { tip.style.opacity = 0; return; }
  tip.textContent = t.dataset.tip;
  tip.style.opacity = 1;
  const r = t.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
  const x = e.clientX || r.left + r.width / 2, y = e.clientY || r.top;
  tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, x - w / 2)) + "px";
  tip.style.top = (y - h - 14 < 8 ? y + 18 : y - h - 14) + "px";
}
["pointermove", "click", "focusin"].forEach((n) => document.addEventListener(n, showTip));
addEventListener("scroll", () => { tip.style.opacity = 0; }, { passive: true });

let width = 0; // redraw at the real width, so chart text stays readable on a phone
new ResizeObserver(() => {
  if (width !== innerWidth) { width = innerWidth; draw(); }
}).observe(document.body);
draw();
