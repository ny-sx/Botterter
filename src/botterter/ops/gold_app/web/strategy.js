// 戦略: every strategy by how far it has come, and the page of one: what it is about, and all of its results.
import {reply} from "./act.js";
import {columns, curve} from "./charts.js";
import {demoAccount, nextLook, PASSED, stats, testRow, verdict} from "./lane.js";
import {nextRenewal, toGo} from "./live.js";
import {inline, md, wrapped} from "./md.js";
import {api} from "./net.js";
import {trade} from "./results.js";
import {card, chip, empty, fold, h, heroPnl, icon, isoDay, item, line, list, more, notice, num, pnl, progress, short,
  small, stamp, table} from "./ui.js";
import {promotion, review} from "./weigh.js";

const TIER = {strong: "good", standard: "", weak: "low"};
const STATUS = {live: "good", "gate failed": "bad"};
const LONG = {test: 4, out: 4};                       // how many of the many that need no look any more

// ---------------------------------------------------------------- all of them
let stage = "";                                       // the only one that is shown, "" for all

export async function strategies() {
  const d = await api("strategies");
  if (!d.count) return card(null, empty("戦略の記録は、まだありません"));
  if (!d.groups.some((g) => g.key === stage)) stage = "";
  const box = h("div", {});
  const pick = (key, name, n) => h("button", {type: "button", "aria-pressed": String(key === stage),
    onclick: () => { stage = key; draw(); }}, name, h("small", {}, n));
  const draw = () => {
    const at = box.querySelector(".filters")?.scrollLeft ?? 0;
    box.replaceChildren(h("div", {class: "filters", role: "group", "aria-label": "段階で絞り込む"},
      pick("", "すべて", d.count), d.groups.map((g) => pick(g.key, g.name, g.items.length))),
    stage ? h("div", {class: "read"}, d.groups.filter((g) => g.key === stage).map((g) => group(g, d.rehearsal)))
      : h("div", {class: "cols"}, [["live", "bench", "candidate", "forward"], ["next", "test", "out"]].map((keys) =>
        h("div", {}, d.groups.filter((g) => keys.includes(g.key)).map((g) => group(g, d.rehearsal, LONG[g.key]))))));
    box.querySelector(".filters").scrollLeft = at;
  };
  draw();
  return box;
}

function group(g, rehearsal, keep = Infinity) {
  const rows = (xs) => h("div", {}, xs.map((m) => entry(m, g.key, rehearsal)));
  return h("section", {class: "group"}, h("h2", {}, `${g.title} ${g.items.length} 本`),
    h("div", {class: "card list"}, more(`stage:${g.key}`, g.items, keep, rows)),
    g.key === "live" && small("本番に上げたあとも、約定の差を見るために、デモでも動かし続けます。"),
    g.key === "forward" && rehearsal && small("リハーサル中は、2 つ目のデモ口座でも、本番と同じ作りで動いています。"));
}

const date = (ts) => stamp(ts || null).split(" ")[0];
/** What counts at a stage: the figure beside the name, and the lines under it as [left, right]. */
const FIGURES = {
  live: (m, rehearsal) => [m.live ? pnl(m.live.r, "R", "b") : chip("組み込み待ち"),
    m.live && [`${rehearsal ? "リハーサル" : "本番"} ${m.live.trades} 回（${m.live.wins} 勝）`, pnl(m.live.net)],
    m.demo && [`デモ ${m.demo.trades} 回`, pnl(m.demo.r, "R")]],
  forward: (m) => [m.demo ? pnl(m.demo.r, "R", "b") : chip("これから"),
    m.demo && [`${PASSED[m.tier] ?? "合格"}　デモ ${m.demo.trades} 回`],
    m.live && [`リハーサル ${m.live.trades} 回`, pnl(m.live.r, "R")]],
  next: (m) => [chip(m.status_ja), [`${date(m.ts)} にゲートへ`]],
  test: (m) => [h("small", {}, `テスト ${m.tests} 回`),
    [`最後は ${date(m.ts)}`, m.last?.net === null ? "結果なし" : pnl(m.last?.net)]],
  out: (m) => [h("small", {}, m.status_ja), [date(m.end?.ts ?? m.ts),
    typeof m.end?.r === "number" && [`${m.end.of} `, pnl(m.end.r, "R")]]],
};
FIGURES.candidate = FIGURES.forward;
FIGURES.bench = (m) => [m.demo ? pnl(m.demo.r, "R", "b") : chip("これから"),
  [m.status_ja, m.demo && `デモ ${m.demo.trades} 回`]];

