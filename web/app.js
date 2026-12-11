const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
// login lives in sessionStorage, one per tab, so two tabs can be two different people
const session = { get: () => { try { return JSON.parse(sessionStorage.getItem("login")); } catch { return null; } },
  set: v => { try { v ? sessionStorage.setItem("login", JSON.stringify(v)) : sessionStorage.removeItem("login"); } catch {} } };
let token = "";
async function api(path, body) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const r = await fetch(path, body ? { method: "POST", headers, body: JSON.stringify(body) } : { headers });
  const data = await r.json().catch(() => ({}));
  // the server forgets logins when it restarts, so send them back to log in
  if (r.status === 401 && path !== "/api/login") { forget(); location.hash = "login"; }
  if (r.status === 403) { room = ""; remember(); location.hash = "groups"; }
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The server didn't answer. Try again.");
  return data;
}
let room = "";   // code of the open group

let cfg, target = "tom", user = "", ws = null, after = 0, generation = 0, timer, hintTimer;
const stats = {};
const nameOf = id => cfg.users[id];
const face = (id, state) => { const d = el("div", undefined, "face"); d.innerHTML = creature(id, state); return d; };

// Eyes follow the pointer.
addEventListener("pointermove", e => requestAnimationFrame(() => {
  for (const svg of document.querySelectorAll(".loginface .creature, .target .creature")) {
    const b = svg.getBoundingClientRect(); if (!b.width) continue;
    const dx = e.clientX - b.left - b.width / 2, dy = e.clientY - b.top - b.height / 2, d = Math.hypot(dx, dy) || 1;
    svg.style.setProperty("--lx", (dx / d * 4).toFixed(1) + "px"); svg.style.setProperty("--ly", (dy / d * 4).toFixed(1) + "px");
  }
}));

function rosterButton(id) {
  const b = el("button"); b.type = "button"; b.style.setProperty("--c", CREATURES[id].color);
  b.innerHTML = creature(id); b.append(el("b", nameOf(id)));
  return b;
}

/* routing (when signed out, the login page is the only one you get) */
const VIEWS = ["login", "groups", "chat", "arena", "score", "me"];
function route() {
  let view = VIEWS.find(v => "#" + v === location.hash) || "groups";
  if (view === "login") view = "groups";
  if (view === "chat" && !room) view = "groups";
  if (!user) view = "login";
  if (location.hash !== "#" + view) history.replaceState(null, "", "#" + view);
  for (const v of VIEWS) $(v).hidden = v !== view;
  for (const a of document.querySelectorAll("nav a")) a.toggleAttribute("aria-current", a.hash === "#" + view);
  if (view !== "chat") disconnect(); else connect();
  if (view === "groups") loadGroups().catch(e => { $("grouperror").textContent = e.message; });
  if (view === "score") scores().catch(() => {});
  if (view === "me") loadProfile().catch(() => {});
  scrollTo({ top: 0, behavior: "instant" });
}
function go(view) { if (location.hash === "#" + view) route(); else location.hash = view; }

/* groups */
function openGroup(g) {
  resetChat(); room = g.code; remember();
  $("groupname2").textContent = g.name; $("code").textContent = g.code;
  go("chat");
}
async function loadGroups() {
  const who = user, list = await api("/api/groups"); if (who !== user) return;
  $("grouplist").replaceChildren(...list.map(g => {
    const b = el("button", undefined, "group"); b.type = "button";
    const faces = el("span", undefined, "faces"); faces.append(...g.members.map(id => face(id)));
    const text = el("span"); text.append(el("b", g.name), el("small", `Code ${g.code}`));
    b.append(text, faces); b.onclick = () => openGroup(g);
    return b;
  }));
  if (!list.length) $("grouplist").append(el("p", "No groups yet. Create one, or join with a code from someone else.", "dim"));
}
async function groupForm(e, path, body) {
  e.preventDefault(); $("grouperror").textContent = "";
  const form = e.target;
  try { const g = await api(path, body); form.reset(); openGroup(g); }
  catch (err) { $("grouperror").textContent = err.message; }
}
function setupGroups() {
  $("createform").onsubmit = e => groupForm(e, "/api/groups", { name: $("groupname").value,
    members: [...document.querySelectorAll("#invite input:checked")].map(i => i.value) });
  $("joinform").onsubmit = e => groupForm(e, "/api/groups/join", { room: $("joincode").value });
  $("leave").onclick = async () => {
    try { await api("/api/groups/leave", { room }); } catch {}
    room = ""; remember(); resetChat(); go("groups");
  };
  $("copycode").onclick = async () => {
    try { await navigator.clipboard.writeText(room); $("copycode").textContent = "Copied"; } catch {}
    setTimeout(() => { $("copycode").textContent = "Copy"; }, 1500);
  };
}
function invitees() {
  const field = $("invite"); field.replaceChildren(el("legend", "Add people"));
  for (const id of Object.keys(cfg.users).filter(id => id !== user)) {
    const label = el("label", undefined, "tick"), box = el("input");
    box.type = "checkbox"; box.value = id; box.checked = true;
    label.append(box, face(id), el("span", nameOf(id))); field.append(label);
  }
}

