// The frame of the app: which screen is shown, the tabs, the unread number, what is shown when something goes wrong.
import {inbox, post1} from "./inbox.js";
import {howToStop, lastLive, live, results} from "./live.js";
import {api, newer, onUnread, Refused, Unreachable} from "./net.js";
import {module, modules, report, reports, test} from "./research.js";
import {keepPush, register, settings, silent} from "./settings.js";
import {h, icon} from "./ui.js";

const TABS = [["live", "本番"], ["modules", "戦略"], ["reports", "研究"], ["results", "成績"], ["inbox", "お知らせ"]];
const ROUTES = [                                      // address, screen, its tab, its title when it is not the tab's
  [/^\/live$/, live, "live"], [/^\/modules$/, modules, "modules"],
  [/^\/module\/([\w@.-]+)$/, module, "modules", "モジュール"], [/^\/test\/(\d+)$/, test, "modules", "テスト"],
  [/^\/reports$/, reports, "reports"], [/^\/report\/([\w-]+)$/, report, "reports", "日報"],
  [/^\/results$/, results, "results"], [/^\/inbox$/, inbox, "inbox"], [/^\/inbox\/(\d+)$/, post1, "inbox", "お知らせ"],
  [/^\/settings$/, settings, "settings"]];
const POLL_S = 15;

const main = document.getElementById("main");
const title = document.getElementById("title");
const nav = document.getElementById("tabs");
const badge = h("span", {class: "badge", hidden: true});
const links = {};
const places = new Map();                             // how far down each page was read, for the way back
let me = null;
let turn = 0;
let shown = "";
let shownAt = 0;
let forward = true;

for (const [key, name] of TABS) {
  links[key] = h("a", {href: `#/${key}`}, icon(key), h("span", {}, name), key === "inbox" && badge);
  nav.append(links[key]);
}
links.settings = document.getElementById("gear");
links.settings.append(icon("settings"));
const back = document.getElementById("back");
back.append(icon("back"));
const refresh = document.getElementById("refresh");
refresh.append(icon("refresh"));

onUnread((n) => {
  badge.hidden = n === 0;
  badge.textContent = n > 99 ? "99+" : String(n);
  links.inbox.setAttribute("aria-label", n ? `お知らせ、未読 ${n} 件` : "お知らせ");
  if (n) navigator.setAppBadge?.(n).catch(() => {});
  else navigator.clearAppBadge?.().catch(() => {});
});

function problem(e) {
  if (!(e instanceof Unreachable) && !(e instanceof Refused)) console.error(e);
  return h("section", {class: "card"}, h("h2", {}, e instanceof Unreachable ? "📡 つながりません" : "表示できません"),
    h("p", {}, e.message), h("button", {class: "main", onclick: () => show()}, "もう一度"),
    e instanceof Unreachable && [h("h3", {}, "本番を止めるとき"), howToStop()]);
}

/** The title and the tab of a page: changed at once, before its figures are there. */
function frame(tab, name) {
  title.textContent = name ?? {settings: "設定", ...Object.fromEntries(TABS)}[tab] ?? "GOLD EA";
  document.title = tab ? `${title.textContent} - GOLD EA` : "GOLD EA";
  back.hidden = name === undefined;
  back.onclick = () => { if (places.size > 1) history.back(); else location.hash = `#/${tab}`; };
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
  const mine = ++turn;
  const hash = location.hash.slice(1) || "/live";
  quiet &&= shown === hash;                           // what is not there yet cannot be refreshed
  const [match, screen, tab, name] = ROUTES.map(([re, ...r]) => [hash.match(re), ...r]).find(([m]) => m)
    ?? [[""], async () => problem(new Refused(404, "この画面はありません")), "live"];
  if (!quiet) frame(tab, name);
  let page = shown === "" && screen === live ? lastLive() : undefined;
  if (page) main.replaceChildren(page);               // at the start: something to read while the PC is asked
  else if (!quiet) main.setAttribute("aria-busy", "true");
  let out = false;
  try {
    me ??= await api("me");
    page = await screen({args: match.slice(1), me, quiet, again: async () => { me = null; await show(); }});
    if (page && screen === live && silent(me)) {
      page.prepend(h("p", {class: "note"}, "🔕 この端末は通知がオフです。", h("a", {href: "#/settings"}, "設定でオンにする")));
    }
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
  main.replaceChildren(page);
  if (!quiet || shown !== hash) scrollTo(0, forward && shown !== hash ? 0 : places.get(hash) ?? 0);
  forward = false;
  shown = hash;
  if (!places.has(hash)) places.set(hash, 0);
}

document.addEventListener("click", (e) => { if (e.target.closest?.('a[href^="#/"]')) forward = true; });
addEventListener("scroll", () => {
  if (location.hash.slice(1) === shown) places.set(shown, scrollY);
}, {passive: true});
addEventListener("hashchange", () => show());
refresh.addEventListener("click", async () => {
  me = null;
  refresh.classList.add("turning");
  await show({quiet: shown !== "/live", asked: true});
  refresh.classList.remove("turning");
});
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && !document.body.classList.contains("out")
    && Date.now() - shownAt > 5000) {
    show({quiet: true});
  }
});
setInterval(() => {
  if (document.visibilityState === "visible" && shown === "/live") show({quiet: true});
}, POLL_S * 1000);

history.scrollRestoration = "manual";
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch((e) => console.warn("no service worker:", e));
  navigator.serviceWorker.addEventListener("message", (e) => {      // a notification was tapped while the app is open
    if (typeof e.data?.go === "string" && e.data.go.startsWith("#/")) {
      forward = true;
      if (location.hash === e.data.go) show();
      else location.hash = e.data.go;
    }
  });
}
await show();
if (me) keepPush(me).then((renewed) => { if (renewed && !me?.push) me = null; }).catch((e) => console.warn("push:", e));
