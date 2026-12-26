// The Markdown of the 日報 and of the posts, as elements. Texts written by an AI stay texts (ui.js).
import {ago, h, table} from "./ui.js";

const INLINE = /`([^`]+)`|\*\*(.+?)\*\*|<t:(\d+)(?::\w)?>|\[([^\]]+)\]\((https?:[^)\s]+)\)/g;
const MODULE = /^gold_[a-z0-9_]+(@[0-9a-f]{6,})?$/;

/** A strategy's name breaks after its _ when the line is too narrow, not anywhere. */
export const wrapped = (t) => t.split(/(?<=_)/).flatMap((x, i) => i ? [h("wbr"), x] : [x]);
export const code = (t) => MODULE.test(t) ? h("a", {class: "mod", href: `#/module/${t}`}, wrapped(t)) : h("code", {}, t);

const tag = (m) => m.tag && h("small", {}, ` 版 ${m.tag}`);
export const page = (m) => `#/module/${m.name}${m.version ? `@${m.version}` : ""}`;
/** A version of a module by its name; with the version's tag where two versions of it stand side by side. */
export const named = (m) => [h("a", {class: "mod", href: page(m)}, wrapped(m.name)), tag(m)];
/** The same without a link, for an entry that is one as a whole. */
export const plain = (m) => [h("b", {}, wrapped(m.name)), tag(m)];

export function inline(text) {
  const out = [];
  let at = 0;
  for (const m of String(text ?? "").matchAll(INLINE)) {
    out.push(text.slice(at, m.index));
    if (m[1] !== undefined) out.push(code(m[1]));
    else if (m[2] !== undefined) out.push(h("strong", {}, inline(m[2])));
    else if (m[3] !== undefined) out.push(ago(Number(m[3])));
    else out.push(`${m[4]}（${m[5]}）`);              // an address stays text: the app opens nothing outside itself
    at = m.index + m[0].length;
  }
  out.push(String(text ?? "").slice(at));
  return out;
}

const ITEM = /^(\s*)(?:[-*•]\s+|・\s*|(\d+)[.)]\s+)(\S.*)$/;
const HEAD = /^(#{1,6})\s+(.*)$/;
const RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const SPECIAL = /^\s*```|^#{1,6}\s|^-#\s|^>|^\s*\|/;
const cells = (line) => line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

/** The lines of a list, from `at` on: nested by their indent, a deeper line without a marker goes on with its item. */
function list(lines, at) {
  const root = {indent: -1, el: null, last: null};
  const stack = [];
  while (at < lines.length && lines[at].trim()) {
    const m = lines[at].match(ITEM);
    if (!m) {
      if (!/^\s{2,}/.test(lines[at]) || !stack.length) break;
      stack.at(-1).last.append(h("br"), ...inline(lines[at].trim()));
      at += 1;
      continue;
    }
    const indent = m[1].replaceAll("\t", "    ").length;
    while (stack.length && indent < stack.at(-1).indent) stack.pop();
    if (!stack.length || indent > stack.at(-1).indent) {
      const el = h(m[2] ? "ol" : "ul", {start: m[2] && m[2] !== "1" ? m[2] : null});
      if (stack.length) stack.at(-1).last.append(el);
      else if (root.el) break;                        // a list that begins further left is a new one
      else root.el = el;
      stack.push({indent, el, last: null});
    }
    const li = h("li", {}, inline(m[3]));
    stack.at(-1).el.append(li);
    stack.at(-1).last = li;
    at += 1;
  }
  return [root.el, at];
}

export function md(text) {
  const lines = String(text ?? "").replaceAll("\r", "").split("\n");
  const out = h("div", {class: "md"});
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const head = line.match(HEAD);
    if (!line.trim()) {
      i += 1;
    } else if (/^\s*```/.test(line)) {
      const end = lines.findIndex((l, k) => k > i && /^\s*```/.test(l));
      const last = end < 0 ? lines.length : end;
      out.append(h("pre", {tabindex: "0"}, lines.slice(i + 1, last).join("\n")));
      i = last + 1;
    } else if (line.includes("|") && RULE.test(lines[i + 1] ?? "") && lines[i + 1].includes("|")) {
      const right = cells(lines[i + 1]).map((c, k) => c.endsWith(":") ? k : -1);
      let end = i + 2;
      while (end < lines.length && lines[end].trim().startsWith("|")) end += 1;
      out.append(table(cells(line).map(inline), lines.slice(i + 2, end).map((l) => cells(l).map(inline)), right));
      i = end;
    } else if (head) {
      out.append(h(`h${Math.min(6, head[1].length + 1)}`, {}, inline(head[2])));
      i += 1;
    } else if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
      out.append(h("hr"));
      i += 1;
    } else if (line.startsWith("-# ") || /^_[^_].*_\s*$/.test(line)) {
      out.append(h("p", {class: "small"}, inline(line.replace(/^-# |^_|_\s*$/g, ""))));
      i += 1;
    } else if (line.startsWith(">")) {
      const from = i;
      while (i < lines.length && lines[i].startsWith(">")) i += 1;
      out.append(h("blockquote", {}, md(lines.slice(from, i).map((l) => l.replace(/^>\s?/, "")).join("\n"))));
    } else if (ITEM.test(line)) {
      const [el, next] = list(lines, i);
      out.append(el);
      i = next;
    } else {
      const p = h("p", {}, inline(line.trim()));       // every line break of a post is meant
      i += 1;
      while (i < lines.length && lines[i].trim() && !SPECIAL.test(lines[i]) && !ITEM.test(lines[i])) {
        p.append(h("br"), ...inline(lines[i].trim()));
        i += 1;
      }
      out.append(p);
    }
  }
  return out;
}
