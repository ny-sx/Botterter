// フォワード (the versions on the demo account), バックテスト (tests and gates on past prices) and what belongs to one
// module or one test.
import {columns, curve} from "./charts.js";
import {inline, md} from "./md.js";
import {api} from "./net.js";
import {trade} from "./results.js";
import {card, chip, day, empty, fold, h, heroPnl, icon, isoDay, item, line, list, more, notice, num, percent, pnl,
  progress, small, stamp, table, tabs, tiles} from "./ui.js";

const TIER = {strong: "good", standard: "", weak: "low"};
const PASSED = {strong: "強い合格", standard: "標準合格", weak: "弱い合格"};
const verdict = (passed, tier) => h("span", {class: `verdict ${passed ? "yes" : "no"}`}, icon(passed ? "check" : "cross"),
  passed ? PASSED[tier] ?? "合格" : "不合格");

// ---------------------------------------------------------------- フォワード
export async function forward() {
  const d = await api("forward");
  if (!d.groups.length) return card(null, empty("デモで動いているモジュールは、まだありません"));
  return h("div", {},
    h("section", {class: "group top"}, h("p", {class: "label"}, "デモの損益（動いているモジュールの合計）"), heroPnl(d.net),
      h("p", {class: "small"}, pnl(d.r, "R"), `　決済 ${num(d.trades)} 回`,
        d.today.trades > 0 && ["　今日 ", pnl(d.today.net)])),
    h("div", {class: "cols"},
      h("div", {}, card(null, curve("forward", {title: "累計の損益（デモ）", points: d.curve})
          ?? empty("グラフは 2 日目から出ます"),
        small(`枠 ${d.slots[0]} / ${d.slots[1]} 本`, d.evaluated && `　進み具合は ${stamp(d.evaluated)} の集計`),
        fold("rules", "本番候補になる条件・デモから外れる条件", () => md(d.rules.join("\n"))))),
      h("div", {}, d.groups.map((g) => list(`${g.title} ${g.items.length} 本`, g.items.map(onDemo))))));
}

const goal = (name, have, need, digits) => {
  const part = need > 0 ? Math.min(1, Math.max(0, have / need)) : 1;
  const bar = h("i", {});
  bar.style.width = `${part * 100}%`;
  return h("div", {class: part >= 1 ? "done" : null}, h("span", {}, name),
    h("span", {}, `${num(have, digits)} / ${num(need, digits)}`), h("div", {class: "track"}, bar));
};

function onDemo(m) {
  const x = m.demo;
  return item(`#/module/${m.name}@${m.version}`, line(h("b", {}, m.name), x ? pnl(x.r, "R", "b") : chip(m.status_ja)),
    m.summary && h("p", {class: "small clamp"}, m.summary),
    x && m.status === "forward" && h("div", {class: "goals"}, goal("営業日", x.days, x.due_days, 0),
      goal("決済", x.closes, x.need_closes, 0), goal("強さ t", x.t, x.need_t, 1)),
    x && x.warnings.map((w) => notice("fault", w)));
}

// ---------------------------------------------------------------- バックテスト
export async function backtests() {
  const d = await api("backtests");
  if (!d.count && !d.gates.length) return card(null, empty("テストとゲートの記録は、まだありません"));
  const passed = d.gates.filter((g) => g.gate?.passed).length;
  return h("div", {class: "read"},
    small("過去の値動きでの成績です。研究 AI の探索テストと、本番前の合否を決めるゲートがあります。"),
    tabs("backtests", {tests: [`探索テスト ${num(d.count)}`, () => tests(d)],
      gates: [`ゲート ${d.gates.length}`, () => list(`${d.gates.length} 本のうち ${passed} 本が合格`, d.gates.map(gated),
        d.gates.length === 0 && empty("まだありません"))]}));
}

const gated = (m) => item(`#/module/${m.name}@${m.version}`,
  line(h("b", {}, m.name), m.gate ? verdict(m.gate.passed, m.tier) : chip(m.status_ja)),
  m.summary && h("p", {class: "small clamp"}, m.summary),
  line([stamp(m.gate?.ts ?? m.ts).split(" ")[0], m.gate?.passed && `　${m.status_ja}`],
    typeof m.gate?.r === "number" && ["最終確認 ", pnl(m.gate.r, "R")], "small"));

