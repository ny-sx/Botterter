// Talking to the PC. Every answer also carries the number of unread posts, which goes on the app's icon.

/** No answer from the app: the PC, its line or Tailscale is off; `reached`: only the app itself does not run. */
export class Unreachable extends Error {
  constructor(reached) {
    super(reached ? "PC にはつながりましたが、アプリが動いていません。再起動中なら、1 分ほどで戻ります。"
      : "PC につながりません。この端末の Tailscale がオンか、確かめてください。オンなら、PC か回線が止まっています。");
    this.reached = reached;
  }
}

/** The app said no; the message is its sentence for the human. */
export class Refused extends Error {
  constructor(status, text) {
    super(text);
    this.status = status;
  }
}

/** A sentence for the human; what else goes wrong is a fault of the pages' own code, in English. */
export const ours = (e) => e instanceof Unreachable || e instanceof Refused || e.constructor === Error;
const SLIP = "アプリの不具合で、最後までできませんでした。";
/** Why something did not work, for the human. after: what to do when nobody knows how far it came. */
export function reason(e, after = "") {
  if (ours(e)) return e.message;
  console.error(e);
  return SLIP + after;
}
export const CHECK = "操作が効いたかどうかは、「本番」のいちばん上の状態と「お知らせ」で確かめてください。";

const LOADED = document.querySelector("meta[name=version]").content;
/** The version of the pages on the PC, once it is another one than what runs here (ops was updated). */
export let newer = null;

const QUICK = ["me", "live", "todo"];                 // these answer at once: silence means that the PC is not there
const listeners = [];
/** How many posts are unread, of the kinds that count on this device. */
export let unread = 0;
export const onUnread = (f) => listeners.push(f);

async function ask(path, options) {
  let r;
  let d;
  try {
    r = await fetch(`/api/${path}`, {credentials: "same-origin", cache: "no-store",
      signal: AbortSignal.timeout(QUICK.includes(path) ? 8000 : 20000), ...options});
  } catch {
    throw new Unreachable(false);
  }
  try {
    d = await r.json();
  } catch {                                           // Tailscale answers in the app's place while ops is down: 502.
    throw new Unreachable(!r.ok);                     // An answer that was cut off on its way is the line's fault
  }
  const version = r.headers.get("X-Version");
  if (version && version !== LOADED) newer = version;
  if (!r.ok) throw new Refused(r.status, d.error ?? `HTTP ${r.status}`);
  const n = r.headers.get("X-Unread");
  if (n !== null) {
    unread = Number(n);
    for (const f of listeners) f(unread);
  }
  return d;
}

export const api = (path) => ask(path, {});
export const post = (path, body) => ask(path, {method: "POST", headers: {"Content-Type": "application/json"},
  body: JSON.stringify(body)});
/** A form with images: these may take a while on a mobile line. */
export const upload = (path, form) => ask(path, {method: "POST", body: form, signal: AbortSignal.timeout(90000)});
