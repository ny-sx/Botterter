// 本番: the real account, or the rehearsal while one runs: its state, what waits for an answer, and the operations.
import {act, howToStop, question, stopAll} from "./act.js";
import {inline, named, page as pageOf, plain, wrapped} from "./md.js";
import {api, ours, Unreachable} from "./net.js";
import {silent} from "./settings.js";
import {card, clock, day, dot, empty, fold, h, hero, icon, isoDay, item, line, list, meter, more, notice, num, pnl,
  press, scarce, sheet, small, stamp, tiles, yen, when} from "./ui.js";

const KEPT = "gold.live.3";                           // the last live screen, for when the PC cannot be reached
for (const old of ["gold.live", "gold.live.2"]) localStorage.removeItem(old);      // as earlier versions kept it

/** The state does not wait long for the questions. */
export async function live({quiet, me, again}) {
  const state = api("live");
  const late = state.then(() => new Promise((done) => { setTimeout(done, 3000, null); }));
  const [d, todo] = await Promise.all([state, Promise.race([api("todo").catch(noQuestions), late])]);
  const all = page(d, todo, {quiet, again, setup: setup(me)});
  localStorage.setItem(KEPT, JSON.stringify({d, todo}));                // only what can be shown is worth keeping
  return all;
}

/** The questions are not the state: when only they do not come, the page stands and says so (null). Of a PC that is not
 *  there the state tells. */
function noQuestions(e) {
  if (e.status === 401) throw e;
  return null;
}

/** What this device still lacks. */
function setup(me) {
  const off = silent(me);
  return me.pin && !off ? null : [me.pin ? "この端末は通知がオフです。" : off ? "通知がオフで、暗証番号もまだありません。"
    : "再開や昇格に使う暗証番号が、まだありません。", h("a", {href: "#/settings"}, "設定を開く")];
}

/** The page as it was last seen on this device: while the PC is asked at the start (undefined: never seen), and with
 *  the error when there is no answer about now. */
export function lastLive(error = null, quiet = false, again = undefined) {
  try {
    const kept = JSON.parse(localStorage.getItem(KEPT) ?? "null");
    if (kept) return page(kept.d, kept.todo, {quiet, again, old: {error}});
  } catch (e) {                                       // kept by another version of the app
    console.warn("the last state cannot be shown:", e);
    localStorage.removeItem(KEPT);
  }
  return error ? h("div", {}, stale(error, null, again)) : undefined;
}

/** old: this is not the state of now. null: the same is on the screen already. What a page shows is kept on the page
 *  itself: two refreshes can overtake each other. */
function page(d, todo, {quiet, again, setup: lacks = null, old = null}) {
  const why = old?.error;
  const same = JSON.stringify([{...d, now: 0, age_min: 0}, todo, lacks?.[0], old && [d.now, why?.message]]);
  if (quiet && same === document.getElementById("main").firstElementChild?.same) {
    const at = document.getElementById("asof");       // only the clock goes on
    at?.replaceChildren(...asOf(d));
    at?.setAttribute("aria-label", asOfSaid(d));
    return null;
  }
  const lost = why instanceof Unreachable;            // the PC does not even answer: nothing can be sent
  const at = old ? `（${stamp(d.now)}）` : "";         // beside the figures that somebody may act on
  const asked = !lost && (todo === null || todo.length > 0);
  const questions = !lost && (todo === null ? notice("fault", "答えが要るものを、いま読めません。") : todo.length > 0 && asks(todo));
  const phone = matchMedia("(max-width: 899px)").matches;
  const top = old ? stale(why, d, again, asked) : state(d, again, asked);
  const buttons = !lost && operations(d, old !== null);
  const urgent = phone && !top.classList.contains("calm");      // under a large box and the balance the tabs hid them
  const all = h("div", {},
    top, urgent && buttons,
    lacks && notice("info", lacks),
    !phone && questions,
    d.account && balance(d.account, at),
    !urgent && buttons,
    phone && questions,
    h("div", {class: "cols"},
      h("div", {}, d.account && positions(d, at), d.account && room(d.account, at), agenda(d)),
      h("div", {}, modules(d), health(d))));
  all.same = same;
  return all;
}