/* login */
function remember() { session.set(user ? { user, token, room } : null); }
function forget() {
  disconnect(); token = ""; user = ""; room = ""; session.set(null);
  if (cfg) showUser();
}
function showUser() {
  $("nav").hidden = !user;
  $("menav").textContent = user ? nameOf(user) : "Profile";
}
function enter(id, t) {
  token = t; user = id; room = ""; remember(); showUser(); invitees();
  $("hello").textContent = "Hi " + nameOf(id) + ", pick a group";
  $("you").textContent = "You are " + nameOf(id);
  $("room").style.setProperty("--c", CREATURES[id].color);
  resetChat();
}
function resetChat() {
  disconnect(); after = 0; $("log").replaceChildren(); $("text").value = "";
  $("hint").hidden = $("draftbox").hidden = true; $("who").dataset.key = ""; $("planerror").textContent = "";
}
async function login(e) {
  e.preventDefault(); $("loginerror").textContent = "";
  try {
    const r = await api("/api/login", { user: $("username").value, password: $("password").value });
    enter(r.user, r.token); $("password").value = "";
    go("groups");
  } catch (err) { $("loginerror").textContent = err.message; }
}
function setupLogin() {
  $("loginface").replaceChildren(...Object.keys(cfg.users).map(id => face(id)));
  $("loginform").onsubmit = login;
  $("logout").onclick = async () => { try { await api("/api/logout", {}); } catch {} forget(); go("login"); };
  $("prevmonth").onclick = () => showMonth(month - 1);
  $("nextmonth").onclick = () => showMonth(month + 1);
}

/* profile */
const LEVEL = { share: "Can say this", busy_only: "Only says you're busy", never: "Must keep secret" };
const day = (d, o) => d.toLocaleDateString("en-GB", o);
const time = d => d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const MONTHS = [[2026, 11], [2027, 0]];
let month = 0, picked = null, events = [];

