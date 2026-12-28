<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.png">
    <img src="docs/assets/logo-light.png" alt="OpenTKeeper" width="420">
  </picture>
</p>

<p align="center"><strong>The time spent for each client, from the timer to the time sheet.</strong></p>

<p align="center">
OpenTKeeper is a desktop time tracker for macOS. It measures the time spent per client project and per action, keeps it in text files you can open without it, and turns it into Excel time sheets in your own template. If you use more than one Mac, say a laptop and a desktop, you can keep them in sync through Dropbox, with no account to create and no server to set up. And from an iPhone, you can start and stop the timer.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-18181b?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-18181b?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/macOS-Apple%20Silicon-18181b?style=flat-square&logo=apple&logoColor=white" alt="macOS, Apple Silicon">
  <a href="https://github.com/nj376/opentkeeper/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/nj376/opentkeeper/tests.yml?style=flat-square&label=tests" alt="Tests"></a>
  <a href="https://github.com/nj376/opentkeeper/releases"><img src="https://img.shields.io/github/v/release/nj376/opentkeeper?style=flat-square&color=18181b" alt="Latest release"></a>
</p>

<p align="center">
  <a href="#get-started">Get started</a> ·
  <a href="#track-without-thinking-about-it">Features</a> ·
  <a href="#the-journal">The journal</a> ·
  <a href="#the-excel-template">The Excel template</a> ·
  <a href="#updates">Updates</a> ·
  <a href="#how-it-works">How it works</a>
</p>

<p align="center"><strong>English</strong> | <a href="README.fr.md">Français</a></p>

<p align="center">
  <img src="docs/assets/timer.png" alt="The Timer screen, with a parallel task" width="100%">
</p>

<p align="center"><em>A project, an action, Start.</em></p>

---

## What is OpenTKeeper?

When you work for several clients, the hours scatter: a call here, an hour of development there, a build running in the background. At the end of the month you have to rebuild all of it from memory, project by project, before you can send an invoice.

OpenTKeeper keeps that count as you go. You choose a project, type what you are doing, and press Start. At the end of the month, each action is filed under a tag and the time sheet comes out in Excel, with your logo.

It was written for **macOS** and tested on an Apple Silicon Mac (macOS 26). Intel Macs have not been tested. Windows and Linux are not supported. The interface is available in English and French.

## Track without thinking about it.

*A timer that stays out of the way.*

<p align="center"><img src="docs/assets/mini.png" alt="Mini mode" width="360"></p>

- **Start, Pause, Stop →** a single main timer, with the actions already used on the project suggested as you type.
- **Parallel tasks →** a build or an export can run next to your main work. Both are counted in full.
- **Mini mode →** a small window that can stay on top of the others.
- **Timer left open →** if you forgot to stop, or left the other Mac running, OpenTKeeper asks what to do instead of guessing.

## Start the timer from your iPhone.

*The same journal, in your pocket.*

<p align="center"><img src="docs/assets/phone.png" alt="The phone version, ready then running" width="560"></p>

- **Start and Stop →** choose a project and an action, or start one of today's slices again. Stop also ends a timer started on a Mac.
- **Forgotten timer →** if it dates from another day, the page asks for the real end time.
- **Without network →** the page opens and shows the last reading. Starting and stopping need a network.
- **The rest on the Mac →** corrections, parallel tasks, closing and time sheets.

