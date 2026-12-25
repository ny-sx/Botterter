// 設定 (this device's notifications, the registered devices, how things work) and the registration of a new device.
import {howToStop} from "./live.js";
import {api, post} from "./net.js";
import {ago, card, chip, fold, h, inline, press, small} from "./ui.js";

const APPLE = /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent)
  && navigator.maxTouchPoints > 1);
const PHONE = APPLE || /Android/.test(navigator.userAgent);
const INSTALLED = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
const WANTED = "gold.push";                           // "on" while this device should get notifications
const canPush = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

function bytes(key) {
  const raw = atob(key.replaceAll("-", "+").replaceAll("_", "/") + "=".repeat((4 - key.length % 4) % 4));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

async function subscribe(me) {
  const reg = await navigator.serviceWorker.ready;
  await (await reg.pushManager.getSubscription())?.unsubscribe();        // a new address: the old one may be dead
  const sub = await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: bytes(me.key)});
  await post("device", {push: sub.toJSON()});
  localStorage.setItem(WANTED, "on");
}

async function unsubscribe() {
  localStorage.removeItem(WANTED);
  await post("device", {push: null});
  await (await (await navigator.serviceWorker.ready).pushManager.getSubscription())?.unsubscribe();
}

/** At the start: a device whose address was lost (the push service gave it up) gets a new one, without a question. */
export async function keepPush(me) {
  if (localStorage.getItem(WANTED) !== "on" || !canPush() || Notification.permission !== "granted") return false;
  const reg = await navigator.serviceWorker.ready;
  if (me.push && await reg.pushManager.getSubscription()) return true;
  await subscribe(me);
  return true;
}

/** Should this device be reminded that nothing rings on it? */
export const silent = (me) => me.phone && !me.push;

function pushCard(me, again) {
  const said = h("p", {class: "small", role: "status"});
  const act = (f, done) => async (e) => {
    e.target.disabled = true;
    try {
      await f();
      said.textContent = done;
      if (done === "") await again();
    } catch (err) {
      said.textContent = `⚠ ${err.message}`;
    }
    e.target.disabled = false;
  };
  if (!canPush()) {
    return card("通知", small(APPLE ? "iPhone では、ホーム画面に追加したアプリの中でだけ通知を使えます（iOS 16.4 以降）。Safari の共有ボタン →「ホーム画面に追加」。"
      : "このブラウザは通知に対応していません。"));
  }
  const on = async () => {
    if (await Notification.requestPermission() !== "granted") {
      throw new Error(APPLE ? "通知が許可されていません。iPhone の「設定」→「通知」→「GOLD EA」で許可してください。"
        : "通知が許可されていません。ブラウザの設定で、この住所の通知を許可してください。");
    }
    await subscribe(me);
  };
  const test = async () => {
    await post("device/test", {});
    setTimeout(() => said.isConnected && again(), 14000);              // if it failed, the reason is shown then
  };
  const prefs = {...me.prefs};
  return card("通知",
    h("div", {class: "row middle"}, h("p", {}, "この端末への通知: ", h("b", {}, me.push ? "オン" : "オフ")),
      me.push ? h("button", {class: "quiet", onclick: act(unsubscribe, "")}, "オフにする")
        : h("button", {class: "main", onclick: act(on, "")}, "オンにする")),
    me.push_error && h("p", {class: "warn"}, `⚠ 最後の通知を送れませんでした: ${me.push_error}`),
    me.push && [h("fieldset", {}, h("legend", {}, "知らせる種類"), me.categories.map((c) => h("label", {class: "switch"},
      h("span", {}, c.name), h("input", {type: "checkbox", role: "switch", checked: prefs[c.key] === true,
        onchange: async (e) => {
        prefs[c.key] = e.target.checked;
        try {
          await post("device", {prefs});
          said.textContent = "保存しました";
        } catch (err) {
          e.target.checked = prefs[c.key] = !prefs[c.key];
          said.textContent = `⚠ ${err.message}`;
        }
      }})))),
    h("button", {class: "quiet", onclick: act(test, "10 秒後に届きます。画面をロックして待ってください。")}, "テスト通知を送る")],
    said, !me.push && !me.phone && small("PC の通知は、スマホと二重になるので、はじめはオフにしてあります。"));
}

