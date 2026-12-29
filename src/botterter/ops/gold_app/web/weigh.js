// What a strategy is weighed by before it goes to the real account: the figures of a promotion, the independent review.
import {inline, md} from "./md.js";
import {api} from "./net.js";
import {card, chip, fold, h, notice, num, pnl, small, stamp, yen} from "./ui.js";

const PATIENCE_MS = 3000;
/** The strategy behind a question about a promotion; null for another question, and when it takes too long: the question
 *  can be answered without. It is read before the buttons are drawn, so that they do not move under the finger. */
export const behind = (question) => question?.kind !== "candidate" ? null : Promise.race([
  api(question.ref).catch(() => null), new Promise((done) => { setTimeout(done, PATIENCE_MS, null); })]);

const facts = (rows) => h("dl", {class: "facts"}, rows.filter(Boolean).map(([k, ...v]) =>
  h("div", {}, h("dt", {}, k), h("dd", {}, v))));
const under = (...text) => h("small", {class: "under"}, ...text);
const grave = (r) => r.issues.filter((i) => i.severity === "high");

/** d: the strategy's page (api module/…), a: what the promotion would mean now, null when it was not measured. */
export function promotion(d) {
  const [x, a] = [d.demo, d.ask];
  const whose = d.rehearsal ? "リハーサルの口座の残高" : "残高";
  const bad = d.review && grave(d.review).length;
  return h("div", {class: "weigh"},
    facts([
      x && ["デモの損益", pnl(x.r, "R"), under(pnl(x.net))],
      x && ["決済", `${num(x.trades)} 回`, x.closes !== x.trades && under(`うち本番で入れる大きさ ${num(x.closes)} 回`)],
      x && ["いちばん大きい下落", `${num(x.dd_r, 1)} R`, under(`ゲートでは ${num(x.gate_dd_r, 1)} R`)],
      x && ["強さ t", num(x.t, 2), under(`基準 ${num(x.need_t, 1)}、${x.seen ? "デモの取引だけ" : "研究が見ていない取引"}`)],
      a?.fit && ["1 回のリスク", `残高の ${num(a.fit.risk_pct, 1)} % ほど`,
        under(`${whose} ${yen(a.balance)}のとき。最大 ${num(a.fit.largest_pct, 1)} %`)],
      a && ["本番の枠", `いま ${a.live} 本`, under(`上限 ${a.max} 本`)],
      ["独立レビュー", d.review?.verdict_ja ?? "まだありません", bad > 0 && under(`重い指摘 ${bad} 件`)]]),
    x && d.evaluated && small(`デモの成績は今の値、強さ t は朝の集計（${stamp(d.evaluated)}）です。`),
    d.old_years && small(d.old_years),
    a && blocks(a),
    small("昇格すると、本番の EA に自動で入ります（リハーサル中は、リハーサルが終わったあと）。"));
}

/** What the PC would refuse the promotion for (gold_panel.decide), said before the button is pressed. */
function blocks(a) {
  const names = (live) => a.same.filter((s) => s.live === live).map((s) => s.name).join("、");
  const [there, beside] = [names(true), names(false)];
  return [there ? notice("fault", `取引が重なるので、昇格するには、先に ${there} を本番から外してください。`)
    : a.live >= a.max && notice("fault", `本番は上限の ${a.max} 本です。昇格するには、先に 1 本を本番から外してください。`),
  beside && small(`${beside} とも取引が重なっています。本番に上げられるのは、そのうち 1 本だけです。`)];
}

/** The independent review, on the strategy's own page. Nearly all of them have something to say: no alarm. */
export function review(id, r) {
  if (!r) return card("独立レビュー", small("別の AI による検査は、まだありません。"));
  const said = (i) => [h("h3", {}, inline(i.title)), md(i.evidence)];
  return card("独立レビュー", h("p", {class: "row middle"}, chip(r.verdict_ja), h("small", {}, stamp(r.ts))),
    small("合格した戦略の弱点を、別の AI が探した結果です。"), r.summary && md(r.summary),
    grave(r).length > 0 && [h("h3", {}, `重い指摘 ${grave(r).length} 件`),
      h("ul", {}, grave(r).map((i) => h("li", {}, inline(i.title))))],
    r.issues.length > 0 && fold(`review:${id}`, `指摘の中身 ${r.issues.length} 件`, () => r.issues.flatMap(said)));
}
