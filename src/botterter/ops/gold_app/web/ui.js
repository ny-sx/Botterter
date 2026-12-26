// The building blocks of the pages: elements, icons, numbers and times in Japanese, sheets and short messages.
//
// Every text goes into the page as a text node. Nothing in this app turns a string into HTML: 日報 and reviews are
// written by an AI that has also read web pages.
import {CHECK, reason} from "./net.js";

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
  live: "M3 12h4l2.5-6.5 5 13 2.5-6.5h4",
  results: "M5 20v-7M12 20V4M19 20V9.5",
  strategies: "M12 4l8 4.3-8 4.3-8-4.3zM4 12.2l8 4.3 8-4.3M4 16l8 4.3 8-4.3",
  forward: "M4 6.5l7 5.5-7 5.5zM13 6.5l7 5.5-7 5.5z",
  backtests: "M4.6 11.5a7.5 7.5 0 1 1 1.7 5.3M4 7.2v4.3h4.3M12 8v4.3l2.8 1.7",
  reports: "M12 6.6C10.4 5.3 8 4.7 4 4.7v12.9c4 0 6.4.6 8 1.9 1.6-1.3 4-1.9 8-1.9V4.7c-4 0-6.4.6-8 1.9zM12 6.6v12.9",
  bell: "M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15zM10 21a2.2 2.2 0 0 0 4 0",
  gear: "M4 7.5h8M18 7.5h2M4 16.5h2M12 16.5h8M12 7.5a3 3 0 1 0 6 0 3 3 0 0 0-6 0M6 16.5a3 3 0 1 0 6 0 3 3 0 0 0-6 0",
  back: "M14.5 5.5L8 12l6.5 6.5",
  next: "M9.5 6l6 6-6 6",
  refresh: "M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 3.5v4h-4",
  stop: "M7.5 7.5h9v9h-9z",
  pause: "M9 6.5v11M15 6.5v11",
  play: "M8.5 6v12l9.5-6z",
  moon: "M19.5 14.2A8 8 0 0 1 9.8 4.5a8 8 0 1 0 9.7 9.7z",
  more: "M6 12h.01M12 12h.01M18 12h.01",
  event: "M4.5 6.5h15v13h-15zM4.5 10.5h15M8.5 4v4M15.5 4v4",
  remove: "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM8.5 12h7",
  undo: "M8 5.5L4 9.5l4 4M4 9.5h10a5 5 0 0 1 0 10h-3",
  power: "M12 3.5v8M7.3 6.8a7.5 7.5 0 1 0 9.4 0",
  check: "M5 12.5l4.5 4.5L19 7.5",
  cross: "M6.5 6.5l11 11M17.5 6.5l-11 11",
  alert: "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM12 8v4.5M12 16h.01",
  image: "M4 5.5h16v13H4zM4 15.5l4.5-4.5 5 5M12.5 15l3-3 4.5 4M15 9h.01",
  send: "M12 19V5.5M6 11.5l6-6 6 6",
  comment: "M20 11.5a7.5 7.5 0 0 1-11 6.6L4.5 19.5l1.4-4.5A7.5 7.5 0 1 1 20 11.5z",
  file: "M6.5 3.5h7l4 4v13h-11zM13.5 3.5v4h4",
};
export const icon = (name, kind = "") => s("svg", {viewBox: "0 0 24 24", class: `icon ${name} ${kind}`,
  "aria-hidden": "true"}, s("path", {d: ICONS[name]}));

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
const unit = (text) => h("span", {class: "unit"}, text);

/** A profit or loss: signed, and coloured like in the MT5 app (blue plus, red minus). */
export function pnl(v, of = "円", tag = "span") {
  const digits = of === "円" ? 0 : of === "%" ? 2 : 1;
  const x = none(v) ? 0 : Math.round(v * 10 ** digits);
  return h(tag, {class: `pnl ${x > 0 ? "plus" : x < 0 ? "minus" : "zero"}`},
    none(v) ? "—" : [num(v, digits, true), unit(of)]);
}

/** The one large figure of a page. */
export const hero = (v, of = "円") => h("p", {class: "hero"}, num(v), unit(of));
export const heroPnl = (v, of = "円") => h("p", {class: "hero"}, pnl(v, of));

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
/** A day with its time: 12/28（月）08:05, as the posts write it. */
export const when = (ts) => `${day(ts)}${clock(ts)}`;
export const isoDay = (iso) => iso ? iso.replaceAll("-", "/").replace(/\/0/g, "/") : "—";

