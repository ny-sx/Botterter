// What the human does: operations of the real account and answers to questions (the PC's side: actions.py).
//
// A press goes to the PC. What cannot be taken back comes back as a question, which stands in a sheet, with the PIN
// where one is needed; the PC does it only if that is still the question. The outcome stands above the tabs, on
// whatever page the human is by then.
import {inline, md} from "./md.js";
import {api, CHECK, ours, post, reason, Refused, Unreachable} from "./net.js";
import {fold, h, icon, press, say, sheet, small} from "./ui.js";
import {behind, promotion} from "./weigh.js";

const LATE_MS = 5000;                                 // 全停止 without an answer: the other ways to stop are shown
const PATIENCE_MS = 6 * 60e3;                         // of silence; MT5 needs 2 to 4 minutes to start again
const STOP_PATIENCE_MS = 90e3;                        // the EA has closed everything within a minute
const WAITING = {kill: "停止の指示を出しました。全部決済されるのを待っています", restart: "MT5 を再起動しています（2〜4 分）",
  restart_ops: "新しい版を確かめています", merge: "取り込んでいます", discard: "記録しています", answer: "記録しています",
  promote: "記録しています", skip: "記録しています"};
const sleep = (ms) => new Promise((done) => { setTimeout(done, ms); });

let refresh = () => {};
/** f: draws the page on the screen again, after something was done. */
export const onDone = (f) => { refresh = f; };

/** Do one thing. d: {op, key, ...}; begun: called once the PC does it, at once or after the question. */
export async function act(d, begun = () => {}) {
  const r = await post("act", d);
  if (r.question) ask(d, r, begun);
  else {
    begun();
    follow(d.op, r.id);
  }
}

/** The ways to stop the account, in the order that works. e: why the app could not (none: the help, with its own way).
 *  While ops is off its Discord bot is, too, so MT5 comes first then; when only the app is off, the bot still answers.
 *  The EA goes on either way: it may open positions after a close by hand. */
export function howToStop(e) {
  const way = (...text) => h("li", {}, text);
  return h("div", {},
    e?.reached && h("p", {}, "アプリが動いていません。その間も、EA は取引を続けます。"),
    h("ol", {},
      !e && way("登録した端末のアプリで、「本番」にある赤い「全停止」を押します。確認なしで、すぐ全部決済して止まります。"),
      !e?.reached && way("Discord で ", h("code", {}, "/gold_stop"), " を実行します。これも確認なしで、すぐ止まります。"),
      way(e?.reached ? "" : "どちらも返事をしないとき（PC か回線が落ちているとき）は、",
        "スマホの MT5 アプリで、EA が取引している口座（リハーサル中は 2 つ目のデモ口座）を開き、「トレード」で建玉の行を左にスワイプして閉じます。"),
      e?.reached && way("Discord で ", h("code", {}, "/gold_stop"), " も 1 回試します。返事があれば、それで全部止まります。",
        "返事がなければ、Discord の係も一緒に止まっています。"),
      way("閉じたあとも、EA が動いていれば、新しい建玉が出ることがあります。ときどき見て、出たらまた閉じます。アプリが戻ったら、すぐ「全停止」を押します。")),
    small("損切りと利確は XM のサーバーにあるので、PC が落ちていても効きます。"));
}

let ways = null;                                      // the sheet below, while it is open
/** 全停止 is not sure to have worked: why, and what else stops the account. It stays while the press is sent again. */
function otherWays(why, e) {
  if (!ways?.isConnected) {
    ways = sheet("止められたか分かりません", () => h("div", {}, h("p", {role: "status"}),
      h("button", {class: "big danger", type: "button", onclick: press(stopAll)}, icon("stop"), "もう一度、全停止を送る"),
      h("h3", {}, "ほかの止め方"), h("div", {class: "ways"})));
  }
  ways.querySelector("[role=status]").textContent = why;
  ways.querySelector(".ways").replaceChildren(howToStop(e));
}

let last = 0;                                         // the last press of 全停止 speaks for those before it
let arrived = 0;                                      // and one that the PC has taken for all
/** 本番を全停止: one press, no question. When the PC does not answer, the human must learn at once what else stops it. */
export async function stopAll() {
  const mine = ++last;
  const before = arrived;
  const end = say("wait", "全停止を送っています", "kill");
  if (ways?.isConnected) ways.querySelector("[role=status]").textContent = "もう一度、送っています。";
  const late = setTimeout(() => otherWays("PC から、まだ返事がありません。送り続けています。待つ間に、ほかの方法でも止められます。", {}), LATE_MS);
  try {
    const {id} = await post("act", {op: "kill"});
    arrived += 1;
    clearTimeout(late);
    ways?.close();
    follow("kill", id, end);
    refresh();                                        // the page says so before the EA does
  } catch (e) {
    clearTimeout(late);
    if (e.status === 401) {                           // not registered any more: that page has the ways, too
      ways?.close();
      end("fault", e.message);
      refresh();
    } else if (mine !== last || arrived > before) end();
    else {
      end("fault", "全停止が届いたか分かりません。");
      otherWays(reason(e, CHECK), e);
    }
  }
}