/** What waits for an answer; each opens with its evidence and its buttons. */
const asks = (todo) => h("section", {class: "group asks"}, h("h2", {}, `答えが要るもの ${todo.length} 件`),
  h("div", {class: "card list"}, todo.map((t) => h("button", {class: "item", type: "button",
    onclick: press(() => question(t))}, dot("new"), h("span", {}, t.title.replaceAll("`", "")), icon("next")))));

// ---------------------------------------------------------------- the state, with 全停止 beside it
const lit = (level, ...text) => h("p", {class: "light"}, dot(level), h("span", {}, text));
/** 全停止 is the first of the operations, left of 新規を止める; on a phone it is the only one (human decisions 2026-12-26), so
 *  the questions come after the operations there, and on a fault or a hold the balance, too. On the PC it stands in the box at the top as well when something pushes
 *  the operations down: a fault, a hold, a question, a low screen (spare: only that one needs it). twin false: the page
 *  has no operations, as without the PC, and this is the only 全停止 on a phone, too. */
const halt = (spare = false, twin = true) => h("button", {class: ["halt", spare && "spare", twin && "twin"].filter(Boolean)
  .join(" "), type: "button", onclick: press(stopAll)},
  icon("stop"), "全停止");
const where = (d) => d?.rehearsal && small(["リハーサル中（2 つ目のデモ口座）", "本物のお金は動いていません"].map((x) =>
  h("span", {class: "whole"}, x)));
const way = (name, label, f) => h("button", {class: "big", type: "button", onclick: press(f)}, icon(name), label);

/** Not the state of now: the PC is being asked (error null), or it did not say. d: what was seen last, or null. */
function stale(error, d, again, asked) {
  const kept = d && `下は ${stamp(d.now)} の状態です。今とは違うことがあります。`;
  if (!error) {
    return h("section", {class: "state calm"}, h("div", {}, lit("wait", h("b", {}, "つないでいます")), small(kept)),
      halt(d && !asked), where(d));
  }
  const lost = error instanceof Unreachable;
  return h("section", {class: "state stop"},
    lit("stop", h("b", {}, lost ? "つながりません" : "今の状態を読めません")),
    h("p", {}, lost ? error.message : ours(error)
      ? "PC の中でエラーが起きています。「全停止」は使えます。ほかの操作は、効かないことがあります。"
      : "PC からは届きましたが、この画面を作れませんでした。アプリの不具合です。「全停止」は使えます。"),
    d && [h("p", {}, kept), where(d)],
    fold("stop-ways", lost ? "全停止も届かないとき" : "全停止が効かないとき", () => h("div", {}, howToStop(error),
      !lost && small(ours(error) ? `PC からの答え: ${error.message}` : `不具合の内容: ${error.message}`))),
    h("div", {class: "state-foot"}, h("button", {class: "text", type: "button", onclick: again && press(again)},
      "もう一度つなぐ"), halt(false, Boolean(d) && !lost)));
}

const asOf = (d) => [clock(d.now), d.why ? " に確認" : " 現在",            // why: the first line says how old it is
  !d.why && (d.age_min === null || d.age_min >= 1.5)
    ? `・EA の応答は${d.age_min === null ? "なし" : ` ${num(d.age_min)} 分前`}` : "", icon("refresh")];

const asOfSaid = (d) => `${asOf(d).slice(0, -1).join("")}。押すと新しくします`;
/** The sign on the button turns while the PC is asked, long enough to be seen. A second press asks again. */
const turning = (again) => async (e) => {
  const button = e.currentTarget;
  button.classList.add("asking");
  try {
    await Promise.all([again(), new Promise((done) => { setTimeout(done, 400); })]);
  } finally {
    button.classList.remove("asking");
  }
};

/** When the account is without a position next, windows that touch each other as one; not what goes on from the window
 *  that is on now. Without the calendar nothing is said: it would look as if nothing else came. */