function entry(m, key, rehearsal) {
  const [main, ...lines] = FIGURES[key](m, rehearsal);
  return item(`#/module/${m.name}@${m.version}`, line(h("b", {}, wrapped(m.name)), main),
    m.summary && h("p", {class: "small clamp"}, m.summary),
    lines.filter(Boolean).map(([left, right]) => line(left, right, "small")));
}

// ---------------------------------------------------------------- one of them
export async function strategy({args: [key]}) {
  const d = await api(`module/${encodeURIComponent(key)}`);
  const id = `${d.name}@${d.version}`;
  const step = (x) => h("li", {}, h("small", {}, stamp(x.ts)), h("p", {}, x.text),
    x.why && h("small", {}, inline(x.why)));
  const rows = (xs) => h("div", {}, xs.map((t) => testRow(t, d.version)));
  return h("div", {},
    h("section", {class: "group top"}, h("h2", {class: "title"}, wrapped(d.name)), d.summary && h("p", {}, d.summary),
      h("p", {class: "chips"}, chip(d.status_ja, STATUS[d.status]), d.tier_ja && chip(d.tier_ja, TIER[d.tier]),
        [d.family, d.overnight && "夜またぎあり", d.slow && "取引が少ない戦略", d.seen && "見て生まれた案"].map((x) => x && chip(x))),
      about(d)),
    d.question && card(d.question.back ? "控えから本番に戻しますか？" : "本番に昇格しますか？", promotion(d), reply(d.question)),
    h("div", {class: d.result ? "cols trio" : "cols"},
      h("div", {}, d.live && liveCard(d.live, d.rehearsal), d.demo && demoCard(id, d)),
      d.result && h("div", {}, gate(id, d.result, d.old_years), (d.review || d.result.passed) && review(id, d.review)),
      h("div", {},
        card("これまで", d.steps.length ? h("ol", {class: "steps"}, d.steps.map(step))
          : empty("まだゲートに送っていません")),
        d.tests.length > 0 && list(`探索テスト ${d.tests.length} 回`, more(`tests:${d.name}`, d.tests, 6, rows)))));
}

/** What it is about: the idea at once, its rules on a tap (then on every strategy's page, until it is closed). */
function about(d) {
  const t = d.details;
  const param = (p) => [h("code", {}, p.name), String(p.default ?? "—"), [p.grid ?? "—"].flat().join("、")];
  const other = (v) => [h("a", {href: `#/module/${d.name}@${v}`}, v), " "];
  const part = (name, text) => text && [h("h3", {}, name), md(text)];
  return h("div", {class: "card"}, h("h3", {}, "ねらい"),
    t.why ? md(t.why) : h("p", {class: "small"}, "日本語の説明は、まだ書かれていません。"),
    fold("about", "入る条件・決済・弱点・設定", () => [part("入る条件", t.entry), part("決済", t.exit), part("弱点", t.weak),
      d.rationale && part("研究 AI の説明（英語の原文）", d.rationale),
      d.params?.length > 0 && [h("h3", {}, "設定"), table(["名前", "既定", "試す値"], d.params.map(param))],
      small(`版 ${d.version}`, d.versions.length > 0 && ["　ほかの版: ", d.versions.map(other)])].flat(Infinity)
      .filter(Boolean)));
}

function liveCard(x, rehearsal) {
  return card(rehearsal ? "リハーサルの成績（2 つ目のデモ口座）" : "本番の成績", heroPnl(x.r, "R"),
    h("p", {class: "small"}, pnl(x.net), `　${x.trades} 回（${x.wins} 勝）　${isoDay(x.since)} から`),
    x.expected && small(x.expected),
    x.trial && progress("試用期間", x.trial[0], x.trial[1], `${x.trial[0]} / ${x.trial[1]} 回`),
    x.why ? notice("stop", `${rehearsal ? "リハーサル" : "本番"}から外れます: ${x.why}`) : [toGo(x), nextRenewal(x.look)]);
}

