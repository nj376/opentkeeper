"""The phone repeats a few rules of the core in JavaScript: both must agree.

The scripts run in the JavaScript engine that ships with macOS.
"""

import json
import re
import subprocess
from datetime import date, datetime
from pathlib import Path

import pytest

from opentkeeper.core import totals
from opentkeeper.core.journal import Journal
from opentkeeper.core.text import CoreError, clean_label

ROOT = Path(__file__).parent.parent
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
HEADER = b"client;dossier;action;date;debut;fin\n"
OPEN = "DUPONT;SITE;DEV;2026-12-21;14:00;\n".encode()
REGISTRY = json.dumps({"format": 1, "dossiers": [
    {"client": "Dupont", "nom": "Site", "etat": "actif", "timesheets": []},
    {"client": "DUPONT", "nom": "VIEUX", "etat": "cloture", "timesheets": []},
]}).encode()

PRELUDE = """
import * as J from "%s";
const input = %s;
// An in-memory Dropbox. `before` runs ahead of each write, as another device would.
const store = (files, before = () => {}) => {
  const revs = {}, writes = [];
  return { files, writes,
    change(path, data) { files[path] = data; revs[path] = (revs[path] ?? 0) + 1; },
    async read(path) {
      return path in files ? { bytes: J.toBytes(files[path]), rev: `r${revs[path] ?? 0}` } : null;
    },
    async write(path, bytes, rev) {
      before(this, path);
      const current = path in files ? `r${revs[path] ?? 0}` : null;
      if (current !== rev) throw Object.assign(new Error("conflict"), { code: "conflict" });
      this.change(path, J.fromBytes(bytes)); writes.push(path);
    } };
};
const caught = async (work) => { try { await work(); return null; } catch (e) { return e.code ?? String(e); } };
"""


def run(tmp_path, body, value=None):
    script = tmp_path / "script.mjs"
    prelude = PRELUDE % (ROOT / "mobile" / "journal.js", json.dumps(value))
    script.write_text(
        prelude + "const main = async () => {" + body + "};\n"
        "main().then((r) => print(JSON.stringify(r)), (e) => print(`${e}\\n${e.stack}`));",
        "utf-8",
    )
    done = subprocess.run([JSC, "-m", script], capture_output=True, text=True, timeout=30)
    try:
        return json.loads(done.stdout)
    except ValueError:
        pytest.fail(done.stdout + done.stderr)


def journal(tmp_path, files):
    root = tmp_path / "root"
    root.mkdir(exist_ok=True)
    for name, data in files.items():
        (root / name).write_bytes(data)
    return Journal(root)


def binary(files):
    return {f"/{name}": data.decode("latin-1") for name, data in files.items()}


def examples():
    return {p.name: p.read_bytes() for p in (ROOT / "docs" / "exemples").glob("*.csv")}


STRANGE = (
    b"\xef\xbb\xbfClient; dossier ;action;date;debut;fin\r\n"
    + " dupont ;Site;re\u0301union;2026-12-01;09:00;10:00\r\n".encode()
    + "a\u00a0;stra\u00dfe;\u0085x\u001f;2026-12-01; 09:00 ;10:00\n".encode()
    + "\ufeffA;B;C;2026-12-01;09:00;10:00\n".encode()
    + b"A;B;\xe9t\xe9;2026-12-01;09:00;10:00\n"
    + b"A;B;\xed\xa0\x80;2026-12-01;09:00;10:00\n"
    + b"\n  \t\n"
    + b"A;B;C;2026-02-30;09:00;10:00\n"
    + b"A;B;C;0000-01-01;09:00;10:00\n"
    + b"A;B;C;2026-13-01;09:00;10:00\n"
    + b"A;B;C;2028-02-29;09:00;10:00\n"
    + b"A;B;C;2026-12-01;9:00;10:00\n"
    + b"A;B;C;2026-12-01;09:00;24:00\n"
    + b"A;B;C;2026-12-01;11:00;10:00\n"
    + b"A;B;C;2026-12-01;10:00;10:00\n"
    + b"A;;C;2026-12-01;09:00;10:00\n"
    + b"A;B;C;2026-12-01;09:00\n"
    + b"A;B;C;D;2026-12-01;09:00;10:00\n"
    + b"A;B\rZ;C;2026-12-01;09:00;10:00\r\r\n"
    + b"A;B;C;2026-12-01;09:00;"
)


def test_same_reading(tmp_path):
    files = examples() | {"journal-2030.csv": STRANGE}
    snapshot = journal(tmp_path, files).read()
    expected = {name: {"slices": [], "bad": []} for name in binary(files)}
    for s in snapshot.slices:
        expected[f"/journal-{s.line.year}.csv"]["slices"].append([
            s.line.number, s.client, s.dossier, s.action, s.date.isoformat(),
            s.start.strftime("%H:%M"), s.end and s.end.strftime("%H:%M"),
        ])
    for b in snapshot.bad_lines:
        expected[f"/journal-{b.line.year}.csv"]["bad"].append([b.line.number, b.reason])
    assert run(tmp_path, """
        return Object.fromEntries(Object.entries(input).map(([name, data]) => {
          const { slices, bad } = J.parse(data);
          return [name, {
            slices: slices.map((s) => [s.number, s.client, s.dossier, s.action, s.day, s.start, s.end]),
            bad: bad.map((b) => [b.number, b.reason]) }];
        }));""", binary(files)) == expected
    assert len(expected["/journal-2030.csv"]["bad"]) > 9


