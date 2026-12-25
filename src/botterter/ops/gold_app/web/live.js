// 本番: the real account, or the rehearsal while one runs: its state, what waits for an answer, and the operations.
import {act, howToStop, question, stopAll} from "./act.js";
import {code, inline} from "./md.js";
import {api} from "./net.js";
import {silent} from "./settings.js";
import {card, clock, day, dot, empty, h, hero, icon, item, line, list, meter, more, notice, num, pnl, press, scarce,
  sheet, small, stamp, tiles, yen} from "./ui.js";

const KEPT = "gold.live.2";                           // the last live screen, for when the PC cannot be reached
let drawn = "";
localStorage.removeItem("gold.live");                 // as the first version of the app kept it

export async function live({quiet, me, again}) {
  const [d, todo] = await Promise.all([api("live"), api("todo")]);
  localStorage.setItem(KEPT, JSON.stringify({d, todo}));
  return page(d, todo, {quiet, again, setup: setup(me)});
}

/** What this device still lacks. */
function setup(me) {
  const off = silent(me);
  return me.pin && !off ? null : [me.pin ? "この端末は通知がオフです。" : off ? "通知がオフで、暗証番号もまだありません。"
    : "再開や昇格に使う暗証番号が、まだありません。", h("a", {href: "#/settings"}, "設定を開く")];
}

/** The page as it was last seen on this device (undefined: never): while the PC is asked at the start, and with the
 *  error when it does not answer. */
export function lastLive(error = null, quiet = false) {
  try {
    const kept = JSON.parse(localStorage.getItem(KEPT) ?? "null");
    return kept ? page(kept.d, kept.todo, {quiet, old: {error}}) : undefined;
  } catch (e) {                                       // kept by another version of the app
    console.warn("the last state cannot be shown:", e);
    localStorage.removeItem(KEPT);
    return undefined;
  }
}

/** old: this is not the state of now. null: the same is on the screen already. */
function page(d, todo, {quiet, again, setup: lacks = null, old = null}) {
  const same = JSON.stringify([{...d, now: 0, age_min: 0}, todo, lacks?.[0], old, old?.error?.message]);
  if (quiet && same === drawn) {                      // leave the page alone, only the clock goes on
    document.getElementById("asof")?.replaceChildren(...asOf(d));
    return null;
  }
  drawn = same;
  const lost = old?.error;
  return h("div", {},
    old ? stale(old.error, d.now) : state(d, again),
    d.rehearsal && notice("info", h("b", {}, "リハーサル中"), "　2 つ目のデモ口座で、本番と同じしくみを動かしています。"),
    lacks && notice("info", lacks),
    !lost && todo.length > 0 && asks(todo),
    d.account && balance(d.account),
    !lost && operations(d),
    h("div", {class: "cols"},
      h("div", {}, d.account && room(d.account), d.account && positions(d)),
      h("div", {}, modules(d), agenda(d), d.account && health(d))));
}

/** What waits for an answer; each opens with its evidence and its buttons. */
const asks = (todo) => h("section", {class: "group asks"}, h("h2", {}, `要対応 ${todo.length} 件`),
  h("div", {class: "card list"}, todo.map((t) => h("button", {class: "item", type: "button",
    onclick: () => question(t)}, dot("new"), h("span", {}, t.title.replaceAll("`", "")), icon("next")))));

function stale(error, ts) {
  const kept = `下は ${stamp(ts)} の状態です。今とは違うことがあります。`;
  return error ? h("section", {class: "state stop"}, h("p", {}, dot("stop"), h("b", {}, "つながりません")),
    h("p", {}, error.message, " ", kept), h("h3", {}, "本番を止めるとき"), howToStop())
    : h("section", {class: "state calm"}, h("p", {}, dot("wait"), h("b", {}, "つないでいます"), h("span", {}, kept)));
}

const asOf = (d) => [clock(d.now), " 現在", d.age_min === null || d.age_min >= 1.5
  ? `・EA の応答は${d.age_min === null ? "なし" : ` ${num(d.age_min)} 分前`}` : "", icon("refresh")];