function demoCard(id, d) {
  const x = d.demo;
  const t = d.demo_trades;
  return card("デモの成績",
    heroPnl(x.r, "R"),
    h("p", {class: "small"}, pnl(x.net), `　${x.trades} 回　${isoDay(x.since)} から`,
      x.today.trades > 0 && ["　", h("span", {class: "whole"}, "今日 ", pnl(x.today.net))]),
    small(demoAccount(d.demo_account)),
    d.left_out.trades > 0 && small(`ほかに強制決済 ${d.left_out.trades} 回（集計外、`, pnl(d.left_out.net), "）"),
    d.status === "candidate" && small("本番候補の条件を満たして、昇格するかどうかの答えを待っています。"),
    ["bench", "bench ready"].includes(d.status) && small("本番から外れて、控えでデモを続けています。定期点検で直近の成績がプラスなら、本番に戻せます。"),
    d.status === "live" && small("本番に上げたあとも、約定の差を見るために動かし続けています。"),
    t && curve(`demo:${id}`, {title: "累計の損益（デモ、円）", points: t.curve}),
    d.status === "forward" && [h("h3", {}, "本番候補まで"),
      progress("営業日", x.days, x.due_days, `${x.days} / ${x.due_days} 日`),
      progress("決済", x.closes, x.need_closes, `${x.closes} / ${x.need_closes} 回`),
      progress(x.seen ? "強さ t（デモの取引だけ）" : "強さ t（研究が見ていない取引）", x.t, x.need_t, `${num(x.t, 2)} / ${num(x.need_t, 1)}`),
      small(nextLook(x)), d.evaluated && small(`営業日と強さ t は朝の集計（${stamp(d.evaluated)}）です。判定も朝の集計で行います。`)],
    small(`いちばん大きい下落 ${num(x.dd_r, 1)} R（ゲートでは ${num(x.gate_dd_r, 1)} R）`),
    x.warnings.map((w) => notice("fault", w)),
    t && fold(`fills:${id}`, `取引 ${t.count} 回`, () => [more(`fills:${id}`, t.trades, 20,
      (xs) => h("div", {}, xs.map((x) => trade(x, false)))),
    t.trades.length < t.count && small(`新しいほうから ${t.trades.length} 件です。`)].filter(Boolean)));
}

/** A condition: its name, and what was measured under it. */
function check(c) {
  const [, name, value] = c.text.match(/^(.*?): (.*)$/s) ?? [null, c.text, ""];
  return h("li", {class: c.ok ? "yes" : "no"}, icon(c.ok ? "check" : "cross"), h("div", {},
    h("p", {}, h("span", {class: "sr"}, c.ok ? "合格 " : "不合格 "), inline(name)), value && small(inline(value))));
}
function gate(id, r, before) {
  const need = r.checks.filter((c) => c.used);
  const shown = r.checks.filter((c) => !c.used);
  const part = (f) => ({label: f.final ? "最終" : isoDay(f.from).slice(5), value: f.net, trades: f.trades, pale: !f.used,
    long: `${isoDay(f.from)}〜${isoDay(f.to)}${f.params ? `（${f.params}）` : ""}`});
  const tried = (g) => [`${g.chosen ? "選択: " : ""}${g.params}`, pnl(g.net), `${g.trades} 回`];
  return card("ゲート（本番前の最終検定）",
    h("p", {class: "row middle"}, verdict(r.passed), h("small", {}, stamp(r.ts))),
    h("ul", {class: "checks"}, need.map(check)),
    shown.length > 0 && fold(`checks:${id}`, `参考の項目 ${shown.length} 件`,
      () => h("ul", {class: "checks"}, shown.map(check))),
    r.folds.length > 0 && columns(`folds:${id}`, {title: "区間ごとの損益", head: "区間", items: r.folds.map(part),
      note: "濃い棒 = 合否を決める区間。右端は最終確認期間"}),
    r.curve.length > 1 && curve(`gate:${id}`, {title: "累計の損益（選んだ設定・全期間、円）", points: r.curve,
      note: [r.params && `選んだ設定: ${r.params}`, typeof r.walk === "number"
        && `区間ごとに、直前までのデータで設定を選び直した合計は ${num(r.walk, 0, true)} 円（最終確認期間は含みません）`]
        .filter(Boolean).join("。"),
      band: r.holdout_start && {from: r.holdout_start, text: "最終確認期間"}}),
    r.stats && [h("h3", {}, "選んだ設定・全期間の成績"),
      small("合否は、上の項目で決まります。設定は、最終確認期間より前のデータで選びました。",
        "円は、いつも 0.01 ロットで取引したときの額です。"), stats(`gate:${id}`, r.stats)],
    r.grid.length > 0 && fold(`grid:${id}`, `試した設定 ${r.grid.length} 通り`,
      () => table(["設定", "損益", "取引"], r.grid.map(tried), [1, 2])),
    before && small(before));
}
