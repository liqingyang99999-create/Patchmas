# Patchmas

**Which releases need a second look before I ship?** Click 8.5.1 reads like a routine update. Both files on PyPI require Python 3.10 or later, and my app still runs on 3.9. Patchmas catches that mismatch even when the GitHub note gives me no warning.

This personal agent runs on a **Fly.io Sprite**. It reads public releases through the **GitHub connector**, checks them against archived PyPI file requirements and remembers what you reviewed.

Each patch on the sweater opens a release. Review it to stitch in a checkmark. If the evidence changes under the same tag, Patchmas reopens the decision and shows the difference.

![Patchmas release inbox with six selectable patches on a knitted sweater](docs/patchmas.png)

## Try it offline

Use Python 3.10+ with SQLite and a modern browser. Run from the repository root or double-click `start.cmd` on Windows. No package install, API key or account is needed.

```sh
python -B -m patchmas --open --port 0
```

The server listens on loopback. Ctrl+C stops it. The demo profile targets **Python 3.9** regardless of which interpreter runs Patchmas.

1. Open **Click 8.5.1** in the inbox. Compare the quiet release note with the wheel and source archive. Both files exclude Python 3.9.
2. Choose **Try 3.10**. The number of releases that exclude your Python version drops from **3 to 0**. **End preview** returns to Click. Choose **Inbox**. The saved profile still says 3.9.
3. Choose **Review HTTPX**. Find the watched term `FunctionAuth` in 0.29.0 and select **Mark reviewed**. The sweater gains a checkmark.
4. Choose **Replay edit**. A Python requirement appears in the note under the same tag. The review reopens. Inspect the changed line and the decision trail in **Activity**.

This replay uses [real excerpts](docs/SOURCES.md) and simulates the timing of the HTTPX edit. To start over, open **Activity** and choose **Reset replay**. This clears only the demo's settings, history and decisions.

## Inspect the Sprite run

Choose **Sprite run** (`/run`) to inspect the [redacted record](patchmas/static/run.json) from a private Fly.io Sprite on 28 December 2026. The official GitHub connector returned six successful responses in the connection check. Select a release to see its full-note fingerprint and inspect the two PyPI file records captured separately on 26 December.

**Two scans** (`/run#history`) shows the persistence test. A fresh agent read the same SQLite database. All six releases were unchanged, and HTTPX stayed reviewed. Both views use local records and work offline. The receipt is project-generated and unsigned. The [second private run](docs/SPRITE.md#what-the-merged-inbox-caught) shows which warning the agent added from the file metadata. The [Sprite guide](docs/SPRITE.md) explains how to reproduce the checks.

## How the agent decides

- **Collect.** In live mode, select up to three of eight public repositories in **My stack**. Patchmas verifies the canonical public repository, then keeps up to two supported stable releases from the first ten [GitHub release results](https://docs.github.com/en/rest/releases/releases) per project.
- **Compare.** Track the tag, release ID, publication time and normalized text fingerprint. Recheck changed or missing releases by ID. A missing page entry alone cannot establish deletion. A failed scan leaves the prior inbox intact.
- **Prioritize.** Local English rules flag runtime requirements, watched terms, security cues and sparse notes. The agent also checks [six archived PyPI versions](docs/LABELS.md). A file requirement above your saved version raises priority. Unmatched evidence stays visible for manual review. **Check Python requirements** (`/labels`) lets you inspect the file records or compare an exported receipt.
- **Remember.** Each source has its own SQLite database, with up to 36 snapshots and 80 recent events. Removing a project drops its snapshots from the active archive. Concurrent updates invalidate stale review actions.

These deterministic checks need no model service. They can miss unusual wording or releases outside the scan window. Meeting a file minimum alone cannot establish compatibility or safety. Patchmas never installs a package or executes a release note.

## Choose a source

| Source | How to run |
| --- | --- |
| `demo` | The default offline replay. Only external source links leave the app. |
| `public` | `python -B -m patchmas --source public --approved-public-read --once` uses anonymous GitHub requests. Replace `--once` with `--open` for the UI. |
| `sprite` | Follow the [private setup](docs/SPRITE.md). Each scan requires a pinned GitHub connector inside Sprites 2. Discovery failures stop the scan. |

A three-project scan normally uses six GETs and can use up to twelve. Check [GitHub rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) before repeated reads. The UI checks on request. An optional [foreground watch](docs/WATCH.md) runs a bounded number of scans on a Sprite and can incur charges. No background job is installed.

For new Click, Flask or HTTPX versions outside the six saved records, the [follow-up CLI](docs/FOLLOWUP.md) previews eligible URLs offline. A separate `--approved-public-read` flag enables direct PyPI reads. Its report leaves the inbox and archived records unchanged.

## Verify locally

```sh
python -B -m unittest discover -s tests -v
python -B -m patchmas --once
python -B -m patchmas --audit
python -B -m patchmas.labels --runtime 3.9
```

The tests run offline. Add `--source sprite` or `--source public` to `--audit` to check an existing archive without contacting the provider. The audit recomputes SHA-256 fingerprints and checks snapshot consistency.

Keep `.patchmas/` and any custom `--state-dir` private. **Download brief** and **JSON receipt** can include quoted contact details, review decisions and stack preferences. Inspect them before sharing. See [sources, credits and licenses](docs/SOURCES.md).
