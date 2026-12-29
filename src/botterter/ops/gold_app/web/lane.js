// フォワード (what the demo account has to decide about) and バックテスト (tests and gates on past prices), with the page
// of one test.
import {columns, curve} from "./charts.js";
import {md, wrapped} from "./md.js";
import {api} from "./net.js";
import {card, chip, day, empty, fold, h, heroPnl, icon, isoDay, item, line, list, more, notice, num, percent, pnl,
  short, small, stamp, table, tabs, tiles} from "./ui.js";

export const PASSED = {strong: "強い合格", standard: "標準合格", weak: "弱い合格"};
export const verdict = (passed, tier) => h("span", {class: `verdict ${passed ? "yes" : "no"}`},
  icon(passed ? "check" : "cross"), passed ? PASSED[tier] ?? "合格" : "不合格");

// ---------------------------------------------------------------- フォワード
/** The yen of the demo are those of its account, not of the real one: R can be compared. */
export const demoAccount = (a) => a && `デモ口座 ${short(a.balance)}円、1 回のリスク ${a.risk_pct} %`;

/** When the demo decides about a version next, counted from the last morning. */
export const nextLook = (x) => x.due_days > x.days
  ? `${x.first ? "最初" : "次"}の判定まで あと ${x.due_days - x.days} 営業日` : "判定は、次の朝の集計で出ます";

export async function forward() {
  const d = await api("forward");
  const down = d.host?.word === "NG" && notice("fault", h("b", {}, `${d.host.name}: `), d.host.text);
  const host = d.host && !down && small(`${d.host.name}: ${d.host.word}`);
  if (!d.groups.length) return h("div", {}, down || host, card(null, empty("デモで確認中の戦略は、まだありません")),
    d.short && shortLane(d.short));
  const lead = d.evaluated && h("p", {class: "small lead"},
    `戦略ごとの R と決済は今の値、営業日と強さ t は朝の集計（${stamp(d.evaluated)}）です。判定も朝の集計で行います。`);
  const now = d.short && shortLane(d.short);
  const groups = (wanted) => d.groups.filter((g) => (g.key === "candidate") === wanted)
    .map((g) => list(`${g.title} ${g.items.length} 本`, g.items.map(onDemo)));
  const asked = groups(true);
  return h("div", {},
    down,
    h("section", {class: "group top"}, h("p", {class: "label"}, "デモの損益（確認中の戦略の合計）"), heroPnl(d.r, "R"),
      h("p", {class: "small"}, pnl(d.net), `　決済 ${num(d.trades)} 回`,
        d.today.trades > 0 && ["　今日 ", pnl(d.today.net)]), small(demoAccount(d.demo_account)), host),
    h("div", {class: "cols"},
      h("div", {}, card(null, curve("forward", {title: "累計の損益（デモ、円）", points: d.curve})
          ?? empty("グラフは 2 日目から出ます"),
        small(`枠 ${d.slots[0]} / ${d.slots[1]} 本`),
        fold("rules", "本番候補になる条件・デモから外れる条件", () => md(d.rules.join("\n")))),
        asked.length > 0 && [lead, asked]),
      h("div", {}, !asked.length && lead, groups(false),
        small("合格の強い順、同じ強さなら R の大きい順です。目標の日数と回数は、合格の強さで違います。"), now)));
}

/** The short lane: modules for the market of now, on the demo only, judged all together on one day. */
function shortLane(s) {
  const on = s.items.filter((x) => x.state !== "ended"), over = s.items.filter((x) => x.state === "ended");
  return [list(`短期枠（今の相場向け、デモだけ） ${s.slots[0]} / ${s.slots[1]} 本`,
      on.length ? on.map(ofNow) : empty("いま動いているものはありません"),
      over.length > 0 && item(null, fold("short-over", `終わったもの ${over.length} 本`, () => over.map(ofNow)))),
    s.judged ? notice("info", h("span", {}, "まとめての判定: "), md(s.judged))
      : s.judge_on && small(`${isoDay(s.judge_on)}に、全部の取引をまとめて 1 回だけ判定します（いま決済 ${num(s.closes)} 回）。`,
        "それまで合計の成績は出しません。本番には出ません。")];
}

const ofNow = (x) => item(null,
  line(h("b", {}, wrapped(x.name)), x.entered ? pnl(x.r, "R", "b") : chip(x.state_ja)),
  x.entered && line([`${isoDay(x.entered)}から ${x.days} 営業日`], `決済 ${num(x.closes)} 回`, "small"),
  x.state === "running" && small(`次の点検 ${isoDay(x.next)}、遅くとも ${isoDay(x.last)}まで`),
  x.why && small(`終わった理由: ${x.why}`),
  small("今だけの理由: ", x.why_now), small("終わる条件: ", x.ends_when));