/** What holds trading, the most serious first, and the way out of it; one quiet line while it trades. */
function state(d, again) {
  const at = h("button", {class: "asof", id: "asof", type: "button", "aria-label": "新しくする", onclick: again}, asOf(d));
  const near = (d.account?.room ?? []).filter((r) => r.left > 0 && scarce(r.left, r.whole));
  const lines = [...d.states.map((x) => [x.level, inline(x.text)]), ...near.map((r) =>
    ["fault", [h("b", {}, `損失の上限（${r.name}）まで、あと ${yen(r.left)}`), "です"]])];
  if (!lines.length) {
    return h("section", {class: "state calm"}, h("p", {}, dot("good"), h("b", {}, "稼働中"), h("span", {}, "新規エントリーあり")),
      at);
  }
  return h("section", {class: `state ${lines[0][0]}`},
    lines.map(([level, text]) => h("p", {}, dot(level), h("span", {}, text))),
    d.held && h("button", {class: "big", type: "button", onclick: press(() => act({op: "resume"}))}, icon("play"),
      "取引を再開する"),
    h("p", {class: "right"}, at));
}

function balance(a) {
  const part = (v) => pnl(a.balance > v ? 100 * v / (a.balance - v) : null, "%");
  return h("section", {class: "group top"}, h("p", {class: "label"}, "残高"), hero(a.balance),
    h("p", {class: "small"}, "含み損益 ", pnl(a.equity - a.balance), `　有効証拠金 ${yen(a.equity)}`),
    h("div", {class: "card"}, tiles(Object.entries(a.nets).map(([name, v]) => [name, pnl(v), part(v)]))));
}

// ---------------------------------------------------------------- the operations
const quick = (name, label, f, kind = "") => h("button", {class: `quick ${kind}`, type: "button", onclick: press(f)},
  h("span", {}, icon(name)), label);
const choice = (name, title, text, f) => h("button", {class: "choice", type: "button", onclick: press(f)}, icon(name),
  h("span", {}, h("b", {}, title), text && h("small", {}, text)), icon("next"));

function operations(d) {
  return h("section", {class: "group", "aria-label": "操作"}, h("div", {class: "quicks"},
      quick("stop", "全停止", stopAll, "danger"),
      d.paused ? quick("play", "新規を再開", () => act({op: "unpause"}))
        : quick("pause", "新規を止める", () => act({op: "pause"})),
      quick("moon", "休む", () => rest(d)), quick("more", "その他", () => others(d))));
}

/** One of several things to do; the sheet goes once it was taken up. */
const pick = (title, intro, rows) => sheet(title, (close) => h("div", {class: "choices"}, intro && h("p", {}, intro),
  rows.map(([name, label, text, f]) => choice(name, label, text, async () => { await f(); close(); }))));

function rest(d) {
  const go = (key) => () => act({op: "rest", key});
  pick("決済して休む", "建玉を閉じ、時間になるまで取引しません。そのあとは自動で再開します。", [
    ["moon", "1 時間", "", go("1h")], ["moon", "4 時間", "", go("4h")],
    ["moon", "翌営業日まで", `${day(d.next_day)} ${clock(d.next_day)} に再開`, go("day")]]);
}

function others(d) {
  const windows = d.rests.map((r) => ["undo", `${stamp(r.from)}〜${stamp(r.to)}`,
    `${r.name || "時刻指定"}${r.on ? "・いま休み中" : ""}`, () => act({op: "cancel", key: r.key})]);
  const known = d.removable.map((m) => ["remove", m.name, m.text, () => act({op: "remove", key: m.key})]);
  pick("その他の操作", null, [
    ["event", "イベントを登録", "その時間は建玉を閉じ、新規も出しません", async () => event()],
    windows.length > 0 && ["undo", "休み・予定を取り消す", `${windows.length} 件`,
      async () => pick("休み・予定を取り消す", "取り消すものを選びます。", windows)],
    known.length > 0 && ["remove", "モジュールを外す", "選んだモジュールだけ止めます",
      async () => pick("モジュールを外す", "外すものを選びます。次の画面で、もう一度確かめます。", known)],
    ["power", "MT5 を再起動", "EA の応答がないとき", () => act({op: "restart"})]].filter(Boolean));
}

/** In Japan's time, for a field of the page: 2026-12-26T21:30. */
const field = (ts) => new Date((ts + 9 * 3600) * 1000).toISOString().slice(0, 16);

