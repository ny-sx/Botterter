// 研究: the 日報 of the research runs (GOLD, and the lanes that only do research), and the human's comments for GOLD's
// next one.
import {inline, md} from "./md.js";
import {api, reason, upload} from "./net.js";
import {ago, clock, day, empty, h, icon, item, line, list, more, num, press, say, small, stamp, when} from "./ui.js";

const MAX_IMAGES = 4;                                 // as on the PC (actions.py)
const LONG_SIDE = 2000;                               // px of an image as it is sent: a chart stays readable
let lane = "gold";                                    // whose research is shown, also on the way back from a 日報
const draft = (run) => `gold.draft:${run}`;

// ---------------------------------------------------------------- comments
const answer = (a) => h("div", {class: "answered"}, md(a.text || "回答は日報の中にあります。"),
  h("p", {class: "small"}, h("a", {href: `#/report/${a.run_id}`}, `${stamp(a.ts)} の回答`)));
/** linked: with the way to the 日報 it was written about. */
const comment = (c, linked) => h("article", {class: "said"}, h("div", {class: "bubble"}, h("p", {}, inline(c.text)),
  h("p", {class: "small"}, stamp(c.ts), c.images > 0 && `　画像 ${c.images} 枚`, linked && c.run_id && ["　",
    h("a", {href: `#/report/${c.run_id}`}, "元の日報")])),
c.answers.length ? c.answers.map(answer) : small("次の研究が読んで答えます。"));

/** The image as it is sent: not larger than needed, and as JPEG (a phone's photo has 10 MB). It is its own preview. */
async function shrink(file) {
  const image = await createImageBitmap(file).catch(() => { throw new Error(`「${file.name}」を画像として読めません`); });
  const part = Math.min(1, LONG_SIDE / Math.max(image.width, image.height));
  const canvas = h("canvas", {width: Math.round(image.width * part), height: Math.round(image.height * part)});
  const ink = canvas.getContext("2d");
  ink.fillStyle = "#fff";                             // JPEG knows no transparency
  ink.fillRect(0, 0, canvas.width, canvas.height);
  ink.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas;
}
const jpeg = (canvas) => new Promise((done) => { canvas.toBlob(done, "image/jpeg", 0.9); });

/** The field for a comment. run: the 日報 it is about, "" for none. */
function composer(run, hint, again) {
  const images = [];
  const box = h("textarea", {rows: "1", maxlength: "4000", placeholder: hint, "aria-label": "コメント",
    value: localStorage.getItem(draft(run)) ?? ""});
  const shown = h("div", {class: "thumbs"});
  const send = h("button", {class: "round send", type: "submit", "aria-label": "送る"}, icon("send"));
  const pick = h("input", {type: "file", accept: "image/*", multiple: true, class: "file", "aria-label": "画像を添える"});
  const change = () => {
    box.style.height = "auto";
    box.style.height = `${box.scrollHeight}px`;
    send.disabled = !box.value.trim() && !images.length;
    form.toggleAttribute("data-busy", !send.disabled);               // the page is not drawn again meanwhile (app.js)
    if (box.value) localStorage.setItem(draft(run), box.value);
    else localStorage.removeItem(draft(run));
    shown.replaceChildren(...images.map((c, i) => h("button", {type: "button", "aria-label": `画像 ${i + 1} を外す`,
      onclick: () => { images.splice(i, 1); change(); }}, c, icon("cross"))));
  };
  const add = async () => {
    for (const f of [...pick.files].slice(0, MAX_IMAGES - images.length)) images.push(await shrink(f));
    if (pick.files.length > MAX_IMAGES) say("info", `画像は ${MAX_IMAGES} 枚までです`);
    pick.value = "";
    change();
  };
  const go = async () => {
    const body = new FormData();
    body.append("text", box.value);
    body.append("run", run);
    for (const [i, c] of images.entries()) body.append("image", await jpeg(c), `${i + 1}.jpg`);
    await upload("comment", body);
    images.length = 0;
    box.value = "";
    change();
    say("good", "送りました。次の研究が読んで、日報で答えます。");
    await again();
  };
  const form = h("form", {class: "composer", onsubmit: (e) => {
    e.preventDefault();
    press(go)({currentTarget: send}).then(change);
  }}, shown, box, h("div", {class: "tools"}, h("label", {class: "round"}, icon("image"), pick), send));
  box.addEventListener("input", change);
  pick.addEventListener("change", () => add().catch((e) => say("fault", reason(e))));
  requestAnimationFrame(change);                      // its height, once it is on the page
  return form;
}

// ---------------------------------------------------------------- the 日報
/** What the runs do: now, next, and the last one if it was left out. */
function runs(x) {
  if (!x) return null;
  const took = x.minutes?.map((m) => num(m));
  const long = took && `最近は ${took[0] === took[1] ? took[0] : took.join("〜")} 分`;
  const now = {running: () => [h("b", {}, "研究中です"), `（${clock(x.since)} から${long ? `。${long}` : ""}）`],
    waiting: () => [h("b", {}, "研究は、PC が空くのを待っています"), x.since && `（${clock(x.since)} から）`],
    after: () => [h("b", {}, "研究の後片づけ中です")]}[x.state]?.();
  return h("section", {class: "group top"}, now && h("p", {}, now),
    x.at && h(now ? "small" : "p", {}, "次の研究は ", h(now ? "span" : "b", {}, when(x.at)), " から",
      !now && long && h("small", {}, `（${long}）`)),
    x.skipped && small(`${stamp(x.skipped.ts)} の研究は見送りました（${x.skipped.why}）。`));
}

