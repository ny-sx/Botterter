// What the human does: operations of the real account and answers to questions (the PC's side: actions.py).
//
// A press goes to the PC. What cannot be taken back comes back as a question, which stands in a sheet, with the PIN
// where one is needed; the PC does it only if that is still the question. The outcome stands above the tabs, on
// whatever page the human is by then.
import {inline, md} from "./md.js";
import {api, post, Refused, Unreachable} from "./net.js";
import {fold, h, icon, press, say, sheet} from "./ui.js";

const PATIENCE_MS = 6 * 60e3;                         // MT5 needs 2 to 4 minutes to start again
const WAITING = {restart: "MT5 を再起動しています（2〜4 分）", restart_ops: "新しいコードを確かめています", merge: "マージしています", discard: "記録しています",
  answer: "記録しています", promote: "記録しています", skip: "記録しています"};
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

export function howToStop() {
  return h("ol", {}, h("li", {}, "Discord で ", h("code", {}, "/gold_stop"), " を実行します。確認なしで、すぐ全部決済して止まります。"),
    h("li", {}, "Discord も返事をしないとき（PC か回線が落ちているとき）は、スマホの MT5 アプリの「トレード」で、建玉の行を左にスワイプして"
      + "閉じます。損切りと利確は XM のサーバーにあるので、PC が落ちても残っています。"));
}

/** 本番を全停止: one press, no question. When the PC does not answer, the human must learn at once what else stops it. */
export async function stopAll() {
  try {
    await act({op: "kill"});
  } catch (e) {
    if (!(e instanceof Unreachable)) throw e;
    sheet("止められたか分かりません", () => h("div", {}, h("p", {}, e.message), howToStop()));
  }
}

async function follow(op, id) {
  const end = say("wait", WAITING[op] ?? "EA の返事を待っています（1 分まで）");
  const until = Date.now() + PATIENCE_MS;
  for (;;) {
    await sleep(800);
    try {
      const r = await api(`act/${id}`);
      if (r.done) {
        end(r.ok ? "good" : "fault", md(r.text));
        break;
      }
    } catch (e) {                                     // out of reach for a moment: it goes on at the PC
      if (e instanceof Refused || Date.now() > until) {
        end("fault", e.message);
        break;
      }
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
        wrong.textContent = err.message;
      }
      if (pin) pin.value = "";
      go.disabled = false;
    }}, text, pin, wrong, go);
    return form;
  });
}

// ---------------------------------------------------------------- the questions that wait for an answer
const own = (t, begun) => () => sheet("ほかの答えを書く", (close) => {
  const box = h("textarea", {rows: "4", maxlength: "1000", required: true, "aria-label": "答え"});
  const send = async () => {
    await act({op: "answer", key: t.key, text: box.value}, begun);
    close();
  };
  return h("form", {onsubmit: (e) => { e.preventDefault(); press(send)({currentTarget: e.submitter}); }},
    h("p", {}, inline(t.title)), box, h("button", {class: "big strong", type: "submit"}, "この答えで決める"));
});

/** The buttons under a question. */
function answers(t, begun) {
  const to = (d) => press(() => act({key: t.key, ...d}, begun));
  const button = (name, kind, d) => h("button", {class: `big ${kind}`, type: "button", onclick: to(d)}, name);
  if (t.kind === "candidate") {
    return h("div", {class: "pair"}, button("見送る", "", {op: "skip"}), button("本番に昇格", "strong", {op: "promote"}));
  }
  if (t.kind === "fix") {
    return h("div", {class: "pair"}, button("Discard", "", {op: "discard"}), button("Merge", "strong", {op: "merge"}));
  }
  return h("div", {class: "options"},
    t.options.map((o, i) => button(o, "option", {op: "answer", option: i})),
    t.options.length === 0 && button("解決済みにする", "option", {op: "answer", option: "done"}),
    h("div", {class: "pair"}, h("button", {class: "text", type: "button", onclick: own(t, begun)}, "ほかの答えを書く"),
      h("button", {class: "text", type: "button", onclick: to({op: "answer", option: "drop"})}, "対応しない")));
}

const KIND = {candidate: "本番への昇格", fix: "自動修正", decision: "判断待ち"};
/** The buttons of a question, under the post that asked it. */
export const reply = (t, begun) => h("div", {class: "ask"},
  t.answer && h("p", {class: "answer"}, icon("check"), h("span", {}, "いまの答え: ", inline(t.answer))),
  t.answer ? fold(`again:${t.ref}`, "答えを変える", () => answers(t, begun)) : answers(t, begun));

/** A question over the page: its evidence, its buttons and where more is written. */
export const question = (t) => sheet(KIND[t.kind], (close) => h("div", {}, h("h3", {}, inline(t.title)),
  t.text && md(t.text), reply(t, close),
  t.ref.startsWith("module/") && h("a", {class: "big", href: `#/${t.ref}`}, "この戦略を見る"),
  t.kind === "fix" && t.post && h("a", {class: "big", href: `#/inbox/${t.post}`}, "変更の中身を見る")));
