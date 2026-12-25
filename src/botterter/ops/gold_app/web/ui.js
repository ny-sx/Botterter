// The building blocks of the pages: elements, icons, numbers and times in Japanese, Markdown.
//
// Every text goes into the page as a text node. Nothing in this app turns a string into HTML: 日報 and reviews are
// written by an AI that has also read web pages.

const SVG = "http://www.w3.org/2000/svg";

function fill(el, attrs, children) {
  for (const [k, v] of Object.entries(attrs ?? {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value" || k === "checked") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false && c !== ""));
  return el;
}

export const h = (tag, attrs, ...children) => fill(document.createElement(tag), attrs, children);
export const s = (tag, attrs, ...children) => fill(document.createElementNS(SVG, tag), attrs, children);

const ICONS = {
  live: "M3 12h4l2.5-7 5 14 2.5-7h4",
  modules: "M12 3.5 3.5 8l8.5 4.5L20.5 8zM4 12.3l8 4.3 8-4.3M4 16.4l8 4.3 8-4.3",
  reports: "M6 3.5h8l4 4v13H6zM14 3.5v4h4M9 12h6M9 15.5h6",
  results: "M4 20h16M7 20v-7M12 20V5M17 20V10",
  inbox: "M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15zM10 21a2.2 2.2 0 0 0 4 0",
  settings: "M4 7h9M19 7h1M4 17h1M11 17h9M13 7a3 3 0 1 0 6 0 3 3 0 0 0-6 0M5 17a3 3 0 1 0 6 0 3 3 0 0 0-6 0",
  back: "M15 5l-7 7 7 7",
  refresh: "M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 3.5v4h-4",
};
export const icon = (name) => s("svg", {viewBox: "0 0 24 24", class: "icon", "aria-hidden": "true"},
  s("path", {d: ICONS[name]}));

// ---------------------------------------------------------------- numbers (never "-0")
const FORMATS = [0, 1, 2].map((n) => new Intl.NumberFormat("ja-JP", {minimumFractionDigits: n,
  maximumFractionDigits: n}));
const none = (v) => v === null || v === undefined;

export function num(v, digits = 0, sign = false) {
  if (none(v)) return "—";
  const x = Math.round(v * 10 ** digits) / 10 ** digits || 0;
  return (sign && x > 0 ? "+" : "") + FORMATS[digits].format(x);
}
export const yen = (v) => none(v) ? "—" : `${num(v)} 円`;
export const percent = (v, digits = 0) => none(v) ? "—" : `${num(v * 100, digits)}%`;

/** A profit or loss: signed, and coloured like in the MT5 app (blue plus, red minus). */
export function pnl(v, unit = "円", tag = "span") {
  const digits = unit === "円" ? 0 : unit === "%" ? 2 : 1;
  const x = none(v) ? 0 : Math.round(v * 10 ** digits);
  return h(tag, {class: x > 0 ? "plus" : x < 0 ? "minus" : "zero"},
    none(v) ? "—" : `${num(v, digits, true)}${unit === "%" ? "" : " "}${unit}`);
}

/** An amount for an axis: 12万, 5,000. */
export const short = (v) => Math.abs(v) >= 10000 ? `${num(v / 10000, v % 10000 ? 1 : 0)}万` : num(v);

// ---------------------------------------------------------------- times: always Japan's
const format = (o) => new Intl.DateTimeFormat("ja-JP", {timeZone: "Asia/Tokyo", ...o});
const CLOCK = format({hour: "2-digit", minute: "2-digit", hourCycle: "h23"});
const DAY = format({month: "numeric", day: "numeric"});
const WEEKDAY = format({weekday: "short"});
const SERVER_DAY = format({timeZone: "UTC", month: "numeric", day: "numeric"});
const SERVER_WEEKDAY = format({timeZone: "UTC", weekday: "short"});

export const clock = (ts) => CLOCK.format(ts * 1000);
export const day = (ts) => `${DAY.format(ts * 1000)}（${WEEKDAY.format(ts * 1000)}）`;
export const stamp = (ts) => none(ts) ? "—" : `${DAY.format(ts * 1000)} ${clock(ts)}`;
/** A day of the trade server ("2026-12-16"): 12/16（水）. */
export const serverDay = (iso) => `${SERVER_DAY.format(Date.parse(iso))}（${SERVER_WEEKDAY.format(Date.parse(iso))}）`;
export const isoDay = (iso) => iso ? iso.replaceAll("-", "/").replace(/\/0/g, "/") : "—";

export function ago(ts, now = Date.now() / 1000) {
  if (none(ts)) return "—";
  const m = Math.max(0, Math.round((now - ts) / 60));
  if (now - ts < -90) return `${stamp(ts)}`;
  return m < 1 ? "たった今" : m < 60 ? `${m} 分前` : m < 48 * 60 ? `${Math.floor(m / 60)} 時間前` : `${Math.floor(m / 1440)} 日前`;
}

// ---------------------------------------------------------------- pieces of a page
export const card = (title, ...children) => h("section", {class: "card"}, title && h("h2", {}, title), ...children);
export const chip = (text, kind = "") => h("span", {class: `chip ${kind}`}, text);
export const empty = (text) => h("p", {class: "empty"}, text);
export const small = (...children) => h("p", {class: "small"}, ...children);

/** What a button does: it waits meanwhile, and says why when it did not work. */
export const press = (f) => async (e) => {
  const button = e.currentTarget;
  button.disabled = true;
  try {
    await f(button);
  } catch (err) {
    alert(err.message);
  }
  button.disabled = false;
};

/** Figures side by side. rows: [name, value, a second value]. */
export const tiles = (rows) => h("dl", {class: "tiles"}, rows.map(([name, value, second]) =>
  h("div", {}, h("dt", {}, name), h("dd", {}, value), second && h("dd", {class: "sub"}, second))));

const opened = new Map();
/** A section that opens on a tap, and stays as it was left when the page is drawn again. */
export function fold(id, title, body, open = false) {
  const inside = h("div", {class: "fold-body"});
  const put = () => { if (!inside.firstChild) inside.append(...[body()].flat()); };
  const box = h("details", {class: "fold", open: opened.get(id) ?? open,
    ontoggle: () => { opened.set(id, box.open); if (box.open) put(); }}, h("summary", {}, title), inside);
  if (box.open) put();
  return box;
}

/** rows: arrays of cells; numeric: the columns that hold numbers. */
export function table(head, rows, numeric = []) {
  const cell = (tag) => (c, i) =>
    h(tag, {class: numeric.includes(i) ? "n" : null, scope: tag === "th" ? "col" : null}, c);
  return h("div", {class: "scroll", tabindex: "0", role: "region", "aria-label": "表"},
    h("table", {}, h("thead", {}, h("tr", {}, head.map(cell("th")))),
      h("tbody", {}, rows.map((r) => h("tr", {}, r.map(cell("td")))))));
}

/** The first n of many, with a button for the rest; all of them once it was pressed. */
export function more(id, items, n, draw) {
  const key = `more:${id}`;
  const box = h("div", {}, draw(opened.get(key) ? items : items.slice(0, n)));
  if (items.length > n && !opened.get(key)) {
    const all = () => {
      opened.set(key, true);
      box.replaceChildren(draw(items));
    };
    box.append(h("button", {class: "quiet", onclick: all}, `ほか ${items.length - n} 件を表示`));
  }
  return box;
}

const LEVEL = {good: "", low: "残り半分以下", critical: "残りわずか"};
const share = (part, whole) => whole > 0 ? Math.min(1, Math.max(0, part / whole)) : 0;
export const scarce = (left, whole) => share(left, whole) <= 0.2;

/** What is left of a limit: full = nothing lost. */
export function meter(name, left, whole, text) {
  const part = share(left, whole);
  const level = part > 0.5 ? "good" : scarce(left, whole) ? "critical" : "low";
  const bar = h("i", {});
  bar.style.width = `${(part * 100).toFixed(1)}%`;
  return h("div", {class: `meter ${level}`},
    h("div", {class: "meter-row"}, h("span", {}, name),
      h("span", {}, level !== "good" && h("em", {}, `⚠ ${left > 0 ? LEVEL[level] : "上限です"}`), text)),
    h("div", {class: "track", role: "meter", "aria-label": `${name}、残り`, "aria-valuemin": 0, "aria-valuemax": 100,
      "aria-valuenow": Math.round(part * 100)}, bar));
}

/** Towards a target: the bar is full when it is reached. */
export function progress(name, have, need, text) {
  const part = need > 0 ? share(have, need) : 1;
  const bar = h("i", {});
  bar.style.width = `${(part * 100).toFixed(1)}%`;
  return h("div", {class: "meter goal"},
    h("div", {class: "meter-row"}, h("span", {}, name),
      h("span", {}, part >= 1 && h("em", {class: "done"}, "✓ 達成"), text)),
    h("div", {class: "track", role: "progressbar", "aria-label": name, "aria-valuemin": 0, "aria-valuemax": 100,
      "aria-valuenow": Math.round(part * 100)}, bar));
}

// ---------------------------------------------------------------- Markdown: that of the 日報 and of the Discord posts
const INLINE = /`([^`]+)`|\*\*(.+?)\*\*|<t:(\d+)(?::\w)?>|\[([^\]]+)\]\((https?:[^)\s]+)\)/g;
const MODULE = /^gold_[a-z0-9_]+(@[0-9a-f]{6,})?$/;

export const code = (t) => MODULE.test(t) ? h("a", {class: "mod", href: `#/module/${t}`}, t) : h("code", {}, t);

export function inline(text) {
  const out = [];
  let at = 0;
  for (const m of String(text ?? "").matchAll(INLINE)) {
    out.push(text.slice(at, m.index));
    if (m[1] !== undefined) out.push(code(m[1]));
    else if (m[2] !== undefined) out.push(h("strong", {}, inline(m[2])));
    else if (m[3] !== undefined) out.push(ago(Number(m[3])));
    else out.push(`${m[4]}（${m[5]}）`);              // an address stays text: the app opens nothing outside itself
    at = m.index + m[0].length;
  }
  out.push(String(text ?? "").slice(at));
  return out;
}

const ITEM = /^(\s*)(?:[-*•]\s+|・\s*|(\d+)[.)]\s+)(\S.*)$/;
const HEAD = /^(#{1,6})\s+(.*)$/;
const RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const SPECIAL = /^\s*```|^#{1,6}\s|^-#\s|^>|^\s*\|/;
const cells = (line) => line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

/** The lines of a list, from `at` on: nested by their indent, a deeper line without a marker goes on with its item. */
function list(lines, at) {
  const root = {indent: -1, el: null, last: null};
  const stack = [];
  while (at < lines.length && lines[at].trim()) {
    const m = lines[at].match(ITEM);
    if (!m) {
      if (!/^\s{2,}/.test(lines[at]) || !stack.length) break;
      stack.at(-1).last.append(h("br"), ...inline(lines[at].trim()));
      at += 1;
      continue;
    }
    const indent = m[1].replaceAll("\t", "    ").length;
    while (stack.length && indent < stack.at(-1).indent) stack.pop();
    if (!stack.length || indent > stack.at(-1).indent) {
      const el = h(m[2] ? "ol" : "ul", {start: m[2] && m[2] !== "1" ? m[2] : null});
      if (stack.length) stack.at(-1).last.append(el);
      else if (root.el) break;                        // a list that begins further left is a new one
      else root.el = el;
      stack.push({indent, el, last: null});
    }
    const li = h("li", {}, inline(m[3]));
    stack.at(-1).el.append(li);
    stack.at(-1).last = li;
    at += 1;
  }
  return [root.el, at];
}

export function md(text) {
  const lines = String(text ?? "").replaceAll("\r", "").split("\n");
  const out = h("div", {class: "md"});
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const head = line.match(HEAD);
    if (!line.trim()) {
      i += 1;
    } else if (/^\s*```/.test(line)) {
      const end = lines.findIndex((l, k) => k > i && /^\s*```/.test(l));
      const last = end < 0 ? lines.length : end;
      out.append(h("pre", {tabindex: "0"}, lines.slice(i + 1, last).join("\n")));
      i = last + 1;
    } else if (line.includes("|") && RULE.test(lines[i + 1] ?? "") && lines[i + 1].includes("|")) {
      const right = cells(lines[i + 1]).map((c, k) => c.endsWith(":") ? k : -1);
      let end = i + 2;
      while (end < lines.length && lines[end].trim().startsWith("|")) end += 1;
      out.append(table(cells(line).map(inline), lines.slice(i + 2, end).map((l) => cells(l).map(inline)), right));
      i = end;
    } else if (head) {
      out.append(h(`h${Math.min(6, head[1].length + 1)}`, {}, inline(head[2])));
      i += 1;
    } else if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
      out.append(h("hr"));
      i += 1;
    } else if (line.startsWith("-# ") || /^_[^_].*_\s*$/.test(line)) {
      out.append(h("p", {class: "small"}, inline(line.replace(/^-# |^_|_\s*$/g, ""))));
      i += 1;
    } else if (line.startsWith(">")) {
      const from = i;
      while (i < lines.length && lines[i].startsWith(">")) i += 1;
      out.append(h("blockquote", {}, md(lines.slice(from, i).map((l) => l.replace(/^>\s?/, "")).join("\n"))));
    } else if (ITEM.test(line)) {
      const [el, next] = list(lines, i);
      out.append(el);
      i = next;
    } else {
      const p = h("p", {}, inline(line.trim()));       // every line break of a post is meant
      i += 1;
      while (i < lines.length && lines[i].trim() && !SPECIAL.test(lines[i]) && !ITEM.test(lines[i])) {
        p.append(h("br"), ...inline(lines[i].trim()));
        i += 1;
      }
      out.append(p);
    }
  }
  return out;
}
