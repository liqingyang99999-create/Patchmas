# Patchmas

## [Open the Live Demo →](https://patchmas.pages.dev/)

**Tap the heart on the sweater.** Would you ship Click 8.5.1 on Python 3.9? The release note looks routine. Both files on PyPI require 3.10.

Patchmas is a personal release watcher that runs on a **Fly.io Sprite**. It reads public releases through the **official GitHub connector** and turns each one into a patch on a Christmas sweater. It checks Python requirements, remembers what you reviewed and shows the diff if a note changes.

**No sign-in or setup.** This browser replay uses archived data. [View the recorded Sprite run →](https://patchmas.pages.dev/run)

[![Open the Patchmas demo. Six patches represent releases of HTTPX, Flask and Click. The heart opens Click 8.5.1.](docs/patchmas.png)](https://patchmas.pages.dev/)

*The screenshot shows the local replay. Click it to open the browser demo.*

## A one-minute walkthrough

1. **Can I use this release on Python 3.9?** Open the heart for **Click 8.5.1**. Compare the wheel and source archive, then choose **Try 3.10**. At 3.9, **3 of 6** releases need a newer Python. At 3.10, **all 6** meet the file minimum. The preview leaves your profile and other alerts unchanged.
2. **What if a note changes after I review it?** Choose **End preview** → **Inbox** → **Review HTTPX**. Find `FunctionAuth` in 0.29.0 and choose **Mark reviewed**. Now select **Replay edit**. A line about Python 3.10 appears under the same tag. Open **Activity** to see why the review reopened.

The Python agent precomputed the demo results from [real excerpts](docs/SOURCES.md). **Replay edit** reveals an existing HTTPX line later to simulate a change. Decisions stay in your browser. The demo makes no live Sprite requests. To start over, choose **Activity** → **Reset replay** → **Restart replay**.

## What ran on Fly.io

On 28 December 2026 a private Sprite read public releases for HTTPX, Flask and Click. The GitHub connector supplied the release notes. The [12 PyPI file records](docs/LABELS.md) came from a separate snapshot taken on 26 December.

| Check | Observed result |
| --- | --- |
| [GitHub connector](https://patchmas.pages.dev/run) | All six requests returned HTTP 200. Open a release to inspect its note fingerprint and two file records. |
| [Two scans](https://patchmas.pages.dev/run#history) | A fresh agent in the same process reopened the SQLite database. All six notes were unchanged. HTTPX stayed reviewed. |
| [What the file check caught](docs/SPRITE.md#what-the-merged-inbox-caught) | In a later run, the full Click 8.5.1 note triggered no rule. Patchmas flagged it for Python 3.9 after checking [both files](https://patchmas.pages.dev/labels#en/4). |

Neither live run observed an upstream edit. Patchmas generated the [run receipt](patchmas/static/run.json) and [follow-up record](docs/sprite-check.json). Both are redacted and unsigned. The [Sprite guide](docs/SPRITE.md) explains how to reproduce the checks.

## Run locally

Use **Python 3.10+** with SQLite and a modern browser. The **3.9** you see in the inbox is the target version for the sample project. The offline replay needs no package install, API key or account.

From the repository root, run the command below or double-click [start.cmd](start.cmd) on Windows.

```sh
python -B -m patchmas --open --port 0
```

The server listens on loopback and opens a browser tab. Press Ctrl+C to stop it.

### Choose a source

| Mode | How to run |
| --- | --- |
| `demo` | Default offline replay. Only external source links leave the app. |
| `public` | `python -B -m patchmas --source public --approved-public-read --once` reads GitHub anonymously. Replace `--once` with `--open` for the UI. |
| `sprite` | Follow the [private setup](docs/SPRITE.md). Each scan verifies the pinned GitHub connector inside Sprites 2 and stops if discovery fails. |

A three-project scan normally makes six GET requests and can use up to twelve. Check [GitHub rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) before repeated reads. The UI scans on request. The optional [foreground watch](docs/WATCH.md) runs a bounded number of scans on a Sprite and can incur charges. It installs no background job.

### How the agent decides

- **Collect.** In live mode, select up to three of eight public repositories in **My stack**. Patchmas verifies each repository and keeps up to two supported stable releases from its first ten [GitHub release results](https://docs.github.com/en/rest/releases/releases).
- **Compare.** The agent tracks the tag, release ID, publication time and normalized note fingerprint. It rechecks changed or missing releases by ID. A missing list entry alone cannot prove deletion. A failed scan leaves the prior inbox intact.
- **Prioritize.** Local rules flag English runtime requirements, watched terms, security cues and sparse notes. The file check covers [six archived versions](docs/LABELS.md). Unmatched releases stay visible for manual review. The [follow-up CLI](docs/FOLLOWUP.md) previews eligible PyPI reads offline and requires separate approval to fetch new evidence.
- **Remember.** Each source has its own SQLite database with up to 36 snapshots and 80 recent events. Removing a project drops its snapshots from the active archive. Concurrent updates invalidate stale review actions.

The rules need no model service. They can miss unusual wording or releases outside the scan window. A file minimum alone cannot establish compatibility or safety. Patchmas never installs packages or executes release notes.

### Verify offline

```sh
python -B -m unittest discover -s tests -v
python -B -m patchmas --once
python -B -m patchmas --audit
python -B -m patchmas.labels --runtime 3.9
```

The `--once` command creates or updates the demo archive. The audit recomputes SHA-256 fingerprints and checks snapshot consistency. Add `--source sprite` or `--source public` to `--audit` to check an existing archive without contacting the provider.

Keep `.patchmas/` and any custom `--state-dir` private. **Download brief** and **JSON receipt** can include quoted contact details, review decisions and stack preferences. Inspect exports before sharing.

[Sources, credits and licenses](docs/SOURCES.md)
