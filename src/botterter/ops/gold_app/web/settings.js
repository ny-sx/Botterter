// 設定 (this device's notifications, the PIN, the registered devices, how things work) and the registration of a new
// device.
import {act, howToStop} from "./act.js";
import {inline} from "./md.js";
import {api, post, reason} from "./net.js";
import {ago, card, chip, fold, h, notice, press, say, sheet, small} from "./ui.js";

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
      said.textContent = reason(err);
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
        : "通知が許可されていません。ブラウザの設定で、このアドレスの通知を許可してください。");
    }
    await subscribe(me);
  };
  const test = async () => {
    await post("device/test", {});
    setTimeout(() => said.isConnected && again(), 14000);              // if it failed, the reason is shown then
  };
  return card("通知",
    h("div", {class: "row middle"}, h("p", {}, "この端末への通知"),
      me.push ? h("button", {class: "pill", type: "button", onclick: act(unsubscribe, "")}, "オフにする")
        : h("button", {class: "pill strong", type: "button", onclick: act(on, "")}, "オンにする")),
    me.push_error && notice("fault", `最後の通知を送れませんでした: ${me.push_error}`),
    me.push && [h("fieldset", {}, h("legend", {}, "知らせる種類"), me.categories.map((c) => h("label", {class: "switch"},
      h("span", {}, c.name), h("input", {type: "checkbox", role: "switch", checked: me.prefs[c.key] === true,
        onchange: async (e) => {
        const on = e.target.checked;
        try {
          await post("device", {prefs: {[c.key]: on}});                // this one only: the page may be an old one
          me.prefs[c.key] = on;
          me.counted = (await api("me")).counted;                      // what 大事なもの and the bell go by
          said.textContent = "保存しました";
        } catch (err) {
          e.target.checked = !on;
          said.textContent = reason(err);
        }
      }})))),
    h("button", {class: "pill", type: "button", onclick: act(test, "10 秒後に届きます。画面をロックして待ってください。")},
      "テスト通知を送る")],
    said, !me.push && !me.phone && small("PC の通知は、スマホと二重になるので、はじめはオフにしてあります。"));
}

// ---------------------------------------------------------------- the PIN
function choosePin(me, again) {
  sheet(me.pin ? "暗証番号を変える" : "暗証番号を決める", (close) => {
    const digits = (id, label) => [h("label", {for: id}, label), h("input", {id, class: "pin", inputmode: "numeric",
      autocomplete: "off", maxlength: "12", required: true})];
    const pin = digits("pin-new", "新しい暗証番号（6〜12 桁の数字）");
    const same = digits("pin-same", "もう一度");
    const code = me.pin_needs_code && [
      h("label", {for: "pin-code"}, "Discord の ", h("code", {}, "/gold_app"), " が出すコード"),
      h("input", {id: "pin-code", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "11",
        placeholder: "1234 5678", required: true})];
    const field = (parts) => h("div", {class: "field"}, parts);
    const wrong = h("p", {class: "wrong", role: "alert"});
    const go = h("button", {class: "big strong", type: "submit"}, "この番号にする");
    return h("form", {onsubmit: async (e) => {
      e.preventDefault();
      wrong.textContent = pin[1].value === same[1].value ? "" : "2 つの番号が違います";
      if (wrong.textContent) return;
      go.disabled = true;
      try {
        await post("pin", {pin: pin[1].value, code: code ? code[1].value : null});
        close();
        say("good", "暗証番号を決めました。");
        await again();
      } catch (err) {
        wrong.textContent = reason(err);
      }
      go.disabled = false;
    }}, field(pin), field(same), code && field(code), wrong, go);
  });
}

const pinCard = (me, again) => card("暗証番号", h("div", {class: "row middle"},
  h("p", {}, me.pin ? "決めてあります" : "まだありません"),
  h("button", {class: `pill ${me.pin ? "" : "strong"}`, type: "button", onclick: () => choosePin(me, again)},
    me.pin ? "変える" : "決める")),
small("再開・昇格・自動修正の取り込みなど、取引を動かす側の操作で使います。止める操作には要りません。5 回続けて間違えると、15 分間使えなくなります。"));

// ---------------------------------------------------------------- the devices
function removeDevice(d, again) {
  const name = d.me ? "この端末を解除する" : "登録を解除する";
  sheet(name, (close) => {
    const go = async () => {
      await post("device/remove", {id: d.id});
      close();
      if (d.me) {
        localStorage.clear();
        location.reload();
      } else await again();
    };
    return h("div", {}, h("p", {}, `「${d.name}」の登録を解除します。その端末では、もうアプリを見られなくなります。`,
      d.me && "もう一度使うには、Discord の /gold_app が出す新しいコードが要ります。"),
      h("button", {class: "big danger", type: "button", onclick: press(go)}, name));
  });
}

