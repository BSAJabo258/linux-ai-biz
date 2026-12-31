// What the two phone apps share (docs/IPHONE.md): asking Jarvis, waiting for slow answers, and
// the card the owner answers. The rules are Jarvis's own page's: nothing is pre-picked unless
// Jarvis suggests it, Accept waits a moment so a stray tap approves nothing, one answer per tap.
export const KEY = new URLSearchParams(location.search).get("k") || "";
export const $ = (id) => document.getElementById(id);
export const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = String(text); return n; };
export const link = (path) => path + "?k=" + encodeURIComponent(KEY);
const SETTLE_MS = 900;

export async function api(path, body) {
  const opt = { method: body === undefined ? "GET" : "POST", headers: { "X-Jarvis-Key": KEY } };
  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  let r;
  try { r = await fetch(path, opt); } catch (e) { throw new Error("No connection to Jarvis. Is Tailscale on?"); }
  if (r.status === 403) throw new Error("This link is out of date. Run 'bau jarvis phone' and use the new one.");
  try { return await r.json(); } catch (e) { throw new Error("Jarvis gave no answer (" + r.status + "). Try again in a moment."); }
}
export async function settle(r) {      // a slow answer comes back as a job to check on
  for (let i = 0; r && r.job && i < 150; i++) { await new Promise(ok => setTimeout(ok, 2000)); r = await api("/api/job/" + encodeURIComponent(r.job)); }
  if (r && r.job) throw new Error("Jarvis is still busy with that. Look again in a minute.");
  return r;
}

const ACCEPT = /^(setup_step|autopilot_answer|fanvue_review|fan_reply|fanvue_drop|governor_finding|clip_post|clip_batch|agent_approve|work_review|work_hold|upgrade_decide)$/;
// Draw one waiting card into `box`. `done(message, ok, answer)` runs after the owner answered.
export function card(box, c, done, words = {}) {
  box.textContent = ""; const picked = {}, shown = performance.now();
  const [head, ...rest] = c.summary.replace(/^Setup: /, "").split("\n");
  box.appendChild(el("h2", null, head)); if (rest.join("").trim()) box.appendChild(el("div", "text", rest.join("\n").trim()));
  if (c.preview) fetch("/api/preview/" + encodeURIComponent(c.id), { headers: { "X-Jarvis-Key": KEY } }).then(r => r.ok ? r.blob() : null).then(b => {
    if (!b || !box.contains(btns)) return; const m = el(b.type.startsWith("image/") ? "img" : "video", "media"); m.src = URL.createObjectURL(b);
    if (m.tagName === "VIDEO") { m.controls = true; m.playsInline = true; } else m.alt = "The picture this card is about"; box.insertBefore(m, form); }).catch(() => {});
  const form = el("div", "form"), note = el("p", "note"), btns = el("div", "btns"), no = el("button", "no", words.no || "Not now"), yes = el("button", "yes", words.yes || (ACCEPT.test(c.tool) ? "Accept" : "Confirm"));
  const fields = (c.form && c.form.fields) || [], notes = c.form && c.form.notes;
  const check = () => { const miss = fields.filter(f => !picked[f.name]); yes.disabled = miss.length > 0;
    note.className = "note"; note.textContent = miss.length ? "First choose: " + miss.map(f => f.label).join(" · ") : notes ? notes[picked.promotes || ""] || notes.default || "" : ""; };
  for (const f of fields) { form.appendChild(el("label", null, f.label));
    if (f.options) { const row = el("div", "opts"); for (const [v, l] of f.options) { const b = el("button", "opt", l); b.type = "button";
      b.onclick = () => { picked[f.name] = v; row.querySelectorAll(".opt").forEach(x => x.classList.toggle("on", x === b)); check(); }; row.appendChild(b); if (f.value === v) b.click(); } form.appendChild(row); }
    else { const num = f.type === "number", i = el(num ? "input" : "textarea"); if (num) { i.type = "number"; i.inputMode = "decimal"; i.step = "0.01"; i.min = f.min; i.max = f.max; } i.setAttribute("aria-label", f.label);
      i.oninput = () => { const v = i.value.trim(); picked[f.name] = num && (v === "" || +v < f.min || +v > f.max) ? "" : v; check(); }; form.appendChild(i); if (f.value !== undefined) { i.value = f.value; i.oninput(); } }
    if (f.why) form.appendChild(el("small", null, "Suggested: " + f.why)); }
  const say = (t) => { note.className = "note bad"; note.textContent = t; };
  const answer = async (approve) => { if (approve && performance.now() - shown < SETTLE_MS) return;
    yes.disabled = no.disabled = true; note.className = "note"; note.textContent = approve ? "Working on it…" : "";
    try { const r = await settle(await api("/api/confirm", { id: c.id, approve, choices: { ...picked }, via: "click" }));
      if (r.retry) { no.disabled = false; check(); say(r.error); return; }
      const out = r.result || {}; done(!approve ? "Okay, I won't." : r.done ? out.say || out.said || "Done." : "That didn't go through: " + (out.error || r.error || "unknown error"), !approve || !!r.done, r);
    } catch (e) { no.disabled = false; check(); say(e.message); } };
  yes.onclick = () => answer(true); no.onclick = () => answer(false);
  btns.append(no, yes); box.append(form, note, btns); check();
}