/** The tests of one module in a row belong together: tried one after the other with other settings. */
function tests(d) {
  const blocks = [];
  for (const t of d.tests) {
    if (blocks.at(-1)?.[0].name === t.name) blocks.at(-1).push(t);
    else blocks.push([t]);
  }
  const block = (ts) => h("section", {class: "group"},
    h("h2", {}, ts[0].ts ? day(ts[0].ts) : "日時の記録なし"),
    h("div", {class: "card list"}, h("a", {class: "item head", href: `#/module/${ts[0].name}`}, h("b", {}, ts[0].name),
      ts[0].summary && h("p", {class: "small clamp"}, ts[0].summary)),
    more(`block:${ts[0].id}`, ts, 4, (xs) => h("div", {}, xs.map((t) => testRow(t))))));
  return h("div", {}, more("blocks", blocks, 12, (xs) => h("div", {}, xs.map(block))),
    d.tests.length < d.count && small(`新しいほうから ${d.tests.length} 回分です。前のものは、モジュールの記録にあります。`));
}

const month = (iso) => iso ? isoDay(iso.slice(0, 7)) : "—";
/** The months of a test, or its days when it lies within one month. */
const span = (t) => [t.from, t.to].map(month(t.from) === month(t.to) ? isoDay : month).join("〜");
const testRow = (t, version) => item(`#/test/${t.id}`,
  line(t.params || "既定の設定", t.why ? h("small", {}, t.why) : pnl(t.net, "円", "b")),
  line([span(t), !t.why && `　${num(t.trades)} 回`, !t.why && t.pf ? `　PF ${num(t.pf, 2)}` : "",
    version && t.version !== version && "　別の版"], !t.why && pnl(t.r, "R"), "small"));

export async function test({args: [id]}) {
  const d = await api(`test/${id}`);
  return h("div", {class: "read"},
    h("section", {class: "group top"}, h("h2", {class: "title"}, d.name), d.summary && h("p", {}, d.summary),
      d.failed ? notice("fault", d.failed) : [heroPnl(d.net),
        h("p", {class: "small"}, pnl(d.r, "R"), `　${num(d.trades)} 回`)],
      d.mismatch && notice("fault", `取引記録とテスターの合計が違います: ${d.mismatch}`)),
    (d.curve.length > 1 || d.stats) && card(null, curve(`test:${id}`, {title: "累計の損益", points: d.curve}),
      d.stats && stats(`test:${id}`, d.stats)),
    !d.failed && !d.stats && card(null, empty("取引の記録が残っていません")),
    card("条件", h("dl", {class: "facts"}, [["設定", d.params || "既定の設定"], ["期間", `${isoDay(d.from)}〜${isoDay(d.to)}`],
      ["実行", stamp(d.ts)], d.quality !== null && ["実ティック", percent(d.quality)], d.symbol && ["銘柄", d.symbol]]
      .filter(Boolean).map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v)))),
    h("a", {class: "big", href: `#/module/${d.name}@${d.version}`}, "モジュールの記録")),
    small("研究 AI の探索テストです。いちばん新しい期間は、ゲートの最終確認に取っておくので含みません。"));
}

// ---------------------------------------------------------------- a module
export async function module({args: [key]}) {
  const d = await api(`module/${encodeURIComponent(key)}`);
  const id = `${d.name}@${d.version}`;
  const step = (x) => h("li", {}, h("small", {}, stamp(x.ts)), h("p", {}, x.text),
    x.why && h("small", {}, inline(x.why)));
  const param = (p) => [p.name, String(p.default ?? "—"), [p.grid ?? "—"].flat().join("、")];
  const other = (v) => [h("a", {href: `#/module/${d.name}@${v}`}, v), " "];
  const rows = (xs) => h("div", {}, xs.map((t) => testRow(t, d.version)));
  return h("div", {},
    h("section", {class: "group top"}, h("h2", {class: "title"}, d.name), d.summary && h("p", {}, d.summary),
      h("p", {class: "chips"}, chip(d.status_ja), d.tier_ja && chip(d.tier_ja, TIER[d.tier]),
        [d.timeframe, d.family, d.overnight && "夜またぎあり", d.slow && "取引が少ない戦略"].map((x) => x && chip(x)))),
    h("div", {class: "cols"},
      h("div", {}, d.demo && demoCard(id, d), d.result && gate(id, d.result)),
      h("div", {},
        card("これまで", d.steps.length ? h("ol", {class: "steps"}, d.steps.map(step))
          : empty("まだゲートに送っていません")),
        d.tests.length > 0 && list(`探索テスト ${d.tests.length} 回`, more(`tests:${d.name}`, d.tests, 6, rows)),
        card("中身", d.rationale && [h("h3", {}, "ねらい（研究 AI の説明）"), h("p", {}, d.rationale)],
          d.params?.length > 0 && [h("h3", {}, "設定"), table(["名前", "既定", "試す値"], d.params.map(param))],
          small(`版 ${d.version}`, d.versions.length > 0 && ["　ほかの版: ", d.versions.map(other)])))));
}

