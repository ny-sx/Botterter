// 本番 (the real account, or the rehearsal while one runs) and 成績, its results.
import {columns, curve} from "./charts.js";
import {api} from "./net.js";
import {card, chip, clock, code, day, empty, fold, h, inline, isoDay, md, meter, more, num, percent, pnl, serverDay,
  scarce, small, stamp, tiles, yen} from "./ui.js";

const KEPT = "gold.live";                             // the last live screen, for when the PC cannot be reached
const SEVERITY = {"🛑": "critical", "⛔": "critical", "⚠": "serious", "⏸": "warning", "⏳": "warning"};
let drawn = "";

export function howToStop() {
  return h("ol", {}, h("li", {}, "Discord で ", h("code", {}, "/gold_stop"), " を実行します。確認なしで、すぐ全部決済して止まります。"),
    h("li", {}, "Discord も返事をしないとき（PC か回線が落ちているとき）は、スマホの MT5 アプリの「トレード」で、建玉の行を左にスワイプして"
      + "閉じます。損切りと利確は XM のサーバーにあるので、PC が落ちても残っています。"));
}

export async function live({quiet}) {
  const [d, todo] = await Promise.all([api("live"), api("todo")]);
  localStorage.setItem(KEPT, JSON.stringify({d, todo}));
  return page(d, todo, quiet);
}

/** The page as it was last seen on this device (undefined: never): while the PC is asked at the start, and with the
 *  error when it does not answer. */
export function lastLive(error = null, quiet = false) {
  try {
    const kept = JSON.parse(localStorage.getItem(KEPT) ?? "null");
    return kept ? page(kept.d, kept.todo, quiet, {error}) : undefined;
  } catch (e) {                                       // kept by another version of the app
    console.warn("the last state cannot be shown:", e);
    localStorage.removeItem(KEPT);
    return undefined;
  }
}

/** old: this is not the state of now. null: the same is on the screen already. */
function page(d, todo, quiet, old = null) {
  const same = JSON.stringify([{...d, now: 0, age_min: 0}, todo, old, old?.error?.message]);
  if (quiet && same === drawn) {                      // leave the page alone, only the clock goes on
    document.getElementById("asof")?.replaceChildren(...asOf(d));
    return null;
  }
  drawn = same;
  return h("div", {},
    old && banner(old.error, d.now),
    d.rehearsal && h("p", {class: "note"}, "🧪 リハーサル中です。2 つ目のデモ口座で、本番と同じしくみを動かしています。"),
    !old && [state(d), h("p", {class: "small", id: "asof"}, asOf(d))],
    todo.length > 0 && card(`要対応 ${todo.length} 件`, todo.map(question)),
    h("div", {class: "cols"},
      h("div", {}, d.account && account(d.account), d.account && room(d.account), d.account && health(d), stopping()),
      h("div", {}, d.account && positions(d), modules(d), agenda(d))));
}

function banner(error, ts) {
  const kept = h("p", {}, `下は ${stamp(ts)} の状態です。今とは違うことがあります。`);
  return error ? h("section", {class: "state critical"}, h("p", {}, `📡 ${error.message}`), kept,
    h("h3", {}, "本番を止めるとき"), howToStop())
    : h("section", {class: "state"}, h("p", {}, "⏳ ", h("b", {}, "つないでいます…")), kept);
}

const later = (el) => { el.classList.add("later"); return el; };      // on a phone after the right column
const stopping = () => later(card("止めるとき", howToStop(), small("操作のボタンは、次の段階でこの画面に入ります。")));

const asOf = (d) => [`${stamp(d.now)} 現在`, d.age_min === null ? "" : `・EA の最後の応答は${d.age_min < 1.5 ? "たった今"
  : ` ${num(d.age_min)} 分前`}`];

function state(d) {
  const lines = d.states.map((x) => h("p", {}, `${x.icon} `, inline(x.text)));
  const near = (d.account?.room ?? []).filter((r) => r.left > 0 && scarce(r.left, r.whole));
  return [lines.length ? h("section", {class: `state ${SEVERITY[d.states[0].icon] ?? "rest"}`}, lines)
    : h("section", {class: "state good"}, h("p", {}, "🟢 ", h("b", {}, "稼働中"), "（新規エントリーあり）")),
  near.length > 0 && h("section", {class: "state serious"}, near.map((r) =>
    h("p", {}, "⚠ ", h("b", {}, `損失の上限（${r.name}）まで、あと ${yen(r.left)}です`))))];
}