function nextStop(d) {
  if (d.stopped || !d.calendar) return null;
  const end = (xs, from) => xs.reduce((to, x) => x.to > from && x.from <= to ? Math.max(to, x.to) : to, from);
  const early = (xs) => xs.toSorted((a, b) => a.from - b.from);
  // the box names the end of a rest and of a release each for itself (gold_holds.states): so does what is left out here
  const ahead = early([d.rests, d.agenda].map(early).flatMap((xs) => xs.filter((x) => x.from > end(xs, d.now))));
  const [first, second] = ahead;
  if (!first) return null;
  const to = end(ahead, first.from);
  return small(`次の停止 ${day(first.from) === day(d.now) ? "" : day(first.from)}${clock(first.from)}〜${
    day(first.from) === day(to) ? "" : day(to)}${clock(to)}（${first.name || "休み"}${second?.from <= to ? " ほか" : ""}）`);
}

/** What holds trading, the most serious first, and the way out of it; a quiet line while it trades. */
function state(d, again, asked) {
  const at = h("button", {class: "asof", id: "asof", type: "button", "aria-label": asOfSaid(d),
    onclick: turning(again)}, asOf(d));
  const near = (d.account?.room ?? []).filter((r) => r.left > 0 && scarce(r.left, r.whole));
  const holds = d.states.filter((x) => x.level !== "info");
  const infos = d.states.filter((x) => x.level === "info").map((x) => small(inline(x.text)));
  const says = holds.length ? holds.map((x) => lit(x.level, inline(x.text)))
    : [lit(d.closed ? "rest" : "good", h("b", {}, "稼働中")),
      d.closed ? small(`市場は閉まっています${d.account && d.modules.length ? "。開くと、自動で取引を続けます" : ""}`)
        : !infos.length && small("新規エントリーあり")];
  if (!holds.length && !near.length) {
    return h("section", {class: "state calm"}, h("div", {}, says, infos, at), halt(!asked), nextStop(d), where(d));
  }
  // a stop that was planned is grey, but not with a limit near
  const level = near.length && ["hold", "rest", undefined].includes(holds[0]?.level) ? "fault" : holds[0].level;
  return h("section", {class: `state ${level}`}, says,
    near.length > 0 && lit("fault", h("b", {}, "損失の上限が近づいています"), "（",
      near.map((r) => `${r.name} あと ${yen(r.left)}`).join("、"), "）"), infos,
    d.why && h("p", {}, d.why),
    nextStop(d), where(d),
    d.restart && way("power", "MT5 を再起動", () => act({op: "restart"})),
    d.stopped && way("play", "再開", () => act({op: "resume"})),
    h("div", {class: `state-foot ${d.restart && !d.stopped ? "apart" : ""}`}, at, !d.stopped && halt()));
}

function balance(a, at) {
  const part = (v) => pnl(a.balance > v ? 100 * v / (a.balance - v) : null, "%");
  return h("section", {class: "group top money"}, h("p", {class: "label"}, `残高${at}`), hero(a.balance),
    h("p", {class: "small"}, "含み損益 ", pnl(a.equity - a.balance), `　有効証拠金 ${yen(a.equity)}`),
    h("div", {class: "card"}, tiles(Object.entries(a.nets).map(([name, v]) => [name, pnl(v), part(v)]))));
}

// ---------------------------------------------------------------- the operations
const quick = (name, label, f, kind = "") => h("button", {class: `quick ${kind}`, type: "button", onclick: press(f)},
  h("span", {}, icon(name)), label);

/** What was stopped goes on here, but after 全停止: 再開 is in the box at the top. */
function operations(d, old) {
  const on = d.rests.filter((r) => r.on);
  return h("section", {class: "group operations", "aria-label": "操作"}, h("div", {class: "quicks"},
    !d.stopped && [
      quick("stop", "全停止", stopAll, "all"),
      d.paused ? quick("play", "新規を再開", () => act({op: "unpause"}))
        : quick("pause", "新規を止める", () => act({op: "pause"})),
      on.length === 0 ? quick("moon", "休む", () => rest(d, old))
        : quick("play", "休みを終える", () => on.length > 1 ? windows(d) : act({op: "cancel", key: on[0].key}))],
    quick("more", "その他", () => others(d))));
}

