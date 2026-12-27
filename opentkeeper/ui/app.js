"use strict";

const $ = (id) => document.getElementById(id);
const REFRESH = 10000;
const SCREENS = [
  ["timer", "chrono"], ["dossiers", "folder"], ["journal", "journal"],
  ["activity", "activity-icon"], ["sheets", "sheet"], ["settings", "settings"], ["help", "help"],
  ["about", "about"],
];
let state = null;
let texts = {};
let help = [];
let language = null;
let screen = "timer";

/* --- Text --- */

function t(key, params = {}) {
  return (texts[key] ?? key).replace(/\{(\w+)\}/g, (all, name) => params[name] ?? all);
}

async function loadLanguage(code) {
  texts = await (await fetch(`i18n/${code}.json`)).json();
  help = await (await fetch(`i18n/help.${code}.json`)).json();
  language = code;
  document.documentElement.lang = code;
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  for (const el of document.querySelectorAll("[data-i18n-label]")) {
    el.setAttribute("aria-label", t(el.dataset.i18nLabel));
  }
  $("help-search").placeholder = t("help.hint");
  drawn.clear();
}

const two = (n) => String(n).padStart(2, "0");
const long = (minutes) => `${number(Math.floor(minutes / 60))}\u00a0h\u00a0${two(minutes % 60)}`;
const short = (minutes) => `${Math.floor(minutes / 60)}:${two(minutes % 60)}`;
const clock = (s) => `${two(Math.floor(s / 3600))}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}`;
const date = (iso, options) =>
  new Intl.DateTimeFormat(language, options).format(new Date(iso.length === 10 ? `${iso}T00:00` : iso));
