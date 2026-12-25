// When a part of the app does not load, or does not fit the others, nothing else would say so: the page stayed empty.
// This file needs none of them.
setTimeout(() => {
  const blank = document.querySelector("#main > .blank");
  if (!blank || document.documentElement.classList.contains("runs")) return;                       // set by app.js
  const make = (tag, name, text) => Object.assign(document.createElement(tag), {className: name, textContent: text});
  const again = make("button", "big strong", "もう一度");
  again.onclick = () => location.reload();
  const card = make("section", "card", "");
  card.append(make("p", "title", "画面を読み込めません"),
    make("p", "", "EA は、アプリとは別に動いています。本番を止めるときは、Discord で /gold_stop を実行します。"),
    make("p", "", "Discord も返事をしないときは、スマホの MT5 アプリの「トレード」で、建玉の行を左にスワイプして閉じます。"), again);
  blank.replaceWith(card);
}, 15000);
