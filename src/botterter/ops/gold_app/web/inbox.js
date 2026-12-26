// お知らせ: every GOLD post by time, with a filter by kind.
import {reply} from "./act.js";
import {md} from "./md.js";
import {api, post} from "./net.js";
import {behind, promotion} from "./weigh.js";
import {ago, card, clock, day, dot, empty, h, icon, item, line, list, press, small} from "./ui.js";

let category = "";
let pages = 1;                                        // how many of them are open, for the way back from a post
const PAGE = 40;                                      // the server's page size (store.inbox)

const plain = (t) => t.replace(/<t:(\d+)(?::\w)?>/g, (_, ts) => ago(Number(ts)))
  .replace(/\*\*|`|^-#\s|^#{1,6}\s|^>\s?/gm, "");

function entry(x, me, names) {
  const fresh = !x.read && me.counted.includes(x.category);           // the same ones as in the number on the bell
  const [first, ...rest] = plain(x.text).split("\n").filter((l) => l.trim());
  return item(`#/inbox/${x.id}`,
    line([fresh && [dot("new"), h("span", {class: "sr"}, "未読 ")], names[x.category] ?? "", x.file && icon("file")],
      clock(x.ts), "small meta"),
    h("p", {class: `subject ${fresh ? "fresh" : ""}`}, first),
    rest.length > 0 && h("p", {class: "small clamp"}, rest.join(" ")));
}

export async function inbox({me, again}) {
  const names = Object.fromEntries(me.categories.map((c) => [c.key, c.name]));
  const load = (before) => api(`inbox?category=${category}${before ? `&before=${before}` : ""}`);
  const items = await load();
  for (let k = 1; k < pages && items.length === k * PAGE; k += 1) items.push(...await load(items.at(-1).id));
  const days = h("div", {});
  let last = "";
  let of = null;
  const add = (xs) => {
    for (const x of xs) {
      if (day(x.ts) !== last) days.append(list(last = day(x.ts), of = h("div", {})));
      of.append(entry(x, me, names));
    }
    if (xs.length && xs.length % PAGE === 0) {
      days.append(h("button", {class: "text", type: "button", onclick: press(async (button) => {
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
  return h("div", {class: "read"},
    h("div", {class: "filters", role: "group", "aria-label": "種類で絞り込む"},
      [{key: "", name: "すべて"}, ...me.categories].map((c) => h("button", {type: "button",
        "aria-pressed": String(c.key === category), onclick: only(c.key)}, c.name))),
    unread && h("p", {class: "right"}, h("button", {class: "text", type: "button", onclick: press(allRead)},
      "すべて既読にする")),
    items.length ? days : card(null, empty("まだ、お知らせはありません")));
}

/** Where a post leads: its module, test or 日報. */
function target(ref) {
  const page = {module: "この戦略", test: "このテスト", report: "この日報"}[(ref ?? "").split("/")[0]];
  return page && [`#/${ref}`, page];
}

export async function post1({args: [id], me}) {
  const x = await api(`inbox/${id}`);
  const d = await behind(x.question);
  const to = target(x.ref);
  const kind = (l) => /^\+(?!\+\+)/.test(l) ? "added" : /^-(?!--)/.test(l) ? "gone" : null;
  const kinds = me.categories.find((c) => c.key === x.category);
  return h("div", {class: "read"},
    small(kinds?.name ?? "お知らせ", `　${day(x.ts)} ${clock(x.ts)}（${ago(x.ts)}）`),
    h("article", {class: "card"}, md(x.text)),
    x.question && h("div", {class: "card"}, x.question.note && small(x.question.note), d && promotion(d), reply(x.question)),
    x.category === "todo" && !x.question && small("この質問には、もう答えが出ています。"),
    to && h("a", {class: "big", href: to[0]}, `${to[1]}を開く`),
    x.file && card("添付", /^(diff|---|\+\+\+|@@)/m.test(x.file)
      ? h("pre", {tabindex: "0"}, x.file.split("\n").map((l) => [h("span", {class: kind(l)}, l), "\n"])) : md(x.file)));
}
