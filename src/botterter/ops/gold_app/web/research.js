// 戦略 (every module from its first test to the real account) and 研究 (the 日報 of the research runs).
import {columns, curve} from "./charts.js";
import {trade} from "./live.js";
import {api} from "./net.js";
import {ago, card, chip, code, empty, fold, h, inline, isoDay, md, more, num, percent, pnl, progress, small, stamp,
  table, tiles} from "./ui.js";

// ---------------------------------------------------------------- 戦略
const TIER = {strong: "good", standard: "", weak: "low"};
const CLOSED = ["test", "out"];                       // long, and nothing to do there

export async function modules() {
  const d = await api("modules");
  if (!d.groups.length) return card(null, empty("ゲートやテストの記録は、まだありません"));
  return h("div", {},
    h("p", {class: "small"}, `デモの枠 ${d.slots[0]}/${d.slots[1]}`,
      d.evaluated && `・デモの成績は ${stamp(d.evaluated)} の集計（1 日 1 回）`),
    d.groups.map((g) => CLOSED.includes(g.key)
      ? fold(`group:${g.key}`, `${g.title} ${g.items.length} 本`, () => more(g.key, g.items, 30,
        (xs) => h("div", {class: "grid"}, xs.map(item))))
      : h("section", {}, h("h2", {class: "group"}, `${g.title} ${g.items.length} 本`),
        h("div", {class: "grid"}, g.items.map(item)))),
    fold("rules", "本番候補になる条件・デモから外れる条件", () => md(d.rules.join("\n"))));
}

function item(m) {
  const demo = m.demo;
  const goals = demo && [["営業日", demo.days, demo.due_days, 0], ["決済", demo.closes, demo.need_closes, 0],
    ["強さ t", demo.t, demo.need_t, 1]];
  return h("a", {class: "card link", href: `#/module/${m.name}@${m.version}`},
    h("div", {class: "row"}, h("b", {class: "name"}, m.name), m.tier_ja ? chip(m.tier_ja, TIER[m.tier])
      : !m.tests && chip(m.status_ja)),
    m.summary && h("p", {}, m.summary),
    h("p", {class: "small"}, m.gate && [m.gate.passed ? "ゲート合格 " : "ゲート不合格 ", pnl(m.gate.r, "R")],
      demo && [`・デモ `, pnl(demo.r, "R"), `（${demo.trades} 回）`],
      m.tests && [`テスト ${m.tests} 回・最後は `, m.last.status === "done" ? pnl(m.last.net) : "結果なし", `・${ago(m.ts)}`],
      !m.gate && !m.tests && m.status_ja),
    demo && m.status === "forward" && h("p", {class: "small"}, goals.map(([name, have, need, digits]) =>
      `${have >= need ? "✓ " : ""}${name} ${num(have, digits)}/${num(need, digits)}`).join("・")),
    demo && demo.warnings.map((w) => h("p", {class: "small warn"}, `⚠ ${w}`)));
}

export async function module({args: [key]}) {
  const d = await api(`module/${encodeURIComponent(key)}`);
  const id = `${d.name}@${d.version}`;
  const step = (x) => h("li", {}, h("small", {}, stamp(x.ts)), x.text, x.why && h("small", {}, inline(x.why)));
  const param = (p) => [p.name, String(p.default ?? "—"), [p.grid ?? "—"].flat().join("、")];
  const other = (v) => [h("a", {href: `#/module/${d.name}@${v}`}, v), " "];
  const rows = (xs) => h("div", {}, xs.map((t) => testRow(t, d.version)));
  return h("div", {},
    h("h2", {class: "title"}, d.name),
    h("p", {class: "chips"}, chip(d.status_ja), d.tier_ja && chip(d.tier_ja, TIER[d.tier]),
      [d.timeframe, d.family, d.overnight && "夜またぎあり", d.slow && "取引が少ない戦略"].map((x) => x && chip(x))),
    d.summary && h("p", {}, d.summary),
    h("div", {class: "cols"},
      h("div", {}, d.demo && demoCard(id, d), d.result && gate(id, d.result)),
      h("div", {},
        card("これまで", d.steps.length ? h("ol", {class: "steps"}, d.steps.map(step))
          : empty("まだゲートに送っていません")),
        d.tests.length > 0 && card(`テスト ${d.tests.length} 回`, more(`tests:${d.name}`, d.tests, 6, rows)),
        card("中身", d.rationale && [h("h3", {}, "ねらい（研究 AI の説明）"), h("p", {}, d.rationale)],
          d.params?.length > 0 && [h("h3", {}, "設定"), table(["名前", "既定", "試す値"], d.params.map(param))],
          small(`版 ${d.version}`, d.versions.length > 0 && ["・ほかの版: ", d.versions.map(other)])))));
}

