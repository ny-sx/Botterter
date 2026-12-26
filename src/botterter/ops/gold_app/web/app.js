// The frame of the app: which screen is shown, the tabs, the unread number, what is shown when something goes wrong.
import {howToStop, onDone, stopAll} from "./act.js";
import {inbox, post1} from "./inbox.js";
import {backtests, forward, test} from "./lane.js";
import {lastLive, live} from "./live.js";
import {api, newer, onUnread, ours, Refused, Unreachable} from "./net.js";
import {report, reports} from "./research.js";
import {results} from "./results.js";
import {keepPush, register, settings} from "./settings.js";
import {strategies, strategy} from "./strategy.js";
import {card, h, icon, press, say, small, stamp, uncover} from "./ui.js";

const TABS = [["live", "本番"], ["results", "成績"], ["strategies", "戦略"], ["forward", "フォワード"],
  ["backtests", "バックテスト"], ["reports", "研究"]];
const ROUTES = [                                      // address, screen, its tab, its title when it is not the tab's
  [/^\/live$/, live, "live"], [/^\/results$/, results, "results"], [/^\/strategies$/, strategies, "strategies"],
  [/^\/forward$/, forward, "forward"], [/^\/backtests$/, backtests, "backtests"], [/^\/reports$/, reports, "reports"],
  [/^\/module\/([\w@.-]+)$/, strategy, null, "戦略"], [/^\/test\/(\d+)$/, test, "backtests", "探索テスト"],
  [/^\/report\/([\w-]+)$/, report, "reports", "日報"], [/^\/inbox$/, inbox, "inbox", "お知らせ"],
  [/^\/inbox\/(\d+)$/, post1, "inbox", "お知らせ"], [/^\/settings$/, settings, "settings", "設定"]];
const POLL_S = 15;
const RETRY_MS = 2500;
const FRESH_MS = 60e3;                                // so long what was left on the screen counts as the state of now

const main = document.getElementById("main");
const top = document.getElementById("top");
const title = document.getElementById("title");
const nav = document.getElementById("tabs");
const back = document.getElementById("back");
const badge = h("span", {class: "badge", hidden: true});
const links = {inbox: document.getElementById("bell"), settings: document.getElementById("gear")};
const places = new Map();                             // how far down each page was read, for the way back
let me = null;
let turn = 0;
let shown = "";
let shownAt = 0;
let tab = "live";                                     // the one a page without a tab of its own was opened from
let depth = -1;
let held = 0;                                         // a finger or the mouse is down: until when that is respected
let ahead = true;                                     // the page is opened, not gone back to
let aged = null;                                      // takes the message away that what stands there is old
/** Nothing is changed under a finger, or before its click has come: the press would be lost, or hit another button. */
const touched = () => Date.now() < held;

for (const [key, name] of TABS) {
  links[key] = h("a", {href: `#/${key}`}, icon(key), h("span", {}, name));
  nav.append(links[key]);
}
links.inbox.append(icon("bell"), badge);
links.settings.append(icon("gear"));
back.append(icon("back"));

onUnread((n) => {
  badge.hidden = n === 0;
  badge.textContent = n > 99 ? "99+" : String(n);
  links.inbox.setAttribute("aria-label", n ? `お知らせ、未読 ${n} 件` : "お知らせ");
  if (n) navigator.setAppBadge?.(n).catch(() => {});
  else navigator.clearAppBadge?.().catch(() => {});
});

/** Instead of a page that could not be made; 本番 shows its last state then (lastLive). */
function problem(e) {
  const lost = e instanceof Unreachable;
  const [said, raw] = ours(e) ? e.message.split("詳細: ")
    : ["この画面を作れませんでした。アプリの不具合です。「もう一度」で直らなければ、PC での作業が要ります。", e.message];
  return h("div", {class: "read"}, card(lost ? "つながりません" : "表示できません", h("p", {}, said), raw && small(raw),
    h("button", {class: "big strong", type: "button", onclick: () => show()}, "もう一度")),
  lost && card("本番を止めるとき", h("button", {class: "big danger", type: "button", onclick: press(stopAll)},
    icon("stop"), "全停止"), howToStop(e)));
}