function devicesCard(me, devices, again) {
  const address = location.protocol === "https:" ? location.origin : me.address;       // on the PC itself: not this one
  const row = (d) => h("div", {class: "row middle"},
    h("div", {}, h("p", {}, d.name, " ", d.me && chip("この端末")),
      h("p", {class: "small"}, `最後に使ったのは ${ago(d.seen)}　通知 ${d.push ? "オン" : "オフ"}`),
      d.push_error && notice("fault", `通知を送れていません: ${d.push_error}`)),
    h("button", {class: "pill", type: "button", onclick: () => removeDevice(d, again)},
      d.me ? "この端末を解除" : "解除"));
  return card("登録した端末", devices.map(row),
    small("端末を足すには、その端末の Tailscale をオンにして、ブラウザで",
      address ? [" ", h("code", {}, address), " "] : "このアプリのアドレス",
      "を開き、Discord の ", h("code", {}, "/gold_app"), " が出すコードを入れます。",
      !address && ["アドレスは、PC で ", h("code", {}, "tailscale serve status"), " を実行すると出ます。"]),
    small("覚えのない端末があれば、「解除」を押してください。"));
}

const opsCard = () => card("アプリの更新", h("div", {class: "row middle"}, h("p", {}, "アプリの本体（PC の ops）を再起動"),
  h("button", {class: "pill", type: "button", onclick: press(() => act({op: "restart_ops"}))}, "再起動")),
small("アプリを直したあと、新しい画面に切り替えるときに使います。始まるまで、ふつうは 20 分まで待ちます（時刻は、押したあとに出ます）。始まれば 1 分ほどで戻ります。EA の取引は止まりません。"));

const HELP = [
  ["画面の見かた", ["**本番**: いちばん上に、今の状態と次に止まる時刻。その下に、残高、操作のボタン（左端の赤い丸が「全停止」）、答えが要るもの、建玉、損失の上限までの余裕、予定、戦略。PC では、答えが要るものが残高の上に並び、異常や質問があるときは「全停止」がいちばん上にも出ます。見ている間は 15 秒ごとに新しくなります。",
    "**成績**: 本番の日・週・月の損益と、戦略ごとの成績、取引の一覧です。外した戦略の成績も残ります。",
    "**戦略**: 全部の戦略を、本番・候補・フォワード・待ち・テスト・終了の段階に分けて並べます。押すと、ねらいと入る条件、これまでの成績、独立レビュー（別の AI による検査）が見られます。昇格の質問には、そこからも答えられます。",
    "**フォワード**: デモ口座で確かめている戦略の成績と、本番候補になるまでの進み具合です。成績と決済は今の値、営業日・強さ t と判定は朝の集計です。本番に上げた戦略は「戦略」にあります。",
    "**バックテスト**: 過去の値動きでの成績です。研究 AI の探索テストと、合否を決めるゲートがあります。",
    "**研究**: 研究 AI の日報です。次の研究の時刻と、日報が見られます。日報ごとにコメントを書けて、次の研究が答えます。「PC での作業待ち」は、あなたの答えや自動修正の提案のうち、PC での作業がまだのものです。PC の Claude が、終えたときに消します。",
    "**お知らせ**（右上のベル）: Discord の GOLD チャンネルに届くものが、全部ここにも届きます。開くと「大事なもの」（この端末に通知する種類）が並び、「すべて」や種類ごとにも見られます。「未回答」は、あなたの答えを待っている質問です。1 年分残ります。",
    "いま開いているタブをもう一度押すと、新しい内容を読み込みます。"]],
  ["操作の決まり", ["**確認なし**: 全停止、新規を止める、決済して休む、イベントの登録、質問への回答。",
    "**確認 1 回**: 戦略を外す、見送る、自動修正を取り込まない、MT5 の再起動、アプリの本体の再起動。",
    "**確認と暗証番号**: 再開、新規の再開、休み・予定の取り消し、本番に昇格、自動修正の取り込み。",
    "結果は、画面と Discord の両方に出ます。発注と決済をするのは、今までどおり EA だけです。"]],
  ["ことばの意味", (t) => [
    `**強さ t**: 利益が偶然でない確かさの目安です。${t ? `${t.min_unseen_t} 以上（2021〜2023 年にはっきり勝てていない戦略は ${t.min_unseen_t_recent} 以上）が` : "決まった値以上が"}本番候補の条件です。`,
    `**強い・標準・弱い合格**: ゲートの結果の確かさです。弱いほど、デモで長く確かめます${t
      ? `（営業日と決済: 強い ${t.tiers.strong.join(" 日・")} 回、標準 ${t.tiers.standard.join(" 日・")} 回、弱い ${
        t.tiers.weak.join(" 日・")} 回。取引が少ない戦略は別の決まり）` : ""}。`,
    "**最終確認期間**: 研究 AI に見せずに取っておいた、いちばん新しい期間です。",
    "**見て生まれた案**: デモの取引や最新 90 日の相場を見て作った戦略です。もう見た期間は証拠にならないので、強さ t をデモの取引だけで計算します。",
    "**想定の範囲内**: ゲートの成績どおりなら、10 回に 8 回はこの幅に入ります。",
    "**外す基準**: 通算の最高点からの下落がここまで来たら、自動で本番から外れます。",
    `**試用**: 本番に入って最初の${t ? ` ${t.trial_trades} 回です。損失が残高の ${t.trial_loss_pct}% に` : "取引です。損失が決まった枠に"
    }達したら、自動で外れます。`,
    "**PF**: 利益の合計 ÷ 損失の合計です。1 を超えるとプラスです。",
    "**R**: 1 回の取引で「負けたら失う額」を 1 とした単位です。+2 R なら、賭けた額の 2 倍の利益です。口座の大きさが違っても比べられます。",
    "Discord では、「取り込む」は Merge、「取り込まない」は Discard、「戦略」はモジュールと書いてあります。"]],
  ["つながらないとき", ["iPhone の Tailscale アプリを開き、オンになっているか見ます。ほかの VPN を使っている間は、Tailscale は使えません。",
    "「アプリが動いていません」と出たら、PC で動くアプリの本体が止まっているか、再起動中です。その間も EA は取引を続けます。",
    "通知は、Tailscale がオフでも届きます。"]],
  ["端末をなくしたとき", ["ほかの端末のこの画面で「解除」を押すか、Discord で `/gold_app` を `remove_all: True` で実行します。その場で見られなくなります。"]],
];