function demoCard(id, d) {
  const x = d.demo;
  const t = d.demo_trades;
  return card("デモの成績",
    h("p", {class: "hero"}, pnl(x.r, "R")),
    h("p", {class: "small"}, pnl(x.net), `・${x.trades} 回・${isoDay(x.since)} から`,
      x.today.trades > 0 && ["・今日 ", pnl(x.today.net)]),
    d.status === "candidate" && small("本番候補の条件を満たして、昇格するかどうかの答えを待っています。"),
    d.status === "forward" && [
      progress("営業日", x.days, x.due_days, `${x.days} / ${x.due_days} 日`),
      progress("決済", x.closes, x.need_closes, `${x.closes} / ${x.need_closes} 回`),
      progress("強さ t（研究が見ていない取引）", x.t, x.need_t, `${num(x.t, 2)} / ${num(x.need_t, 1)}`),
      small(`${x.first ? "最初" : "次"}の判定は、${x.due_days} 営業日目の朝です。`)],
    small(`いちばん大きい下落 ${num(x.dd_r, 1)} R（ゲートでは ${num(x.gate_dd_r, 1)} R）`),
    x.warnings.map((w) => h("p", {class: "warn"}, `⚠ ${w}`)),
    t && curve(`demo:${id}`, {title: "累計の損益（デモ）", points: t.curve}),
    t && fold(`fills:${id}`, `取引 ${t.trades.length} 件`, () => more(`fills:${id}`, t.trades, 20,
      (xs) => h("div", {}, xs.map((x) => trade(x, false))))));
}