/** One of several things to do, [icon, name, what it means, f, how]; the sheet goes once it was taken up. how "now":
 *  the press does it, no page follows; "off": it would do nothing. */
const pick = (title, intro, rows) => sheet(title, (close) => h("div", {class: "choices"},
  intro.filter(Boolean).map((x) => h("p", {}, x)),
  rows.filter(Boolean).map(([name, label, text, f, how]) => h("button", {class: "choice", type: "button",
    disabled: how === "off", onclick: press(async () => { await f(); close(); })}, icon(name),
  h("span", {}, h("b", {}, label), text && h("small", {}, text)), how ? null : icon("next")))));

/** When the closed market opens, as far as that is known; 0: it is open. */
const opens = (d, now) => !d.closed ? 0 : d.opens && d.opens > now ? d.opens : Infinity;

/** No question follows: what a press does, and until when, stands on the button. old: d is what was seen last, maybe
 *  days ago; the market may have opened or closed since. */
function rest(d, old) {
  const now = Date.now() / 1000;
  const [open, known] = [opens(d, now), d.closed && d.opens > now ? `（${when(d.opens)} に開きます）` : ""];
  const ends = [["1h", "1 時間", now + 3600], ["4h", "4 時間", now + 4 * 3600],
    ["day", "翌営業日まで", d.next_day > now ? d.next_day : null]];
  const early = (end) => end && open < Infinity && end <= open;      // over before the market opens: it stops nothing
  const none = ends.every(([, , end]) => early(end));
  pick("決済して休む", [
    old && !known ? "押すと、すぐに建玉を全部閉じます（市場が閉まっていれば、開いてからです）。選んだ時刻まで、新規も出しません。"
      : !d.closed ? "押すと、すぐに建玉を全部閉じます。選んだ時刻まで、新規も出しません。"
        : none ? `市場は閉まっています${known}。どの休みも、開く前に終わるので、いまは選べません。`
          : known ? `市場は閉まっています${known}。開いたらすぐに建玉を全部閉じ、選んだ時刻まで取引しません。`
            : "市場は閉まっています。選んだ時刻までに開いたら、すぐに建玉を全部閉じ、その時刻まで取引しません。",
    !none && (d.paused ? "新規は止めたままなので、休みのあとも「新規を再開」を押すまで、新しい取引はしません。"
      : d.day_until > now ? `1 日の損失の上限で止まっているので、休みが先に終わっても、${when(d.day_until)} までは取引しません。`
        : "そのあとは、自動で再開します。"),
    ends.some(([, , end]) => early(end)) && "市場が開いてからも止めるには、「新規を止める」か「全停止」を使います。"],
  ends.map(([key, label, end]) => ["moon", label,
    end && `${when(end)} まで${early(end) ? "。市場が開く前に終わります" : ""}`,
    () => act({op: "rest", key}), early(end) ? "off" : "now"]));
}

/** Rests and events that are on or to come. */
const windows = (d) => pick("休み・予定を取り消す", ["取り消すものを選びます。次の画面で、もう一度確かめます。"],
  d.rests.map((r) => ["undo", `${stamp(r.from)}〜${stamp(r.to)}`,
    `${r.name || "時刻指定"}${r.on ? "・いま休み中" : ""}`, () => act({op: "cancel", key: r.key})]));

function others(d) {
  const known = d.removable.map((m) => ["remove", wrapped(m.name), m.text, () => act({op: "remove", key: m.key})]);
  pick("その他の操作", [], [
    ["event", "イベントを登録", "決めた時間だけ建玉を閉じ、新規も出しません", async () => event(d)],
    d.rests.length > 0 && ["undo", "休み・予定を取り消す", `${d.rests.length} 件`, async () => windows(d)],
    known.length > 0 && ["remove", "戦略を外す", `選んだ戦略だけ、${d.rehearsal ? "リハーサル" : "本番"}から外します`,
      async () => pick("戦略を外す", ["外すものを選びます。次の画面で、もう一度確かめます。"], known)],
    ["power", "MT5 を再起動", "EA の応答がないとき", () => act({op: "restart"})]]);
}

