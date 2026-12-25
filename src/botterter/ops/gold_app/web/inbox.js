// お知らせ: every GOLD post by time, with a filter by kind.
import {api, post} from "./net.js";
import {ago, card, chip, clock, day, empty, h, md, press} from "./ui.js";

let category = "";
let pages = 1;                                        // how many of them are open, for the way back from a post
const PAGE = 40;                                      // the server's page size (store.inbox)

const plain = (t) => t.replace(/<t:(\d+)(?::\w)?>/g, (_, ts) => ago(Number(ts)))
  .replace(/\*\*|`|^-#\s|^#{1,6}\s|^>\s?/gm, "");

function entry(x, me, names) {
  const fresh = !x.read && me.counted.includes(x.category);           // the same ones as in the number on the tab
  const [first, ...rest] = plain(x.text).split("\n").filter((l) => l.trim());
  return h("a", {class: "row link", href: `#/inbox/${x.id}`},
    h("div", {},
      h("p", {class: "small"}, fresh && h("span", {class: "new"}, "未読"),
        `${clock(x.ts)}・${names[x.category] ?? ""}`, x.file && "・📎"),
      h("p", {}, h("b", {}, first)), rest.length > 0 && h("p", {class: "small clamp"}, rest.join(" "))));
}

export async function inbox({me, again}) {
  const names = Object.fromEntries(me.categories.map((c) => [c.key, c.name]));
  const load = (before) => api(`inbox?category=${category}${before ? `&before=${before}` : ""}`);
  const items = await load();
  for (let k = 1; k < pages && items.length === k * PAGE; k += 1) items.push(...await load(items.at(-1).id));
  const list = h("div", {class: "card flush"});
  let last = "";
  const add = (xs) => {
    for (const x of xs) {
      if (day(x.ts) !== last) list.append(h("h2", {class: "group"}, last = day(x.ts)));
      list.append(entry(x, me, names));
    }
    if (xs.length && xs.length % PAGE === 0) {
      list.append(h("button", {class: "quiet", onclick: press(async (button) => {
        const older = await load(xs.at(-1).id);
        pages += 1;
        button.remove();
        add(older);
      })}, "もっと前を表示"));
    }
  };
  add(items);
  const only = (key) => () => {
    category = key;
    pages = 1;
    again();
  };
  const allRead = async () => {
    await post("read", {up_to: Math.max(...items.map((x) => x.id))});
    await again();
  };
  const unread = !category && items.some((x) => !x.read && me.counted.includes(x.category));
  return h("div", {},
    h("div", {class: "filters", role: "group", "aria-label": "種類で絞り込む"},
      [{key: "", name: "全部"}, ...me.categories].map((c) =>
        h("button", {"aria-pressed": String(c.key === category), onclick: only(c.key)}, c.name))),
    unread && h("p", {class: "right"}, h("button", {class: "quiet", onclick: press(allRead)}, "すべて既読にする")),
    items.length ? list : card(null, empty("まだ、お知らせはありません")));
}

/** Where a post leads: its module, test or 日報; questions wait on the first screen. */
function target(ref) {
  const [kind, ...rest] = (ref ?? "").split("/");
  const page = {module: "モジュールの記録", test: "テストの記録", report: "日報"}[kind];
  if (page) return [`#/${ref}`, page];
  return rest.length ? ["#/live", "本番の画面（要対応）"] : null;
}

export async function post1({args: [id], me}) {
  const x = await api(`inbox/${id}`);
  const to = target(x.ref);
  return h("div", {class: "read"},
    h("p", {class: "chips"}, chip(me.categories.find((c) => c.key === x.category)?.name ?? "お知らせ"),
      h("small", {}, `${day(x.ts)} ${clock(x.ts)}（${ago(x.ts)}）`)),
    h("article", {class: "card"}, md(x.text)),
    to && h("p", {}, h("a", {class: "button", href: to[0]}, `${to[1]}を開く`)),
    x.file && h("section", {class: "card"}, h("h2", {}, "添付"),
      /^(diff|---|\+\+\+|@@)/m.test(x.file) ? h("pre", {tabindex: "0"}, x.file.split("\n").map((l) =>
        [h("span", {class: /^\+(?!\+\+)/.test(l) ? "plus" : /^-(?!--)/.test(l) ? "minus" : null}, l), "\n"]))
          : md(x.file)));
}
