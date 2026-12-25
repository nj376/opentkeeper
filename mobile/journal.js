// The journal on the phone: the few rules of opentkeeper/core that starting and
// stopping need. tests/test_mobile.py runs both versions on the same files.
//
// A file is a string of bytes (one character per byte) and only the targeted
// line is ever rewritten, so unreadable lines and hand-made formatting survive.
// Moments are wall clock texts, "2026-12-31T23:05": they sort, and daylight
// saving cannot shift them.

const HEADER = "client;dossier;action;date;debut;fin";
const BOM = "\xef\xbb\xbf";
const TIME = /^([01][0-9]|2[0-3]):[0-5][0-9]$/;
const TRIES = 5;

export class RuleError extends Error {
  constructor(code, params = {}) {
    super(code);
    this.code = code; // same codes as the core
    this.params = params;
  }
}

/* --- Text --- */

export const fromBytes = (bytes) => Array.from(bytes, (b) => String.fromCharCode(b)).join("");
export const toBytes = (data) => Uint8Array.from(data, (c) => c.charCodeAt(0));
const decode = (raw) => decodeURIComponent(escape(raw)); // strict UTF-8, throws otherwise
const encode = (text) => unescape(encodeURIComponent(text));

// What Python's strip() removes; trim() differs on a few characters.
const BLANK = "[\\t-\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]+";
const EDGES = new RegExp(`^${BLANK}|${BLANK}$`, "g");
const strip = (text) => text.replace(EDGES, "");
export const normalize = (text) => strip(text.normalize("NFC")).toUpperCase();

export function cleanLabel(text, field) {
  const label = normalize(text);
  if (!label) throw new RuleError("label_empty", { field });
  if (label.includes(";")) throw new RuleError("label_semicolon", { field });
  if (/[\p{Cc}\p{Zl}\p{Zp}]/u.test(label)) throw new RuleError("label_control_character", { field });
  return label;
}

/* --- Time --- */

const two = (n) => String(n).padStart(2, "0");
export const moment = (d) =>
  `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}T${two(d.getHours())}:${two(d.getMinutes())}`;
const dayOf = (at) => at.slice(0, 10);
const timeOf = (at) => at.slice(11);
const minuteOf = (time) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3));
const nextDay = (day) => new Date(Date.parse(`${day}T00:00Z`) + 86_400_000).toISOString().slice(0, 10);