const work = (w) => item(null, h("p", {}, inline(w.title)), h("p", {class: "small"}, inline(w.text)),
  h("p", {class: "small"}, w.kind === "decision" ? "あなたの答え" : "自動修正からの提案", w.lane && `（${w.lane}）`,
    `　${stamp(w.ts)}`));

const waiting = (xs) => xs.length > 0 && [list(`PC での作業待ち ${xs.length} 件`,
  more("work", xs, 5, (some) => h("div", {}, some.map(work)))),
small("PC の Claude が、作業を終えたときに消します。あなたが押すものはありません。")];

/** How much of what was allowed for a lane is used. */
const progress = (p) => p && h("section", {class: "group"}, h("h2", {}, "進み具合"),
  h("p", {}, `試した案 ${p.tests} / ${p.max_tests} 件　合格 ${p.passed} 件`),
  h("p", {}, `最終確認 ${p.seals} / ${p.max_seals} 回　合格 ${p.seals_passed} 件`),
  !p.stopped && p.until && small(`${day(p.until)}か、どちらかの上限で自動で止まります。`));

/** The Nikkei and the currencies: research only, so no gate, no strategy on the demo and no comments. */
function other(x, jobs) {
  const row = (r) => item(`#/report/${r.run_id}`, line(h("b", {}, when(r.ts)), h("small", {}, ago(r.ts))),
    r.lead && h("p", {class: "clamp"}, r.lead),
    h("p", {class: "small"}, `試した案 ${r.tests} 件　合格 ${r.passed} 件`, r.warnings > 0 && `　警告 ${r.warnings} 件`));
  const over = x.progress?.stopped;
  return [runs(x.next), over && h("section", {class: "group top"}, h("p", {}, h("b", {}, "研究は止まっています"),
    `（${over}）。続けるかどうかは、Claude に伝えてください。`)), h("div", {class: "cols wide-left"},
    h("div", {}, list("日報", x.reports.length ? more(`reports:${x.key}`, x.reports, 5, (xs) => h("div", {}, xs.map(row)))
      : empty("研究の日報は、まだありません"))),
    h("div", {}, progress(x.progress), small("研究だけで、売買はしません。コメントを読むのは、いまは GOLD の研究だけです。"), waiting(jobs)))];
}

export async function reports({again}) {
  const d = await api("reports");
  const chosen = d.lanes.find((x) => x.key === lane);
  const pick = h("div", {class: "filters", role: "group", "aria-label": "研究を選ぶ"},
    [{key: "gold", name: "GOLD"}, ...d.lanes].map((x) => h("button", {type: "button",
      "aria-pressed": String(x.key === (chosen?.key ?? "gold")), onclick: () => { lane = x.key; again(); }}, x.name)));
  if (chosen) return h("div", {}, pick, other(chosen, d.work));
  const row = (r) => item(`#/report/${r.run_id}`,
    line(h("b", {}, when(r.ts)), h("small", {}, ago(r.ts))),
    r.lead && h("p", {class: "clamp"}, r.lead),
    h("p", {class: "small"}, `テスト ${r.tests} 回`, r.gates.length > 0 && `　ゲート依頼 ${r.gates.length} 本`,
      r.comments > 0 && `　コメント ${r.comments} 件`, r.warnings > 0 && `　警告 ${r.warnings} 件`));
  return h("div", {}, pick, runs(d.next), h("div", {class: "cols wide-left"},
    h("div", {}, list("日報", d.reports.length ? more("reports", d.reports, 5, (xs) => h("div", {}, xs.map(row)))
      : empty("研究の日報は、まだありません"))),
    h("div", {}, waiting(d.work),
    h("section", {class: "group"}, h("h2", {}, "研究へのコメント"),
      composer("", "試してほしいこと、気づいたこと", again),
      d.comments.length ? more("comments", d.comments, 5, (xs) => h("div", {}, xs.map((c) => comment(c, true))))
        : small("コメントは、次の研究が必ず読んで日報で答えます。")))));
}

/** The 日報 without its title lines: the page has its own. */
function body(text) {
  const lines = text.split("\n");
  while (lines.length && (!lines[0].trim() || /^#\s|^##\s*エージェントの報告/.test(lines[0]))) lines.shift();
  return lines.join("\n");
}

export async function report({args: [run], again}) {
  const d = await api(`report/${run}`);
  lane = d.lane?.key ?? "gold";
  const turn = h("nav", {class: "turn", "aria-label": "前後の日報"},
    d.older ? h("a", {href: `#/report/${d.older}`}, icon("back"), "前の日報") : h("span", {}),
    d.newer && h("a", {href: `#/report/${d.newer}`}, "次の日報", icon("next")));
  return h("div", {class: "read"},
    h("section", {class: "group top"}, h("h2", {class: "title"}, when(d.ts)),
      small(d.lane && `${d.lane.name}の研究　`, `研究の時間 ${num(d.minutes)} 分`)),
    h("article", {class: "paper"}, md(body(d.text))),
    !d.lane && h("section", {class: "group"}, h("h2", {}, "コメント"), d.comments.map((c) => comment(c)),
      composer(run, "この日報にコメントする", again)), turn);
}
