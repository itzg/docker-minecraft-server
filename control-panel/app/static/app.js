"use strict";
const $ = id => document.getElementById(id);
const main = $("main");
let status = null, tab = "players", timer = null, pageTimer = null, dirty = false, drawn = 0;

function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k in n && k !== "list") n[k] = v;
    else n.setAttribute(k, v);
  }
  n.append(...kids.flat().filter(x => x !== null && x !== undefined && x !== false));
  return n;
}

async function api(path, body) {
  let r, data = {};
  try {
    r = await fetch("/api/" + path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json", "X-Panel": "1" }, body: JSON.stringify(body) });
  } catch { throw Object.assign(new Error("Can't reach the host computer. It may be asleep or offline."), { offline: true }); }
  try { data = await r.json(); } catch { /* the tunnel answered instead of the site */ }
  if (r.status === 401) { boot(); throw Object.assign(new Error("Sign in again."), { quiet: true }); }
  if (!r.ok) throw new Error(data.error || "Can't reach the host computer. It may be asleep or offline.");
  return data;
}

let toastTimer;
function toast(text) { $("toast").textContent = text; clearTimeout(toastTimer); toastTimer = setTimeout(() => $("toast").textContent = "", 5000); }

// Run an action from a button: blocks double taps and shows any error.
async function act(button, fn) {
  if (button) button.disabled = true;
  try { return await fn(); }
  catch (e) { if (!e.quiet) toast(e.message); }
  finally { if (button) button.disabled = false; refresh(); }
}

function ask(title, text, yes, danger) {
  $("ask-title").textContent = title; $("ask-text").textContent = text;
  $("ask-yes").textContent = yes; $("ask-yes").className = "block" + (danger ? " danger" : "");
  $("ask").returnValue = "no"; $("ask").showModal();
  return new Promise(done => $("ask").addEventListener("close", () => done($("ask").returnValue === "yes"), { once: true }));
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
function ago(t) {
  const m = Math.max(0, Math.floor((Date.now() - new Date(t)) / 60000));
  return m < 1 ? "less than a minute" : m < 60 ? plural(m, "minute", "minutes") : m < 2880 ? plural(Math.floor(m / 60), "hour", "hours") : plural(Math.floor(m / 1440), "day", "days");
}
const size = b => b < 1048576 ? `${Math.max(1, Math.round(b / 1024))} KB` : b < 1073741824 ? `${(b / 1048576).toFixed(1)} MB` : `${(b / 1073741824).toFixed(2)} GB`;

// ---------- the scene and power switch ----------
const HEAD = { on: "Server is on", off: "Server is off", starting: "Starting up", stopping: "Turning off", problem: "Something's wrong", unknown: "Can't tell yet" };

function drawStatus() {
  const s = status, st = s.state;
  document.body.dataset.state = st;
  $("headline").textContent = HEAD[st];
  let d = "";
  if (s.job) d = s.job.text + (/[.!]$/.test(s.job.text) ? "" : "…");
  else if (s.error) d = s.error;
  else if (st === "on") {
    d = `${s.online} of ${s.max ?? "?"} players online. On for ${ago(s.since)}.`;
    if (s.offIn) d = `Nobody is playing. It turns off by itself in ${plural(s.offIn, "minute", "minutes")}.`;
    else if (s.stats.memory) d += ` Using ${s.stats.memory.replace(/([\d.]+)([KMG])iB/, (_, n, u) => (u === "G" ? (+n).toFixed(1) : Math.round(n)) + ` ${u}B`)} of memory.`;
  }
  else if (st === "starting") d = "This usually takes a minute or two.";
  else d = s.note || (st === "off" ? "Nobody can join until you turn it on." : "");
  if ($("detail").textContent !== d) $("detail").textContent = d;
  const isOff = st === "off", p = $("power");
  p.textContent = isOff ? "Turn on" : "Turn off";
  p.classList.toggle("danger", false);
  p.classList.toggle("quiet", !isOff);
  p.disabled = !!s.job || st === "unknown";
  $("restart").hidden = !(st === "on" || st === "problem");
  $("restart").disabled = !!s.job;
  document.title = `${HEAD[st]} | Minecraft server`;
  drawCrowd(st === "on" ? s.online : 0);
}

// One small figure stands on the hills for each person playing.
function drawCrowd(n) {
  n = Math.min(n, 12);
  if (n === drawn) return;
  drawn = n;
  const g = $("crowd"), heights = g.dataset.heights.split(","), NS = "http://www.w3.org/2000/svg";
  g.replaceChildren();
  const shirts = ["#c2452d", "#2f62a3", "#e0a526", "#7a4a9c", "#1f8a80", "#d9d4c8"];
  for (let i = 0; i < n; i++) {
    const col = 46 + i * 2 - (i % 2 ? 0 : 1), x = col * 20 + 4, y = 320 - heights[col];
    for (const [dx, dy, w, h, c] of [[1, -30, 10, 10, "#c68e6a"], [1, -31, 10, 4, "#4a3222"], [0, -20, 12, 11, shirts[i % 6]], [1, -9, 4, 9, "#2c3550"], [7, -9, 4, 9, "#2c3550"]]) {
      const r = document.createElementNS(NS, "rect");
      for (const [k, v] of Object.entries({ x: x + dx, y: y + dy, width: w, height: h, fill: c })) r.setAttribute(k, v);
      g.append(r);
    }
  }
}

async function refresh() {
  clearTimeout(timer);
  if (!document.body.classList.contains("in")) return;
  try {
    const before = status;
    status = await api("status");
    drawStatus();
    const finished = before?.job && !status.job, changed = before && (before.state !== status.state || before.players.join() !== status.players.join());
    if (finished && !status.error) toast({ backup: "Backup saved", restore: "World ready", update: "Server software is up to date", tunnel: "Public address updated" }[before.job.kind] || "");
    if ((finished || changed) && tab !== "console" && !dirty) show(tab, true);
  } catch (e) {
    if (e.quiet) return;
    status = { state: "unknown", note: e.message, players: [], online: 0, stats: {} };
    drawStatus();
  }
  if (!document.hidden) timer = setTimeout(refresh, 3000);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });

$("power").onclick = async () => {
  const off = status.state === "off";
  if (!off && status.online && !await ask("Turn off the server?", `${plural(status.online, "person is", "people are")} playing. The world is saved first.`, "Turn off", true)) return;
  act($("power"), () => api("power", { action: off ? "start" : "stop" }));
};
$("restart").onclick = async () => {
  if (status.online && !await ask("Restart the server?", `${plural(status.online, "person", "people")} will be disconnected. The world is saved first.`, "Restart", true)) return;
  act($("restart"), () => api("power", { action: "restart" }));
};

// ---------- sections ----------
const PAGES = { players: ["Players", players], console: ["Console", consolePage], settings: ["Settings", settingsPage], backups: ["Backups", backupsPage], account: ["Account", account], join: ["", joinPage] };

async function show(name, soft) {
  if (!soft && dirty && !await ask("Leave without saving?", "Your changes to the settings will be lost.", "Leave", true)) return;
  if (!soft) dirty = false;
  tab = name;
  clearTimeout(pageTimer);
  for (const b of $("tabs").children) b.dataset.tab === (name === "join" ? "players" : name) ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
  if (!soft) main.replaceChildren(el("p", { className: "soft" }, "Loading…"));
  try {
    const nodes = await PAGES[name][1]();
    if (tab !== name || (soft && main.contains(document.activeElement) && document.activeElement.matches("input, textarea"))) return;
    main.replaceChildren(...nodes);
    if (name === "console") startLog();
  } catch (e) { if (!e.quiet && tab === name) main.replaceChildren(el("p", { className: "err" }, e.message)); }
}

async function players() {
  const [lists, join] = await Promise.all([api("players"), api("join")]), on = status?.state === "on", now = status?.players || [];
  const send = (button, action, name, done) => act(button, async () => { const r = await api("player", { action, name }); toast(r.reply || done); show("players", true); });
  const sure = async (e, action, name, title, text, yes) => { const b = e.currentTarget; if (await ask(title, text, yes, true)) send(b, action, name, yes); };
  const group = (title, names, empty, buttons, add) => el("section", {}, el("h2", {}, title),
    names.length ? el("ul", { className: "rows" }, names.map(n => el("li", {}, el("span", { className: "name" }, n), on && el("span", { className: "row" }, buttons(n))))) : el("p", { className: "soft" }, empty),
    on && add && el("form", { className: "adder", onsubmit: e => { e.preventDefault(); const i = e.target.elements[0]; const v = i.value; i.blur(); send(e.submitter, add[0], v, "Added"); } },
      el("input", { placeholder: "Player name", ariaLabel: add[1], required: true, maxLength: 32, autocomplete: "off", autocapitalize: "off", spellcheck: false }), el("button", { className: "block quiet" }, add[1])));
  const link = (text, fn, danger) => el("button", { type: "button", className: "link" + (danger ? " danger" : ""), onclick: fn }, text);
  const h = location.hostname, local = h === "localhost" || h === "127.0.0.1";
  return [
    join.hasKey && join.address
      ? el("section", {}, el("h2", {}, "How to join"), el("p", {}, "From any network, add this server in Minecraft Java Edition:"),
        el("p", { className: "address" }, join.address),
        join.state === "failing" && el("p", { className: "err" }, "The public address isn't connected. Open Change to see why."),
        join.allowOnly && !lists.allowed.length && el("p", { className: "err" }, "Nobody can join yet. Add player names to the allowed list below."),
        el("div", { className: "row" }, el("button", { className: "block", onclick: () => share(join.address) }, "Send to friends"), link("Change", () => show("join"))))
      : el("section", {}, el("h2", {}, "How to join"), el("p", {}, "Right now, only devices on your home network or Tailscale can join", !local && [", at ", el("strong", {}, h)], "."),
        el("p", { style: "margin-top:12px" }, el("button", { className: "block", onclick: () => show("join") }, "Let people join from any network"))),
    group("Playing now", now, on ? "Nobody is playing right now." : "Players appear here when the server is on.", n => [
      !lists.admins.includes(n) && link("Make admin", e => sure(e, "op", n, `Make ${n} an admin?`, "Admins can use every command in the game.", "Make admin")),
      link("Kick", e => sure(e, "kick", n, `Kick ${n}?`, "They're disconnected but can join again.", "Kick")),
      link("Ban", e => sure(e, "ban", n, `Ban ${n}?`, "They're disconnected and can't come back until you unban them.", "Ban"), true)]),
    group("Admins", lists.admins, "No admins yet.", n => [link("Remove", e => sure(e, "deop", n, `Remove ${n} as admin?`, "They can still play.", "Remove"))], ["op", "Add admin"]),
    group("Allowed list", lists.allowed, "Empty. To use the list, turn it on in Settings.", n => [link("Remove", e => send(e.currentTarget, "disallow", n, "Removed"))], ["allow", "Allow player"]),
    group("Banned", lists.banned, "Nobody is banned.", n => [link("Unban", e => send(e.currentTarget, "pardon", n, "Unbanned"))], ["ban", "Ban player"]),
    !on && el("section", {}, el("p", { className: "soft" }, "Turn the server on to change these lists.")),
  ].filter(Boolean);
}

async function share(address) {
  const text = `Join our Minecraft server (Java Edition): ${address}`;
  try {
    if (navigator.share && matchMedia("(pointer: coarse)").matches) await navigator.share({ text });
    else { await navigator.clipboard.writeText(address); toast("Address copied"); }
  } catch (e) { if (e.name !== "AbortError") toast("Couldn't copy it. Select the address and copy it yourself."); }
}

async function joinPage() {
  const j = await api("join"), on = status?.state === "on";
  const key = el("input", { type: "password", autocomplete: "off", required: !j.hasKey, placeholder: j.hasKey ? "Saved. Paste a new one to replace it" : "", oninput: () => dirty = true });
  const address = el("input", { value: j.address, placeholder: "example.joinmc.link", autocomplete: "off", autocapitalize: "off", spellcheck: false, inputMode: "url", oninput: () => dirty = true });
  const only = el("input", { type: "checkbox", checked: j.hasKey ? j.allowOnly : true, onchange: () => dirty = true });
  const out = (text, href) => el("a", { href, target: "_blank", rel: "noopener" }, text);
  const save = (b, done) => act(b, async () => { await api("join", { key: key.value, address: address.value, allowOnly: only.checked }); dirty = false; toast(done); show(address.value.trim() ? "players" : "join"); });
  return [el("section", { className: "gate" }, el("button", { className: "link back", onclick: () => show("players") }, "Back to players"),
    el("h2", {}, "Let people join from any network"), el("p", { className: "soft" }, "A free playit.gg tunnel gives your server a public address. Your friends don't install anything, and your router stays as it is."),
    j.state === "failing" && el("p", { className: "err", style: "margin-top:12px" }, "playit keeps stopping. The secret key may be wrong. It says: " + j.note),
    el("form", { onsubmit: e => { e.preventDefault(); save(e.submitter, "Saved"); } },
      el("ol", { className: "steps" },
        el("li", {}, el("p", {}, "Make a playit account and choose Docker on its ", out("setup page", "https://playit.gg/account/setup/wizard/new-account/docker/docker-name"), ". It shows a secret key."), field("Secret key", key)),
        el("li", {}, el("p", {}, j.hasKey ? (on ? "Your key is saved and the server is on, so go to the next step." : "Your key is saved. Turn the Minecraft server on.") : "Save the key, then turn the Minecraft server on."), !j.hasKey && el("button", { className: "block quiet" }, "Save key")),
        el("li", {}, el("p", {}, "In playit, open ", out("Tunnels", "https://playit.gg/account/tunnels"), " and create one for Minecraft Java. Use local address 127.0.0.1 and port 25565. Copy the address it gives you."), field("Public address", address))),
      el("label", { className: "tick" }, only, el("span", {}, "Only let in people on the allowed list", el("small", { className: "soft", style: "display:block" }, "Strangers can find public servers, so keep this on. Add your friends' names in Players while the server is on."))),
      !j.accounts && el("p", { className: "err" }, "Minecraft account checks are off, so anyone could join using a friend's name. Turn them on in Settings before going public."),
      el("div", { className: "row" }, el("button", { className: "block" }, "Save"),
        j.hasKey && j.address && el("button", { type: "button", className: "block quiet", onclick: e => act(e.currentTarget, async () => toast((await api("join-check", {})).reply)) }, "Check it works"))),
    j.hasKey && el("p", { style: "margin-top:20px" }, el("button", { className: "link danger", onclick: async e => { const b = e.currentTarget; if (await ask("Remove the public address?", "Only devices on your Tailscale will be able to join.", "Remove", true)) act(b, async () => { await api("join", { remove: true }); dirty = false; show("players"); }); } }, "Remove public address")))];
}

let logBox;
async function consolePage() {
  logBox = el("div", { className: "log", tabIndex: 0, role: "log", ariaLabel: "Server messages", ariaLive: "off" });
  const input = el("input", { placeholder: "Command, such as say Hello", ariaLabel: "Command", autocomplete: "off", autocapitalize: "off", spellcheck: false, maxLength: 1000 });
  const past = []; let at = 0;
  input.onkeydown = e => {
    if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
    e.preventDefault(); at = Math.min(past.length, Math.max(0, at + (e.key === "ArrowUp" ? -1 : 1))); input.value = past[at] || "";
  };
  return [logBox, el("form", { className: "adder", style: "max-width:none", onsubmit: e => {
    e.preventDefault(); const command = input.value.trim(); if (!command) return;
    act(e.submitter, async () => {
      const r = await api("command", { command });
      past.push(command); at = past.length; input.value = "";
      replies.push(["> " + command, r.reply || "Done."]); drawLog(true);
    });
  } }, input, el("button", { className: "block" }, "Send"))];
}
let replies = [], lines = [];
function drawLog(jump) {
  const end = jump || logBox.scrollHeight - logBox.scrollTop - logBox.clientHeight < 40;
  const last = replies.slice(-5).flat().map(t => el("div", { className: "mine" }, t));
  logBox.replaceChildren(...(lines.length ? lines.map(t => el("div", { className: /\bERROR\b|\bFATAL\b|Exception/.test(t) ? "bad" : /\bWARN/.test(t) ? "warn" : "" }, t)) : [el("div", {}, "No messages yet. They appear here once the server has been turned on.")]), ...last);
  if (end) logBox.scrollTop = logBox.scrollHeight;
}
async function startLog() {
  clearTimeout(pageTimer);
  if (tab !== "console") return;
  if (!document.hidden && getSelection().isCollapsed) try { lines = (await api("logs")).lines; if (tab === "console") drawLog(!logBox.childElementCount); } catch (e) { if (e.quiet) return; }
  if (tab === "console") pageTimer = setTimeout(startLog, 3000);
}

async function settingsPage() {
  const { fields, values, kept } = await api("settings"), inputs = {}, groups = {};
  for (const f of fields) {
    const id = "f-" + f.key, v = values[f.key], props = { id, oninput: () => dirty = true };
    const input = f.type === "bool" ? el("input", { ...props, type: "checkbox", checked: v })
      : f.type === "choice" ? el("select", props, f.options.map(([val, text]) => el("option", { value: val, selected: val === v }, text)))
      : f.type === "lines" ? el("textarea", { ...props, rows: 4, value: v, spellcheck: false, autocapitalize: "off" })
      : f.type === "int" ? el("input", { ...props, type: "number", min: f.min, max: f.max, value: v, inputMode: "numeric" })
      : el("input", { ...props, value: v, maxLength: f.max, autocomplete: "off" });
    inputs[f.key] = input;
    const help = f.help && el("small", { id: id + "-help" }, f.help);
    if (help) input.setAttribute("aria-describedby", id + "-help");
    (groups[f.group] ??= []).push(f.type === "bool" ? el("div", { className: "field tick" }, el("label", {}, input, f.label), help)
      : el("div", { className: "field" + (f.type === "lines" ? " wide" : "") }, el("label", { htmlFor: id }, f.label), input, help));
  }
  const live = ["on", "starting", "problem"].includes(status?.state);
  const saveIt = restart => async e => {
    const b = e.currentTarget;
    if (restart && status.online && !await ask("Restart now?", `${plural(status.online, "person", "people")} will be disconnected.`, "Save and restart", true)) return;
    act(b, async () => {
      const vals = Object.fromEntries(fields.map(f => [f.key, f.type === "bool" ? inputs[f.key].checked : inputs[f.key].value]));
      await api("settings", { values: vals, restart }); dirty = false;
      toast(restart ? "Saved. Restarting" : live ? "Saved. Changes start after a restart" : "Saved");
      show("settings", true);
    });
  };
  return [...Object.entries(groups).map(([g, items]) => el("section", {}, el("h2", {}, g), el("div", { className: "fields" }, items))),
    kept.length > 0 && el("section", {}, el("p", { className: "soft" }, `Kept from your earlier setup: ${kept.join(", ")}.`)),
    el("section", {}, el("h2", {}, "Server software"), el("p", { className: "soft" }, "Downloads the newest version of the program that runs your server. If the server is on, it restarts."),
      el("button", { className: "link", onclick: async e => { const b = e.currentTarget; if (await ask("Update the server software?", "If the server is on, everyone playing is disconnected while it restarts.", "Update")) act(b, () => api("update", {})); } }, "Update now")),
    el("div", { className: "savebar row" }, live && el("button", { className: "block", onclick: saveIt(true) }, "Save and restart"),
      el("button", { className: "block" + (live ? " quiet" : ""), onclick: saveIt(false) }, "Save")),
  ].filter(Boolean);
}

async function backupsPage() {
  const list = (await api("backups")).backups, when = t => new Date(t * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  const go = (b, body) => act(b, async () => { await api("backups", body); show("backups", true); });
  return [
    el("section", {}, el("h2", {}, "World backups"), el("p", { className: "soft" }, "Each one holds the world, admins, allowed list and bans. They're saved on the host computer in control-panel/backups."),
      el("p", { style: "margin-top:14px" }, el("button", { className: "block", onclick: e => go(e.currentTarget, { action: "create" }) }, "Back up now"))),
    el("section", {}, list.length ? el("ul", { className: "rows" }, list.map(b => el("li", {},
      el("span", {}, el("span", { className: "name" }, when(b.time)), " ", el("span", { className: "soft" }, size(b.size) + (b.auto ? ", automatic" : ""))),
      el("span", { className: "row" },
        el("button", { className: "link", onclick: async e => { const x = e.currentTarget; if (await ask("Restore this backup?", `The world goes back to ${when(b.time)}. Your current world is backed up first, and the server is off while this happens.`, "Restore", true)) go(x, { action: "restore", name: b.name }); } }, "Restore"),
        el("a", { className: "link", href: "/api/backups/" + b.name, download: b.name }, "Download"),
        el("button", { className: "link danger", onclick: async e => { const x = e.currentTarget; if (await ask("Delete this backup?", "It can't be brought back.", "Delete", true)) go(x, { action: "delete", name: b.name }); } }, "Delete"))))) : el("p", { className: "soft" }, "No backups yet.")),
    el("section", {}, el("h2", {}, "Start a new world"), el("p", { className: "soft" }, "Your current world is backed up, then removed. Admins and lists stay."),
      el("button", { className: "link danger", onclick: async e => { const x = e.currentTarget; if (await ask("Start a new world?", "Everyone starts again in a fresh world. You can go back by restoring the backup.", "Start new world", true)) go(x, { action: "new-world" }); } }, "Start new world")),
  ];
}

async function account() {
  const cur = pass("current-password"), next = pass("new-password");
  next.minLength = 12;
  return [el("section", { className: "gate" }, el("h2", {}, "Change password"), el("form", { onsubmit: e => { e.preventDefault(); act(e.submitter, async () => { await api("password", { current: cur.value, password: next.value }); e.target.reset(); toast("Password changed. Other devices were signed out"); }); } },
      field("Current password", cur), field("New password, at least 12 characters", next), el("div", {}, el("button", { className: "block" }, "Change password")))),
    el("section", {}, el("h2", {}, "Sign out"), el("div", { className: "row" }, ...[["This device", false], ["All devices", true]].map(([t, everywhere]) =>
      el("button", { className: "link", onclick: e => act(e.currentTarget, async () => { await api("logout", { everywhere }); boot(); }) }, t))))];
}

// ---------- signing in ----------
const pass = kind => el("input", { type: "password", autocomplete: kind, required: true, maxLength: 200 });
let fieldId = 0;
function field(label, input) { input.id = "p" + ++fieldId; return el("div", { className: "field" }, el("label", { htmlFor: input.id }, label), input); }

function gate(title, text, kids, button, submit) {
  const err = el("p", { className: "err", role: "alert" });
  main.replaceChildren(el("section", { className: "gate" }, el("h2", {}, title), text && el("p", { className: "soft" }, text),
    el("form", { onsubmit: async e => {
      e.preventDefault(); const b = e.submitter; if (b) b.disabled = true; err.textContent = "";
      try { await submit(); boot(); } catch (x) { err.textContent = x.message; if (b) b.disabled = false; }
    } }, kids, err, el("div", {}, el("button", { className: "block" }, button)))));
  main.querySelector("input")?.focus();
}

async function boot() {
  clearTimeout(timer); clearTimeout(pageTimer);
  document.body.classList.remove("in"); document.body.dataset.state = "unknown";
  $("hero").hidden = $("tabs").hidden = true; dirty = false; status = null; drawCrowd(0);
  let s;
  try { s = await (await fetch("/api/session")).json(); }
  catch { main.replaceChildren(el("p", { className: "err" }, "Can't reach the host computer. It may be asleep or offline."), el("button", { className: "link", onclick: boot }, "Try again")); return; }
  if (!s.ready) {
    if (!s.local) { main.replaceChildren(el("section", { className: "gate" }, el("h2", {}, "Set a password first"), el("p", {}, "On the computer that runs the server, open ", el("code", {}, "http://localhost:8090"), " and choose a password. Then come back here."))); return; }
    const p = pass("new-password"), again = pass("new-password"), eula = el("input", { type: "checkbox", required: true });
    p.minLength = 12;
    return gate("Set up your server site", "Anyone with this password can control your server, so make it long and use it only here.", [field("Password, at least 12 characters", p), field("Same password again", again),
      el("label", { className: "tick" }, eula, el("span", {}, "I accept the ", el("a", { href: "https://aka.ms/MinecraftEULA", target: "_blank", rel: "noopener" }, "Minecraft EULA")))], "Set password",
      async () => { if (p.value !== again.value) throw new Error("The two passwords don't match."); await api("setup", { password: p.value, eula: eula.checked }); });
  }
  if (!s.signedIn) { const p = pass("current-password"); return gate("Minecraft server", "", [field("Password", p)], "Sign in", () => api("login", { password: p.value })); }
  document.body.classList.add("in");
  $("hero").hidden = $("tabs").hidden = false;
  $("tabs").replaceChildren(...Object.entries(PAGES).filter(([, [t]]) => t).map(([k, [t]]) => { const b = el("button", { onclick: () => show(k) }, t); b.dataset.tab = k; return b; }));
  await refresh();
  if (status) show(tab);
}
window.addEventListener("beforeunload", e => { if (dirty) e.preventDefault(); });
boot();
