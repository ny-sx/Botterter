// The charts, drawn as SVG at the width they have on the screen. Each shows one series, so none needs a legend; a
// finger, the mouse or the arrow keys read single values, and the same figures are in the table below each chart. Blue
// is a profit and red a loss, as everywhere; a running total has the colour of where it stands now.
import {fold, h, num, pnl, s, short, table} from "./ui.js";

const AXIS = 22;                                      // the band of the labels below a plot
const TOP = 26;                                       // room for the figure at the end of a line
let fades = 0;

/** Round steps from below lo to above hi, about n of them. */
function ticks(lo, hi, n) {
  const raw = (hi - lo) / n || 1;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((k) => k >= raw * 0.999);
  const out = [];
  for (let k = Math.floor(lo / step + 1e-6); ; k += 1) {
    out.push(k * step || 0);
    if (k * step >= hi - step * 1e-6) return out;
  }
}

/** One chart: draw(width, tip) gives the SVG; it is drawn again when the width changes (rotated, resized). */
function figure(id, {title, note, draw, head, rows, numeric}) {
  const plot = h("div", {class: "plot"});
  const tip = h("div", {class: "tip", hidden: true});
  let width = 0;
  new ResizeObserver(([e]) => {
    const w = Math.round(e.contentRect.width);
    if (!w || w === width) return;
    width = w;
    tip.hidden = true;
    plot.replaceChildren(draw(w, tip), tip);
  }).observe(plot);
  const body = () => {
    const box = table(head, rows(), numeric);
    box.classList.add("tall");
    return box;
  };
  return h("figure", {class: "chart"}, h("figcaption", {}, title, note && h("small", {}, note)), plot,
    fold(`table:${id}`, "表で見る", body));
}

/** The tooltip beside x, inside the plot: the value first, then what it belongs to. */
function place(tip, x, width, lines) {
  tip.replaceChildren(...lines.map((l, i) => h(i ? "span" : "b", {}, l)));
  tip.hidden = false;
  const w = tip.offsetWidth;
  tip.style.left = `${Math.max(0, Math.min(width - w, x + 12 + w > width ? x - 12 - w : x + 12))}px`;
}

/** Reading single values: the nearest of n marks under the pointer, or by the arrow keys. */
function reader(svg, n, nearest, show, hide) {
  let at = n - 1;
  let timer = 0;
  const read = (i) => {
    clearTimeout(timer);
    at = i;
    svg.classList.add("reading");
    show(i);
  };
  const stop = () => {
    svg.classList.remove("reading");
    hide();
  };
  const point = (e) => read(nearest(e.clientX - svg.getBoundingClientRect().left));
  svg.addEventListener("pointermove", point);
  svg.addEventListener("pointerdown", point);
  svg.addEventListener("pointercancel", stop);         // the finger scrolls the page
  svg.addEventListener("pointerleave", (e) => {
    clearTimeout(timer);
    if (e.pointerType === "touch") timer = setTimeout(stop, 4000);     // it lay on the value until now
    else stop();
  });
  svg.addEventListener("focus", () => { if (svg.matches(":focus-visible")) read(at); });
  svg.addEventListener("blur", stop);
  svg.addEventListener("keydown", (e) => {
    const step = {ArrowLeft: -1, ArrowRight: 1, Home: -n, End: n}[e.key];
    if (!step) return;
    e.preventDefault();
    read(Math.max(0, Math.min(n - 1, at + step)));
  });
}

function frame(width, height, label, lo, hi) {
  const marks = ticks(lo, hi, 4);
  let [y0, y1] = [marks[0], marks.at(-1)];
  const tiny = 0.15 * (marks[1] - marks[0]);          // not a whole empty step for a small dip below 0, or above it
  if (lo < 0 && -lo < tiny) {
    marks.shift();
    y0 = lo;
  }
  if (hi > 0 && hi < tiny) {
    marks.pop();
    y1 = hi;
  }
  const left = Math.max(...marks.map((v) => short(v).length)) * 6.6 + 10;
  const y = (v) => TOP + (height - TOP - AXIS) * (1 - (v - y0) / (y1 - y0 || 1));
  const svg = s("svg", {width, height, viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": label,
    tabindex: "0"},
    marks.map((v) => [s("line", {x1: left, x2: width, y1: y(v), y2: y(v), class: v === 0 ? "base" : "grid"}),
      s("text", {x: left - 6, y: y(v) + 4, class: "tick", "text-anchor": "end"}, short(v))]));
  return {svg, left, y};
}