const BUTTONS = {candidate: "「本番に昇格」か「見送り」", fix: "「Merge」か「Discard」", decision: "選択肢か「その他」"};
function question(t) {
  return h("article", {class: "todo"}, h("h3", {}, inline(t.title)),
    t.text && fold(`todo:${t.ref}`, "くわしく", () => md(t.text)),
    t.options.length > 0 && !t.text.includes(t.options[0]) && h("ul", {}, t.options.map((o) => h("li", {}, o))),
    small(`答えは、Discord の投稿のボタン（${BUTTONS[t.kind]}）で。`,
      t.ref.startsWith("module/") && [" ", h("a", {href: `#/${t.ref}`}, "このモジュールの記録を見る")]));
}

function account(a) {
  const share = (v) => pnl(a.balance > v ? 100 * v / (a.balance - v) : null, "%");
  return card(null, h("p", {class: "label"}, "残高"), h("p", {class: "hero"}, yen(a.balance)),
    h("p", {class: "small"}, "含み損益 ", pnl(a.equity - a.balance), `・有効証拠金 ${yen(a.equity)}`),
    tiles(Object.entries(a.nets).map(([name, v]) => [name, pnl(v), share(v)])));
}

function room(a) {
  return card("損失の上限まで", a.room.map((r) => meter(r.name, r.left, r.whole, `あと ${yen(Math.max(0, r.left))}`)),
    small("上限に達すると、EA が全部決済します。「今日」は翌営業日に自動で再開し、ほかは「再開」を押すまで止まります。",
      a.counted && ` ${a.counted}。`));
}

const price = (v) => v ? num(v, 2) : "なし";
function positions(d) {
  const row = (p) => h("div", {class: "row"},
    h("div", {}, h("p", {}, code(p.name)),
      h("p", {class: "small"}, `${p.side === "buy" ? "買い" : "売り"} ${num(p.lots, 2)} ロット @${num(p.price, 2)}`,
        `・${stamp(p.time)} から`),
      h("p", {class: "small"}, `損切り ${price(p.sl)}・利確 ${price(p.tp)}`)),
    h("div", {class: "n"}, pnl(p.profit, "円", "b")));
  return card(`建玉 ${d.position_count} 件`, d.positions.map(row),
    d.position_count === 0 && empty("いまは建玉がありません"),
    d.position_count > d.positions.length && small(`くわしく出せるのは ${d.positions.length} 件までです。`),
    d.other_positions > 0 && small(`ほかに、EA が触らない建玉が ${d.other_positions} 件あります。`));
}

function modules(d) {
  return card(`本番のモジュール ${d.modules.length} 本`,
    d.modules.map((m) => h("div", {class: "block"},
      h("div", {class: "row"}, h("p", {}, code(m.name), " ",
        m.trial && chip(`試用 ${m.trial[0]}/${m.trial[1]} 回`)), h("p", {class: "n"}, pnl(m.r, "R", "b"))),
      h("p", {class: "small"}, `${m.trades} 回（${m.wins} 勝）・`, pnl(m.net)),
      m.expected && h("p", {class: "small"}, m.expected),
      m.why ? h("p", {class: "alarm"}, `⛔ 本番から外れます: ${m.why}`)
        : meter("外す基準まで", m.left_r, m.limit_r, `あと ${num(m.left_r, 1)} R`))),
    d.modules.length === 0 && empty("本番のモジュールはまだありません"),
    d.waiting.length > 0 && small("組み込み待ち: ", d.waiting.map((w) => [code(w.name), " "])));
}

function agenda(d) {
  const line = (x) => h("li", {}, h("b", {}, `${day(x.ts)} ${clock(x.ts)}`), ` ${x.name}`,
    h("small", {}, `${clock(x.from)}〜${clock(x.to)} は建玉なし`));
  return card("予定", d.rests.map((r) => h("p", {class: "note"},
    `💤 ${r.on ? "休み中" : "休み"}: ${stamp(r.from)}〜${stamp(r.to)}`,
    r.name && `（${r.name}）`)),
  d.agenda.length > 0 ? more("agenda", d.agenda, 4, (xs) => h("ul", {class: "plain"}, xs.map(line)))
    : empty(d.calendar ? "7 日以内に、止まる指標はありません" : "指標カレンダーを読めませんでした"));
}