const followed = new Set();
/** Wait for the outcome of an operation. end: the message that is on the screen already. */
async function follow(op, id, end = say("wait", "", op)) {
  if (followed.has(id)) {                             // a second press of what is being done already
    end();
    return;
  }
  followed.add(id);
  end("wait", WAITING[op] ?? "EA の返事を待っています（1 分まで）");
  let left = op === "kill" ? STOP_PATIENCE_MS : PATIENCE_MS;
  for (;;) {
    const from = Date.now();
    await sleep(800);
    try {
      const r = await api(`act/${id}`);
      if (r.done) {
        end(r.ok ? "good" : "fault", md(r.text));
        break;
      }
    } catch (e) {                                     // out of reach for a moment: it goes on at the PC
      left -= Math.min(Date.now() - from, 21e3);      // a phone that slept meanwhile did not wait
      if (e instanceof Unreachable && left > 0) continue;
      const known = op === "kill" ? "停止の指示は PC に届いていますが、全部決済されたかは、まだ分かりません。" : "";
      const text = `${known}${reason(e, CHECK)}${e instanceof Refused || !ours(e) ? "" : "結果は、つながったあとに「お知らせ」で確かめてください。"}`;
      end("fault", text);
      if (known) otherWays(text, e);
      break;
    }
  }
  refresh();
}

/** The question over what cannot be taken back. q: {question, button, pin, has_pin, ends}. */
function ask(d, q, begun) {
  sheet(q.button, (close) => {
    const text = h("div", {}, md(q.question));
    const wrong = h("p", {class: "wrong", role: "alert"});
    if (q.pin && !q.has_pin) {
      return h("div", {}, text, h("p", {}, "この操作には暗証番号が要ります。まだ決めていません。"),
        h("a", {class: "big", href: "#/settings"}, "設定で決める"));
    }
    const pin = q.pin && h("input", {class: "pin", inputmode: "numeric", autocomplete: "off", maxlength: "12",
      "aria-label": "暗証番号", placeholder: "暗証番号", required: true});
    const go = h("button", {class: `big ${q.ends ? "danger" : "strong"}`, type: "submit"}, q.button);
    const form = h("form", {onsubmit: async (e) => {
      e.preventDefault();
      go.disabled = true;
      wrong.textContent = "";
      try {
        const r = await post("act", {...d, read: q.question, pin: pin?.value});
        if (r.id) {
          close();
          begun();
          follow(d.op, r.id);
          return;
        }
        q = r;                                        // something else holds by now: that is asked instead
        text.replaceChildren(md(q.question));
        wrong.textContent = "状況が変わりました。もう一度確かめてください。";
      } catch (err) {
        if (wrong.isConnected) wrong.textContent = reason(err, CHECK);
        else say("fault", reason(err, CHECK), d.op);         // the sheet was closed while the PC was asked
      }
      if (pin) pin.value = "";
      go.disabled = false;
    }}, text, pin, wrong, go);
    return form;
  });
}

// ---------------------------------------------------------------- the questions that wait for an answer
const own = (t, begun) => () => sheet("ほかの答えを書く", (close) => {
  const kept = `gold.answer:${t.key}`;                // what was typed is there again after a detour
  const box = h("textarea", {rows: "4", maxlength: "1000", required: true, "aria-label": "答え",
    value: localStorage.getItem(kept) ?? "", oninput: () => localStorage.setItem(kept, box.value)});
  const send = async () => {
    await act({op: "answer", key: t.key, text: box.value}, begun);
    localStorage.removeItem(kept);
    close();
  };
  return h("form", {onsubmit: (e) => { e.preventDefault(); press(send)({currentTarget: e.submitter}); }},
    h("p", {}, inline(t.title)), box, h("button", {class: "big strong", type: "submit"}, "この答えで決める"));
});

/** The buttons under a question. */
function answers(t, begun) {
  const to = (d) => press(() => act({key: t.key, ...d}, begun));
  const button = (name, kind, d) => h("button", {class: `big ${kind}`, type: "button", onclick: to(d)}, name);
  if (t.back) return button("本番に戻す", "strong", {op: "promote"});       // no answer: it stays on the bench
  if (t.kind === "candidate") {
    return h("div", {class: "pair"}, button("見送る", "", {op: "skip"}), button("本番に昇格", "strong", {op: "promote"}));
  }
  if (t.kind === "fix") {
    return h("div", {class: "pair"}, button("取り込まない", "", {op: "discard"}), button("取り込む", "strong", {op: "merge"}));
  }
  return h("div", {class: "options"},
    t.options.map((o, i) => button(o, "option", {op: "answer", option: i})),
    t.options.length === 0 && button("解決済みにする", "option", {op: "answer", option: "done"}),
    h("div", {class: "pair"}, h("button", {class: "text", type: "button", onclick: own(t, begun)}, "ほかの答えを書く"),
      h("button", {class: "text", type: "button", onclick: to({op: "answer", option: "drop"})}, "対応しない")));
}

const KIND = {candidate: "本番への昇格", fix: "自動修正", decision: "質問"};
/** The buttons of a question, under the post that asked it. */
export const reply = (t, begun) => h("div", {class: "ask"},
  t.answer && h("p", {class: "answer"}, icon("check"), h("span", {}, "いまの答え: ", inline(t.answer))),
  t.answer ? fold(`again:${t.ref}`, "答えを変える", () => answers(t, begun)) : answers(t, begun));

/** A question over the page: its evidence, its buttons and where more is written. */
export async function question(t) {
  const d = await behind(t);
  sheet(KIND[t.kind], (close) => h("div", {}, h("h3", {}, inline(t.title)), t.note && small(t.note),
    d && promotion(d), t.text && (d ? fold(`why:${t.key}`, "くわしい根拠", () => md(t.text)) : md(t.text)), reply(t, close),
    t.kind === "decision" && t.post && small("押すと、すぐに決まります。あとで、お知らせから変えられます。"),
    t.ref.startsWith("module/") && h("a", {class: "big", href: `#/${t.ref}`}, "この戦略を開く"),
    t.kind === "fix" && t.post && h("a", {class: "big", href: `#/inbox/${t.post}`}, "変更の中身を見る")));
}