function demoCard(id, d) {
  const x = d.demo;
  const t = d.demo_trades;
  return card("デモの成績",
    heroPnl(x.r, "R"),
    h("p", {class: "small"}, pnl(x.net), `　${x.trades} 回　${isoDay(x.since)} から`,
      x.today.trades > 0 && ["　今日 ", pnl(x.today.net)]),
    d.status === "candidate" && small("本番候補の条件を満たして、昇格するかどうかの答えを待っています。"),
    t && curve(`demo:${id}`, {title: "累計の損益（デモ）", points: t.curve}),
    d.status === "forward" && [h("h3", {}, "本番候補まで"),
      progress("営業日", x.days, x.due_days, `${x.days} / ${x.due_days} 日`),
      progress("決済", x.closes, x.need_closes, `${x.closes} / ${x.need_closes} 回`),
      progress("強さ t（研究が見ていない取引）", x.t, x.need_t, `${num(x.t, 2)} / ${num(x.need_t, 1)}`),
      small(`${x.first ? "最初" : "次"}の判定は、${x.due_days} 営業日目の朝です。`)],
    small(`いちばん大きい下落 ${num(x.dd_r, 1)} R（ゲートでは ${num(x.gate_dd_r, 1)} R）`),
    x.warnings.map((w) => notice("fault", w)),
    t && fold(`fills:${id}`, `取引 ${t.trades.length} 件`, () => more(`fills:${id}`, t.trades, 20,
      (xs) => h("div", {}, xs.map((x) => trade(x, false))))));
}

const check = (c) => h("li", {class: c.ok ? "yes" : "no"}, icon(c.ok ? "check" : "cross"),
  h("span", {}, inline(c.text)));
function gate(id, r) {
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
    r.curve.length > 1 && curve(`gate:${id}`, {title: "累計の損益（ゲート）", points: r.curve,
      note: r.params && `選んだ設定: ${r.params}`,
      band: r.holdout_start && {from: r.holdout_start, text: "最終確認期間"}}),
    r.stats && stats(`gate:${id}`, r.stats),
    r.grid.length > 0 && fold(`grid:${id}`, `試した設定 ${r.grid.length} 通り`,
      () => table(["設定", "損益", "取引"], r.grid.map(tried), [1, 2])));
}

/** What a list of trades adds up to: the figures, the months, and how the trades split. */
function stats(id, st) {
  const one = [["取引", `${num(st.trades)} 回`], ["勝率", percent(st.win_rate)], ["PF", num(st.pf, 2)],
    ["最大の下落", `${num(st.max_dd_r, 1)} R`], ["平均の保有", `${num(st.avg_hold_min)} 分`]];
  const split = (rows, name) => table([name, "損益", "R", "取引"],
    rows.map((x) => [x.key, pnl(x.net), pnl(x.r, "R"), `${x.trades} 回`]), [1, 2, 3]);
  return [tiles(one),
    columns(`months:${id}`, {title: "月ごとの損益", head: "月", items: st.months.map((m) => ({
      label: isoDay(m.key).slice(2), long: isoDay(m.key), value: m.net, r: m.r, trades: m.trades}))}),
    fold(`split:${id}`, "内訳（向き・時刻・決済の理由）", () => [split(st.sides, "向き"),
      split(st.hours.map((x) => ({...x, key: `${x.key} 時`})), "時刻"), small("時刻はサーバーの時計です（日本時間は +7 時間、夏は +6 時間）。"),
      table(["決済の理由", "取引"], st.reasons.map((x) => [x.key, `${x.trades} 回`]), [1])])];
}