export async function settings({me, again}) {
  // the figures of ことばの意味 are not worth a page that does not open
  const [devices, terms] = await Promise.all([api("devices"), api("terms").catch(() => null)]);
  return h("div", {class: "cols"},
    h("div", {}, pushCard(me, again), pinCard(me, again), devicesCard(me, devices, again), opsCard()),
    h("div", {}, card("使い方", fold("help:stop", "本番を止めるとき", howToStop, false),
      HELP.map(([title, lines]) => fold(`help:${title}`, title, () => h("ul", {},
        (typeof lines === "function" ? lines(terms) : lines).map((l) => h("li", {}, inline(l))))))),
    small("このアプリは自宅の PC で動いていて、あなたの端末からだけ開けます。")));
}

// ---------------------------------------------------------------- registration
export function register({again}) {
  const said = h("p", {class: "wrong", role: "alert"});
  const field = {code: h("input", {id: "code", name: "code", inputmode: "numeric", autocomplete: "one-time-code",
    maxlength: "11",
    placeholder: "1234 5678", required: true}),
  name: h("input", {id: "name", name: "name", maxlength: "30", value: APPLE ? "iPhone" : PHONE ? "スマホ" : "PC",
    required: true})};
  const send = h("button", {class: "big strong", type: "submit"}, "この端末を登録する");
  const form = h("form", {onsubmit: async (e) => {
    e.preventDefault();
    send.disabled = true;
    said.textContent = "";
    try {
      await post("register", {code: field.code.value, name: field.name.value, phone: PHONE});
      location.hash = PHONE ? "#/settings" : "#/live";
      await again();
    } catch (err) {
      said.textContent = reason(err);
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
    h("button", {class: "text", type: "button", onclick: () => box.replaceChildren(form)}, "追加せずに、Safari のまま登録する")]
    : form);
  return h("div", {class: "read"}, h("section", {class: "group top"}, h("h2", {class: "title"}, "端末の登録")),
    h("div", {class: "card"}, box),
    small("登録した端末にだけ、GOLD EA の状態と成績を表示します。"),
    h("div", {class: "card"}, fold("stop-ways", "本番を止めるとき", howToStop)));
}
