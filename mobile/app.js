// The page: shows what the journal says and calls the gestures of journal.js.
import * as dropbox from "./dropbox.js";
import * as journal from "./journal.js";

const $ = (id) => document.getElementById(id);
const REFRESH = 30_000;
const LAST = "opentkeeper.last"; // last reading, to show a running timer without network
const KEPT = "opentkeeper.kept"; // timers from another day confirmed as really running
const STARTED = "opentkeeper.started"; // {key, at}: the journal has no seconds

let texts = {};
let language = "en";
let view = null; // {found, dossiers, slices, bad}
let sync = "reading"; // reading, ok, offline, error
let busy = false;

const load = (key) => JSON.parse(localStorage.getItem(key) ?? "null");
const save = (key, value) => localStorage.setItem(key, JSON.stringify(value));

/* --- Text --- */

const t = (key, params = {}) => (texts[key] ?? key).replace(/\{(\w+)\}/g, (all, name) => params[name] ?? all);
const two = (n) => String(n).padStart(2, "0");
const long = (minutes) => `${Math.floor(minutes / 60)}\u00a0h\u00a0${two(minutes % 60)}`;
const clock = (s) => `${two(Math.floor(s / 3600))}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}`;
const capital = (text) => text[0].toUpperCase() + text.slice(1);
const date = (day, parts) => new Intl.DateTimeFormat(language, parts).format(new Date(`${day}T12:00`));
const longDate = (slice) => new Intl.DateTimeFormat(language, {
  weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", hour12: false,
}).format(new Date(`${slice.day}T${slice.start}`));

async function loadLanguage() {
  language = navigator.language.toLowerCase().startsWith("fr") ? "fr" : "en";
  texts = await (await fetch(`i18n/${language}.json`)).json();
  document.documentElement.lang = language;
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  $("action").placeholder = t("field.hint");
  $("recent").setAttribute("aria-label", t("field.recent"));
}

/* --- DOM --- */

// Labels only ever reach the page as text nodes.
function h(tag, attributes = {}, ...children) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) el.addEventListener(name.slice(2), value);
    else if (value !== false && value != null) el.setAttribute(name, value === true ? "" : value);
  }
  el.append(...children.filter((c) => c != null));
  return el;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  svg.setAttribute("class", "i");
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", `#${name}`);
  svg.append(use);
  return svg;
}

// Rebuild a block only when its data changed, so focus and typing survive.
const drawn = new Map();
function draw(id, data, build) {
  const key = JSON.stringify(data);
  if (drawn.get(id) === key) return;
  drawn.set(id, key);
  $(id).replaceChildren(...build());
}

let messageTimer;
function say(text) {
  $("message").textContent = text;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => { $("message").textContent = ""; }, 8000);
}

function sayError(error) {
  const params = { detail: error.message, ...error.params };
  if (params.field) params.field = t(`field.${params.field}`);
  say(t(texts[`error.${error.code}`] ? `error.${error.code}` : "error.unexpected", params));
}

/* --- Rendering --- */

const keyOf = (s) => [s.client, s.dossier, s.action, s.day, s.start].join(";");
const nameOf = (s) => `${s.client} · ${s.dossier}`;
const isActive = (s) => view.dossiers.some((d) => d.active && d.client === s.client && d.dossier === s.dossier);

function elapsed(slice) {
  const started = load(STARTED);
  const from = started?.key === keyOf(slice) ? started.at : new Date(`${slice.day}T${slice.start}`).getTime();
  return Math.max(0, Math.floor((Date.now() - from) / 1000));
}