const check = (c) => h("li", {}, h("span", {class: c.ok ? "yes" : "no"}, c.ok ? "✓" : "✕"), " ", inline(c.text));
function gate(id, r) {
  const need = r.checks.filter((c) => c.used);
  const shown = r.checks.filter((c) => !c.used);
  const fold1 = (f) => ({label: f.final ? "最終" : isoDay(f.from).slice(5), value: f.net, trades: f.trades, pale: !f.used,
    long: `${isoDay(f.from)}〜${isoDay(f.to)}${f.params ? `（${f.params}）` : ""}`});
  const tried = (g) => [`${g.chosen ? "● " : ""}${g.params}`, pnl(g.net), `${g.trades} 回`];
  return card("ゲート（本番前の最終検定）",
    h("p", {class: `state ${r.passed ? "good" : "critical"}`}, h("b", {}, r.passed ? "✓ 合格" : "✕ 不合格"),
      ` ${stamp(r.ts)}`),
    h("h3", {}, "合否を決める項目"), h("ul", {class: "checks"}, need.map(check)),
    shown.length > 0 && fold(`checks:${id}`, `参考の項目 ${shown.length} 件`,
      () => h("ul", {class: "checks"}, shown.map(check))),
    r.folds.length > 0 && columns(`folds:${id}`, {title: "区間ごとの損益", head: "区間", items: r.folds.map(fold1),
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
    ["いちばん大きい下落", `${num(st.max_dd_r, 1)} R`], ["平均の保有", `${num(st.avg_hold_min)} 分`]];
  const split = (rows, name) => table([name, "損益", "R", "取引"],
    rows.map((x) => [x.key, pnl(x.net), pnl(x.r, "R"), `${x.trades} 回`]), [1, 2, 3]);
  return [tiles(one),
    columns(`months:${id}`, {title: "月ごとの損益", head: "月", items: st.months.map((m) => ({
      label: isoDay(m.key).slice(2), long: isoDay(m.key), value: m.net, r: m.r, trades: m.trades}))}),
    fold(`split:${id}`, "内訳（向き・時刻・決済の理由）", () => [split(st.sides, "向き"),
      split(st.hours.map((x) => ({...x, key: `${x.key} 時`})), "時刻"), small("時刻はサーバーの時計です（日本時間は +7 時間、夏は +6 時間）。"),
      table(["決済の理由", "取引"], st.reasons.map((x) => [x.key, `${x.trades} 回`]), [1])])];
}

const testRow = (t, version) => h("a", {class: "row link", href: `#/test/${t.id}`},
  h("div", {}, h("p", {}, t.params || "既定の設定"),
    h("p", {class: "small"}, `${isoDay(t.from)}〜${isoDay(t.to)}・${stamp(t.ts)}`, t.version !== version && "・別の版")),
  h("div", {class: "n"}, t.status === "done" ? pnl(t.net, "円", "b") : "結果なし",
    t.status === "done" && h("small", {}, pnl(t.r, "R"), `・${t.trades} 回`)));

export async function test({args: [id]}) {
  const d = await api(`test/${id}`);
  return h("div", {},
    h("h2", {class: "title"}, code(d.name)), d.summary && h("p", {}, d.summary),
    h("p", {class: "small"}, `${isoDay(d.from)}〜${isoDay(d.to)}・${d.params || "既定の設定"}・${stamp(d.ts)}`,
      d.quality !== null && `・実ティック ${percent(d.quality)}`, d.symbol && `・${d.symbol}`),
    card(null,
      d.failed ? h("p", {class: "warn"}, `⚠ ${d.failed}`)
        : [h("p", {class: "hero"}, pnl(d.net)), h("p", {class: "small"}, pnl(d.r, "R"), `・${num(d.trades)} 回`)],
      d.mismatch && h("p", {class: "warn"}, `⚠ 取引記録とテスターの合計が違います: ${d.mismatch}`),
      d.curve.length > 1 && curve(`test:${id}`, {title: "累計の損益", points: d.curve}),
      d.stats ? stats(`test:${id}`, d.stats) : !d.failed && empty("取引の記録が残っていません")),
    small("研究 AI の探索テストです。いちばん新しい期間は、ゲートの最終確認に取っておくので含みません。"));
}

// ---------------------------------------------------------------- 研究
const answer = (a) => h("blockquote", {}, md(a.text || "回答は日報の中にあります。"),
  h("p", {class: "small"}, h("a", {href: `#/report/${a.run_id}`}, `${stamp(a.ts)} の回答`)));
const comment = (c) => h("article", {class: "todo"}, h("p", {}, "💬 ", inline(c.text)),
  h("p", {class: "small"}, stamp(c.ts), c.images > 0 && `・画像 ${c.images} 枚`,
    c.run_id && ["・", h("a", {href: `#/report/${c.run_id}`}, "書いた日報")]),
  c.answers.length ? c.answers.map(answer) : small("⏳ 次の研究が読んで答えます。"));

export async function reports() {
  const d = await api("reports");
  const row = (r) => h("a", {class: "card link", href: `#/report/${r.run_id}`},
    h("div", {class: "row"}, h("b", {}, stamp(r.ts)), h("small", {}, ago(r.ts))),
    r.lead && h("p", {class: "clamp"}, r.lead),
    h("p", {class: "small"}, `テスト ${r.tests} 回`, r.gates.length > 0 && `・ゲート依頼 ${r.gates.length} 本`,
      r.warnings > 0 && `・⚠ 警告 ${r.warnings} 件`, r.comments > 0 && `・💬 ${r.comments} 件`));
  const list = (xs) => h("div", {class: "stack"}, xs.map(row));
  const said = (xs) => h("div", {}, xs.map(comment));
  return h("div", {class: "cols wide-left"},
    h("div", {}, d.reports.length ? more("reports", d.reports, 15, list) : card(null, empty("研究の日報は、まだありません"))),
    h("div", {}, card("コメントと回答",
      d.comments.length ? more("comments", d.comments, 5, said) : empty("コメントはまだありません"),
      small("コメントは、Discord の日報の投稿に返信して書きます。アプリから書けるのは次の段階です。"))));
}

/** The 日報 without its title lines: the page has its own. */
function body(text) {
  const lines = text.split("\n");
  while (lines.length && (!lines[0].trim() || /^#\s|^##\s*エージェントの報告/.test(lines[0]))) lines.shift();
  return lines.join("\n");
}

export async function report({args: [run]}) {
  const d = await api(`report/${run}`);
  const turn = h("nav", {class: "turn", "aria-label": "前後の日報"},
    d.older ? h("a", {href: `#/report/${d.older}`}, "← 前の日報") : h("span", {}),
    d.newer && h("a", {href: `#/report/${d.newer}`}, "次の日報 →"));
  return h("div", {class: "read"},
    h("h2", {class: "title"}, `${stamp(d.ts)} の日報`),
    h("p", {class: "small"}, `研究の時間 ${num(d.minutes)} 分・実行 ID ${run}`),
    d.warnings.map((w) => h("p", {class: "warn"}, `⚠ ${w}`)),
    d.comments.length > 0 && card("この日報とコメント", d.comments.map(comment)),
    h("article", {class: "card"}, md(body(d.text))), turn);
}