const longDate = (iso) =>
  date(iso, { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", hour12: false });
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const elapsed = (track) => track.started_at
  ? Math.max(0, Math.floor((Date.now() - new Date(track.started_at)) / 1000))
  : track.elapsed;

/* --- DOM --- */

// Labels typed by the user only ever reach the page as text nodes.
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
  const key = JSON.stringify([language, data]);
  if (drawn.get(id) === key) return;
  drawn.set(id, key);
  $(id).replaceChildren(...build());
}

let toastTimer;
function toast(message) {
  $("toast").textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").textContent = ""; }, 6000);
}

/* --- Calls to Python --- */

function errorText({ code, params }) {
  const shown = { ...params };
  if (shown.field) shown.field = t(`field.${shown.field}`);
  return t(`error.${code}`, shown);
}

// Return the error, if any; the caller may show it closer to the field.
async function call(method, ...args) {
  const answer = await window.pywebview.api[method](...args);
  if (answer.error) return answer.error;
  state = answer.state;
  call.at = Date.now();
  call.result = answer.result;
  if (state.language !== language) await loadLanguage(state.language);
  render();
  if (state.lost?.length) toast(t("timer.lost", { actions: state.lost.join(", ") }));
  return null;
}

// Ask without changing anything: {result} or {error}.
const query = (method, ...args) => window.pywebview.api[method](...args);

async function act(method, ...args) {
  const error = await call(method, ...args);
  if (error) toast(errorText(error));
  return !error;
}

/* --- Rendering --- */

function render() {
  const dark = state.theme === "dark" ||
    (state.theme === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  for (const button of document.querySelectorAll("[data-language]")) {
    button.setAttribute("aria-pressed", button.dataset.language === state.language);
  }
  for (const button of document.querySelectorAll("[data-theme-choice]")) {
    button.setAttribute("aria-pressed", button.dataset.themeChoice === state.theme);
  }
  const ready = state.root !== null;
  document.body.classList.toggle("mini", state.mini);
  const visible = state.mini ? "timer" : screen; // the full window comes back where it was
  $("welcome").hidden = ready;
  $("storage").hidden = !ready;
  $("brand").disabled = !ready;
  for (const el of document.querySelectorAll("[data-screen]")) {
    el.hidden = !ready || el.dataset.screen !== visible;
  }
  renderUpdate(ready && document.querySelector(`[data-screen="${visible}"]`));
  const live = ready && [state.main, ...state.parallel].some((x) => x?.started_at);
  const current = screen === "design" ? "sheets" : screen;
  draw("nav-items", [ready, live, current], () => SCREENS.map(([name, symbol]) =>
    h("button", { type: "button", disabled: !ready, "aria-current": name === current && "page", onclick: () => show(name) },
      icon(symbol), t(`nav.${name}`), name === "timer" && live ? h("i", { class: "live" }) : null)));
  document.body.hidden = false;
  renderHelpPanel(visible);
  if (!ready) return renderWelcome();
  renderTimer();
  if (visible === "journal") loadJournal();
  if (visible === "activity") loadActivity();
  if (visible === "dossiers") loadProjects();
  if (visible === "sheets") loadSheet();
  if (visible === "design" && design && drawnLanguage !== language) { drawnLanguage = language; drawDesign(); }
  if (visible === "settings") loadSettings();
  if (visible === "help") renderHelp();
  nextLeftOpen();
}

function renderUpdate(main) {
  const shown = Boolean(main && state.update && !state.update.hidden);
  $("update").hidden = !shown || state.mini;
  $("mini-update").hidden = !shown;
  if (!shown) return;
  const { version, page, command } = state.update;
  if ($("update").parentNode !== main) main.prepend($("update"));
  $("update-title").textContent = $("mini-update").ariaLabel = t("update.available", { version });
  $("mini-update").textContent = version;
  $("update-command").textContent = command;
  $("update-page").href = page;
}

function show(name) {
  if (name === "about") return openAbout(); // a dialog: the current screen stays behind it
  screen = name;
  if (name === "help") { article = null; $("help-search").value = ""; }
  if (state.mini && name !== "timer") act("set_mini", false);
  else render();
}

function renderWelcome() {
  $("suggested-root").textContent = state.suggested_root;
  $("missing-root").hidden = !state.missing_root;
  $("missing-root").textContent = t("welcome.missing", { path: state.missing_root });
}

// `chosen` is always listed, even a closed project missing from `dossiers`.
function options(select, chosen, dossiers = state.dossiers) {
  const value = JSON.stringify(chosen);
  const list = !chosen || dossiers.some((d) => JSON.stringify(d) === value) ? dossiers : [chosen, ...dossiers];
  const before = $(select).value;
  draw(select, list, () => list.map((d) => h("option", { value: JSON.stringify(d) }, d.join(" · "))));
  if (chosen || before) $(select).value = chosen ? value : before;
  if ($(select).selectedIndex < 0) $(select).selectedIndex = 0;
}

function renderTimer() {
  const { main, selected } = state;
  $("storage-text").textContent = t(state.dropbox ? "storage.dropbox" : "storage.local");
  $("storage-path").textContent = state.root;
  $("conflicts").hidden = !state.conflicts.length;
  $("conflicts").textContent = t("timer.conflicts", { files: state.conflicts.join(", ") });

  options("dossier", selected);
  $("dossier").disabled = Boolean(main) || !state.dossiers.length;
  $("action").disabled = Boolean(main) || !state.dossiers.length;
  if (main) $("action").value = main.action;
  draw("actions", state.actions, () => state.actions.map((a) => h("option", { value: a })));
  draw("clients", state.dossiers, () =>
    [...new Set(state.dossiers.map(([client]) => client))].map((c) => h("option", { value: c })));

  $("pin").setAttribute("aria-pressed", state.on_top);
  $("since-start").hidden = !main?.started_at;
  $("status").className = main?.started_at ? "pill running" : "pill";
  draw("status", [main, state.dossiers.length > 0], () => {
    if (main?.started_at) {
      const time = date(main.started_at, { hour: "2-digit", minute: "2-digit", hour12: false });
      return [h("i", { class: "live" }), t("timer.running_since", { time })];
    }
    const key = main ? "timer.paused" : state.dossiers.length ? "timer.idle" : "timer.no_dossier";
    return [h("i", { class: "still" }), t(key)];
  });
  draw("main-actions", [main?.id, Boolean(main?.started_at), state.dossiers.length > 0], () => {
    if (!state.dossiers.length && !main) {
      return [h("button", { type: "button", class: "btn primary", onclick: () => { show("dossiers"); $("new-client").focus(); } },
        icon("plus"), t("dossier.new"))];
    }
    if (!main) {
      return [h("button", { type: "submit", class: "btn primary" },
        icon("play"), t("timer.start"))];
    }
    const running = Boolean(main.started_at);
    return [
      h("button", { type: "button", class: "btn primary", onclick: () => act(running ? "pause" : "resume", main.id) },
        icon(running ? "pause" : "play"), t(running ? "timer.pause" : "timer.resume")),
      h("button", { type: "button", class: "btn", onclick: () => act("stop", main.id) }, icon("stop"), t("timer.stop")),
    ];
  });

  const later = state.left_open.filter((s) => s.postponed);
  draw("left-open", later, () => later.map((s) =>
    h("div", { class: "task warn" }, h("span", { class: "tile" }, icon("chrono")),
      h("div", { class: "grow" },
        h("div", { class: "label" }, t("left_open.title")),
        h("div", {}, h("b", {}, s.action), ` · ${s.client} · ${s.dossier}, `,
          t("left_open.since", { date: longDate(s.started_at) }))),
      h("button", { type: "button", class: "btn", onclick: () => openLeft(s) },
        t("left_open.show")))));

  draw("parallel", state.parallel, () => state.parallel.map((p) => {
    const running = Boolean(p.started_at);
    return h("section", { class: "task", "aria-label": `${t("parallel.label")} ${p.action}` },
      h("span", { class: "tile" }, icon("shuffle")),
      h("div", { class: "grow" },
        h("div", { class: "label" }, t(running ? "parallel.label" : "parallel.paused")),
        h("div", {}, h("b", {}, p.action), h("span", { class: "muted" }, ` · ${p.client} · ${p.dossier}`))),
      h("span", { class: running ? "time" : "time idle", "data-track": p.id }),
      h("button", { type: "button", class: "btn icon", "aria-label": `${t(running ? "timer.pause" : "timer.resume")} ${p.action}`, onclick: () => act(running ? "pause" : "resume", p.id) },
        icon(running ? "pause" : "play")),
      h("button", { type: "button", class: "btn icon", "aria-label": `${t("timer.stop")} ${p.action}`, onclick: () => act("stop", p.id) },
        icon("stop")));
  }));
  if (!main) $("parallel-form").hidden = true;
  $("add-parallel").hidden = !main || !$("parallel-form").hidden;
  options("parallel-dossier");

  const { minutes } = state;
  draw("stats", [minutes, state.dossier_days, state.since, state.today, selected], () => [
    [t("stats.today"), minutes.today,
      minutes.running ? t("stats.running", { time: long(minutes.running) }) : t("stats.all_dossiers")],
    [date(state.today, { month: "long" }), minutes.month, t("stats.all_dossiers")],
    [t("stats.dossier"), minutes.dossier, !selected ? "" : state.since
      ? t("stats.since", { dossier: selected[1], date: date(state.since, { month: "short", year: "numeric" }) })
      : selected[1], `(${t("stats.days", { days: number(state.dossier_days) })})`],
  ].map(([label, value, note, days]) => h("div", { class: "stat" },
    h("div", { class: "label" }, label), h("b", {}, long(value), " ", days ? h("span", {}, days) : ""), h("small", {}, note))));

  $("today").textContent = t("list.today", { date: date(state.today, { weekday: "long", day: "numeric", month: "long" }) });
  draw("slices", state.slices, () => !state.slices.length
    ? [h("div", { class: "row muted" }, t("list.empty"))]
    : state.slices.map((s) => h("div", { class: "row" },
      h("span", { class: "mono" }, `${s.start} – ${s.end ?? "…"}`),
      h("span", { class: "grow" }, h("b", {}, s.action), h("span", { class: "muted" }, ` · ${s.client} · ${s.dossier}`)),
      h("span", { class: s.end ? "value" : "value running" }, s.end ? short(s.minutes) : t("list.running")))));
  tick();
}

function tick() {
  if (!state?.root) return;
  $("root-read").textContent = t("settings.read", { seconds: Math.round((Date.now() - call.at) / 1000) });
  $("clock").textContent = clock(state.main ? elapsed(state.main) : 0);
  $("clock").classList.toggle("idle", !state.main?.started_at);
  for (const p of state.parallel) {
    const el = document.querySelector(`[data-track="${p.id}"]`);
    if (el) el.textContent = clock(elapsed(p));
  }
}

/* --- Timer left open --- */

let left = null;
const leftKey = () => [left.client, left.dossier, left.action, left.started_at];
const leftChoice = () => $("left-form").elements.left.value;

function nextLeftOpen() {
  if (left && !state.left_open.some((s) => s.started_at === left.started_at && s.action === left.action)) {
    closeLeft(); // settled on the other Mac meanwhile
  }
  const next = state.left_open.find((s) => !s.postponed);
  if (next && !document.querySelector("dialog[open]")) openLeft(next);
}

function openLeft(item) {
  left = item;
  const started = new Date(item.started_at);
  const minutes = Math.max(0, Math.floor((Date.now() - started) / 60000));
  const days = Math.floor(minutes / 1440);
  const time = days ? t("left_open.days", { days, hours: Math.floor(minutes / 60) % 24 }) : long(minutes);
  $("left-form").reset();
  $("left-form").elements.left.value = "adopt";
  $("left-slice").replaceChildren(h("b", {}, item.action), h("span", { class: "muted" }, ` · ${item.client} · ${item.dossier}`));
  $("left-since").textContent = t("left_open.ago", { date: longDate(item.started_at), time });
  $("left-now-help").textContent = t(days || started.getDate() !== new Date().getDate() ? "left_open.now_nights" : "left_open.now_help");
  $("left-date").value = item.started_at.slice(0, 10);
  $("left-dialog").showModal();
  updateLeft();
}

function closeLeft() {
  left = null;
  $("left-dialog").close();
}

let leftTurn = 0;
async function updateLeft() {
  const turn = ++leftTurn;
  const choice = leftChoice();
  const [day, time] = [$("left-date").value, $("left-time").value];
  $("left-fields").hidden = choice !== "at";
  $("left-preview").hidden = true;
  $("left-submit").disabled = choice === "at";
  $("left-submit").textContent = t(`left_open.submit_${choice}`, { time: time || "…" });
  if (choice !== "at" || !day || !time) return;
  const { result, error } = await query("preview_close", left.started_at, day, time);
  if (turn !== leftTurn) return; // an older answer
  $("left-submit").disabled = Boolean(error);
  $("left-preview").hidden = false;
  $("left-preview").textContent = error ? errorText(error)
    : t(result.lines > 1 ? "left_open.preview_cut" : "left_open.preview", { time: long(result.minutes), lines: result.lines });
}

/* --- Journal --- */

let view = null;
let edited = null; // {line, open} while the panel shows; line is null for a new slice
const number = (n) => new Intl.NumberFormat(language).format(n);
const sameLine = (a, b) => a && b && a.year === b.year && a.number === b.number && a.raw === b.raw;
const origin = (line) => t("slice.origin", { number: number(line.number), year: line.year });

let journalTurn = 0;
async function loadJournal() {
  const turn = ++journalTurn;
  const dossier = JSON.parse($("filter-dossier").value || "null");
  const period = $("filter-period").value || state.today.slice(0, 7);
  const { result, error } = await query("journal", dossier, period);
  if (turn !== journalTurn) return;
  if (error) return toast(errorText(error));
  view = result;
  $("journal-subtitle").textContent = t("journal.subtitle", { file: view.file, lines: number(view.lines) });
  draw("filter-dossier", view.dossiers, () => [h("option", { value: "null" }, t("journal.all_dossiers")),
    ...view.dossiers.map((d) => h("option", { value: JSON.stringify(d) }, d.join(" · ")))]);
  $("filter-dossier").value = JSON.stringify(dossier);
  const years = [...new Set(view.months.map((m) => m.slice(0, 4)))];
  draw("filter-period", view.months, () => [
    ...view.months.map((m) => h("option", { value: m }, capital(date(`${m}-01`, { month: "long", year: "numeric" })))),
    ...years.map((y) => h("option", { value: y }, t("journal.whole_year", { year: y })))]);
  $("filter-period").value = period;
  if ($("filter-period").selectedIndex < 0) { // its last slice is gone
    $("filter-period").value = state.today.slice(0, 7);
    return loadJournal();
  }
  drawRows();
}

function drawRows() {
  draw("bad-lines", view.bad, () => view.bad.map((b) => h("div", { class: "callout warn bad" }, icon("warning"),
    h("span", { class: "grow" },
      h("b", {}, t("journal.unreadable", { number: number(b.line.number), year: b.line.year })), " ",
      t(`reason.${b.reason}`, { value: b.value }), " ", t("journal.ignored")),
    h("button", { type: "button", class: "btn", onclick: () => {
      const [client, dossier, action, day, start, end] = b.fields;
      edit({ line: b.line, client, dossier, action, date: day, start, end });
    } }, t("journal.correct")))));
  draw("journal-rows", [view.rows, edited?.line], () => !view.rows.length
    ? [h("tr", {}, h("td", { colspan: 7 }, t("journal.empty")))]
    : view.rows.map((r) => h("tr", { class: sameLine(edited?.line, r.line) && "current" },
      h("td", {}, date(r.date, { day: "2-digit", month: "2-digit" })),
      h("td", {}, `${r.client} · ${r.dossier}`),
      h("td", { class: "action" }, r.action),
      h("td", { class: "mono" }, r.start),
      h("td", { class: r.end ? "mono" : "mono running" }, r.end ?? "…"),
      h("td", { class: r.end ? "right" : "right running" }, r.end ? short(r.minutes) : t("list.running")),
      h("td", {}, h("button", { type: "button", class: "btn icon", "aria-label": `${t("journal.correct")} ${r.action} ${r.date} ${r.start}`, onclick: () => edit(r) }, icon("pencil"))))));
}

// Open the panel on a journal row, on an unreadable line, or on a new slice.
function edit(row) {
  const line = row?.line ?? null;
  edited = { line, open: Boolean(row) && row.end === null };
  $("slice-title").textContent = t(line ? "slice.correct" : "slice.add");
  $("slice-origin").textContent = line ? origin(line) : t("slice.new_help");
  options("slice-dossier", row?.client && row.dossier ? [row.client, row.dossier] : state.selected);
  $("slice-action").value = row?.action ?? "";
  $("slice-date").value = row?.date ?? state.today;
  $("slice-start").value = row?.start ?? "";
  $("slice-end").value = row?.end ?? "";
  $("delete-slice").hidden = !line;
  $("slice-error").hidden = true;
  confirmDelete(false);
  $("slice-form").hidden = false;
  if (view) drawRows();
  updatePreview();
  $("slice-action").focus();
}

function closePanel() {
  edited = null;
  $("slice-form").hidden = true;
  if (view) drawRows();
}

function confirmDelete(asked) {
  $("delete-confirm").hidden = !asked;
  $("slice-actions").hidden = asked;
}

let previewTurn = 0;
async function updatePreview() {
  const turn = ++previewTurn;
  const values = ["slice-date", "slice-start", "slice-end"].map((id) => $(id).value);
  const box = $("slice-preview");
  if (!values.every(Boolean)) {
    box.hidden = !edited?.open;
    box.textContent = t("slice.still_open");
    return;
  }
  const { result } = await query("preview_slice", edited.line, ...values);
  if (turn !== previewTurn) return;
  box.hidden = !result;
  if (!result) return;
  const first = result.overlaps[0];
  box.replaceChildren(
    h("b", {}, t("slice.duration", { time: long(result.minutes) })), " ",
    result.next_day ? `${t(result.lines > 1 ? "slice.next_day" : "slice.midnight")} ` : "",
    ...(first ? [
      h("b", {}, t(result.overlaps.length > 1 ? "slice.overlaps" : "slice.overlap",
        { action: first.action, start: first.start, end: first.end ?? "…", others: result.overlaps.length - 1 })), " ",
      t("slice.overlap_help")] : []));
}

async function finishEdit(method, ...args) {
  const error = await call(method, ...args);
  $("slice-error").hidden = !error;
  if (error) {
    confirmDelete(false);
    $("slice-error").textContent = errorText(error);
    return;
  }
  closePanel();
  toast(t(method === "delete_slice" ? "slice.deleted" : "slice.saved"));
}

/* --- Activity --- */

let activity = null;
// What the screen shows; every load asks for exactly this.
const scope = { year: null, client: null, dossier: null, byClient: true, day: null };
const dayLabel = (iso) => capital(date(iso, { weekday: "long", day: "numeric", month: "long" }));

let activityTurn = 0;
async function loadActivity() {
  const turn = ++activityTurn;
  const { result, error } = await query("activity", scope.year, scope.client, scope.dossier, scope.byClient, scope.day);
  if (turn !== activityTurn) return;
  if (error) return toast(errorText(error));
  activity = result;
  drawActivity();
}

// Back to the start of the card, for the keyboard as for the eyes.
async function openScope(change) {
  Object.assign(scope, { day: null }, change);
  await loadActivity();
  document.querySelector("[data-screen=activity]").scrollTop = 0;
  $("activity-scope").querySelector("b").focus({ preventScroll: true });
}

async function pickDay(iso) {
  scope.day = scope.day === iso ? null : iso;
  await loadActivity();
}

// A running timer redraws these blocks every minute: the focus stays on the same button.
function redraw(id, data, build) {
  const buttons = () => [...$(id).querySelectorAll("button")];
  const at = buttons().indexOf(document.activeElement);
  draw(id, data, build);
  if (at >= 0) buttons()[at]?.focus({ preventScroll: true });
}

const shade = (level, text) => h("span", {}, h("i", { class: `shade l${level}` }), text);

function drawActivity() {
  const { year, years, days, parts, detail } = activity;
  const { client, dossier } = scope;
  const january = Date.UTC(year, 0, 1);
  const count = (Date.UTC(year + 1, 0, 1) - january) / 864e5;
  const lead = (new Date(january).getUTCDay() + 6) % 7; // weeks start on Monday
  const weeks = Math.ceil((lead + count) / 7);
  const iso = (n) => new Date(january + n * 864e5).toISOString().slice(0, 10);
  const column = (n) => Math.floor((n + lead) / 7) + 1;
  $("activity").style.setProperty("--weeks", weeks);

  $("activity-year").textContent = year;
  $("year-before").disabled = !years.some((y) => y < year);
  $("year-after").disabled = !years.some((y) => y > year);

  redraw("activity-scope", [client, dossier], () => {
    const path = [[t("activity.all"), { client: null, dossier: null }], client && [client, { dossier: null }], dossier && [dossier]].filter(Boolean);
    return path.flatMap(([name, change], i) => i === path.length - 1 ? [h("b", { tabindex: "-1" }, name)]
      : [h("button", { type: "button", onclick: () => openScope(change) }, name), icon("right")]);
  });
  const worked = Object.keys(days).length;
  const hours = activity.day_steps.at(-1);
  const one = (n) => new Intl.PluralRules(language).select(n) === "one"; // zero is singular in French only
  draw("activity-figures", [activity.total, worked, activity.average, activity.long_days], () => [
    h("strong", {}, long(activity.total)),
    ...[[number(worked), t(one(worked) ? "activity.day" : "activity.days")], [long(activity.average), t("activity.average")],
      [number(activity.long_days), t(one(activity.long_days) ? "activity.long_day" : "activity.long_days", { hours })]]
      .map(([value, label], i) => h("div", {}, h("b", {}, value, i === 2 && activity.long_days ? h("i", { class: "dot" }) : null), h("small", {}, label)))]);

  draw("activity-months", year, () => Array.from({ length: 12 }, (_, m) => {
    const first = (Date.UTC(year, m, 1) - january) / 864e5;
    const label = h("span", {}, capital(date(iso(first), { month: "short" })));
    label.style.gridColumn = `${column(m ? first + 6 : 0)} / span 4`;
    return label;
  }));
  draw("activity-weekdays", null, () => [5, 7, 9].map((d) => h("span", {}, capital(date(`2026-01-0${d}`, { weekday: "short" }))))); // Monday, Wednesday, Friday
  const stop = scope.day ?? (state.today.startsWith(year) ? state.today : iso(count - 1));
  redraw("activity-days", [year, days, scope.day, state.today], () => Array.from({ length: count }, (_, n) => {
    const day = iso(n);
    const [minutes, level] = days[day] ?? [0, 0];
    const cell = h("button", { type: "button", "data-day": day, class: `shade l${level}${day === state.today ? " today" : ""}`,
      disabled: day > state.today && !minutes, tabindex: day === stop ? 0 : -1, "aria-pressed": String(day === scope.day),
      "aria-label": `${dayLabel(day)}, ${minutes ? long(minutes) : t("activity.nothing")}` });
    cell.style.gridArea = `${(n + lead) % 7 + 1} / ${column(n)}`;
    return cell;
  }));
  readDay(null);
  const steps = activity.day_steps;
  draw("activity-scale", steps, () => [shade(0, t("activity.nothing")), shade(1, t("activity.under", { hours: steps[0] })),
    ...steps.slice(1).map((to, i) => shade(i + 2, t("activity.between", { from: steps[i], to }))),
    shade(steps.length + 1, t("activity.over", { hours: steps.at(-1) }))]);

  redraw("activity-detail", [scope.day, detail], () => !scope.day ? [] : [h("div", { class: "day-detail" },
    h("div", { class: "bar" }, h("h2", { class: "grow" }, t("activity.day_total", { day: dayLabel(scope.day), time: long(days[scope.day]?.[0] ?? 0) })),
      h("button", { type: "button", class: "btn small", onclick: () => openJournal(scope.day) }, t("activity.journal")),
      h("button", { type: "button", class: "tool", "aria-label": t("activity.close"), onclick: async () => {
        const day = scope.day;
        await pickDay(day);
        document.querySelector(`[data-day="${day}"]`)?.focus();
      } }, icon("cross"))),
    ...detail.map(([c, d, action, minutes]) => h("div", { class: "line" },
      h("span", { class: "grow" }, h("b", {}, action), h("span", { class: "muted" }, ` · ${c} · ${d}`)), h("b", {}, long(minutes)))))]);

  $("activity-split").hidden = Boolean(client);
  for (const button of document.querySelectorAll("[data-split]")) {
    button.setAttribute("aria-pressed", (button.dataset.split === "client") === scope.byClient);
  }
  $("activity-list-title").textContent = !client ? "" : t(dossier ? "activity.actions" : "activity.dossiers");
  const [low, high] = [activity.week_steps[0], activity.week_steps.at(-1)];
  draw("activity-week-scale", activity.week_steps, () => [h("span", {}, t("activity.week_under", { hours: low })),
    ...[1, 2, 3, 4, 5].map((l) => h("i", { class: `shade l${l}` })), h("span", {}, t("activity.over", { hours: high }))]);
  redraw("activity-parts", [year, client, dossier, scope.byClient, parts], () => !parts.length
    ? [h("p", { class: "row muted" }, t("activity.empty"))]
    : parts.map(({ key, minutes, closed, dossiers, weeks: loads }) => {
      const whole = key.length === 1 && !dossier; // a client
      const note = whole ? t(dossiers > 1 ? "activity.many_dossiers" : "activity.one_dossier", { count: dossiers })
        : [!client && key[0], closed && t("activity.closed")].filter(Boolean).join(" · ");
      const share = new Intl.NumberFormat(language, { style: "percent" }).format(minutes / activity.total);
      const strip = h("span", { class: "weeks", "aria-hidden": "true" }, ...loads.map(([load, level], w) =>
        h("i", { class: `shade l${level}`, title: t("activity.week", { day: date(iso(Math.max(0, w * 7 - lead)), { day: "numeric", month: "long" }), time: long(load) }) })));
      const content = [h("span", { class: "part-line" }, h("b", {}, key.at(-1)), h("span", { class: "muted" }, note), h("span", { class: "spacer" }),
        h("span", { class: "muted" }, share), h("b", { class: "time" }, long(minutes)), dossier ? null : icon("right")), strip];
      return dossier ? h("div", { class: "part" }, ...content)
        : h("button", { type: "button", class: "part", onclick: () => openScope({ client: key[0], dossier: key[1] ?? null }) }, ...content);
    }));
}

// The total of the day under the pointer or the focus.
function readDay(cell) {
  const [day, total] = cell ? [dayLabel(cell.dataset.day), long(activity.days[cell.dataset.day]?.[0] ?? 0)] : [];
  $("activity-read").replaceChildren(...(cell ? [h("b", {}, day), ` ${total}`] : [h("span", { class: "muted" }, t("activity.hint"))]));
}

async function openJournal(day) {
  const choose = (id, value) => { // the list may not be loaded yet
    if (![...$(id).options].some((o) => o.value === value)) $(id).append(h("option", { value }));
    $(id).value = value;
  };
  choose("filter-dossier", scope.dossier ? JSON.stringify([scope.client, scope.dossier]) : "null");
  choose("filter-period", day.slice(0, 7));
  show("journal");
  await loadJournal();
  const row = $("journal-rows").rows[view.rows.findIndex((r) => r.date === day)];
  row?.scrollIntoView({ block: "center" });
  row?.querySelector("button").focus({ preventScroll: true });
}

/* --- Projects --- */

let projects = null;
let tab = "active";
let closing = null; // {key, plan} or {key, error} while a confirmation shows
let noted = null; // project whose note is being edited
const isKey = (key, p) => key && key[0] === p.client && key[1] === p.dossier;

async function loadProjects() {
  const { result, error } = await query("projects");
  if (error) return toast(errorText(error));
  projects = result;
  drawProjects();
}

function drawProjects() {
  const active = projects.projects.filter((p) => p.active);
  const closed = projects.projects.filter((p) => !p.active);
  for (const button of document.querySelectorAll("[data-tab]")) {
    const count = (button.dataset.tab === "active" ? active : closed).length;
    button.setAttribute("aria-pressed", button.dataset.tab === tab);
    button.textContent = t(`projects.${button.dataset.tab}`, { count });
  }
  draw("unknown-projects", projects.unknown, () => projects.unknown.map(([client, dossier]) =>
    h("div", { class: "callout warn line" }, icon("warning"),
      h("span", { class: "grow" }, h("b", {}, `${client} · ${dossier}`), " ", t("projects.unknown")),
      h("button", { type: "button", class: "btn", onclick: () => act("create_dossier", client, dossier) }, t("projects.register")))));
  const shown = tab === "active" ? active : closed;
  draw("projects", [shown, closing], () => {
    if (!shown.length) return [h("p", { class: "muted" }, t(`projects.none_${tab}`))];
    return [...new Set(shown.map((p) => p.client))].map((client) => h("section", { class: "group" },
      h("h2", { class: "label" }, client),
      h("div", { class: "list" }, ...shown.filter((p) => p.client === client).map(projectRow))));
  });
}

function projectRow(p) {
  const key = [p.client, p.dossier];
  const since = p.since && t("projects.since", { date: date(p.since, { month: "long", year: "numeric" }) });
  const ended = p.closed_on && t("projects.closed_on", { date: date(p.closed_on, { day: "numeric", month: "long", year: "numeric" }) });
  return h("div", { class: "project" },
    h("div", { class: "bar" }, h("span", { class: "tile" }, icon("folder")),
      h("div", { class: "grow" }, h("b", {}, p.dossier),
        h("small", {}, [since, ended].filter(Boolean).join(", ")),
        p.note ? h("small", {}, p.note) : null),
      p.running ? h("span", { class: "pill running" }, h("i", { class: "live" }), t("projects.running")) : null,
      h("span", { class: "total" }, long(p.minutes)),
      h("button", { type: "button", class: "btn icon", "aria-label": `${t("dossier.edit")} ${p.dossier}`, onclick: () => editNote(p) }, icon("pencil")),
      ...(p.active
        ? [h("button", { type: "button", class: "btn small", "aria-label": `${t("projects.close")} ${p.dossier}`, onclick: () => askClosing(key) }, t("projects.close"))]
        : [h("button", { type: "button", class: "btn small", "aria-label": `${t("projects.reopen")} ${p.dossier}`, onclick: (event) => submitOnce(event.currentTarget, () => reopenProject(key)) }, t("projects.reopen")),
          h("button", { type: "button", class: "btn small", onclick: () => openSheet(key, "previous") }, t("nav.sheets"))])),
    isKey(closing?.key, p) ? closingBox(p) : null);
}

const day = (iso) => date(iso, { day: "numeric", month: "long", year: "numeric" });

async function askClosing(key) {
  const { result, error } = await query("closing_plan", ...key);
  closing = { key, plan: result, error };
  drawProjects();
}

function closingBox(p) {
  const { key, plan, error } = closing;
  const cancel = h("button", { type: "button", class: "btn", onclick: () => { closing = null; drawProjects(); } }, t("common.cancel"));
  if (error) {
    return h("div", { class: "callout err", role: "alert" }, h("p", {}, errorText(error)), h("div", { class: "actions end" }, cancel));
  }
  const lines = [h("p", {}, h("b", {}, t("closing.question", { dossier: p.dossier })), " ",
    plan.first ? t("closing.sheet", { first: day(plan.first), last: day(plan.last) }) : t("closing.no_sheet"), " ", t("closing.after"))];
  if (plan.running) lines.push(h("p", {}, t("closing.running")));
  if (plan.replaces) lines.push(h("p", {}, t("closing.replaces")));
  if (plan.exists) lines.push(h("p", {}, h("b", {}, t("closing.exists")), " ", t("sheet.exists_help")));
  if (plan.forgotten) lines.push(h("p", {}, forgottenText(plan.forgotten), " ",  t("closing.forgotten")));
  if (plan.missing.length) lines.push(h("p", {}, h("b", {}, t("closing.missing", { actions: plan.missing.join(", ") }))));
  const confirm = plan.missing.length
    ? h("button", { type: "button", class: "btn primary", onclick: () => openSheet(key, "custom", plan.first, plan.last) }, t("closing.file"))
    : h("button", { type: "button", class: "btn primary", onclick: (event) => submitOnce(event.currentTarget, () => closeProject(key, plan.exists)) },
      t(plan.first ? "closing.confirm" : "closing.confirm_only"));
  const see = plan.forgotten && h("button", { type: "button", class: "btn", onclick: () => openSheet(key, "custom", plan.forgotten.first, plan.forgotten.last) }, t("sheet.see"));
  return h("div", { class: "callout warn", role: "alert" }, ...lines, h("div", { class: "actions end" }, cancel, see, confirm));
}

async function closeProject(key, overwrite) {
  const error = await call("close_dossier", ...key, overwrite);
  closing = error ? { key, error } : null;
  $("closed-done").hidden = Boolean(error);
  if (!error) done("closed-done", t("closing.done", { dossier: key[1] }), call.result);
  loadProjects();
}

async function reopenProject(key) {
  if (!await act("reopen_dossier", ...key)) return;
  $("closed-done").hidden = true;
  toast(t("projects.reopened", { dossier: key[1] }));
  loadProjects();
}

function editNote(p) {
  noted = p && [p.client, p.dossier];
  $("note-form").hidden = !p;
  $("dossier-form").hidden = Boolean(p);
  if (!p) return;
  $("note-dossier").textContent = noted.join(" · ");
  $("note").value = p.note;
  $("note").focus();
}

// Message with the path of a generated file and a way to it.
function done(id, message, path) {
  $(id).hidden = false;
  $(id).replaceChildren(h("p", {}, h("b", {}, message), path ? h("span", { class: "mono" }, ` ${path}`) : null),
    path ? h("div", { class: "actions end" }, h("button", { type: "button", class: "btn", onclick: () => query("reveal_sheet") }, t("sheet.reveal"))) : "");
}

const forgottenText = (f) => t(f.first === f.last ? "sheet.forgotten_day" : "sheet.forgotten",
  { time: long(f.minutes), first: day(f.first), last: day(f.last) });

/* --- Time sheets --- */

let sheet = null;
let sheetDossier = null; // null: the project selected in the timer
let period = "current";
let tagFor = null; // action waiting for a new tag

function settle() { // forget the outcome of an earlier generation
  $("overwrite").hidden = $("sheet-done").hidden = true;
}

function openPeriod(name) {
  if (name === "custom" && !$("sheet-first").value) {
    $("sheet-first").value = sheet.first;
    $("sheet-last").value = sheet.last;
  }
  period = name;
  settle();
  loadSheet();
}

function openSheet(key, name, first, last) {
  sheetDossier = key;
  period = name;
  if (first) [$("sheet-first").value, $("sheet-last").value] = [first, last];
  closing = null;
  settle();
  show("sheets");
}

let sheetTurn = 0;
async function loadSheet() {
  const turn = ++sheetTurn;
  for (const button of document.querySelectorAll("[data-period]")) {
    button.setAttribute("aria-pressed", button.dataset.period === period);
  }
  $("sheet-dates").hidden = period !== "custom";
  const { result, error } = await query("sheet", sheetDossier, period, $("sheet-first").value, $("sheet-last").value);
  if (turn !== sheetTurn) return;
  $("generate").disabled = Boolean(error);
  if (error) {
    $("sheet-range").textContent = errorText(error);
    return;
  }
  sheet = result;
  drawSheet();
}

function drawSheet() {
  $("sheet-empty").hidden = Boolean(sheet.dossier);
  $("sheet-body").hidden = !sheet.dossier;
  if (!sheet.dossier) return;
  draw("sheet-dossier", sheet.dossiers, () => sheet.dossiers.map(([client, name, active]) =>
    h("option", { value: JSON.stringify([client, name]) }, `${client} · ${name}${active ? "" : ` (${t("sheet.closed")})`}`)));
  $("sheet-dossier").value = JSON.stringify(sheet.dossier);
  $("sheet-range").textContent = t("sheet.range", { first: day(sheet.first), last: day(sheet.last) });

  draw("sheet-actions", [sheet.actions, sheet.tags], () => !sheet.actions.length
    ? [h("div", { class: "filing" }, h("small", {}, t("error.timesheet_empty")))]
    : sheet.actions.map((a) => {
      const select = h("select", { "aria-label": `${t("field.tag")} ${a.action}`, onchange: () => {
        if (select.value === "+") askTag(a.action);
        else if (select.value) act("assign_tag", a.action, select.value.slice(1));
      } },
      a.tag ? null : h("option", { value: "" }, t("sheet.choose")),
      // The prefix keeps a tag named "+" apart from the last entry.
      ...sheet.tags.map((tag) => h("option", { value: `=${tag}`, selected: tag === a.tag }, tag)),
      h("option", { value: "+" }, t("sheet.new_tag_entry")));
      return h("div", { class: a.tag ? "filing" : "filing new" },
        h("div", { class: "grow" }, h("b", {}, a.action), h("small", {}, !a.tag ? t("sheet.to_file")
          : a.since ? t("sheet.filed", { date: date(a.since, { month: "long", year: "numeric" }) }) : "")),
        h("span", { class: "select" }, select, icon("chevron")));
    }));

  // The same lines as in the Excel file.
  draw("sheet-table", [sheet.days, sheet.total], () => {
    const time = (m) => `${two(Math.floor(m / 60))}:${two(m % 60)}`;
    const line = (kind, ...cells) => h("tr", { class: kind }, ...cells.map((c) => h("td", {}, c)));
    return [
      ...sheet.days.map(([iso, tags, sum]) => h("tbody", {},
        h("tr", { class: "day" }, h("th", { colspan: 3, scope: "rowgroup" }, date(iso, { day: "2-digit", month: "2-digit", year: "numeric" }))),
        ...tags.map(([tag, minutes]) => line("", tag, time(minutes), "")),
        line("day-total", "", "", time(sum)))),
      h("tbody", {}, line("sum", t("template.total"), "", time(sheet.total)),
        line("billed", t("template.billed"), "", `${two(sheet.billed)}:00`))];
  });

  const { forgotten } = sheet;
  draw("sheet-notes", [sheet.missing, sheet.open, sheet.unreadable, forgotten, sheet.unfinished, sheet.warnings, sheet.days.length > 0], () => {
    const note = (kind, text, button) => h("div", { class: `callout ${kind} line` }, h("span", { class: "grow" }, text), button);
    return [
      sheet.missing.length ? note("warn", t("sheet.missing", { actions: sheet.missing.join(", ") })) : null,
      sheet.open ? note("warn", t("sheet.open", { count: sheet.open })) : null,
      sheet.unreadable ? note("warn", t("sheet.unreadable", { count: sheet.unreadable }),
        h("button", { type: "button", class: "btn", onclick: () => show("journal") }, t("nav.journal"))) : null,
      forgotten ? note("warn", forgottenText(forgotten),
        h("button", { type: "button", class: "btn", onclick: () => openSheet(sheet.dossier, "custom", forgotten.first, forgotten.last) }, t("sheet.see"))) : null,
      sheet.unfinished && sheet.days.length ? note("note", t("sheet.unfinished")) : null,
      ...templateWarnings(sheet.warnings),
    ].filter(Boolean);
  });
  $("sheet-path").textContent = sheet.path;
  $("generate").disabled = Boolean(sheet.missing.length) || !sheet.days.length;
}

function askTag(action) {
  tagFor = action;
  $("tag-form").hidden = false;
  $("tag-name").value = "";
  $("tag-name").placeholder = action ? t("sheet.tag_for", { action }) : t("sheet.tag_name");
  $("tag-name").focus();
}

async function generate(overwrite) {
  settle();
  $("generate").disabled = true;
  const error = await call("generate_sheet", ...sheet.dossier, sheet.first, sheet.last, overwrite);
  $("generate").disabled = false;
  if (error?.code === "timesheet_exists") $("overwrite").hidden = false; // made meanwhile
  else if (error) toast(errorText(error));
  else {
    const { path, template_created } = call.result;
    done("sheet-done", t(template_created ? "sheet.done_template" : "sheet.done"), path);
  }
}

/* --- Customizing the time sheet --- */

const COLORS = [["ink", "#18181b"], ["red", "#c4001a"], ["blue", "#1d4e89"], ["green", "#1d7a4f"], ["ochre", "#94600f"]];
// The sample: for each day, its tags; for each tag, its actions. Numbers point into design.sample_labels.
const SAMPLE = [
  ["2026-12-21", [[1, [[2, 200]]], [4, [[5, 60]]]]],
  ["2026-12-22", [[1, [[2, 85], [3, 45]]], [4, [[5, 50]]]]],
  ["2026-12-23", [[6, [[7, 150]]]]],
];
let design = null; // the choices being made, with the logo as a data URL
let designSaved = null; // as they are in the folder
let designSection = "identity";
let drawnLanguage = null; // the choices are only drawn again for another language
let designLogo = null; // a logo picked since, not saved yet

async function openDesign() {
  show("design");
  if (design && JSON.stringify(design) !== designSaved) return drawDesign(); // keep unsaved choices
  settleDesign();
  const { result, error } = await query("template_layout");
  $("design-body").hidden = Boolean(error);
  $("design-save").disabled = $("design-reset").disabled = Boolean(error);
  if (error) return toast(errorText(error));
  keepDesign(result);
}

function keepDesign({ options, logo, foreign, fonts }) {
  design = { ...options, logo: logo || null };
  designSaved = JSON.stringify(design);
  designLogo = null;
  $("design-font").replaceChildren(...fonts.map((name) => h("option", { value: name }, name)));
  $("design-foreign").hidden = !foreign;
  drawDesign();
}

function settleDesign() {
  for (const id of ["replace", "saved", "error"]) $(`design-${id}`).hidden = true;
}

function change(name, value) {
  design[name] = value;
  settleDesign();
  drawDesign();
}

// As in the template: short dates are the same in every language.
const designDate = (iso, whole) => whole ? date(iso, { weekday: "long", day: "numeric", month: "long", year: "numeric" })
  : iso.split("-").reverse().join("/");

function drawDesign() {
  if (!design) return;
  for (const button of document.querySelectorAll("[data-section]")) {
    button.setAttribute("aria-pressed", button.dataset.section === designSection);
  }
  for (const part of document.querySelectorAll("[data-part]")) part.hidden = part.dataset.part !== designSection;
  for (const el of document.querySelectorAll("[data-option]")) {
    const value = design[el.dataset.option];
    if (el.type === "button") el.setAttribute("aria-checked", value);
    else if (el.value !== value) el.value = value;
    if (el.dataset.hint) el.placeholder = t(el.dataset.hint);
  }
  $("design-logo").hidden = $("design-unpick").hidden = !design.logo;
  if (design.logo) $("design-logo").src = design.logo;
  $("design-logo-text").textContent = t(design.logo ? "design.logo_set" : "design.logo_none");
  $("design-pick").textContent = t(design.logo ? "design.logo_change" : "design.logo_pick");
  const color = COLORS.find(([, hex]) => hex === design.accent);
  $("design-accent-name").textContent = color ? t(`design.${color[0]}`) : design.accent;
  for (const [index, button] of [...$("design-colors").children].entries()) {
    button.setAttribute("aria-pressed", COLORS[index] === color);
    button.setAttribute("aria-label", t(`design.${COLORS[index][0]}`));
  }
  const pair = (id, name, ...labels) => draw(id, design[name], () => labels.map((label, index) =>
    h("button", { type: "button", "aria-pressed": String(design[name] === Boolean(index)), onclick: () => {
      change(name, Boolean(index));
      $(id).children[index].focus(); // the buttons were made anew
    } }, label)));
  pair("design-dates", "long_dates", ...[false, true].map((whole) => designDate(SAMPLE[0][0], whole)));
  pair("design-durations", "decimal", "07:30", designTime(450, true));
  drawPaper();
}

const designTime = (minutes, decimal) => decimal
  ? `${new Intl.NumberFormat(language, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(minutes / 60)}\u00a0h`
  : `${two(Math.floor(minutes / 60))}:${two(minutes % 60)}`;

// The rows that core/layout.py lays out in the template, with sample figures.
function drawPaper() {
  const labels = t("design.sample_labels").split("|");
  const time = (minutes) => designTime(minutes, design.decimal);
  const line = (kind, ...cells) => h("tr", { class: kind }, ...cells.map((c) => h("td", {}, c)));
  const sums = new Map();
  let total = 0;
  const rows = SAMPLE.flatMap(([iso, tags]) => {
    let sum = 0;
    const lines = tags.flatMap(([tag, actions]) => {
      const minutes = actions.reduce((all, [, one]) => all + one, 0);
      sum += minutes;
      sums.set(tag, (sums.get(tag) ?? 0) + minutes);
      return [line(design.actions ? "tag-row strong" : "tag-row", labels[tag], time(minutes), ""),
        ...(design.actions ? [...actions].sort(([a], [b]) => labels[a].localeCompare(labels[b])).map(([action, one]) => line("action-row", labels[action], time(one), "")) : [])];
    });
    total += sum;
    return [line("band", designDate(iso, design.long_dates), "", ""), ...lines,
      design.day_total ? line("strong", "", "", time(sum)) : null];
  });
  if (design.recap) {
    rows.push(line("band apart", t("template.recap"), "", ""),
      ...[...sums].sort(([a], [b]) => labels[a].localeCompare(labels[b])).map(([tag, minutes]) => line("tag-row", labels[tag], "", time(minutes))));
  }
  if (design.total) rows.push(line("strong ruled", design.total_label, "", time(total)));
  if (design.billed) rows.push(line("due", design.billed_label, "", time(Math.ceil(total / 60) * 60)));
  const text = (kind, content) => content.trim() ? h("p", { class: kind }, content.trim()) : null;
  const paper = $("paper");
  const [r, g, b] = [1, 3, 5].map((at) => parseInt(design.accent.slice(at, at + 2), 16));
  paper.style.setProperty("--accent", design.accent);
  paper.style.setProperty("--on-accent", (r * 299 + g * 587 + b * 114) / 1000 > 150 ? "#18181b" : "#fff");
  paper.style.fontFamily = `${design.font}, Arial, sans-serif`;
  paper.replaceChildren(...[
    design.logo || design.coords.trim() ? h("div", { class: "paper-top" }, h("p", {}, design.coords.trim()),
      design.logo ? h("img", { src: design.logo, alt: t("design.logo") }) : null) : null,
    h("div", { class: "paper-head" }, h("b", {}, design.title), h("strong", {}, "DUPONT"), h("span", {}, labels[0]),
      h("small", {}, t("template.period").replace("{{periode_debut}}", designDate("2026-12-01")).replace("{{periode_fin}}", designDate("2026-12-31")))),
    h("table", {}, h("thead", {}, h("tr", {}, ...["work", "duration", "sum"].map((key) => h("th", { scope: "col" }, t(`template.${key}`))))),
      h("tbody", {}, ...rows.filter(Boolean))),
    text("paper-foot", design.footer),
    design.signature ? h("p", { class: "paper-sign" }, h("b", {}, t("template.approval")), h("br"), t("template.signature")) : null,
  ].filter(Boolean));
}

function pickLogo(file) {
  const reader = new FileReader();
  const refuse = () => showDesignError({ code: "logo_invalid", params: {} });
  reader.onerror = refuse;
  reader.onload = () => {
    const image = new Image();
    image.onerror = refuse;
    image.onload = () => { designLogo = reader.result; change("logo", reader.result); };
    image.src = reader.result;
  };
  reader.readAsDataURL(file);
}

function showDesignError(error) {
  settleDesign();
  $("design-error").textContent = errorText(error);
  $("design-error").hidden = false;
}

async function saveDesign(replace) {
  $("design-save").disabled = $("design-confirm").disabled = true;
  const sent = JSON.stringify(design);
  const error = await call("save_template", { ...design, logo: Boolean(design.logo) }, design.logo && designLogo, replace);
  $("design-save").disabled = $("design-confirm").disabled = false;
  if (error?.code === "template_foreign") {
    settleDesign();
    $("design-copy").textContent = error.params.file;
    $("design-replace").hidden = false;
    $("design-confirm").focus();
    return;
  }
  if (error) return showDesignError(error);
  const kept = call.result;
  settleDesign();
  designSaved = sent;
  if (JSON.stringify(design) === sent) designLogo = null; // else changed while saving
  $("design-foreign").hidden = true;
  $("design-saved").replaceChildren(h("p", {}, h("b", {}, t("design.saved")), ` ${t("design.saved_help")}`),
    ...(kept ? [h("p", {}, `${t("design.kept")} `, h("span", { class: "mono" }, kept))] : []));
  $("design-saved").hidden = false;
}

/* --- Help --- */

// **bold** and `code`, for our own texts only.
const rich = (text) => text.split(/(\*\*.+?\*\*|`.+?`)/).map((part) =>
  part.startsWith("**") ? h("b", {}, part.slice(2, -2))
    : part.startsWith("`") ? h("span", { class: "mono" }, part.slice(1, -1)) : part);
// Without accents, character for character, so that a match can be located in the text.
const plain = (text) => [...text.normalize("NFC")].map((c) => c.normalize("NFD")[0]).join("").toLowerCase();
const unmarked = (text) => text.replace(/\*\*|`/g, "");

let article = null; // [topic, entry] indexes of the answer being read; null: the help home
let helping = false; // the help panel stays open from one screen to the next

function marked(text, words) {
  const pattern = new RegExp(words.map((w) => w.replace(/[^\p{L}\p{N}]/gu, "\\$&")).join("|"), "gu");
  const parts = [];
  let end = 0;
  for (const { index, 0: { length } } of plain(text).matchAll(pattern)) {
    parts.push(text.slice(end, index), h("mark", {}, text.slice(index, index + length)));
    end = index + length;
  }
  return [...parts, text.slice(end)];
}

// The first topic has no screen of its own: it leads to the projects.
const topicScreen = ({ id }) => id === "start" ? "dossiers" : id;
const topicIcon = ({ id }) => icon(id === "start" ? "play" : SCREENS.find(([name]) => name === id)[1]);

// bars: [label, [[left %, width %, text, style]]]; steps: [title, text]
function figure({ bars = [], steps = [], caption }) {
  return h("figure", {},
    ...bars.map(([label, parts]) => h("div", {}, h("small", {}, label),
      h("div", { class: "track" }, ...parts.map(([left, width, text, style]) => {
        const part = h("span", { class: style }, text);
        part.style.left = `${left}%`;
        part.style.width = `${width}%`;
        return part;
      })))),
    steps.length ? h("ol", {}, ...steps.map(([title, text]) => h("li", {}, h("b", {}, title), h("small", {}, text)))) : null,
    h("figcaption", {}, caption));
}
const answer = (e) => [h("p", {}, ...rich(e.answer)), e.figure ? figure(e.figure) : null].filter(Boolean);

function read(place) {
  article = place;
  $("help-search").value = "";
  renderHelp();
  document.querySelector("[data-screen=help]").scrollTop = 0;
  $("help-view").querySelector("h2").focus({ preventScroll: true });
}

function renderHelp() {
  const words = plain($("help-search").value).split(/\s+/).filter(Boolean);
  const found = !words.length ? [] : help.flatMap((topic, i) => topic.entries.map((e, j) => ({ topic, e, place: [i, j] })))
    .filter(({ topic, e }) => {
      const text = plain(unmarked(`${topic.title} ${e.question} ${e.answer}`));
      return words.every((word) => text.includes(word));
    });
  $("help-clear").hidden = !$("help-search").value;
  $("help-count").textContent = !words.length ? "" : found.length > 1 ? t("help.many", { count: found.length })
    : t(found.length ? "help.one" : "help.none");
  draw("help-view", [words, article], () => words.length ? helpResults(found, words) : article ? helpArticle(...article) : helpHome());
}

function helpHome() {
  return [h("div", { class: "help-home" },
    h("section", {}, h("h2", { class: "label", tabindex: "-1" }, t("help.first_steps")),
      h("ol", { class: "first-steps" }, ...[["help.step1", "help.step1_text"], ["help.step2", "help.step2_text"], ["help.step3", "help.step3_text"]]
        .map(([title, text], i) => h("li", {}, h("span", { class: "rank", "aria-hidden": "true" }, i + 1),
          h("div", {}, h("b", {}, t(title)), h("small", {}, t(text))))))),
    h("section", {}, h("h2", { class: "label" }, t("help.topics")),
      h("div", { class: "topics" }, ...help.map((topic, i) => h("article", {},
        h("div", { class: "bar" }, h("span", { class: "tile" }, topicIcon(topic)), h("h3", {}, topic.title)),
        ...topic.entries.slice(0, 2).map((e, j) => h("button", { type: "button", class: "question", onclick: () => read([i, j]) }, e.question)),
        h("button", { type: "button", class: "more", "aria-label": `${topic.title}, ${t("help.answers", { count: topic.entries.length })}`, onclick: () => read([i, 0]) },
          t("help.answers", { count: topic.entries.length }), icon("arrow")))))))];
}

function helpArticle(i, j) {
  const topic = help[i];
  const e = topic.entries[j];
  const all = help.flatMap(({ entries }, a) => entries.map((_, b) => [a, b]));
  const at = all.findIndex(([a, b]) => a === i && b === j);
  return [h("div", { class: "help-article" },
    h("nav", { "aria-label": topic.title },
      h("button", { type: "button", class: "more", onclick: () => read(null) }, icon("back"), t("help.back")),
      h("p", { class: "label" }, topic.title),
      ...topic.entries.map((other, k) => h("button", { type: "button", class: "question", "aria-current": k === j && "page", onclick: () => read([i, k]) }, other.question))),
    h("article", {}, h("h2", { tabindex: "-1" }, e.question), ...answer(e),
      h("div", {}, h("button", { type: "button", class: "btn primary", onclick: () => show(topicScreen(topic)) }, topic.go, icon("arrow"))),
      h("section", {}, h("h3", { class: "label" }, t("help.next")),
        ...[1, 2].map((n) => all[(at + n) % all.length]).map(([a, b]) =>
          h("button", { type: "button", class: "question", onclick: () => read([a, b]) }, help[a].entries[b].question, icon("arrow"))))))];
}

function helpResults(found, words) {
  if (!found.length) return [h("div", { class: "help-results" }, h("p", {}, t("help.try")),
    h("button", { type: "button", class: "btn", onclick: () => read(null) }, t("help.all_topics")))];
  return [h("div", { class: "help-results" }, ...found.map(({ topic, e, place }) =>
    h("button", { type: "button", class: "result", onclick: () => read(place) }, h("span", { class: "tile" }, topicIcon(topic)),
      h("span", { class: "grow" }, h("b", {}, ...marked(e.question, words)), h("span", {}, ...marked(unmarked(e.answer), words))),
      h("small", {}, topic.title))))];
}

function renderHelpPanel(visible) {
  const topic = help.find(({ id }) => id === (visible === "design" ? "sheets" : visible));
  const shown = Boolean(helping && topic && state.root !== null && !state.mini);
  document.body.classList.toggle("helping", shown);
  $("help-panel").hidden = !shown;
  for (const button of document.querySelectorAll("[data-help]")) button.setAttribute("aria-expanded", shown);
  if (!shown) return;
  $("help-panel-title").textContent = t("help.panel", { screen: topic.title });
  draw("help-panel-body", visible, () => topic.entries.map((e) =>
    h("details", {}, h("summary", {}, h("span", {}, e.question), icon("chevron")), h("div", {}, ...answer(e)))));
}

function toggleHelp(open) {
  helping = open;
  render();
  if (open) $("help-panel-title").focus();
  else document.querySelector("[data-screen]:not([hidden]) [data-help]")?.focus();
}

/* --- Settings and About --- */

let hasTemplate = false;
async function loadSettings() {
  const { result, error } = await query("settings");
  if (error) return toast(errorText(error));
  hasTemplate = result.has_template;
  $("root-path").textContent = state.root;
  $("root-files").textContent = [...result.files, ...(hasTemplate ? [t("settings.template_file")] : [])].join(", ")
    || t("settings.no_file");
  draw("tag-list", result.tags, () => !result.tags.length ? [h("span", { class: "muted" }, t("settings.no_tag"))]
    : result.tags.map(([tag, count]) => h("span", { class: "chip" }, tag, h("span", { class: "muted" }, number(count)))));
  if (document.activeElement !== $("day-hours")) $("day-hours").value = result.day_hours;
  $("template-name").textContent = result.template;
  $("open-template").textContent = t(hasTemplate ? "settings.open_template" : "settings.create_template");
  $("check-updates").setAttribute("aria-checked", result.check_updates);
  $("last-check").textContent = result.last_check
    ? t("settings.last_check", { date: longDate(result.last_check) }) : t("settings.never_checked");
  $("update-status").textContent = state.update ? t("update.available", { version: state.update.version })
    : t(result.last_check ? "settings.up_to_date" : "settings.unknown_version", { version: state.version });
  draw("template-warnings", result.warnings, () => templateWarnings(result.warnings));
}

const templateWarnings = (codes) => codes.map((code) => h("div", { class: "callout warn line" },
  t(code.endsWith("_lost") ? `warning.${code}` : `error.${code}`)));

function openAbout() {
  $("version").textContent = t("about.version", { version: state.version });
  draw("about-intro", null, () => rich(t("about.intro")));
  draw("about-values", null, () => [["folder", "time"], ["journal", "files"], ["lock", "safe"], ["sheet", "excel"]].map(([symbol, key]) =>
    h("div", { class: "value-card" }, h("span", { class: "tile" }, icon(symbol)),
      h("div", {}, h("b", {}, t(`about.${key}`)), h("p", { class: "muted" }, t(`about.${key}_text`))))));
  $("about-dialog").showModal();
}

/* --- Events --- */

async function submitOnce(form, work) {
  if (form.dataset.busy) return; // a double click must not start two timers
  form.dataset.busy = "1";
  try { await work(); } finally { delete form.dataset.busy; }
}

function bind() {
  for (const button of document.querySelectorAll("[data-language]")) {
    button.addEventListener("click", () => act("set_language", button.dataset.language));
  }
  $("use-root").addEventListener("click", () => act("use_suggested_root"));
  $("choose-root").addEventListener("click", () => act("choose_root"));

  $("brand").addEventListener("click", openAbout);
  $("close-about").addEventListener("click", () => $("about-dialog").close());
  $("about-dialog").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.target.close(); });
  $("shrink").addEventListener("click", () => act("set_mini", true));
  $("expand").addEventListener("click", () => act("set_mini", false));
  $("pin").addEventListener("click", () => act("set_on_top", !state.on_top));
  $("help-search").addEventListener("input", () => { article = null; renderHelp(); });
  $("help-clear").addEventListener("click", () => { $("help-search").value = ""; renderHelp(); $("help-search").focus(); });
  $("close-help").addEventListener("click", () => toggleHelp(false));
  $("all-help").addEventListener("click", () => { helping = false; show("help"); });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !$("help-panel").hidden && !document.querySelector("dialog[open]")) toggleHelp(false);
  });
  for (const button of document.querySelectorAll("[data-help]")) {
    button.addEventListener("click", () => toggleHelp($("help-panel").hidden));
  }
  $("mini-update").addEventListener("click", () => act("set_mini", false));
  $("hide-update").addEventListener("click", () => act("hide_update"));
  $("copy-command").addEventListener("click", async () => {
    const { error } = await query("copy_update_command");
    toast(error ? errorText(error) : t("update.copied"));
  });
  $("check-updates").addEventListener("click", () =>
    act("set_check_updates", $("check-updates").getAttribute("aria-checked") !== "true"));
  $("day-hours").addEventListener("change", () => act("set_day_hours", $("day-hours").valueAsNumber));
  $("day-hours").addEventListener("blur", loadSettings); // back to the saved value after a refusal
  $("check-now").addEventListener("click", async () => {
    $("check-now").disabled = true;
    await act("check_updates_now");
    $("check-now").disabled = false;
  });
  $("change-root").addEventListener("click", () => act("choose_root"));
  for (const button of document.querySelectorAll("[data-theme-choice]")) {
    button.addEventListener("click", () => act("set_theme", button.dataset.themeChoice));
  }
  for (const button of document.querySelectorAll("[data-open-template]")) {
    button.addEventListener("click", async () => {
      const { error } = await query("open_template");
      if (error) toast(errorText(error));
      if (screen === "settings") loadSettings();
    });
  }

  for (const button of document.querySelectorAll("[data-customize]")) button.addEventListener("click", openDesign);
  $("design-back").addEventListener("click", () => show("sheets"));
  for (const button of document.querySelectorAll("[data-section]")) {
    button.addEventListener("click", () => { designSection = button.dataset.section; drawDesign(); });
  }
  for (const el of document.querySelectorAll("[data-option]")) {
    if (el.type === "button") el.addEventListener("click", () => change(el.dataset.option, !design[el.dataset.option]));
    else el.addEventListener("input", () => change(el.dataset.option, el.value));
  }
  $("design-colors").append(...COLORS.map(([, hex]) => {
    const button = h("button", { type: "button", onclick: () => change("accent", hex) });
    button.style.background = hex;
    return button;
  }));
  $("design-pick").addEventListener("click", () => $("design-file").click());
  $("design-file").addEventListener("change", ({ target }) => {
    if (target.files[0]) pickLogo(target.files[0]);
    target.value = ""; // the same file can be picked again
  });
  $("design-unpick").addEventListener("click", () => { designLogo = null; change("logo", null); });
  $("design-reset").addEventListener("click", async () => {
    const { result, error } = await query("default_layout");
    if (error) return toast(errorText(error));
    design = { ...result, logo: null };
    designLogo = null;
    settleDesign();
    drawDesign();
  });
  $("design-save").addEventListener("click", () => saveDesign(false));
  $("design-cancel").addEventListener("click", settleDesign);
  $("design-confirm").addEventListener("click", () => saveDesign(true));

  $("dossier").addEventListener("change", () => act("select", ...JSON.parse($("dossier").value)));
  $("main-form").addEventListener("submit", (event) => {
    event.preventDefault();
    if (state.main || !state.dossiers.length) return;
    submitOnce(event.target, () => act("start", ...JSON.parse($("dossier").value), $("action").value));
  });

  const showParallel = (shown) => {
    $("parallel-form").hidden = !shown;
    $("add-parallel").hidden = shown;
    if (shown) {
      $("parallel-dossier").value = $("dossier").value;
      $("parallel-action").value = "";
    }
    $(shown ? "parallel-action" : "add-parallel").focus();
  };
  $("add-parallel").addEventListener("click", () => showParallel(true));
  $("cancel-parallel").addEventListener("click", () => showParallel(false));
  $("parallel-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submitOnce(event.target, async () => {
      if (await act("start", ...JSON.parse($("parallel-dossier").value), $("parallel-action").value, true)) {
        showParallel(false);
      }
    });
  });

  $("left-form").addEventListener("input", updateLeft);
  $("left-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submitOnce(event.target, async () => {
      const choice = leftChoice();
      const args = choice === "at" ? [$("left-date").value, $("left-time").value] : [];
      const key = leftKey();
      closeLeft();
      await act(choice === "adopt" ? "adopt" : "close_left_open", ...key, ...args);
    });
  });
  const later = () => {
    const key = leftKey();
    closeLeft();
    act("postpone", ...key);
  };
  $("left-later").addEventListener("click", later);
  $("left-dialog").addEventListener("cancel", (event) => { event.preventDefault(); later(); });

  $("manual-entry").addEventListener("click", () => { show("journal"); edit(null); });
  $("add-slice").addEventListener("click", () => edit(null));
  $("filter-dossier").addEventListener("change", loadJournal);
  $("filter-period").addEventListener("change", loadJournal);
  $("slice-form").addEventListener("input", updatePreview);
  $("slice-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submitOnce(event.target, () => finishEdit("save_slice", edited.line, ...JSON.parse($("slice-dossier").value || '["",""]'),
      ...["slice-action", "slice-date", "slice-start", "slice-end"].map((id) => $(id).value)));
  });
  $("cancel-slice").addEventListener("click", closePanel);
  $("delete-slice").addEventListener("click", () => { confirmDelete(true); $("keep-slice").focus(); });
  $("keep-slice").addEventListener("click", () => confirmDelete(false));
  $("confirm-delete").addEventListener("click", () => finishEdit("delete_slice", edited.line));

  const changeYear = (step) => {
    const others = activity.years.filter((y) => (y - activity.year) * step > 0);
    if (others.length) scope.year = step > 0 ? Math.min(...others) : Math.max(...others);
    scope.day = null;
    loadActivity();
  };
  $("year-before").addEventListener("click", () => changeYear(-1));
  $("year-after").addEventListener("click", () => changeYear(1));
  for (const button of document.querySelectorAll("[data-split]")) {
    button.addEventListener("click", () => { scope.byClient = button.dataset.split === "client"; loadActivity(); });
  }
  const grid = $("activity-days");
  grid.addEventListener("click", ({ target }) => { if (target.dataset.day) pickDay(target.dataset.day); });
  grid.addEventListener("mouseover", ({ target }) => { if (target.dataset.day) readDay(target); });
  grid.addEventListener("mouseleave", () => readDay(null));
  grid.addEventListener("focusout", () => readDay(null));
  grid.addEventListener("focusin", ({ target }) => { // one stop for the Tab key: the last day read
    grid.querySelector('[tabindex="0"]').tabIndex = -1;
    target.tabIndex = 0;
    readDay(target);
  });
  grid.addEventListener("keydown", (event) => {
    const move = { ArrowLeft: -7, ArrowRight: 7, ArrowUp: -1, ArrowDown: 1 }[event.key];
    if (!move) return;
    event.preventDefault();
    const next = grid.children[[...grid.children].indexOf(event.target) + move];
    if (next && !next.disabled) next.focus();
  });

  $("dossier-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submitOnce(event.target, async () => {
      const error = await call("create_dossier", $("new-client").value, $("new-name").value);
      $("dossier-error").hidden = !error;
      if (error?.params.field === "dossier") error.params.field = "name"; // as labelled here
      if (error) $("dossier-error").textContent = errorText(error);
      else {
        event.target.reset();
        toast(t("dossier.created"));
      }
    });
  });
  $("note-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submitOnce(event.target, async () => {
      if (await act("set_note", ...noted, $("note").value)) editNote(null);
    });
  });
  $("cancel-note").addEventListener("click", () => editNote(null));
  for (const button of document.querySelectorAll("[data-tab]")) {
    button.addEventListener("click", () => { tab = button.dataset.tab; closing = null; drawProjects(); });
  }

  for (const button of document.querySelectorAll("[data-period]")) {
    button.addEventListener("click", () => openPeriod(button.dataset.period));
  }
  $("sheet-dossier").addEventListener("change", () => { sheetDossier = JSON.parse($("sheet-dossier").value); settle(); loadSheet(); });
  for (const id of ["sheet-first", "sheet-last"]) $(id).addEventListener("change", () => { settle(); loadSheet(); });
  $("new-tag").addEventListener("click", () => askTag(null));
  $("cancel-tag").addEventListener("click", () => { $("tag-form").hidden = true; drawn.delete("sheet-actions"); drawSheet(); });
  $("tag-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submitOnce(event.target, async () => {
      const name = $("tag-name").value;
      if (await (tagFor ? act("assign_tag", tagFor, name) : act("add_tag", name))) $("tag-form").hidden = true;
    });
  });
  $("generate").addEventListener("click", () => {
    settle();
    if (sheet.exists) $("overwrite").hidden = false;
    else generate(false);
  });
  $("keep-file").addEventListener("click", settle);
  $("replace-file").addEventListener("click", () => generate(true));

  setInterval(tick, 1000);
  setInterval(() => act("refresh"), REFRESH);
  // Timers slow down in a hidden window.
  document.addEventListener("visibilitychange", () => { if (!document.hidden) act("refresh"); });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", render);
}

async function boot() {
  await loadLanguage("fr");
  bind();
  if (!await act("refresh")) document.body.hidden = false;
}
if (window.pywebview?.api?.refresh) boot();
else window.addEventListener("pywebviewready", boot, { once: true });