const goal = (name, have, need, digits) => {
  const part = need > 0 ? Math.min(1, Math.max(0, have / need)) : 1;
  const bar = h("i", {});
  bar.style.width = `${part * 100}%`;
  return h("div", {class: part >= 1 ? "done" : null}, h("span", {}, name),
    h("span", {}, `${num(have, digits)} / ${num(need, digits)}`), h("div", {class: "track"}, bar));
};

function onDemo(m) {
  const x = m.demo;
  return item(`#/module/${m.name}@${m.version}`, line(h("b", {}, wrapped(m.name)), x ? pnl(x.r, "R", "b") : chip(m.status_ja)),
    m.summary && h("p", {class: "small clamp"}, m.summary),
    m.tier && line([PASSED[m.tier], m.slow && "・取引が少ない戦略"], x && m.status === "forward" && nextLook(x), "small"),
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
  line(h("b", {}, wrapped(m.name)), m.gate ? verdict(m.gate.passed, m.tier) : chip(m.status_ja)),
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
  const block = (ts) => h("div", {class: "card list"}, h("a", {class: "item head", href: `#/module/${ts[0].name}@${ts[0].version}`}, h("b", {}, wrapped(ts[0].name)),
      ts[0].summary && h("p", {class: "small clamp"}, ts[0].summary)),
    more(`block:${ts[0].id}`, ts, 4, (xs) => h("div", {}, xs.map((t) => testRow(t)))));
  const when = (ts) => ts[0].ts ? day(ts[0].ts) : "日時の記録なし";
  const days = (xs) => {                              // one heading for the neighbours of one day
    const of = [];
    for (const ts of xs) {
      if (of.at(-1)?.name === when(ts)) of.at(-1).blocks.push(ts);
      else of.push({name: when(ts), blocks: [ts]});
    }
    return of.map((x) => h("section", {class: "group"}, h("h2", {}, x.name), x.blocks.map(block)));
  };
  return h("div", {}, more("blocks", blocks, 12, (xs) => h("div", {}, days(xs))),
    d.tests.length < d.count && small(`新しいほうから ${d.tests.length} 回分です。前のものは、それぞれの戦略の画面にあります。`));
}

const month = (iso) => iso ? isoDay(iso.slice(0, 7)) : "—";
/** The months of a test, or its days when it lies within one month. */
const span = (t) => [t.from, t.to].map(month(t.from) === month(t.to) ? isoDay : month).join("〜");
export const testRow = (t, version) => item(`#/test/${t.id}`,
  line(t.params || "設定なし", t.why ? h("small", {}, t.why) : pnl(t.net, "円", "b")),
  line([span(t), !t.why && `　${num(t.trades)} 回`, !t.why && t.pf ? `　PF ${num(t.pf, 2)}` : "",
    version && t.version !== version && "　別の版"], !t.why && pnl(t.r, "R"), "small"));

export async function test({args: [id]}) {
  const d = await api(`test/${id}`);
  return h("div", {class: "read"},
    h("section", {class: "group top"}, h("h2", {class: "title"}, wrapped(d.name)), d.summary && h("p", {}, d.summary),
      d.failed ? notice("fault", d.failed) : [heroPnl(d.net),
        h("p", {class: "small"}, pnl(d.r, "R"), `　${num(d.trades)} 回`)],
      d.mismatch && notice("fault", `取引記録とテスターの合計が違います: ${d.mismatch}`)),
    (d.curve.length > 1 || d.stats) && card(null, curve(`test:${id}`, {title: "累計の損益", points: d.curve}),
      d.stats && stats(`test:${id}`, d.stats)),
    !d.failed && !d.stats && card(null, empty("取引の記録が残っていません")),
    card("条件", h("dl", {class: "facts"}, [["設定", d.params || "なし"], ["期間", `${isoDay(d.from)}〜${isoDay(d.to)}`],
      ["実行", stamp(d.ts)], d.quality !== null && ["実ティック", percent(d.quality)], d.symbol && ["銘柄", d.symbol]]
      .filter(Boolean).map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v)))),
    h("a", {class: "big", href: `#/module/${d.name}@${d.version}`}, "この戦略を開く")),
    small("研究 AI の探索テストです。いちばん新しい期間は、ゲートの最終確認に取っておくので含みません。"));
}

/** What a list of trades adds up to: the figures, the months, and how the trades split. */
export function stats(id, st) {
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