function event() {
  sheet("イベントを登録", (close) => {
    const now = Date.now() / 1000;
    const input = (id, attrs) => h("input", {id: `event-${id}`, required: true, ...attrs});
    const when = input("when", {type: "datetime-local", value: field(Math.ceil(now / 3600) * 3600),
      min: field(now - 86400)});
    const before = input("before", {inputmode: "numeric", value: "30", maxlength: "4"});
    const after = input("after", {inputmode: "numeric", value: "60", maxlength: "4"});
    const name = input("name", {maxlength: "40", placeholder: "例: FRB 議長の講演"});
    const line = (id, label, el) => h("div", {class: "field"}, h("label", {for: `event-${id}`}, label), el);
    const send = async () => {
      await act({op: "event", when: when.value.slice(0, 16), before: before.value, after: after.value,
        name: name.value});
      close();
    };
    return h("form", {onsubmit: (e) => { e.preventDefault(); press(send)({currentTarget: e.submitter}); }},
      line("name", "名前", name), line("when", "日時（日本時間）", when),
      h("div", {class: "pair"}, line("before", "何分前から", before), line("after", "何分後まで", after)),
      small("この間は建玉を閉じ、新規も出しません。雇用統計などの指標は、登録しなくても自動で止まります。"),
      h("button", {class: "big strong", type: "submit"}, "登録する"));
  });
}

// ---------------------------------------------------------------- the rest of the page
function room(a) {
  return card("損失の上限まで", a.room.map((r) => meter(r.name, r.left, r.whole, `あと ${yen(Math.max(0, r.left))}`)),
    small("上限に達すると、EA が全部決済します。「今日」は翌営業日に自動で再開し、ほかは「再開」を押すまで止まります。",
      a.counted && ` ${a.counted}。`));
}

const price = (v) => v ? num(v, 2) : "なし";
function positions(d) {
  const row = (p) => item(null, line(code(p.name), pnl(p.profit, "円", "b")),
    line([p.side === "buy" ? "買い" : "売り", ` ${num(p.lots, 2)} ロット　${num(p.price, 2)}　${stamp(p.time)} から`], null,
      "small"),
    line(`損切り ${price(p.sl)}　利確 ${price(p.tp)}`, null, "small"));
  return list(`建玉 ${d.position_count} 件`, d.positions.map(row),
    d.position_count === 0 && empty("いまは建玉がありません"),
    d.position_count > d.positions.length && small(`くわしく出せるのは ${d.positions.length} 件までです。`),
    d.other_positions > 0 && small(`ほかに、EA が触らない建玉が ${d.other_positions} 件あります。`));
}

function modules(d) {
  return list(`本番のモジュール ${d.modules.length} 本`,
    d.modules.map((m) => item(null, line(code(m.name), pnl(m.r, "R", "b")),
      line([`${m.trades} 回（${m.wins} 勝）　`, pnl(m.net)], m.trial && `試用 ${m.trial[0]} / ${m.trial[1]} 回`, "small"),
      m.expected && line(m.expected, null, "small"),
      m.why ? notice("stop", `本番から外れます: ${m.why}`)
        : meter("外す基準まで", m.left_r, m.limit_r, `あと ${num(m.left_r, 1)} R`))),
    d.modules.length === 0 && empty("本番のモジュールはまだありません"),
    d.waiting.length > 0 && small("組み込み待ち: ", d.waiting.map((w) => [code(w.name), " "])));
}

function agenda(d) {
  const row = (x) => item(null, line(x.name || "休み", [day(x.ts ?? x.from), " ", h("b", {}, clock(x.ts ?? x.from))]),
    line(`${clock(x.from)}〜${day(x.from) === day(x.to) ? "" : `${stamp(x.to).split(" ")[0]} `}${clock(x.to)} は建玉なし`,
      x.on ? "休み中" : x.key && "登録した休み", "small"));
  const all = [...d.rests, ...d.agenda].sort((a, b) => a.from - b.from);
  return list("予定", more("agenda", all, 5, (xs) => h("div", {}, xs.map(row))),
  d.agenda.length === 0 && empty(d.calendar ? "7 日以内に、止まる指標はありません" : "指標カレンダーを読めませんでした"));
}

const LIGHT = {OK: "good", NG: "fault"};
const health = (d) => card("MT5 の状態", h("p", {class: "lights"},
  Object.entries(d.health).map(([k, v]) => h("span", {}, dot(LIGHT[v] ?? "rest"), `${k} ${v}`))));