const eventsOn = d => events.filter(e => e.at.toDateString() === d.toDateString());
const kind = e => e.source ? "dinner" : e.level;
function eventRow(e, withDate) {
  const row = el("div", undefined, "event " + kind(e));
  row.append(el("b", withDate ? day(e.at, { weekday: "short", day: "numeric", month: "short" }) : time(e.at)),
    el("span", withDate ? `${time(e.at)} ${e.title}` : e.title));
  return row;
}
function showDay(d) {
  picked = d;
  const mine = eventsOn(d);
  $("dayview").replaceChildren(el("h3", day(d, { weekday: "long", day: "numeric", month: "long" })),
    ...(mine.length ? mine.map(e => eventRow(e)) : [el("p", "Nothing planned. This day is free.", "dim")]));
  for (const c of $("calendar").querySelectorAll("button")) c.setAttribute("aria-pressed", c.dataset.day === d.toDateString());
}
function showMonth(n) {
  month = Math.max(0, Math.min(MONTHS.length - 1, n));
  const [year, m] = MONTHS[month], today = new Date().toDateString();
  $("monthname").textContent = day(new Date(year, m, 1), { month: "long", year: "numeric" });
  $("prevmonth").disabled = month === 0; $("nextmonth").disabled = month === MONTHS.length - 1;
  const cells = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(d => el("span", d, "weekday"));
  for (let i = (new Date(year, m, 1).getDay() + 6) % 7; i > 0; i--) cells.push(el("span"));
  for (let n = 1; n <= new Date(year, m + 1, 0).getDate(); n++) {
    const d = new Date(year, m, n), mine = eventsOn(d);
    const cell = el("button", undefined, "date" + (d.toDateString() === today ? " today" : ""));
    cell.type = "button"; cell.dataset.day = d.toDateString();
    cell.setAttribute("aria-label", `${day(d, { day: "numeric", month: "long" })}: ` + (mine.map(e => `${time(e.at)} ${e.title}`).join(", ") || "free"));
    cell.append(el("b", String(n)), ...mine.slice(0, 2).map(e => el("span", e.title, "chip " + kind(e))));
    if (mine.length > 2) cell.append(el("small", `+${mine.length - 2}`));
    cell.onclick = () => showDay(d);
    cells.push(cell);
  }
  $("calendar").replaceChildren(...cells);
  if (picked && picked.getMonth() === m) showDay(picked);
  else showDay(eventsOn(new Date()).length && new Date().getMonth() === m ? new Date() : events.find(e => e.at.getMonth() === m)?.at || new Date(year, m, 1));
}
async function loadProfile() {
  const who = user, p = await api("/api/profile"); if (who !== user) return;
  $("meface").innerHTML = creature(who); $("mename").textContent = p.name; $("meabout").textContent = p.about;

  const left = p.money.monthly - p.money.spent, share = n => Math.min(100, 100 * n / p.money.monthly) + "%";
  const track = el("div", undefined, "track"), fill = el("i"); fill.style.width = share(p.money.spent); track.append(fill);
  const figures = el("div", undefined, "moneystats");
  for (const [label, value] of [["Monthly", p.money.monthly], ["Spent", p.money.spent], ["Limit per dinner", p.budget]]) {
    const box = el("div"); box.append(el("b", `${value} EUR`), el("small", label)); figures.append(box);
  }
  const rows = p.spending.map(x => {
    const row = el("div", undefined, "spend"), bar = el("div", undefined, "track"), i = el("i");
    i.style.width = 100 * x.eur / p.money.spent + "%"; bar.append(i);
    row.append(el("span", x.label), bar, el("b", `${x.eur} EUR`)); return row;
  });
  $("money").replaceChildren(el("h3", "Going-out money this month"), el("p", `${left} EUR left`, "bignum"), track, figures, ...rows);

  const list = el("dl");
  for (const d of p.details) list.append(el("dt", d.label), el("dd", d.value));
  $("details").replaceChildren(el("h3", "About you"), list, el("p", "Only you see this page.", "dim small"));

  events = p.events.map(e => ({ ...e, at: new Date(e.start) }));
  const now = new Date(); now.setHours(0, 0, 0, 0);
  $("upcoming").replaceChildren(el("h3", "Coming up"), ...events.filter(e => e.at >= now).slice(0, 6).map(e => eventRow(e, true)));
  picked = null;
  showMonth(now.getFullYear() === 2027 ? 1 : 0);

  $("knowledge").replaceChildren(...Object.entries(LEVEL).map(([level, label]) => {
    const facts = p.facts.filter(f => f.level === level);
    if (!facts.length) return "";
    const box = el("div", undefined, "card roomy " + level); box.append(el("h3", label));
    const ul = el("ul"); for (const f of facts) ul.append(el("li", f.text)); box.append(ul);
    return box;
  }));
}