function render() {
  const signed = dropbox.isSignedIn();
  $("connect").hidden = signed;
  $("app").hidden = !signed;
  document.body.hidden = false;
  if (!signed) return;

  $("sync").className = `pill ${sync}`;
  draw("sync", sync, () => [icon(sync === "offline" ? "cloud-off" : "cloud"), t(`sync.${sync}`)]);
  const now = journal.moment(new Date()), today = now.slice(0, 10);
  const open = view?.slices.filter((s) => !s.end) ?? [];
  const kept = load(KEPT) ?? [];
  const offline = sync === "offline";

  draw("open", [open.map(keyOf), kept, today], () => open.map((s) =>
    s.day === today || kept.includes(keyOf(s)) ? runningCard(s, today) : leftCard(s, today)));
  const active = view?.dossiers.filter((d) => d.active) ?? [];
  $("start-form").hidden = !view || open.length > 0 || !active.length;
  $("empty").hidden = !view || open.length > 0 || active.length > 0;
  if (view) $("empty").textContent = t(view.found ? "empty.none" : "empty.missing");
  fillForm(active);
  const running = document.querySelectorAll(".running");
  for (const el of document.querySelectorAll(".running .note")) el.hidden = !offline;
  $("offline").hidden = !offline || running.length > 0; // a running timer carries the note itself
  $("offline-text").textContent = t(open.length ? "offline.running" : "offline.idle");

  const done = (view?.slices ?? []).filter((s) => s.end && s.day === today)
    .sort((a, b) => (a.start < b.start ? 1 : a.start > b.start ? -1 : b.number - a.number));
  $("day").hidden = !view;
  $("date").textContent = capital(date(today, { weekday: "long", day: "numeric", month: "long" }));
  // The figures wait until a forgotten timer is settled: they would count the whole night.
  const settled = running.length === open.length;
  $("figures").hidden = !settled;
  $("none").hidden = settled || done.length > 0;
  draw("slices", [done, open.length, active], () => done.map((s) => h("li", { class: "row" },
      h("span", { class: "times" }, s.start, h("br"), s.end),
      h("div", {}, h("b", {}, s.action), nameOf(s)),
      h("span", { class: "length" }, long(journal.minutesOf(journal.piecesOn(s, today, now)))),
      open.length || !isActive(s) ? null : h("button", {
        type: "button", "data-write": true, "aria-label": t("today.again", s), onclick: () => start(s.client, s.dossier, s.action),
      }, icon("play")))));
  $("bad").hidden = !view?.bad.length;
  if (view?.bad.length) $("bad").textContent = t(view.bad.length > 1 ? "bad.many" : "bad.one", { count: view.bad.length });
  for (const button of document.querySelectorAll("[data-write], #start")) button.disabled = busy || offline || !view;
  tick();
}

// Every second: only the figures move.
function tick() {
  if (!view) return;
  const now = journal.moment(new Date());
  figures(now, now.slice(0, 10));
  for (const el of document.querySelectorAll("[data-clock]")) {
    const slice = view.slices.find((s) => !s.end && keyOf(s) === el.dataset.clock);
    if (!slice) continue;
    el.textContent = clock(elapsed(slice));
    el.classList.toggle("long", el.textContent.length > 8); // 100 hours and more
  }
}

function figures(now, today) {
  const month = today.slice(0, 7);
  const shown = view.slices.map((s) => ({ live: !s.end, pieces: journal.piecesOn(s, today, now) })).filter((s) => s.pieces.length);
  const count = shown.filter((s) => !s.live).length;
  const live = shown.filter((s) => s.live).flatMap((s) => s.pieces);
  const { hours, blocks } = journal.dayStrip(shown.flatMap((s) => s.pieces));
  const stat = (label, minutes, detail) =>
    h("div", {}, h("h3", { class: "label" }, label), h("b", {}, long(minutes)), h("span", {}, detail));
  draw("stats", [now, view.slices], () => [
    stat(t("today.title"), journal.totalOn(view.slices, today, now), live.length
      ? t("today.running", { time: long(journal.minutesOf(live)) })
      : t(count > 1 ? "today.many" : count ? "today.one" : "today.zero", { count })),
    stat(date(today, { month: "long" }), journal.totalOn(view.slices, month, now), t("month.all")),
  ]);
  draw("strip", [shown, hours], () => blocks.map((block, n) => {
    const el = h("i", { class: shown[n].live && "live" });
    el.style.left = `${block.left}%`; // the page rules refuse style attributes
    el.style.width = `${block.width}%`;
    return el;
  }));
  $("strip").setAttribute("aria-label", t("today.strip", { from: hours[0], to: hours[3] }));
  draw("hours", hours, () => hours.map((hour) => h("span", {}, `${hour}\u00a0h`)));
}

const heading = (s) => h("div", {}, h("p", { class: "name" }, s.action), h("p", { class: "project" }, nameOf(s)));

function runningCard(s, today) {
  return h("section", { class: "card running" },
    h("p", { class: "since" }, s.day === today ? t("timer.since", { time: s.start }) : t("timer.since_day", { date: longDate(s) })),
    h("div", { class: "clock", "data-clock": keyOf(s), role: "timer" }), heading(s),
    h("p", { class: "note", hidden: true }, icon("cloud-off"), t("offline.running")),
    h("button", { type: "button", class: "big", "data-write": true, "aria-label": t("timer.stop_label", s), onclick: () => stop(s) },
      icon("stop"), t("timer.stop")));
}