function isDay(text) {
  if (!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(text) || text < "0001") return false;
  const parsed = new Date(`${text}T00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === text;
}

// One piece per day. A piece followed by another ends at 23:59 (specification, 3.1).
export function splitAtMidnight(start, end) {
  if (end < start) throw new RuleError("end_before_start");
  const pieces = [];
  let from = start;
  while (dayOf(from) < dayOf(end)) {
    pieces.push({ day: dayOf(from), start: timeOf(from), end: "23:59" });
    from = `${nextDay(dayOf(from))}T00:00`;
  }
  if (from < end || !pieces.length) pieces.push({ day: dayOf(from), start: timeOf(from), end: timeOf(end) });
  return pieces;
}

/* --- Reading --- */

const linesOf = (data) => data.match(/[^\n]*\n|[^\n]+/g) ?? [];
const withoutBom = (raw) => (raw.startsWith(BOM) ? raw.slice(BOM.length) : raw);

function parseLine(raw) {
  let text;
  try {
    text = decode(withoutBom(raw).replace(/[\r\n]+$/, ""));
  } catch {
    return { reason: "encoding" };
  }
  const fields = text.split(";").map(strip);
  if (fields.length !== 6) return { reason: "field_count" };
  const [client, dossier, action] = fields.slice(0, 3).map(normalize);
  const [day, start, end] = fields.slice(3);
  if (!client || !dossier || !action) return { reason: "empty_field" };
  if (!isDay(day)) return { reason: "date" };
  if (!TIME.test(start)) return { reason: "start" };
  if (end && !TIME.test(end)) return { reason: "end" };
  if (end && end < start) return { reason: "end_before_start" };
  return { client, dossier, action, day, start, end: end || null };
}

function isHeader(raw) {
  try {
    return decode(withoutBom(raw)).split(";").map((f) => strip(f).toLowerCase()).join(";") === HEADER;
  } catch {
    return false;
  }
}

// `number` is the 1-based line number, header included.
export function parse(data) {
  const slices = [], bad = [];
  linesOf(data).forEach((raw, index) => {
    if (index === 0 && isHeader(raw)) return;
    if (!/[^\t-\r ]/.test(withoutBom(raw))) return;
    const found = { ...parseLine(raw), number: index + 1 };
    (found.reason ? bad : slices).push(found);
  });
  return { slices, bad };
}

export function parseDossiers(data) {
  let list;
  try {
    list = JSON.parse(decode(withoutBom(data))).dossiers.map((d) =>
      ({ client: normalize(d.client), dossier: normalize(d.nom), state: d.etat }));
  } catch {
    list = null;
  }
  if (!list?.every((d) => d.client && d.dossier && ["actif", "cloture"].includes(d.state)))
    throw new RuleError("json_invalid", { file: "dossiers.json" });
  return list.map(({ client, dossier, state }) => ({ client, dossier, active: state === "actif" }));
}

/* --- Totals --- */

export const minutesOf = (pieces) =>
  pieces.reduce((sum, piece) => sum + minuteOf(piece.end) - minuteOf(piece.start), 0);

// Pieces of a slice in a period, a day "2026-12-21" or a month "2026-12", nothing after today.
// An open slice runs until `now`.
export function piecesOn(slice, period, now) {
  const start = `${slice.day}T${slice.start}`;
  const end = slice.end ? `${slice.day}T${slice.end}` : now > start ? now : start;
  return splitAtMidnight(start, end).filter((piece) => piece.day.startsWith(period) && piece.day <= dayOf(now));
}
// Overlaps count in full.
export const totalOn = (slices, period, now) =>
  slices.reduce((sum, s) => sum + minutesOf(piecesOn(s, period, now)), 0);

// The day strip: four hours to label and the place of each piece, in %. From 8 to 20, wider if needed.
export function dayStrip(pieces) {
  let from = Math.min(8, ...pieces.map((p) => Math.floor(minuteOf(p.start) / 60)));
  let to = Math.max(20, ...pieces.map((p) => Math.ceil(minuteOf(p.end) / 60)));
  while ((to - from) % 3) if (to < 24) to += 1; else from -= 1;
  const place = (minutes) => (minutes / 60 / (to - from)) * 100;
  return {
    hours: [0, 1, 2, 3].map((n) => from + (n * (to - from)) / 3),
    blocks: pieces.map((p) => ({ left: place(minuteOf(p.start) - from * 60), width: place(minuteOf(p.end) - minuteOf(p.start)) })),
  };
}

// Labels already used on a project, latest first.
export function recentActions(slices, client, dossier) {
  const own = slices.filter((s) => s.client === client && s.dossier === dossier);
  own.sort((a, b) => (`${a.day}T${a.start}` < `${b.day}T${b.start}` ? 1 : `${a.day}T${a.start}` > `${b.day}T${b.start}` ? -1 : 0));
  return [...new Set(own.map((s) => s.action))];
}

/* --- Writing --- */

const lineOf = (s, piece) => encode([s.client, s.dossier, s.action, piece.day, piece.start, piece.end ?? ""].join(";"));
const eolOf = (raw) => (raw.endsWith("\r\n") ? "\r\n" : "\n");

export function append(data, texts) {
  const lines = linesOf(data ?? "");
  if (!lines.length) lines.push(`${HEADER}\n`);
  const eol = eolOf(lines[0]);
  if (!lines.at(-1).endsWith("\n")) lines[lines.length - 1] += eol;
  return lines.join("") + texts.map((text) => text + eol).join("");
}

function substitute(data, number, texts) {
  const lines = linesOf(data);
  const eol = eolOf(lines[number - 1]);
  lines.splice(number - 1, 1, ...texts.map((text) => text + eol));
  return lines.join("");
}

/* --- Gestures ---
 * `store` is dropbox.js: read(path) gives {bytes, rev} or null, and
 * write(path, bytes, rev) throws "conflict" when the file has changed since. */

const pathOf = (year) => `/journal-${year}.csv`;

async function readYear(store, year) {
  const file = await store.read(pathOf(year));
  const data = file ? fromBytes(file.bytes) : null;
  const { slices, bad } = parse(data ?? "");
  const mark = (item) => ({ ...item, year });
  return { year, data, rev: file?.rev ?? null, slices: slices.map(mark), bad: bad.map(mark) };
}

// ponytail: this year and the last one only; a timer left open for longer is seen on the Mac.
export async function readAll(store, now) {
  const year = Number(now.slice(0, 4));
  const [registry, ...years] = await Promise.all([
    store.read("/dossiers.json"), ...[year - 1, year].map((y) => readYear(store, String(y).padStart(4, "0")))]);
  return {
    found: Boolean(registry), // false when the Dropbox folder does not hold the data yet
    dossiers: registry ? parseDossiers(fromBytes(registry.bytes)) : [],
    years,
    slices: years.flatMap((y) => y.slices),
    bad: years.flatMap((y) => y.bad),
  };
}

// Someone else wrote in between: read everything again, then check and write again.
async function retry(gesture) {
  for (let left = TRIES - 1; ; left -= 1) {
    try {
      return await gesture();
    } catch (error) {
      if (error.code !== "conflict" || !left) throw error;
    }
  }
}

export function start(store, client, dossier, action, now) {
  const slice = {
    client: cleanLabel(client, "client"), dossier: cleanLabel(dossier, "dossier"), action: cleanLabel(action, "action"),
  };
  return retry(async () => {
    const all = await readAll(store, now);
    const found = all.dossiers.find((d) => d.client === slice.client && d.dossier === slice.dossier);
    if (!found) throw new RuleError("dossier_unknown", { client: slice.client, dossier: slice.dossier });
    if (!found.active) throw new RuleError("dossier_closed", { client: slice.client, dossier: slice.dossier });
    // Parallel tasks are started on the Mac.
    if (all.slices.some((s) => !s.end)) throw new RuleError("timer_busy");
    const year = all.years.at(-1);
    const text = lineOf(slice, { day: dayOf(now), start: timeOf(now) });
    await store.write(pathOf(year.year), toBytes(append(year.data, [text])), year.rev);
  });
}

// `end` is the real end of a timer left open; without it, the timer stops now.
export function stop(store, slice, now, end = null) {
  if (end && end > now) throw new RuleError("end_in_future");
  const start = `${slice.day}T${slice.start}`;
  // The clock may go back (daylight saving): never end before the start.
  const pieces = splitAtMidnight(start, end ?? (now > start ? now : start));
  return retry(async () => {
    const file = await readYear(store, slice.day.slice(0, 4));
    const open = file.slices.find((s) => !s.end
      && ["client", "dossier", "action", "day", "start"].every((k) => s[k] === slice[k]));
    if (!open) throw new RuleError("slice_gone", { action: slice.action });
    const texts = (year) => pieces.filter((p) => p.day.startsWith(year)).map((p) => lineOf(open, p));
    // Other years first: an interruption then leaves a visible duplicate instead of losing time.
    const others = [...new Set(pieces.map((p) => p.day.slice(0, 4)))].filter((y) => y !== file.year);
    for (const year of others.reverse()) {
      const other = await readYear(store, year);
      const known = linesOf(other.data ?? "").map((raw) => raw.replace(/[\r\n]+$/, ""));
      const missing = texts(year).filter((text) => !known.includes(text)); // already there on a second try
      if (missing.length) await store.write(pathOf(year), toBytes(append(other.data, missing)), other.rev);
    }
    await store.write(pathOf(file.year), toBytes(substitute(file.data, open.number, texts(file.year))), file.rev);
  });
}