/** The title and the tab of a page: changed at once, before its figures are there. of undefined: the registration. */
function frame(of, name) {
  tab = of ?? tab;
  const own = Object.fromEntries(TABS)[tab];
  title.textContent = of === undefined ? "GOLD EA" : name ?? own ?? "GOLD EA";
  document.title = of === undefined ? "GOLD EA" : `${title.textContent} - GOLD EA`;
  top.classList.toggle("inner", name !== undefined);
  back.hidden = name === undefined;
  back.onclick = () => {
    if (history.state?.depth > 0) history.back();
    else {                                            // opened by a notification: the list it belongs to
      depth -= 1;
      location.replace(tab === "inbox" && shown !== "/inbox" ? "#/inbox" : `#/${own ? tab : "live"}`);
    }
  };
  for (const [k, a] of Object.entries(links)) {
    if (k === tab) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
}

/** Load the app again when the PC has other pages than these. Once for each version, and once more when the whole set
 *  of it is here: old files that the service worker kept must not make it go round. */
let ready = false;                                    // a new set of pages is on this device, whole
let asking = false;
const sw = navigator.serviceWorker;
const had = Boolean(sw?.controller);
sw?.addEventListener("controllerchange", () => { if (had) { ready = true; renew(); } });
function renew() {
  if (!newer && !ready) return false;
  if (had && !ready) {                                // fetched beside the page that is open; it goes on meanwhile
    if (!asking) {
      asking = true;
      sw.getRegistration().then((r) => r?.update()).catch(() => {}).finally(() => { asking = false; });
    }
    return false;
  }
  if (touched() || document.querySelector("dialog[open], [data-busy], .bar.wait")) return false;
  const step = `${newer ?? "sw"}${ready ? " whole" : ""}`;
  if (sessionStorage.getItem("gold.version") === step) return false;
  sessionStorage.setItem("gold.version", step);
  location.reload();
  return true;
}

/** Draw the page of the address. quiet: a refresh of what is on the screen, which keeps its place and says nothing when
 *  it does not work, unless the human asked for it. What is old by then stays (it may be read), with a word on it. */
async function show({quiet = false, asked = false} = {}) {
  const hash = location.hash.slice(1) || "/live";
  quiet &&= shown === hash;                           // what is not there yet cannot be refreshed
  if (quiet && main.querySelector("[data-busy]")) return;              // the human is writing
  const mine = ++turn;
  const [match, screen, of, name] = ROUTES.map(([re, ...r]) => [hash.match(re), ...r]).find(([m]) => m)
    ?? [[""], async () => problem(new Refused(404, "この画面はありません")), "live"];
  if (!quiet) {
    if (history.state?.depth === undefined) history.replaceState({depth: depth + 1}, "");
    depth = history.state.depth;                      // how many pages of this app lie behind this one
    for (const d of document.querySelectorAll("dialog")) d.close();
    frame(of, name);
  }
  let page = shown === "" && screen === live ? lastLive() : undefined;
  const begun = Boolean(page);
  if (page) main.replaceChildren(page);               // at the start: something to read while the PC is asked
  else if (!quiet) main.setAttribute("aria-busy", "true");
  if (!quiet && screen === settings) me = null;       // another device may have changed something
  let out = false;
  const since = Date.now();
  const old = quiet && !asked && since - shownAt > FRESH_MS;            // 今日 of yesterday must not be left standing
  const load = async () => {
    me ??= await api("me");
    return screen({args: match.slice(1), me, quiet, opened: ahead, again: async () => { me = null; await show({quiet: true,
      asked: true}); }});
  };
  try {                                               // once more before it says that something is wrong: a phone that
    page = await load().catch(async (e) => {          // wakes up has no line in the first moment
      if (!(screen === live || old) || e.status === 401 || Date.now() - since > RETRY_MS) throw e;
      await new Promise((done) => { setTimeout(done, RETRY_MS); });
      return load();
    });
  } catch (e) {
    if (renew()) return;
    if (!(e instanceof Unreachable) && !(e instanceof Refused)) console.error(e);
    if (e instanceof Refused && e.status === 401) {
      localStorage.clear();                           // removed: nothing of the account stays on this device
      me = null;
      out = true;
      page = register({again: () => show()});
      frame();
    } else {
      page = screen === live ? lastLive(e, quiet, () => show({quiet: true, asked: true})) : undefined;
      if (page === undefined) {
        if (quiet && !(asked && main.firstElementChild?.failed)) {         // the next refresh tries again
          if ((old || asked) && mine === turn) {
            if (asked) aged = aged?.();               // it may have been closed: each press gets its answer
            aged ??= say("fault", `${e instanceof Unreachable ? "PC につながりません"
              : ours(e) ? "PC の中でエラーが起きています" : "アプリの不具合で、画面を作り直せません"}。これは ${
              stamp(shownAt / 1000)} の内容です。`);
          }
          return;
        }
        page = problem(e);
        page.failed = true;
      }
    }
  }
  while (touched() && !asked) await new Promise((done) => { setTimeout(done, 100); });
  if (renew() || mine !== turn) return;               // another page was opened meanwhile
  main.removeAttribute("aria-busy");
  shownAt = Date.now();
  aged?.();
  aged = null;
  if (page === null || (quiet && main.querySelector("[data-busy]"))) {
    ahead = false;
    return;
  }
  document.body.classList.toggle("out", out);
  if (!quiet) page.classList.add("enter");
  main.replaceChildren(page);
  for (const row of main.querySelectorAll(".filters")) {                // the chosen one may stand outside a phone's
    const chosen = row.querySelector('[aria-pressed="true"]');          // window (scrollIntoView moves the page, too)
    if (chosen) row.scrollLeft = chosen.offsetLeft - (row.clientWidth - chosen.offsetWidth) / 2;
  }
  // 再開 stands where 全停止 was as soon as that was pressed. 戻る and the tabs may be pressed quickly.
  if (shown || begun) uncover("#main *", quiet || begun ? 500 : undefined);
  if (!begun && (!quiet || shown !== hash)) scrollTo(0, ahead && shown !== hash ? 0 : places.get(hash) ?? 0);
  ahead = false;
  shown = hash;
  if (!places.has(hash)) places.set(hash, 0);
}

/** The keyboard of a phone lies over the lower part of the page: a sheet stands on it, and the tabs make room.
 *  (iOS keeps the size of the page then and only says how much of it is in view.) */
function makeRoom() {
  const all = document.documentElement;
  const view = window.visualViewport;
  const covered = all.clientHeight - view.height;
  const typing = covered > 120 && view.scale < 1.05;                 // less: the bars of the browser
  all.classList.toggle("typing", typing);
  all.style.setProperty("--keys", `${typing ? Math.max(0, Math.round(covered - view.offsetTop)) : 0}px`);
}
for (const what of ["resize", "scroll"]) window.visualViewport?.addEventListener(what, makeRoom);

document.addEventListener("click", (e) => {
  const a = e.target.closest?.('a[href^="#/"]');
  if (!a) return;
  ahead = true;
  if (a.hash.slice(1) !== shown || a.hash !== location.hash) return;
  e.preventDefault();                                 // the tab that is open: what is new, from the top
  me = null;
  scrollTo({top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"});
  show({quiet: true, asked: true});
});
addEventListener("scroll", () => {
  if (location.hash.slice(1) === shown) places.set(shown, scrollY);
  top.classList.toggle("over", scrollY > 8);
}, {passive: true});
addEventListener("hashchange", () => show());
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible" || document.body.classList.contains("out")
    || Date.now() - shownAt < 5000) return;
  const past = shown === "/live" && location.hash === "#/live" && Date.now() - shownAt > FRESH_MS;
  const old = past && lastLive();                     // 稼働中 of hours ago stood there while a dead PC was asked
  if (old) main.replaceChildren(old);
  show({quiet: true});
});
/** 本番 follows the account while it is looked at, and a page that is old tries to become new. Not while another page is
 *  on its way (it would be begun again, and never come when the PC is slow), nor on the registration page (what was
 *  typed there would be gone). */
setInterval(() => {
  if (document.visibilityState === "visible" && (shown === "/live" || aged) && location.hash === `#${shown}`
    && !document.body.classList.contains("out")) show({quiet: true});
}, POLL_S * 1000);
for (const [what, ms] of [["pointerdown", 10e3], ["pointerup", 400], ["click", 0], ["pointercancel", 0]]) {
  addEventListener(what, () => { held = Date.now() + ms; }, {capture: true, passive: true});
}
onDone(() => {                                        // another page on its way is new enough
  if (shown === (location.hash.slice(1) || "/live")) show({quiet: true});
});

history.scrollRestoration = "manual";
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch((e) => console.warn("no service worker:", e));
  navigator.serviceWorker.addEventListener("message", (e) => {      // a notification was tapped while the app is open
    if (typeof e.data?.go === "string" && e.data.go.startsWith("#/")) {
      ahead = true;
      if (location.hash === e.data.go) show();
      else location.hash = e.data.go;
    }
  });
}
if (!location.hash) history.replaceState(null, "", "#/live");
document.documentElement.classList.add("runs");       // every part is here (late.js)
await show();
if (me) keepPush(me).then((renewed) => { if (renewed && !me?.push) me = null; }).catch((e) => console.warn("push:", e));