function leftCard(s, today) {
  const day = h("input", { type: "date", value: s.day, min: s.day, max: today });
  const time = h("input", { type: "time" });
  const length = h("b");
  const duration = h("p", { class: "duration", role: "status", hidden: true }, t("left.duration"), length);
  const submit = h("button", { type: "submit", class: "big", "data-write": true }, t("left.close"));
  const end = () => (day.value && time.value ? `${day.value}T${time.value.slice(0, 5)}` : null);
  const preview = () => {
    const from = `${s.day}T${s.start}`;
    const valid = end() && end() >= from && end() <= journal.moment(new Date());
    duration.hidden = !valid;
    if (valid) length.textContent = long(journal.minutesOf(journal.splitAtMidnight(from, end())));
    submit.textContent = valid ? t("left.close_at", { time: time.value.slice(0, 5) }) : t("left.close");
  };
  const minutes = Math.floor(elapsed(s) / 60);
  return h("form", { class: "card left", novalidate: true, oninput: preview, onsubmit: (event) => {
    event.preventDefault();
    if (end()) stop(s, end());
    else sayError({ code: "end_required" });
  } },
  h("div", { class: "alert" }, h("span", { class: "tile" }, icon("clock")),
    h("div", {}, h("h2", {}, t("left.title")), h("p", {}, t("left.since", { date: longDate(s), time: long(minutes) })))),
  heading(s),
  h("div", { class: "fields" }, h("label", {}, t("field.end_day"), day), h("label", {}, t("field.end_time"), time)),
  duration, submit,
  h("button", { type: "button", class: "big second", onclick: () => {
    save(KEPT, [...(load(KEPT) ?? []), keyOf(s)]);
    render();
  } }, t("left.keep")));
}

function fillForm(active) {
  if (!active.length) return;
  const chosen = $("dossier").value;
  const latest = view.slices.filter(isActive).reduce((a, b) => (a && `${a.day}${a.start}` > `${b.day}${b.start}` ? a : b), null);
  draw("dossier", active, () => active.map((d) => [nameOf(d), JSON.stringify([d.client, d.dossier])])
    .sort((a, b) => a[0].localeCompare(b[0], language))
    .map(([name, value]) => h("option", { value }, name)));
  const wanted = chosen || (latest && JSON.stringify([latest.client, latest.dossier]));
  if ([...$("dossier").options].some((o) => o.value === wanted)) $("dossier").value = wanted;
  const recent = journal.recentActions(view.slices, ...JSON.parse($("dossier").value)).slice(0, 4);
  draw("recent", recent, () => recent.map((action) =>
    h("button", { type: "button", onclick: () => { $("action").value = action; } }, action)));
}

/* --- Reading and gestures --- */

let turn = 0;
async function refresh() {
  if (!dropbox.isSignedIn()) return;
  const mine = ++turn;
  try {
    const { found, dossiers, slices, bad } = await journal.readAll(dropbox, journal.moment(new Date()));
    if (mine !== turn) return; // a later reading is on its way
    view = { found, dossiers, slices, bad };
    sync = "ok";
    save(LAST, view);
    const open = slices.filter((s) => !s.end).map(keyOf);
    save(KEPT, (load(KEPT) ?? []).filter((key) => open.includes(key)));
  } catch (error) {
    if (mine !== turn) return;
    if (error.code === "signed_out") forget();
    sync = error.code === "offline" ? "offline" : "error";
    if (sync === "error") sayError(error);
  }
  render();
}

// The journal is read again after each gesture, whatever its outcome.
async function act(gesture) {
  if (busy) return;
  busy = true;
  render();
  try {
    await gesture();
    $("message").textContent = "";
  } catch (error) {
    sayError(error);
  }
  await refresh();
  busy = false;
  render();
}

const start = (client, dossier, action) => act(async () => {
  const at = new Date(), now = journal.moment(at);
  await journal.start(dropbox, client, dossier, action, now);
  $("action").value = "";
  save(STARTED, { key: [client, dossier, journal.normalize(action), now.slice(0, 10), now.slice(11)].join(";"), at: at.getTime() });
});

const stop = (slice, end = null) => act(() => journal.stop(dropbox, slice, journal.moment(new Date()), end));

function forget() {
  localStorage.clear(); // this address only serves this app
  view = null;
  drawn.clear();
}

$("start-form").addEventListener("submit", (event) => {
  event.preventDefault();
  $("action").blur();
  start(...JSON.parse($("dossier").value), $("action").value);
});
$("dossier").addEventListener("change", render);
$("sign-in").addEventListener("click", () => dropbox.signIn().catch(sayError));
$("sign-out").addEventListener("click", async () => {
  turn += 1; // a reading under way must not come back
  await dropbox.signOut().catch(() => {}); // without network, the phone forgets all the same
  forget();
  render();
});

await loadLanguage();
try {
  await dropbox.finishSignIn();
} catch (error) {
  sayError(error);
}
if (dropbox.isSignedIn()) view = load(LAST);
render();
refresh();
setInterval(tick, 1000);
setInterval(() => { if (!document.hidden && !busy) refresh(); }, REFRESH);
document.addEventListener("visibilitychange", () => { if (!document.hidden && !busy) refresh(); });
addEventListener("online", () => { if (!busy) refresh(); });
navigator.serviceWorker?.register("worker.js").catch(() => {});