function devicesCard(devices, again) {
  const remove = (d) => press(async () => {
    if (!confirm(`「${d.name}」の登録を解除しますか？\nその端末では、もうアプリを見られなくなります。`)) return;
    await post("device/remove", {id: d.id});
    if (d.me) {
      localStorage.clear();
      location.reload();
    } else await again();
  });
  const row = (d) => h("div", {class: "row"},
    h("div", {}, h("p", {}, d.name, " ", d.me && chip("この端末")),
      h("p", {class: "small"}, `最後に使ったのは ${ago(d.seen)}・通知 ${d.push ? "オン" : "オフ"}`),
      d.push_error && h("p", {class: "small warn"}, `⚠ 通知を送れていません: ${d.push_error}`)),
    h("button", {class: "quiet danger", onclick: remove(d)}, "解除"));
  return card("登録した端末", devices.map(row),
    small("端末を足すには、その端末でこのアプリの住所を開き、Discord の /gold_app が出すコードを入れます。"));
}

const HELP = [
  ["画面の見かた", ["**本番**: 今の状態、答えを待っている質問、残高、損失の上限までの余裕、建玉。見ている間は 15 秒ごとに新しくなります。",
    "**戦略**: すべてのモジュールを、段階ごとに並べています。押すと、ゲートの結果・デモの成績・テストの履歴が見られます。",
    "**研究**: 研究 AI の日報と、あなたのコメントへの回答です。", "**成績**: 本番の日・週・月の損益と、取引の一覧です。",
    "**お知らせ**: Discord の GOLD チャンネルに届くものが、全部ここにも届きます。1 年分残ります。"]],
  ["R とは", ["1 回の取引で「負けたら失う額」を 1 とした単位です。+2 R なら、賭けた額の 2 倍の利益です。口座の大きさが違っても比べられます。"]],
  ["つながらないとき", ["iPhone の Tailscale アプリを開き、オンになっているか見ます。ほかの VPN を使っている間は、Tailscale は使えません。",
    "「アプリが動いていません」と出たら、PC の ops サービスが止まっているか、再起動中です。通知は、Tailscale がオフでも届きます。"]],
  ["端末をなくしたとき", ["ほかの端末のこの画面で「解除」を押すか、Discord で `/gold_app` を `remove_all: True` で実行します。その場で見られなくなります。"]],
];

export async function settings({me, again}) {
  const devices = await api("devices");
  return h("div", {class: "cols"},
    h("div", {}, pushCard(me, again), devicesCard(devices, again)),
    h("div", {}, card("使い方", fold("help:stop", "本番を止めるとき", howToStop, false),
      HELP.map(([title, lines]) => fold(`help:${title}`, title, () => h("ul", {},
        lines.map((l) => h("li", {}, inline(l))))))),
    small("このアプリは自宅の PC で動いていて、あなたの端末からだけ開けます。発注と決済をするのは、今までどおり EA だけです。")));
}

// ---------------------------------------------------------------- registration
export function register({again}) {
  const said = h("p", {class: "warn", role: "alert"});
  const field = {code: h("input", {id: "code", name: "code", inputmode: "numeric", autocomplete: "one-time-code",
    maxlength: "11",
    placeholder: "1234 5678", required: true}),
  name: h("input", {id: "name", name: "name", maxlength: "30", value: APPLE ? "iPhone" : PHONE ? "スマホ" : "PC",
    required: true})};
  const send = h("button", {class: "main", type: "submit"}, "この端末を登録する");
  const form = h("form", {onsubmit: async (e) => {
    e.preventDefault();
    send.disabled = true;
    said.textContent = "";
    try {
      await post("register", {code: field.code.value, name: field.name.value, phone: PHONE});
      location.hash = PHONE ? "#/settings" : "#/live";
      await again();
    } catch (err) {
      said.textContent = `⚠ ${err.message}`;
      send.disabled = false;
    }
  }}, h("ol", {}, h("li", {}, "Discord で ", h("code", {}, "/gold_app"), " を実行します。8 桁のコードが、あなただけに見えます（10 分間有効）。"),
    h("li", {}, h("label", {for: "code"}, "コードを入れます"), field.code),
    h("li", {}, h("label", {for: "name"}, "端末の名前"), field.name)),
  said, send);
  const first = APPLE && !INSTALLED;
  const box = h("div", {}, first ? [h("p", {}, "iPhone では、先にホーム画面へ追加します。通知は、追加したアプリでだけ使えます。"),
    h("ol", {}, h("li", {}, "Safari の共有ボタン（四角から上向きの矢印）を押す"), h("li", {}, "「ホーム画面に追加」を選び、「追加」を押す"),
      h("li", {}, "ホーム画面の「GOLD EA」を開き、そこで登録する")),
    h("button", {class: "quiet", onclick: () => box.replaceChildren(form)}, "追加せずに、Safari のまま登録する")] : form);
  return h("div", {class: "read"}, h("section", {class: "card"}, h("h2", {class: "title"}, "端末の登録"), box),
    small("登録した端末にだけ、GOLD EA の状態と成績を表示します。"));
}