const MARK = {OK: "✓", NG: "⚠"};
const health = (d) => later(card("MT5 の状態", h("p", {class: "chips"},
  Object.entries(d.health).map(([k, v]) => chip(`${MARK[v] ?? "💤"} ${k} ${v}`, v === "NG" ? "bad" : "")))));

// ---------------------------------------------------------------- 成績
/** A closed trade; named: in a list of several modules. */
export function trade(t, named = true) {
  const time = `${stamp(t.opened)}→${clock(t.closed)}`;
  const how = `${t.side} ${num(t.lots, 2)}・${t.why}`;
  return h("div", {class: "row"},
    h("div", {}, h("p", {}, named ? code(t.name) : time), h("p", {class: "small"}, named ? `${time}・${how}` : how)),
    h("div", {class: "n"}, pnl(t.net, "円", "b"), h("small", {}, pnl(t.r, "R"))));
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
let span = "day";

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
    return card(null, empty("本番の取引は、まだありません。最初の決済のあと、ここに日・週・月の成績が出ます。"));
  }
  const total = sum(d.days, "net");
  const trades = sum(d.days, "trades");
  const loss = -sum(d.days, "loss");
  const other = sum(d.days, "other");
  let net = 0;
  let r = 0;
  const points = d.days.map((x) => [x.day, net += x.net, r += x.r]);
  const chart = h("div", {});
  const draw = () => {
    const by = SPANS[span];
    const to = (k) => () => {
      span = k;
      draw();
    };
    chart.replaceChildren(
      h("div", {class: "seg", role: "group", "aria-label": "まとめ方"}, Object.entries(SPANS).map(([k, x]) =>
        h("button", {"aria-pressed": String(k === span), onclick: to(k)}, x.name))),
      columns(`results:${span}`, {title: `${by.name}ごとの損益`, items: grouped(d.days, by).slice(-by.keep),
        head: by.name}));
  };
  draw();
  const now = Object.entries({今日: "day", 今週: "week", 今月: "month"}).map(([name, k]) =>
    [name, pnl(sum(d.days.filter((x) => SPANS[k].of(x.day) === SPANS[k].of(d.today)), "net"))]);
  return h("div", {},
    d.rehearsal && h("p", {class: "note"}, "🧪 リハーサル（2 つ目のデモ口座）の成績です。"),
    h("div", {class: "cols"},
      h("div", {},
        card(null, h("p", {class: "label"}, "通算の損益"), h("p", {class: "hero"}, pnl(total)),
          h("p", {class: "small"}, pnl(r, "R"), `・${isoDay(d.days[0].day)} から`),
          tiles([...now, ["取引", `${num(trades)} 回`], ["勝率", trades ? percent(sum(d.days, "wins") / trades) : "—"],
            ["PF", loss ? num(sum(d.days, "gain") / loss, 2) : "—"]]),
          Math.abs(other) >= 1 && small("このほかに、入出金などが ", yen(other), " あります。")),
        card(null, curve("results", {title: "累計の損益", points}) ?? empty("グラフは 2 日目から出ます")),
        card(null, chart)),
      h("div", {},
        card("モジュールごと", d.modules.map((m) => h("div", {class: "row"},
          h("div", {}, h("p", {}, code(m.name)), h("p", {class: "small"}, `${m.trades} 回（${m.wins} 勝）`),
            m.expected && h("p", {class: "small"}, m.expected)),
          h("div", {class: "n"}, pnl(m.net, "円", "b"), h("small", {}, pnl(m.r, "R"))))),
        d.modules.length === 0 && empty("まだありません")),
        card("取引", d.trades.length ? more("trades", d.trades, 12, (xs) => h("div", {}, xs.map((t) => trade(t))))
          : empty("まだありません")),
        small("PF = 利益の合計 ÷ 損失の合計。1 日の区切りは、日本時間の 7 時（夏は 6 時）です。"))));
}