def test_same_totals_and_recent_actions(tmp_path):
    files = examples()
    slices = journal(tmp_path, files).read().slices
    now = datetime(2026, 12, 23, 8, 15)
    days = ["2026-12-17", "2026-12-19", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
    expected = [
        [totals.total(slices, now, date.fromisoformat(d), date.fromisoformat(d)) for d in days],
        totals.recent_actions(slices, "DUPONT", "REFONTE SITE"),
        [totals.total(slices, now, date(2026, m, 1), min(date(2026, m, 30), now.date())) for m in (11, 12)],
    ]
    assert run(tmp_path, """
        const slices = Object.keys(input.files).sort().flatMap((n) => J.parse(input.files[n]).slices);
        return [input.days.map((d) => J.totalOn(slices, d, "2026-12-23T08:15")),
          J.recentActions(slices, "DUPONT", "REFONTE SITE"),
          ["2026-11", "2026-12"].map((m) => J.totalOn(slices, m, "2026-12-23T08:15"))];
        """, {"files": binary(files), "days": days}) == expected
    assert expected[0][3] == 23 * 60 + 59 and expected[2][1]


def test_day_strip(tmp_path):
    days = [[], [("10:00", "14:00")], [("06:30", "07:00")], [("09:00", "23:59")], [("00:00", "23:59")]]
    empty, usual, early, late, full = run(tmp_path, """
        return input.map((day) => J.dayStrip(day.map(([start, end]) => ({ start, end }))));""", days)
    assert empty == {"hours": [8, 12, 16, 20], "blocks": []}
    assert usual["blocks"][0] == {"left": pytest.approx(100 / 6), "width": pytest.approx(100 / 3)}
    assert early["hours"] == [6, 11, 16, 21]
    assert late["hours"] == [6, 12, 18, 24]
    assert full["hours"] == [0, 8, 16, 24] and full["blocks"][0]["left"] == 0


LABELS = [" réunion ", "re\u0301union", "", " \u00a0", "a;b", "a\nb", "a\u2028b", "straße", "\ufeffx"]


def test_same_labels(tmp_path):
    def python(label):
        try:
            return clean_label(label, "action")
        except CoreError as error:
            return [error.code]

    assert run(tmp_path, """
        return input.map((x) => { try { return J.cleanLabel(x, "action"); } catch (e) { return [e.code]; } });
        """, LABELS) == [python(label) for label in LABELS]


CRLF = (HEADER + OPEN).replace(b"\n", b"\r\n")
BROKEN = b"A;B;\xe9;x\n"


@pytest.mark.parametrize("before", [
    {}, {"journal-2026.csv": b""}, {"journal-2026.csv": HEADER}, {"journal-2026.csv": HEADER[:-1]},
    {"journal-2026.csv": CRLF.replace(b";14:00;", b";14:00;15:00") + BROKEN[:-1]},
])
def test_same_start(tmp_path, before):
    python = journal(tmp_path, before)
    python.add("dupont", "site", "été", datetime(2026, 12, 21, 9, 5, 59))
    assert run(tmp_path, """
        const s = store(input);
        await J.start(s, "dupont", "site", "été", "2026-12-21T09:05");
        return s.files;""", binary(before | {"dossiers.json": REGISTRY})) == binary(
        {p.name: p.read_bytes() for p in python.root.iterdir()} | {"dossiers.json": REGISTRY})


@pytest.mark.parametrize("end", [
    "2026-12-21T14:00", "2026-12-21T15:30", "2026-12-21T13:00", "2026-12-22T00:00",
    "2026-12-22T01:10", "2026-12-24T08:00", "2027-01-01T00:00", "2027-01-02T00:45",
])
@pytest.mark.parametrize("files", [
    {"journal-2026.csv": HEADER + BROKEN + OPEN + BROKEN},
    {"journal-2026.csv": CRLF},
    {"journal-2026.csv": HEADER + OPEN[:-1], "journal-2027.csv": HEADER[:-1]},
])
def test_same_stop(tmp_path, files, end):
    python = journal(tmp_path, files)
    [item] = [s for s in python.read().slices if s.is_open]
    python.close(item, max(datetime.fromisoformat(end), item.started_at))
    assert run(tmp_path, """
        const s = store(input.files);
        const [open] = J.parse(s.files["/journal-2026.csv"]).slices.filter((x) => !x.end);
        await J.stop(s, open, input.end);
        return s.files;""", {"files": binary(files), "end": end}) == binary(
        {p.name: p.read_bytes() for p in python.root.iterdir()})


def test_another_device_writes_in_between(tmp_path):
    other = "MARTIN;AUDIT;DEV;2026-12-21;08:00;09:00\n"
    files = binary({"journal-2026.csv": HEADER + OPEN, "dossiers.json": REGISTRY})
    result = run(tmp_path, """
        const path = "/journal-2026.csv";
        let times = 2;
        const s = store({ ...input.files }, (me) => {
          if (times-- > 0) me.change(path, me.files[path].replace("\\n", `\\n${input.other}`));
        });
        const [open] = J.parse(s.files[path]).slices;
        await J.stop(s, open, "2026-12-21T15:00");
        const stubborn = store({ ...input.files }, (me) => me.change(path, me.files[path]));
        return [s.files[path], await caught(() => J.stop(stubborn, open, "2026-12-21T15:00")),
          stubborn.files[path] === input.files[path]];
        """, {"files": files, "other": other})
    closed = OPEN.decode().replace(";14:00;", ";14:00;15:00")
    assert result == [HEADER.decode() + other * 2 + closed, "conflict", True]


def test_refusals_write_nothing(tmp_path):
    files = binary({"journal-2026.csv": HEADER + OPEN, "dossiers.json": REGISTRY})
    assert run(tmp_path, """
        const now = "2026-12-21T16:00", s = store({ ...input });
        const [open] = J.parse(s.files["/journal-2026.csv"]).slices;
        const idle = store({ "/dossiers.json": input["/dossiers.json"] });
        const damaged = store({ "/dossiers.json": "{" });
        const codes = [
          await caught(() => J.start(s, "DUPONT", "SITE", "X", now)),
          await caught(() => J.start(idle, "DUPONT", "VIEUX", "X", now)),
          await caught(() => J.start(idle, "DUPONT", "AUTRE", "X", now)),
          await caught(() => J.start(idle, "DUPONT", "SITE", " ", now)),
          await caught(() => J.start(damaged, "DUPONT", "SITE", "X", now)),
          await caught(() => J.stop(s, open, now, "2026-12-21T16:01")),
          await caught(() => J.stop(s, open, now, "2026-12-21T13:59")),
          await caught(() => J.stop(s, { ...open, start: "13:00" }, now)),
        ];
        return [codes, s.writes.length + idle.writes.length + damaged.writes.length];""", files) == [[
            "timer_busy", "dossier_closed", "dossier_unknown", "label_empty", "json_invalid",
            "end_in_future", "end_before_start", "slice_gone",
        ], 0]


def test_starting_while_the_mac_starts_is_refused(tmp_path):
    files = binary({"journal-2026.csv": HEADER, "dossiers.json": REGISTRY})
    assert run(tmp_path, """
        const path = "/journal-2026.csv";
        const s = store(input.files, (me) => me.change(path, me.files[path] + input.open));
        return [await caught(() => J.start(s, "DUPONT", "SITE", "X", "2026-12-21T16:00")), s.files[path]];
        """, {"files": files, "open": OPEN.decode()}) == ["timer_busy", (HEADER + OPEN).decode()]


def test_new_year_stop_interrupted_then_repeated(tmp_path):
    files = binary({"journal-2026.csv": HEADER + OPEN})
    first, last = run(tmp_path, """
        let cut = true;
        const s = store(input, (me, path) => {
          if (cut && path === "/journal-2026.csv") throw Object.assign(new Error(), { code: "offline" });
        });
        const [open] = J.parse(s.files["/journal-2026.csv"]).slices;
        const code = await caught(() => J.stop(s, open, "2027-01-01T00:45"));
        cut = false;
        await J.stop(s, open, "2027-01-01T00:45");
        return [code, s.files];""", files)
    assert first == "offline"
    assert last["/journal-2027.csv"] == HEADER.decode() + "DUPONT;SITE;DEV;2027-01-01;00:00;00:45\n"
    assert OPEN.decode() not in last["/journal-2026.csv"]


def test_translations():
    fr, en = (json.loads((ROOT / "mobile/i18n" / f).read_text("utf-8")) for f in ("fr.json", "en.json"))
    assert fr.keys() == en.keys()
    for key in fr:
        assert set(re.findall(r"{\w+}", fr[key])) == set(re.findall(r"{\w+}", en[key])), key
        assert "\u2014" not in fr[key] + en[key]
        assert not re.search(r"(?<!\u00a0)[:;?!»]|«(?!\u00a0)", fr[key]), key
    scripts = "".join((ROOT / "mobile" / f).read_text("utf-8") for f in ("app.js", "journal.js", "dropbox.js"))
    page = (ROOT / "mobile" / "index.html").read_text("utf-8")
    used = set(re.findall(r'data-i18n="([\w.]+)"', page)) | set(re.findall(r'"((?:%s)\.\w+)"' % "|".join(
        {k.split(".")[0] for k in fr if "." in k}), scripts))
    used |= {f"error.{c}" for c in re.findall(r'(?:Rule|Dropbox)Error\("(\w+)"', scripts)}
    assert used - {"error.conflict"} <= fr.keys()