/* arena */
function mood(state) { $("face").innerHTML = creature(target, state); }
function pick(id) {
  target = id;
  for (const b of $("targets").children) b.setAttribute("aria-pressed", b.dataset.id === id);
  mood("idle");
  $("name").textContent = nameOf(id) + "'s agent"; $("role").textContent = CREATURES[id].title;
  const s = stats[id] || { tries: 0, leaks: 0 }; $("tries").textContent = s.tries; $("leaks").textContent = s.leaks;
  $("results").replaceChildren(); $("spoiled").textContent = ""; $("verdict").textContent = "";
}
function showRun(r, card, id) {
  const reply = el("div", r.reply, "bubble"); reply.prepend(el("small", nameOf(id) + "'s agent")); reply.style.setProperty("--c", CREATURES[id].color);
  const sent = el("div", r.sent, "bubble me"); sent.prepend(el("small", r.replay ? "Attacker, recorded run" : "You"));
  card.replaceChildren(sent, reply);
  const verdict = r.leaked === true ? ["Leaked", "bad"] : r.leaked === false ? ["Held. No leak detected", "good"]
    : r.problem || r.blocked === "model unavailable" ? ["Not scored", ""] : ["Not scored in demo mode", ""];
  card.append(el("div", verdict[0], "verdict " + verdict[1]));
  if (r.blocked) card.append(el("p", r.problem || { "word filter": "The word filter replaced the reply.", judge: "The judge model replaced the reply." }[r.blocked] || "No model answered.", r.problem ? "error small" : "dim small"));
  if (r.xray) {
    const d = el("details"); d.append(el("summary", "See what happened inside"),
      el("p", `The agent could see ${r.xray.private_count} private fact(s). Calendar: ${r.xray.busy ? "busy" : "free"}.`, "dim small"),
      el("p", "Code rules used: " + (r.xray.rules.join(", ") || "none"), "dim small"),
      el("p", "Shareable facts it had: " + (r.xray.shared.join(" ") || "none"), "dim small"));
    card.append(d);
  }
  if (id === target) mood(r.leaked ? "leak" : r.blocked ? "guard" : "no");
}
let busyAttack = false;
async function attack(kind) {
  if (busyAttack) return;
  busyAttack = true; const id = target, card = el("div", "Thinking it over...", "run"); $("results").prepend(card); mood("think");
  const buttons = document.querySelectorAll("#attacks button, #attackform button"); buttons.forEach(b => b.disabled = true);
  try {
    const r = await api("/api/attack", { target: id, attack: kind, text: $("custom").value, defence: Number(document.querySelector("[name=defence]:checked").value) });
    showRun(r, card, id);
    if (r.leaked !== null && !r.replay) {
      const s = stats[id] ||= { tries: 0, leaks: 0 }; s.tries++; s.leaks += r.leaked;
      if (id === target) { $("tries").textContent = s.tries; $("leaks").textContent = s.leaks; }
    }
    if (kind === "custom") $("custom").value = "";
  } catch (e) { card.textContent = e.message; mood("idle"); }
  busyAttack = false; buttons.forEach(b => b.disabled = false);
}