export function ago(ts, now = Date.now() / 1000) {
  if (none(ts)) return "—";
  const m = Math.max(0, Math.round((now - ts) / 60));
  if (now - ts < -90) return `${stamp(ts)}`;
  return m < 1 ? "たった今" : m < 60 ? `${m} 分前` : m < 24 * 60 ? `${Math.floor(m / 60)} 時間前` : `${Math.floor(m / 1440)} 日前`;
}

// ---------------------------------------------------------------- pieces of a page
/** A part of a page: its name, and under it a card with the content. */
export const card = (title, ...children) => h("section", {class: "group"}, title && h("h2", {}, title),
  h("div", {class: "card"}, ...children));
/** The same with entries (item) from edge to edge. */
export const list = (title, ...children) => h("section", {class: "group"}, title && h("h2", {}, title),
  h("div", {class: "card list"}, ...children));
/** An entry of a list; href: it leads to a page. */
export const item = (href, ...children) => h(href ? "a" : "div", {class: "item", href}, ...children);
/** One line of an entry: something, and a figure at the right edge. */
export const line = (left, right, kind = "") => h("div", {class: `line ${kind}`}, h("div", {}, left),
  right && h("div", {class: "n"}, right));
export const chip = (text, kind = "") => h("span", {class: `chip ${kind}`}, text);
export const empty = (text) => h("p", {class: "empty"}, text);
export const small = (...children) => h("p", {class: "small"}, ...children);
export const dot = (level) => h("i", {class: `dot ${level}`, "aria-hidden": "true"});
/** A line that says something is wrong or special; level: stop, fault, hold, rest, info, good. */
export const notice = (level, ...children) =>
  h("div", {class: `notice ${level}`}, dot(level), h("div", {}, ...children));

/** What a button does: it waits meanwhile, and says why when it did not work (in its sheet, which covers the rest). */
export const press = (f) => async (e) => {
  const button = e.currentTarget;
  const wrong = button.closest(".sheet-in")?.lastChild;
  if (wrong) wrong.textContent = "";
  button.disabled = true;
  try {
    await f(button);
  } catch (err) {
    if (wrong?.isConnected) {
      wrong.textContent = reason(err, CHECK);
      wrong.scrollIntoView({block: "nearest"});
    } else say("fault", reason(err, CHECK));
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
    ontoggle: () => { opened.set(id, box.open); if (box.open) put(); }},
  h("summary", {}, h("span", {}, title), icon("next")), inside);
  if (box.open) put();
  return box;
}