/** In Japan's time, for a field of the page: 2026-12-26T21:30. */
const field = (ts) => new Date((ts + 9 * 3600) * 1000).toISOString().slice(0, 16);
const count = (el) => Number(el.value.normalize("NFKC").trim() || NaN);

/** No submit button, and no time to begin with: the return key after the name must not register anything, and nothing
 *  is closed by a time that nobody chose. What a press will do stands over the button. */
function event(d) {
  sheet("イベントを登録", (close) => {
    const input = (id, attrs) => h("input", {id: `event-${id}`, required: true, oninput: () => tell(), ...attrs});
    const at = input("when", {type: "datetime-local", min: field(Date.now() / 1000 - 86400)});
    const before = input("before", {inputmode: "numeric", value: "30", maxlength: "4"});
    const after = input("after", {inputmode: "numeric", value: "60", maxlength: "4"});
    const name = input("name", {maxlength: "40", placeholder: "例: FRB 議長の講演"});
    const part = (id, label, el) => h("div", {class: "field"}, h("label", {for: `event-${id}`}, label), el);
    const says = h("div", {role: "status"});
    const go = h("button", {class: "big strong", type: "button", onclick: press(async () => {
      if (!form.reportValidity()) return;
      await act({op: "event", when: at.value.slice(0, 16), before: before.value, after: after.value, name: name.value});
      close();
    })}, "登録する");
    const window = () => {
      const t = Date.parse(`${at.value.slice(0, 16)}+09:00`) / 1000;
      const [from, to, now] = [t - 60 * count(before), t + 60 * count(after), Date.now() / 1000];
      if (!(to > from)) return small("日時を入れると、止まる時間がここに出ます。");
      const end = day(from) === day(to) ? clock(to) : when(to);
      const open = opens(d, now);                     // a closed market: nothing can be closed before
      const first = !open ? "登録すると" : open < Infinity ? "市場が開いたら" : "この間に市場が開いたら";
      go.disabled = to <= now;
      return to <= now ? notice("fault", `${when(from)}〜${end} は、もう過ぎています。`)
        : open < Infinity && to <= open ? notice("rest", `${when(from)}〜${end} は、市場が閉まっています。建玉はそのまま残ります。`)
          : from <= Math.max(now, open < Infinity ? open : 0)
            ? notice("fault", h("b", {}, `${first}、すぐに建玉を全部閉じます。`), `${end} まで、新規も出しません。`)
            : notice("rest", h("b", {}, `${when(from)}〜${end}`), " は、建玉なし・新規なしになります。");
    };
    const tell = () => {
      go.disabled = false;                            // what is missing is asked for by the press
      says.replaceChildren(window());
    };
    const form = h("form", {onsubmit: (e) => e.preventDefault()},
      part("name", "名前", name), part("when", "日時（日本時間）", at),
      h("div", {class: "pair"}, part("before", "何分前から", before), part("after", "何分後まで", after)), says, go,
      small("雇用統計などの指標は、登録しなくても自動で止まります。"));
    tell();
    return form;
  });
}

// ---------------------------------------------------------------- the rest of the page
function room(a, at) {
  return card(`損失の上限まで${at}`, a.room.map((r) =>
    meter(r.name, r.left, r.whole, `あと ${yen(Math.max(0, r.left))}`)),
  // here and not under the balance: there it would push 全停止 down, under the tabs
  small("残高の下の「今日」は、朝 7 時（夏は 6 時）からの損益です。"),
  small("上限に達すると、EA が全部決済します。「今日」は翌営業日に自動で再開し、ほかは「再開」を押すまで止まります。",
    a.counted && ` ${a.counted}。`));
}

