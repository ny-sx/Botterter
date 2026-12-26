// 成績: the real account's results (the rehearsal's while one runs) by day, week and month, and its trades.
import {columns, curve} from "./charts.js";
import {named, page, plain} from "./md.js";
import {api} from "./net.js";
import {card, clock, day, empty, h, heroPnl, isoDay, item, line, list, more, notice, num, percent, pnl, serverDay, small,
  stamp, tabs, tiles, yen} from "./ui.js";

const SHORT = {"保有時間の上限": "時間切れ"};         // it must fit beside the times on a phone

/** A closed trade; several: in a list of several modules. */
export function trade(t, several = true) {
  const time = `${stamp(t.opened)}→${day(t.opened) === day(t.closed) ? clock(t.closed) : stamp(t.closed)}`;
  const why = t.why.split("（")[0];
  const how = [`${t.side} ${num(t.lots, 2)}　`, h("span", {class: "whole"}, SHORT[why] ?? why)];
  return item(null, line(several ? named(t) : time, pnl(t.net, "円", "b")),
    line(several ? [`${time}　`, how] : how, t.r === null ? null : pnl(t.r, "R"), "small"));
}

const monday = (iso) => {
  const d = new Date(iso);
  d.setUTCDate(d.getUTCDate() - (d.getUTCDay() + 6) % 7);
  return d.toISOString().slice(0, 10);
};
const brief = (iso) => isoDay(iso).slice(5);
const SPANS = {
  day: {name: "日", of: (d) => d, label: brief, long: serverDay, keep: 30},
  week: {name: "週", of: monday, label: brief, long: (k) => `${serverDay(k)} からの週`, keep: 26},
  month: {name: "月", of: (d) => d.slice(0, 7), label: (k) => `${Number(k.slice(5))}月`,
    long: (k) => `${k.slice(0, 4)} 年 ${Number(k.slice(5))} 月`, keep: 24},
};

const sum = (days, key) => days.reduce((a, d) => a + d[key], 0);
function grouped(days, by) {
  const groups = Map.groupBy ? Map.groupBy(days, (d) => by.of(d.day))
    : days.reduce((m, d) => m.set(by.of(d.day), [...(m.get(by.of(d.day)) ?? []), d]), new Map());
  return [...groups].map(([k, ds]) => ({label: by.label(k), long: by.long(k), value: sum(ds, "net"), r: sum(ds, "r"),
    trades: sum(ds, "trades")}));
}

export async function results() {
  const d = await api("results");
  if (!d.days.length) {
    return card(null, empty(`${d.rehearsal ? "リハーサル" : "本番"}の取引は、まだありません。`
      + "最初の決済のあと、ここに日・週・月の成績が出ます。"));
  }
  const trades = sum(d.days, "trades");
  const loss = -sum(d.days, "loss");
  const other = sum(d.days, "other");
  let net = 0;
  let r = 0;
  const points = d.days.map((x) => [x.day, net += x.net, r += x.r]);
  const by = Object.fromEntries(Object.entries(SPANS).map(([key, x]) => [key, [x.name, () => columns(`results:${key}`, {
    title: `${x.name}ごとの損益`, items: grouped(d.days, x).slice(-x.keep), head: x.name})]]));
  const now = Object.entries({今日: "day", 今週: "week", 今月: "month"}).map(([name, k]) =>
    [name, pnl(sum(d.days.filter((x) => SPANS[k].of(x.day) === SPANS[k].of(d.today)), "net"))]);
  const lately = (m) => Object.entries(m.spans).filter(([, x]) => x.trades > 0)
    .map(([name, x]) => h("span", {class: "whole"}, `${name} `, pnl(x.net)));
  const module = (m) => item(page(m), line(plain(m), pnl(m.net, "円", "b")),
    line(`${m.trades} 回（${m.wins} 勝）`, pnl(m.r, "R"), "small"),
    lately(m).length > 0 && line(lately(m), null, "small"), m.expected && line(m.expected, null, "small"),
    m.ended && line(`${stamp(m.ended).split(" ")[0]} に外した`, null, "small"), m.why && m.ended && h("p", {class: "small"}, m.why));
  const before = d.gone;
  return h("div", {},
    d.rehearsal && notice("info", h("b", {}, "リハーサル"), "　2 つ目のデモ口座の成績です。"),
    h("section", {class: "group top"}, h("p", {class: "label"}, "通算の損益"), heroPnl(net),
      h("p", {class: "small"}, pnl(r, "R"), `　${isoDay(d.days[0].day)} から`),
      h("div", {class: "card"}, tiles([...now, ["取引", `${num(trades)} 回`],
        ["勝率", trades ? percent(sum(d.days, "wins") / trades) : "—"],
        ["PF", loss ? num(sum(d.days, "gain") / loss, 2) : "—"]])),
      Math.abs(other) >= 1 && small("このほかの入出金: ", yen(other))),
    h("div", {class: "cols"},
      h("div", {}, card(null, curve("results", {title: "累計の損益", points}) ?? empty("グラフは 2 日目から出ます")),
        card(null, tabs("results", by))),
      h("div", {}, list("戦略ごと", d.modules.map(module), d.modules.length === 0 && empty("まだありません")),
        [["外した戦略", before.filter((m) => m.ended)], ["前のリハーサル", before.filter((m) => !m.ended && d.rehearsal)],
          ["今は本番にない戦略", before.filter((m) => !m.ended && !d.rehearsal)]]
          .map(([title, ms]) => ms.length > 0 && list(title, ms.map(module))),
        list("取引", d.trades.length ? more("trades", d.trades, 12, (xs) => h("div", {}, xs.map((t) => trade(t))))
          : empty("まだありません"), d.trades.length < trades && small(`新しいほうから ${d.trades.length} 件です。`)),
        small("PF = 利益の合計 ÷ 損失の合計。1 日の区切りは、日本時間の 7 時（夏は 6 時）です。"))));
}