const YM = (d) => `${String(d.getUTCFullYear()).slice(2)}/${d.getUTCMonth() + 1}`;
const MD = (d) => `${d.getUTCMonth() + 1}/${d.getUTCDate()}`;

/** Days for the labels of a time axis: the firsts of months, or single days when the span is short. */
function dates(from, to, room) {
  const span = (to - from) / 864e5;
  const out = [];
  if (span < 75) {
    const step = Math.max(1, Math.ceil(span / Math.max(1, room)));
    for (let t = from; t <= to; t += step * 864e5) out.push([t, MD(new Date(t))]);
    return out;
  }
  const step = [1, 2, 3, 4, 6, 12, 24].find((k) => span / 30.4 / k <= room) ?? 24;
  const d = new Date(from);
  for (let m = d.getUTCFullYear() * 12 + d.getUTCMonth() + 1; ; m += 1) {
    const t = Date.UTC(Math.floor(m / 12), m % 12, 1);
    if (t > to) return out;
    if (m % step === 0) out.push([t, YM(new Date(t))]);
  }
}

/** A running total by day. points: [day, JPY, R]; band: {from, text} shades the days from there on. */
export function curve(id, {title, note, points, band}) {
  if (points.length < 2) return null;
  const at = points.map((p) => Date.parse(p[0]));
  const values = points.map((p) => p[1]);
  const [lo, hi] = [Math.min(0, ...values), Math.max(0, ...values)];
  const draw = (width, tip) => {
    const height = width > 600 ? 260 : 200;
    const {svg, left, y} = frame(width, height, `${title}。最後は ${num(values.at(-1), 0, true)} 円`, lo, hi);
    const right = width - 6;
    const x = (t) => left + 4 + (right - left - 4) * (t - at[0]) / (at.at(-1) - at[0]);
    const line = points.map((p, i) => `${i ? "L" : "M"}${x(at[i]).toFixed(1)} ${y(values[i]).toFixed(1)}`).join("");
    const end = y(values.at(-1));
    // the figure stands above the last part of the line, or below its end when the line comes down from far above
    const edge = right - 90;
    const way = points.map((_, i) => [x(at[i]), y(values[i])]);
    const first = way.findIndex(([px]) => px >= edge);
    const seen = way.slice(first).map((p) => p[1]);
    if (first > 0) {
      const [[ax, ay], [bx, by]] = way.slice(first - 1, first + 1);
      seen.push(ay + (by - ay) * (edge - ax) / (bx - ax));
    }
    const [near, deep] = [Math.min(...seen), Math.max(...seen)];
    const figureAt = near < end - 40 && deep <= end + 6 && end + 22 < height - AXIS ? end + 20 : near - 10;
    const from = band && Date.parse(band.from);
    if (band && from < at.at(-1)) {
      const bx = Math.max(left, x(from));
      svg.prepend(s("rect", {x: bx, y: TOP, width: right - bx, height: height - TOP - AXIS, class: "band"}));
      // its name stands away from the end of the line and the figure there
      const by = figureAt < height / 2 ? height - AXIS - 6 : TOP + 12;
      if (right - bx > 80) svg.append(s("text", {x: bx + 5, y: by, class: "tick"}, band.text));
    }
    let free = -Infinity;
    for (const [t, text] of dates(at[0], at.at(-1), (right - left) / 58)) {
      const px = Math.min(right - 14, Math.max(left + 14, x(t)));
      if (px - free < 44) continue;
      free = px;
      svg.append(s("text", {x: px, y: height - 5, class: "tick", "text-anchor": "middle"}, text));
    }
    svg.classList.add(values.at(-1) < 0 ? "neg" : "pos");
    const fade = `fade${fades += 1}`;
    const [far, zero] = [values.at(-1) < 0 ? y(lo) : y(hi), y(0)];
    const ground = `L${x(at.at(-1)).toFixed(1)} ${zero}L${x(at[0]).toFixed(1)} ${zero}Z`;
    svg.append(
      s("linearGradient", {id: fade, gradientUnits: "userSpaceOnUse", x1: 0, x2: 0, y1: far, y2: zero},
        s("stop", {offset: 0, class: "fade"}), s("stop", {offset: 1, class: "fade none"})),
      s("path", {d: line + ground, fill: `url(#${fade})`}),
      s("path", {d: line, class: "line"}),
      s("circle", {cx: x(at.at(-1)), cy: end, r: 4, class: "mark"}),
      s("text", {x: right, y: figureAt, class: "end", "text-anchor": "end"},
        `${num(values.at(-1), 0, true)} 円`));
    const cross = s("line", {y1: TOP, y2: height - AXIS, class: "cross", visibility: "hidden"});
    const dot = s("circle", {r: 4, class: "mark", visibility: "hidden"});
    svg.append(cross, dot);
    const show = (i) => {
      for (const el of [cross, dot]) el.setAttribute("visibility", "visible");
      cross.setAttribute("x1", x(at[i]));
      cross.setAttribute("x2", x(at[i]));
      dot.setAttribute("cx", x(at[i]));
      dot.setAttribute("cy", y(values[i]));
      const p = points[i];
      place(tip, x(at[i]), width, [`${num(p[1], 0, true)} 円`, `${num(p[2], 1, true)} R`, p[0].replaceAll("-", "/")]);
    };
    const nearest = (px) => at.reduce((best, t, i) => Math.abs(x(t) - px) < Math.abs(x(at[best]) - px) ? i : best, 0);
    reader(svg, points.length, nearest, show, () => {
      tip.hidden = true;
      for (const el of [cross, dot]) el.setAttribute("visibility", "hidden");
    });
    return svg;
  };
  return figure(id, {title, note, draw, head: ["日", "累計", "R"], numeric: [1, 2],
    rows: () => points.toReversed().map((p) => [p[0].replaceAll("-", "/"), pnl(p[1]), pnl(p[2], "R")])});
}

