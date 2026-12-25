// The frame of the app: which screen is shown, the tabs, the unread number, what is shown when something goes wrong.
import {howToStop, onDone} from "./act.js";
import {inbox, post1} from "./inbox.js";
import {backtests, forward, test} from "./lane.js";
import {lastLive, live} from "./live.js";
import {api, newer, onUnread, Refused, Unreachable} from "./net.js";
import {report, reports} from "./research.js";
import {results} from "./results.js";
import {keepPush, register, settings} from "./settings.js";
import {strategies, strategy} from "./strategy.js";
import {card, h, icon} from "./ui.js";

const TABS = [["live", "本番"], ["results", "成績"], ["strategies", "戦略"], ["forward", "フォワード"],
  ["backtests", "バックテスト"], ["reports", "研究"]];
const ROUTES = [                                      // address, screen, its tab, its title when it is not the tab's
  [/^\/live$/, live, "live"], [/^\/results$/, results, "results"], [/^\/strategies$/, strategies, "strategies"],
  [/^\/forward$/, forward, "forward"], [/^\/backtests$/, backtests, "backtests"], [/^\/reports$/, reports, "reports"],
  [/^\/module\/([\w@.-]+)$/, strategy, null, "戦略"], [/^\/test\/(\d+)$/, test, "backtests", "探索テスト"],
  [/^\/report\/([\w-]+)$/, report, "reports", "日報"], [/^\/inbox$/, inbox, "inbox", "お知らせ"],
  [/^\/inbox\/(\d+)$/, post1, "inbox", "お知らせ"], [/^\/settings$/, settings, "settings", "設定"]];
const POLL_S = 15;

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
let ahead = true;                                     // the page is opened, not gone back to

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

function problem(e) {
  if (!(e instanceof Unreachable) && !(e instanceof Refused)) console.error(e);
  return h("div", {class: "read"}, card(e instanceof Unreachable ? "つながりません" : "表示できません", h("p", {}, e.message),
    h("button", {class: "big strong", type: "button", onclick: () => show()}, "もう一度")),
  e instanceof Unreachable && card("本番を止めるとき", howToStop()));
}

/** The title and the tab of a page: changed at once, before its figures are there. of undefined: the registration. */
function frame(of, name) {
  tab = of ?? tab;
  const own = Object.fromEntries(TABS)[tab];
  title.textContent = of === undefined ? "GOLD EA" : name ?? own ?? "GOLD EA";
  document.title = of === undefined ? "GOLD EA" : `${title.textContent} - GOLD EA`;
  top.classList.toggle("inner", name !== undefined);
  back.hidden = name === undefined;
  back.onclick = () => { if (places.size > 1) history.back(); else location.hash = `#/${own ? tab : "live"}`; };
  for (const [k, a] of Object.entries(links)) {
    if (k === tab) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
}

/** Load the app again when the PC has other pages than these. Once for each version: old files that the service worker
 *  kept must not make it go round. */
function renew() {
  if (!newer || sessionStorage.getItem("gold.version") === newer) return false;
  sessionStorage.setItem("gold.version", newer);
  location.reload();
  return true;
}

/** Draw the page of the address. quiet: a refresh of what is on the screen, which keeps its place and says nothing when
 *  it does not work, unless the human asked for it. */
async function show({quiet = false, asked = false} = {}) {
  const hash = location.hash.slice(1) || "/live";
  quiet &&= shown === hash;                           // what is not there yet cannot be refreshed
  if (quiet && main.querySelector("[data-busy]")) return;              // the human is writing
  const mine = ++turn;
  const [match, screen, of, name] = ROUTES.map(([re, ...r]) => [hash.match(re), ...r]).find(([m]) => m)
    ?? [[""], async () => problem(new Refused(404, "この画面はありません")), "live"];
  if (!quiet) {
    for (const d of document.querySelectorAll("dialog")) d.close();
    frame(of, name);
  }
  let page = shown === "" && screen === live ? lastLive() : undefined;
  if (page) main.replaceChildren(page);               // at the start: something to read while the PC is asked
  else if (!quiet) main.setAttribute("aria-busy", "true");
  let out = false;
  try {
    me ??= await api("me");
    page = await screen({args: match.slice(1), me, quiet, again: async () => { me = null; await show({quiet: true,
      asked: true}); }});
  } catch (e) {
    if (renew()) return;
    if (e instanceof Refused && e.status === 401) {
      localStorage.clear();                           // removed: nothing of the account stays on this device
      me = null;
      out = true;
      page = register({again: () => show()});
      frame();
    } else {
      page = e instanceof Unreachable && screen === live ? lastLive(e, quiet) : undefined;
      if (page === undefined) {
        if (quiet && !asked) return;                  // the next refresh tries again
        page = problem(e);
      }
    }
  }
  if (renew() || mine !== turn) return;               // another page was opened meanwhile
  main.removeAttribute("aria-busy");
  shownAt = Date.now();
  if (page === null) return;
  document.body.classList.toggle("out", out);
  if (!quiet) page.classList.add("enter");
  main.replaceChildren(page);
  if (!quiet || shown !== hash) scrollTo(0, ahead && shown !== hash ? 0 : places.get(hash) ?? 0);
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
  scrollTo({top: 0, behavior: "smooth"});
  show({quiet: true, asked: true});
});
addEventListener("scroll", () => {
  if (location.hash.slice(1) === shown) places.set(shown, scrollY);
  top.classList.toggle("over", scrollY > 8);
}, {passive: true});
addEventListener("hashchange", () => show());
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && !document.body.classList.contains("out")
    && Date.now() - shownAt > 5000) {
    show({quiet: true});
  }
});
setInterval(() => {
  if (document.visibilityState === "visible" && shown === "/live") show({quiet: true});
}, POLL_S * 1000);
onDone(() => show({quiet: true}));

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
await show();
if (me) keepPush(me).then((renewed) => { if (renewed && !me?.push) me = null; }).catch((e) => console.warn("push:", e));