It is a web page to add to the Home Screen, not an App Store application. It needs [a setup](#on-an-iphone), once.

## Correct what needs correcting.

*Every slice of time stays visible and editable.*

<img src="docs/assets/journal.png" alt="The Journal screen" width="100%">

- **Manual entry →** add a slice you forgot, or fix its times, project or action.
- **Unreadable lines →** reported with their line number, never modified nor deleted behind your back.
- **Past midnight →** a slice that crosses midnight is cut into two lines, one per day.

## See your workload.

*The whole year on a single map, one square per day.*

<img src="docs/assets/activity.png" alt="The Activity screen" width="100%">

- **At a glance →** the darker the square, the heavier the day. A red dot marks 8 h or more.
- **By client and by project →** click a line to see its map, then its projects and its actions.
- **Down to the slice →** click a day for its details, then open it in the Journal.

## Close a project cleanly.

*From creation to the last time sheet.*

<img src="docs/assets/projects.png" alt="The Projects screen" width="100%">

- **Grouped by client →** each project shows its total over all years.
- **Closing →** stops the timers, generates the last time sheet, then removes the project from the timer. Its time stays in the journal and can still be exported, and **Reopen** puts the project back in the timer.
- **Forgotten hours →** time that no final time sheet covers is flagged.

## Bill the right total.

*One Excel file per project and per period.*

<img src="docs/assets/timesheet.png" alt="The Time sheets screen" width="100%">

- **Tags →** file each action under a tag once. The next time sheets remember it.
- **Exact time →** days and tags are counted to the minute. Only the grand total is rounded, up to the next full hour.
- **Your period →** last month, this month, or any dates.
- **Your file →** an existing time sheet is never replaced without asking.

<img src="docs/assets/customize.png" alt="The Customize the time sheet screen" width="100%">

- **Your layout →** logo, color, texts, action details, summary by tag, signature box. The preview follows every change.

## Get started

```bash
brew install pipx                                      # pipx, once
pipx install git+https://github.com/nj376/opentkeeper  # OpenTKeeper
opentkeeper                                            # launch the app
```

| Platform | Status | Note |
|---|---|---|
| macOS (Apple Silicon) | Supported | Tested on macOS 26. |
| macOS (Intel) | Untested | Feedback is welcome in the issues. |
| Windows, Linux | Not supported | |

### Your first run in three steps

**1. Choose the folder.** OpenTKeeper suggests `~/Dropbox/OpenTKeeper` if you have Dropbox. Any other folder works, without synchronization between Macs.

**2. Create a project.** A client and a project name, in the Projects screen.

**3. Press Start.** Go back to the Timer, type an action, and off you go.

### On a second Mac

Install OpenTKeeper, then choose the same Dropbox folder. Use one Mac at a time: working on both at once can create conflicted copies in Dropbox. OpenTKeeper reports them and leaves them out of the totals.

### On an iPhone

The phone version is a web page that talks directly to your Dropbox, with no server in between. Everyone publishes their own: the author's page is tied to their own Dropbox app. The setup needs a GitHub account and a Dropbox account.

**1. Copy the repository.** Fork OpenTKeeper. In **Settings**, **Pages**, choose **GitHub Actions** as the source. Your page will be at `https://YOUR-ACCOUNT.github.io/opentkeeper/`.

**2. Create a Dropbox app.** On [dropbox.com/developers/apps](https://www.dropbox.com/developers/apps), choose **Scoped access**, then **App folder**. In **Permissions**, tick `files.content.read` and `files.content.write`, then confirm with **Submit**. In **Settings**, add the address of your page to the **Redirect URIs**, with the final slash.

**3. Connect the two.** In your fork, write the **App key** in `mobile/config.js`. It is public. The **App secret** is not used: never put it in the repository. Then run the **mobile** workflow in the **Actions** tab.

**4. Connect the iPhone.** Open your page in Safari, tap **Share**, then **Add to Home Screen**. Open it from the Home Screen and connect to Dropbox there.

**5. Move your data.** Dropbox has created a folder named after your app, in `Dropbox/Apps` or its translated name. Quit OpenTKeeper on all your Macs, make a backup copy, move the content of your OpenTKeeper folder there, then choose this new location in the Settings of each Mac.

The page can only reach this folder, not the rest of your Dropbox. **Any other page published under the same `github.io` address could read the authorization kept in the phone**: if you publish others, give this one its own domain name. If you lose the phone, remove the access from the connected apps of your Dropbox account.

Tested on an iPhone. Android has not been tested.

### Requirements

macOS, Python 3.11 or later, and [pipx](https://pipx.pypa.io). Excel, or any application that opens `.xlsx` files, to read the time sheets.

## The journal

One text file per year, `journal-2026.csv`, one line per slice of time:

```
client;dossier;action;date;debut;fin
DUPONT;REFONTE SITE;CALL AVEC LE DSI;2026-12-01;09:00;10:00
DUPONT;REFONTE SITE;DEV;2026-12-01;10:15;12:35
DUPONT;REFONTE SITE;DEV;2026-12-21;14:00;
```

- Columns: client, project, action, date, start, end. The separator is a semicolon and the header stays in French.
- Labels are in capitals. Dates are written `YYYY-MM-DD`, times `HH:MM`.
- An empty end means the timer is running.
- You can edit the file by hand: OpenTKeeper reads it again before each change.

`dossiers.json` holds the projects and the periods already exported, `tags.json` the tags and the actions filed under them.

## The Excel template

In **Time sheets**, click **Customize**: logo, your details, color, font, texts, action details, summary by tag, signature box, date and duration formats. The preview follows every change. OpenTKeeper turns it into a `modele-timesheet.xlsx` file in your folder, shared by all your clients.

To go further, open that file in Excel and keep these markers where you want the values:

| Marker | Replaced by |
|---|---|
| `{{client}}`, `{{dossier}}` | Client and project |
| `{{periode_debut}}`, `{{periode_fin}}` | First and last day of the period |
| `{{jour}}` | The day. Everything from this row down to `{{total_jour}}` is repeated for each day worked. |
| `{{tag}}` | The tag. Its row is repeated for each tag of the day. |
| `{{duree}}` | Time for that day and that tag |
| `{{total_jour}}` | Total of the day, on its own row |
| `{{action}}`, `{{duree_action}}` | Optional, on the row after `{{tag}}`: each action of the tag and its time |
| `{{recap_tag}}`, `{{recap_duree}}` | Optional, below the days: each tag and its time over the period |
| `{{total_reel}}`, `{{total_facture}}` | Exact total, billed total |

Images placed in the sheet are kept. Text boxes, shapes, charts and header images are not: OpenTKeeper warns you if your template contains any. A template changed in Excel is never replaced without your agreement, and a copy of it is kept.

## Updates

OpenTKeeper asks GitHub for the latest version, at most once a day. It is an anonymous request, without any data from your journal, and you can turn it off in Settings. **Nothing installs by itself**: a banner shows the command to run.

```bash
pipx upgrade opentkeeper
```

## Documentation

| I want to... | Start here |
|---|---|
| Install OpenTKeeper | [Get started](#get-started) |
| Use it on two Macs | [On a second Mac](#on-a-second-mac) |
| Start the timer from my iPhone | [On an iPhone](#on-an-iphone) |
| Read or edit my data without the app | [The journal](#the-journal) |
| Put my logo on the time sheets | [The Excel template](#the-excel-template) |
| Find out how something works | The **Help** screen, or the **Help** button on each screen |
| Remove it | [Files and uninstalling](#files-and-uninstalling) |

## How it works

```
┌────────────────────────────── OpenTKeeper ───────────────────────────────┐
│                                                                          │
│  Interface   HTML, CSS, JavaScript  (macOS window through pywebview)     │
│      │                                                                   │
│      ▼                                                                   │
│  api.py      the bridge, no business rule                                │
│      │                                                                   │
│      ▼                                                                   │
│  core/       journal, timer, totals, tags, time sheets, updates          │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
       │                                  │
       ▼                                  ▼
┌───────────────────────── Dropbox / OpenTKeeper ──────────────────────────┐
│                                                                          │
│  journal-YYYY.csv                  2026/CLIENT/PROJECT/*.xlsx            │
│  dossiers.json, tags.json          modele-timesheet.xlsx                 │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
```

| Layer | Stack |
|---|---|
| Interface | HTML, CSS and JavaScript written by hand, no framework |
| Window | pywebview |
| Rules | Python, in `opentkeeper/core`, tested without the interface |
| Excel | openpyxl, Pillow |
| Phone | A web page, in `mobile/`, that talks to Dropbox. The tests compare its few rules with those of the Mac |
| Data | CSV and JSON files, no database |

To work on the code:

```bash
git clone https://github.com/nj376/opentkeeper
cd opentkeeper
python3 -m venv .venv
.venv/bin/pip install -e ".[test]"
.venv/bin/pytest
```

## Files and uninstalling

- Your data: the folder you chose, for example `~/Dropbox/OpenTKeeper`.
- Settings of this Mac (language, theme, text size, length of a day, folder): `~/Library/Application Support/OpenTKeeper/config.json`.

```bash
pipx uninstall opentkeeper   # your data and settings stay in place
```

## Why "OpenTKeeper"?

A timekeeper is the person who holds the stopwatch. The T stands for time, and Open for the code and for your files, which remain readable without it.

## License

OpenTKeeper is released under the [MIT License](LICENSE), (c) 2026 Philippe Buschini. It is provided "as is", without warranty. It is not affiliated with Dropbox or Microsoft.