const price = (v) => v ? num(v, 2) : "なし";
function positions(d, at) {
  const row = (p) => item(null, line(named(p), pnl(p.profit, "円", "b")),
    line([p.side === "buy" ? "買い" : "売り", ` ${num(p.lots, 2)} ロット　${num(p.price, 2)}　${stamp(p.time)} から`], null,
      "small"),
    line(`損切り ${price(p.sl)}　利確 ${price(p.tp)}`, null, "small"));
  return list(`建玉 ${d.position_count} 件${at}`, d.positions.map(row),
    d.position_count === 0 && empty("いまは建玉がありません"),
    d.position_count > d.positions.length && small(`くわしく出せるのは ${d.positions.length} 件までです。`),
    d.other_positions > 0 && small(`ほかに、EA が触らない建玉が ${d.other_positions} 件あります。`));
}

/** How near a version is to being taken off the account: by the fall of its R, in its trial first by the money lost
 *  there. The R counts in the trial, too: it stands beside the money once it is the nearer one and half used up.
 *  brief: in a list of many, a bar only where half or less is left. */
export function toGo(m, brief = false) {
  const part = (name, left, whole, text) => brief && left / whole > .5 ? line(`${name} ${text}`, null, "small")
    : meter(name, left, whole, text);
  const fall = () => part("外す基準まで", m.left_r, m.limit_r, `あと ${num(Math.max(0, m.left_r), 1)} R`);
  if (!m.trial_limit) return fall();
  return [part("試用の損失の枠", m.trial_left, m.trial_limit, `あと ${yen(Math.max(0, m.trial_left))}`),
    m.left_r / m.limit_r < Math.min(.5, m.trial_left / m.trial_limit) && fall()];
}
/** The next regular look at a live version, and what it would find now. */
export const nextRenewal = (x) => x && line(`次の点検 ${isoDay(x.next)}`,
  [`デモの直近 ${x.weeks} 週 `, x.closes ? pnl(x.r, "R") : "決済なし"], "small");
/** The share that is left of what is nearer to its end. */
const left = (m) => Math.min(m.left_r / m.limit_r, m.trial_limit ? m.trial_left / m.trial_limit : 1);

function modules(d) {
  const of = d.rehearsal ? "リハーサル" : "本番";
  const row = (m) => item(pageOf(m), line(plain(m), pnl(m.r, "R", "b")),
    line([`${m.trades} 回（${m.wins} 勝）　`, pnl(m.net)], m.trial && `試用 ${m.trial[0]} / ${m.trial[1]} 回`, "small"),
    m.expected && line(m.expected, null, "small"),
    m.day_full && line("今日は新規なし（1 日の損失の上限）", null, "small"),
    !m.why && nextRenewal(m.look),
    m.why ? notice("stop", `${of}から外れます: ${m.why}`) : toGo(m, true));
  // first those that have to go, then those that are nearest to it
  const all = d.modules.toSorted((a, b) => Boolean(b.why) - Boolean(a.why) || left(a) - left(b));
  return list(`${of}の戦略 ${all.length} 本`, all.length > 0 && more("live-modules", all, 5, (xs) => h("div", {}, xs.map(row)), "本"),
    d.modules.length === 0 && empty(`${of}で動く戦略は、まだありません`),
    d.waiting.length > 0 && small("組み込み待ち: ", d.waiting.map((w) => [named(w), " "])),
    d.modules.length > 0 && fold("removal", "戦略が外れる決まり", () => h("ul", {}, d.removal.map((x) => h("li", {}, x)))));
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
/** The parts that everything runs on; 不明: they did not say anything of late. */
function health(d) {
  const light = (name, word) => h("span", {}, dot(LIGHT[word] ?? "rest"), `${name} ${word}`);
  return card("PC と MT5 の状態", h("p", {class: "lights"}, Object.entries(d.health).map(([k, v]) => light(k, v)),
    d.lanes.map((x) => light(x.name, x.word))),
  d.lanes.filter((x) => x.text).map((x) => small(`${x.name}: ${x.text}`)));
}