/** One of several views of a page, chosen above it. views: {key: [name, draw]}; the choice stays. */
export function tabs(id, views) {
  const box = h("div", {});
  const draw = () => {
    const now = opened.get(id) ?? Object.keys(views)[0];
    const to = (key) => () => {
      opened.set(id, key);
      draw();
    };
    box.replaceChildren(h("div", {class: "seg", role: "group"}, Object.entries(views).map(([key, [name]]) =>
      h("button", {type: "button", "aria-pressed": String(key === now), onclick: to(key)}, name))), views[now][1]());
  };
  draw();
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

/** The first n of many, with a button for the rest; all of them once it was pressed. unit: what they are counted in. */
export function more(id, items, n, draw, unit = "件") {
  const key = `more:${id}`;
  const box = h("div", {}, draw(opened.get(key) ? items : items.slice(0, n)));
  if (items.length > n && !opened.get(key)) {
    const all = () => {
      opened.set(key, true);
      box.replaceChildren(draw(items));
    };
    box.append(h("button", {class: "text", type: "button", onclick: all}, `ほか ${items.length - n} ${unit}を表示`));
  }
  return box;
}

const LEVEL = {good: "", low: "残り半分以下", critical: "残りわずか"};
const share = (part, whole) => whole > 0 ? Math.min(1, Math.max(0, part / whole)) : 0;
export const scarce = (left, whole) => share(left, whole) <= 0.2;

function track(part, name, role) {
  const bar = h("i", {});
  bar.style.width = `${(part * 100).toFixed(1)}%`;
  return h("div", {class: "track", role, "aria-label": name, "aria-valuemin": 0, "aria-valuemax": 100,
    "aria-valuenow": Math.round(part * 100)}, bar);
}

/** What is left of a limit: full = nothing lost. */
export function meter(name, left, whole, text) {
  const part = share(left, whole);
  const level = part > 0.5 ? "good" : scarce(left, whole) ? "critical" : "low";
  return h("div", {class: `meter ${level}`},
    h("div", {class: "meter-row"}, h("span", {}, name),
      h("span", {}, level !== "good" && h("em", {}, left > 0 ? LEVEL[level] : "上限です"), text)),
    track(part, `${name}、残り`, "meter"));
}

/** Towards a target: the bar is full when it is reached. */
export function progress(name, have, need, text) {
  const part = need > 0 ? share(have, need) : 1;
  return h("div", {class: `meter goal ${part >= 1 ? "done" : ""}`},
    h("div", {class: "meter-row"}, h("span", {}, name), h("span", {}, part >= 1 && icon("check"), text)),
    track(part, name, "progressbar"));
}

// ---------------------------------------------------------------- over the page
const SETTLE_MS = 450;
let tap = {x: 0, y: 0, at: 0};                        // the last click
let bared = {at: -SETTLE_MS, what: "*", ms: 0};       // when something else came under the finger
/** Something else lies there from now on: what of it takes no second tap, when that comes within ms of the first. */
export const uncover = (what = "*", ms = 2000) => { bared = {at: performance.now(), what, ms}; };
const away = (box) => {
  uncover();
  box.remove();
};
/** The second tap of a double tap is not meant for what came under the finger by the first: the cross of a long sheet
 *  stands over 全停止, a question in お知らせ where its page has 対応しない; neither asks (2026-12-26, in the sample). */
addEventListener("click", (e) => {
  if (!e.detail) return;                              // a key, not a finger
  const now = performance.now();
  const again = now - tap.at < bared.ms && Math.hypot(e.clientX - tap.x, e.clientY - tap.y) < 40;
  tap = {x: e.clientX, y: e.clientY, at: now};
  if (again && now - bared.at < SETTLE_MS && e.target.closest?.(bared.what)) {
    e.preventDefault();
    e.stopImmediatePropagation();
  }
}, true);

/** A sheet: from below on a phone, in the middle on a PC. body(close) gives its content. The second tap of a double tap
 *  on what opened it is no answer (it closed all positions on 2026-12-25, in the sample). */
export function sheet(title, body) {
  const since = performance.now();
  let from = null;                                    // where the finger or the mouse went down
  const box = h("dialog", {class: "sheet", "aria-label": title, onclose: () => away(box),
    onpointerdown: (e) => { from = e.target; },
    onclick: (e) => {                                 // beside it; what was typed is not lost by that
      if (e.target !== box || from !== box) return;
      if (box.querySelector("input, textarea")) document.activeElement?.blur();
      else box.close();
    }});
  box.addEventListener("click", (e) => {
    if (performance.now() - since < SETTLE_MS) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
  box.append(h("div", {class: "sheet-in"},
    h("header", {}, h("h2", {}, title), h("button", {class: "round", type: "button", "aria-label": "閉じる",
      onclick: () => box.close()}, icon("cross"))), body(() => box.close()), h("p", {class: "wrong", role: "alert"})));
  document.body.append(box);
  box.showModal();
  return box;
}

const GLYPH = {good: "check", fault: "alert", stop: "alert", info: "alert"};
/** It goes after a while in which it could be read: a sheet lies over it, a phone sleeps. */
function fade(box) {
  let left = Math.min(12000, 3000 + 100 * box.textContent.length);
  const tick = setInterval(() => {
    if (document.visibilityState === "visible" && !document.querySelector("dialog[open]")) left -= 500;
    if (left > 0 && box.isConnected) return;
    clearInterval(tick);
    box.remove();
  }, 500);
}

/** A message above the tabs, on whatever page. level "wait": it stays until end(level, text); a good one goes after a
 *  while, any other when it is closed. text: a string or an element. end() takes it away. of: what it is about; it
 *  takes the place of what was said of that before. Of a long text the beginning stands there, and the whole in a
 *  sheet: two failed restarts of MT5 lay over 全停止. */
export function say(level, text, of = "") {
  const box = h("div", {class: "bar"});
  const all = document.getElementById("bars");
  const end = (l, t) => {
    if (!l) {
      box.remove();
      return;
    }
    const words = h("div", {class: "words"}, t);
    const whole = () => {
      away(box);
      sheet("結果", () => h("div", {}, t));
    };
    box.className = `bar ${l}`;
    if (l === "wait") {
      box.replaceChildren(h("i", {class: "spin", "aria-hidden": "true"}), h("div", {}, words));
      return;
    }
    box.replaceChildren(icon(GLYPH[l]), h("div", {}, words), h("button", {class: "off", type: "button",
      "aria-label": "閉じる", onclick: () => away(box)}, icon("cross")));
    if (words.scrollHeight > words.clientHeight + 2) {
      words.after(h("button", {class: "whole", type: "button", onclick: whole}, "続きを読む"));
    }
    if (l === "good") fade(box);
  };
  box.dataset.of = of;
  all.append(box);
  end(level, text);
  const over = [...all.children].filter((b) => b !== box && !b.classList.contains("wait"));
  const again = of ? over.filter((b) => b.dataset.of === of) : [];
  for (const b of [...again, ...over.filter((x) => !again.includes(x)).slice(0, -1)]) b.remove();
  return end;
}