/** A column with a round end at the value and a square foot on the zero line. */
function column(x, w, y0, y1) {
  const r = Math.min(4, w / 2, Math.abs(y1 - y0));
  const d = y1 < y0 ? 1 : -1;
  const far = x + w;
  return `M${x} ${y0}V${y1 + d * r}Q${x} ${y1} ${x + r} ${y1}H${far - r}Q${far} ${y1} ${far} ${y1 + d * r}V${y0}Z`;
}

/** Profits and losses side by side. items: {label, value, r, trades, pale, long}; long: the label of the tooltip and
 *  the table. */
export function columns(id, {title, note, items, head = "期間"}) {
  if (!items.length) return null;
  const values = items.map((i) => i.value);
  const [lo, hi] = [Math.min(0, ...values), Math.max(0, ...values)];
  const inR = items.some((i) => i.r !== undefined);
  const cells = (name, value, r, trades) => inR ? [name, value, r, trades] : [name, value, trades];
  const draw = (width, tip) => {
    const height = width > 600 ? 230 : 180;
    const {svg, left, y} = frame(width, height, `${title}（${items.length} 本の棒）`, lo, hi === lo ? 1 : hi);
    const slot = (width - left) / items.length;
    const w = Math.max(1, Math.min(18, slot - 2));
    const mid = (i) => left + slot * (i + 0.5);
    const every = Math.ceil(46 / slot);
    const bars = items.map((d, i) => s("path", {d: column(mid(i) - w / 2, w, y(0), y(d.value)),
      class: `bar ${d.value < 0 ? "neg" : "pos"}${d.pale ? " pale" : ""}`}));
    svg.append(...bars, ...items.map((d, i) => (items.length - 1 - i) % every ? "" :
      s("text", {x: Math.min(width - 16, mid(i)), y: height - 5, class: "tick", "text-anchor": "middle"},
        d.label)).filter(Boolean));
    const show = (i) => {
      bars.forEach((b, k) => b.classList.toggle("dim", k !== i));
      const d = items[i];
      place(tip, mid(i), width, [`${num(d.value, 0, true)} 円`,
        `${inR ? `${num(d.r, 1, true)} R・` : ""}${num(d.trades)} 回`, d.long ?? d.label]);
    };
    const nearest = (px) => Math.max(0, Math.min(items.length - 1, Math.floor((px - left) / slot)));
    reader(svg, items.length, nearest, show, () => {
      tip.hidden = true;
      bars.forEach((b) => b.classList.remove("dim"));
    });
    return svg;
  };
  return figure(id, {title, note, draw, head: cells(head, "損益", "R", "取引"), numeric: [1, 2, 3],
    rows: () => items.toReversed().map((i) => cells(i.long ?? i.label, pnl(i.value), pnl(i.r, "R"), num(i.trades)))});
}