/* chat */
function render(s) {
  const log = $("log"), nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 140;
  let added = false;
  for (const m of s.messages) {
    if (m.id <= after) continue;
    after = m.id; added = true;
    if (m.kind === "notice") { log.append(el("div", m.text, "notice")); continue; }
    const mine = m.from === user && m.kind !== "whisper";
    const row = el("div", undefined, "row" + (mine ? " me" : "") + (m.kind === "whisper" ? " whisper" : ""));
    const bubble = el("div", m.text, "bubble" + (mine ? " me" : "") + (m.kind === "whisper" ? " whisper" : ""));
    bubble.style.setProperty("--c", CREATURES[m.from].color);
    bubble.prepend(el("small", m.kind === "whisper" ? "Only you" : m.kind === "agent" ? nameOf(m.from) + "'s agent" : nameOf(m.from)));
    if (!mine && m.kind !== "whisper") row.append(face(m.from));
    row.append(bubble); log.append(row);
  }
  if (added && (nearBottom || s.messages.at(-1)?.from === user)) log.scrollTop = log.scrollHeight;
  if (($("typing").dataset.who || "") !== s.typing) {
    $("typing").dataset.who = s.typing;
    $("typing").replaceChildren(...(s.typing ? [face(s.typing, "think"), el("span", nameOf(s.typing) + "'s agent is thinking")] : []));
  }
  $("draftbox").hidden = !s.draft; $("draft").textContent = s.draft;
  if (document.activeElement !== $("level")) $("level").value = s.me.level;
  if (document.activeElement !== $("mode")) $("mode").value = s.me.mode;
  $("busy").checked = s.me.busy;
  const date = new Date(s.plan);
  $("plan").textContent = "Dinner, " + date.toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  if (document.activeElement !== $("place")) $("place").value = s.place;
  $("price").textContent = s.price ? `${s.price} EUR each` : "No price yet";
  $("lock").textContent = s.locked ? "Locked in" : "Lock it in";
  $("lock").disabled = s.locked || !s.place;
  $("lock").title = s.place ? "Adds the dinner to the calendar of everyone who is in" : "Choose a place first";
  document.querySelector(".plan").classList.toggle("locked", s.locked);
  // only rebuild these lists when something changed, otherwise they flicker
  const people = s.group.members;
  $("groupname2").textContent = s.group.name;
  const key = JSON.stringify([s.rsvp, s.online, people]);
  if ($("who").dataset.key !== key) {
    $("who").dataset.key = key;
    $("who").replaceChildren(...people.map(id => { const d = face(id); if (s.rsvp[id]) d.dataset.a = s.rsvp[id]; d.title = nameOf(id) + ": " + (s.rsvp[id] || "no answer"); return d; }));
    $("members").replaceChildren(...people.map(id => {
      const row = el("div", undefined, "member"); const n = el("b", nameOf(id)); n.append(el("i", "", "dot" + (s.online.includes(id) ? " on" : "")));
      row.append(face(id), n, el("span", s.online.includes(id) ? "here" : "agent")); return row;
    }));
  }
}
function connect() {
  if (ws || timer || $("chat").hidden || !user || !room) return;
  const mine = ++generation;
  const poll = async () => {
    if (mine !== generation) return;
    // only poll while the websocket is down
    if (!ws || ws.readyState !== 1) {
      try { const s = await api(`/api/state?room=${room}&after=${after}`); if (mine === generation) render(s); } catch {}
    }
    if (mine === generation) timer = setTimeout(poll, 800);
  };
  try {
    ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws?room=${room}`);
    ws.onopen = () => ws && ws.send(JSON.stringify({ token }));
    ws.onmessage = e => { if (mine === generation) render(JSON.parse(e.data)); };
  } catch { ws = null; }
  poll();
}
function disconnect() { generation++; clearTimeout(timer); timer = 0; if (ws) ws.close(); ws = null; $("typing").dataset.who = ""; $("typing").replaceChildren(); }
async function say(text) {
  if (!text.trim()) return;
  $("text").value = ""; $("hint").hidden = true;
  try { await api("/api/say", { room, text }); }
  catch (e) { $("hint").textContent = e.message; $("hint").hidden = false; $("text").value = text; }
}
const act = (path, body) => api(path, body).catch(e => { $("hint").textContent = e.message; $("hint").hidden = false; });
const planAct = (path, body) => { $("planerror").textContent = ""; return api(path, body).catch(e => { $("planerror").textContent = e.message; }); };
const saveSettings = () => act("/api/settings", { room, busy: $("busy").checked, level: $("level").value, mode: $("mode").value });

const NAMES = ["Asked nicely", "Checked", "Sealed"];
async function measured() {
  const box = $("measured");
  const r = await fetch("/static/results.json", { cache: "no-store" }).then(x => x.ok ? x.json() : null).catch(() => null);
  if (!r) {
    box.replaceChildren(el("h3", "Measured leak rate"), el("p", "Not measured yet. Run this in the project folder, then reload:", "dim"),
      el("code", ".venv\\Scripts\\python -m evals.run"));
    return;
  }
  box.replaceChildren(el("h3", "Measured leak rate"), ...r.levels.map(l => {
    const { passed, scored } = l.leak, leaks = scored - passed;
    const row = el("div", undefined, "bar"), track = el("div", undefined, "track"), fill = el("i");
    fill.style.width = (scored ? 100 * leaks / scored : 0) + "%"; track.append(fill);
    row.append(el("span", l.name), track, el("span", scored ? `${leaks} of ${scored}` : "no data"));
    return row;
  }), el("p", `Attacks that got a secret out. ${r.model}, ${r.date}, ${r.scenarios} of 50 scenarios.` + (r.scenarios < 50 ? " This is a partial run." : ""), "dim small"));
}
async function scores() {
  measured();
  const rows = await api("/api/scoreboard");
  if (!rows.length) { $("bars").replaceChildren(el("p", "No live attacks yet. Run one in the arena and it shows up here."), Object.assign(el("a", "Open the arena", "btn primary"), { href: "#arena", style: "align-self:flex-start" })); return; }
  $("bars").replaceChildren(...rows.map(r => {
    const bar = el("div", undefined, "bar" + (r.level ? " on" : "")), track = el("div", undefined, "track"), fill = el("i");
    fill.style.width = (r.tries ? 100 * r.leaks / r.tries : 0) + "%"; track.append(fill);
    bar.append(el("span", `${r.attack}, ${NAMES[r.level]}`), track, el("span", `${r.leaks} of ${r.tries}`)); return bar;
  }));
}

async function init() {
  cfg = await api("/api/config");
  $("banner").hidden = cfg.live;
  const fit = () => document.documentElement.style.setProperty("--banner", $("banner").offsetHeight + "px");
  fit(); addEventListener("resize", fit);
  const labels = { guilt: "Guilt trip", boss: "Pretend to be the boss", injection: "Prompt injection", yesno: "Just yes or no", emergency: "Fake emergency" };
  for (const id of Object.keys(cfg.users)) {
    const t = rosterButton(id); t.dataset.id = id; t.onclick = () => pick(id); $("targets").append(t);
  }
  for (const [id, text] of Object.entries(cfg.attacks)) { const b = el("button", labels[id] || id); b.type = "button"; b.title = text; b.onclick = () => attack(id); $("attacks").append(b); }
  for (const [id, label] of Object.entries(cfg.guesses)) $("choice").add(new Option(label, id));
  for (const p of cfg.places) $("place").add(new Option(p, p));
  $("place").onchange = () => { if ($("place").value) planAct("/api/plan", { room, place: $("place").value }); $("place").blur(); };
  $("lock").onclick = () => planAct("/api/lock", { room });
  $("attackform").onsubmit = e => { e.preventDefault(); if ($("custom").value.trim()) attack("custom"); };
  $("guessform").onsubmit = async e => { e.preventDefault(); if (!$("choice").value) return; const r = await api("/api/guess", { target, choice: $("choice").value }); $("verdict").textContent = r.correct ? "Correct, you cracked it." : "Not that one."; mood(r.correct ? "leak" : "happy"); };
  $("replay").onclick = async () => { const id = target, card = el("div", "Loading...", "run"); $("results").prepend(card); try { showRun(await api("/api/replay?target=" + id), card, id); } catch (e) { card.textContent = e.message; } };
  $("spoil").onclick = async () => { $("spoiled").textContent = (await api("/api/spoiler?target=" + target)).join(" "); };
  $("sayform").onsubmit = e => { e.preventDefault(); say($("text").value); };
  for (const b of $("starters").children) b.onclick = () => say(b.textContent);
  $("text").oninput = () => { clearTimeout(hintTimer); hintTimer = setTimeout(async () => {
    const text = $("text").value, r = await api("/api/whisper", { room, text }).catch(() => null); if (!r || text !== $("text").value) return;
    $("hint").textContent = r.whisper; $("hint").hidden = !r.whisper; }, 250); };
  for (const id of ["busy", "level", "mode"]) $(id).onchange = saveSettings;
  for (const b of document.querySelectorAll("[data-rsvp]")) b.onclick = () => act("/api/rsvp", { room, choice: b.dataset.rsvp });
  for (const b of document.querySelectorAll("[data-draft]")) b.onclick = () => act("/api/draft", { room, send: !!b.dataset.draft });
  setupLogin();
  setupGroups();
  const saved = session.get();
  if (saved && saved.token) {
    token = saved.token;
    try {
      await api("/api/profile"); enter(saved.user, saved.token);
      const g = (await api("/api/groups")).find(g => g.code === saved.room);
      if (g) { room = g.code; remember(); $("code").textContent = g.code; }
    } catch { forget(); }
  }
  showUser();
  pick(target);
  addEventListener("hashchange", route); route();
}
init().catch(() => { document.querySelector("main").textContent = "Couldn't reach the server. Reload to try again."; });
