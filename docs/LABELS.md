# What the package files say

**Why did Click 8.5.1 make the review queue?** Its archived release note triggered no urgent text cue for the sample Python 3.9 profile. Its wheel and source archive both require 3.10+. Patchmas checks the saved file requirements alongside the note and raises the priority of this release.

HTTPX 0.29.0 illustrates a different problem. The [versioned PyPI description](https://pypi.org/project/httpx/0.29.0/) said 3.9+. The [release metadata and both file records](https://pypi.org/pypi/httpx/0.29.0/json) gave 3.10+. The [GitHub release](https://github.com/encode/httpx/releases/tag/0.29.0) and [versioned project configuration](https://github.com/encode/httpx/blob/0.29.0/pyproject.toml) also indicate 3.10+. The replay reveals that existing line later to demonstrate how a review reopens. The timing is fictional.

## Inspect the six examples

Open **Check Python requirements** (`/labels`) below the inbox. The page reads the active selection once at startup. Reload it after changing **My stack**. If a live selection includes unmatched releases, **Try the six examples** opens the archived set.

1. Start with the default Python 3.9 profile. Three of six releases require a newer interpreter.
2. Choose **Try 3.10**. All six now meet the declared lower bound. Dependencies, wheel tags and platform support remain untested.
3. Choose **Restore 3.9**. Inspect a release's file names, public release ID, timestamps and fingerprints. Source links open external sites.

In the inbox and on this page, previewing a runtime changes only the file comparison. Saving an actual runtime change in **My stack** can reopen a review, including when a quiet note crosses a file threshold. **Activity** attributes that decision to the profile change. The source fingerprint stays the same.

## Compare an export

| File | Where it comes from | What it contains |
| --- | --- | --- |
| **JSON receipt** | Inbox | The active release evidence and preferences. Use **Open receipt** on `/labels` to compare this file in browser memory. |
| **Save checks** | `/labels` | A compact report for the selected Python version. It omits quotes, other preferences and unmatched names. |
| **Download JSON** | `/run` | The [historical Sprite test](SPRITE.md) with redacted operational details. |

Only the inbox receipt can be imported. The file stays on this machine. Import a single UTF-8 JSON file of at most 1,500,000 bytes. The browser and command line reject repeated object keys, including escaped variants. Two release entries with the same key are a separate case. Both entries are held. While reading a new file or after a failed import, the browser hides the previous check, disables saving and prints only the import status. Select another file or restore the opening view to start again.

## Evidence and refusal rules

| Record | Python minimum | Description minimum extracted | Python 3.9 |
| --- | --- | --- | --- |
| [HTTPX 0.29.0](https://pypi.org/pypi/httpx/0.29.0/json) | 3.10 | 3.9 | Below |
| [HTTPX 0.28.1](https://pypi.org/pypi/httpx/0.28.1/json) | 3.8 | 3.8 | Meets |
| [Flask 3.1.3](https://pypi.org/pypi/flask/3.1.3/json) | 3.9 | No simple sentence extracted | Meets |
| [Flask 3.1.2](https://pypi.org/pypi/flask/3.1.2/json) | 3.9 | No simple sentence extracted | Meets |
| [Click 8.5.1](https://pypi.org/pypi/click/8.5.1/json) | 3.10 | No simple sentence extracted | Below |
| [Click 8.5.0](https://pypi.org/pypi/click/8.5.0/json) | 3.10 | No simple sentence extracted | Below |

- The [catalog](../patchmas/data/labels.json) records six matching GitHub identities from anonymous public reads on 26 December 2026 at 14:50:47 UTC, checked at 15:15:48 UTC. PyPI metadata was captured separately at 19:26:35–38 UTC. A later GitHub refresh encountered an anonymous rate limit. Its response did not replace the original evidence. The [Sprite run](SPRITE.md) followed on 28 December.
- Each eligible record must agree on repository, tag, publication time, release ID, canonical URL, content fingerprint and availability. The replay accepts the registered short excerpts only. The two live modes need the saved full-note digest. The mode printed on an imported receipt is a declaration. A digest check alone cannot authenticate a receipt. A missing identity field, repeated release entry, unmatched release or changed note is held for review. Up to 36 entries and 1.5 MB per file are accepted.
- GitHub uses the application's normalized note fingerprint. The PyPI fingerprint covers the original response bytes, while the comparison retains a small public metadata subset. The project description parser recognizes only a single self-named sentence of the form “Package requires Python 3.x+.” Missing extractions say nothing about other descriptions or languages.
- A release and its files must agree on a single simple lower bound. A missing or yanked record, complex constraint, inconsistent spelling or a changed catalog stops that check. The parser intentionally handles only these six captured versions. Consult [Requires-Python](https://packaging.python.org/en/latest/specifications/core-metadata/#requires-python) and the [PyPI JSON API](https://docs.pypi.org/api/json/) for the full semantics. The metadata listed by PyPI comes from the publisher. No distribution was downloaded, opened or installed to test the claims.

## Reading the note alongside the files

With Python 3.9 selected, these example sentences lead to different decisions.

| Example from a note | Decision |
| --- | --- |
| Minimum Python version bumped from 3.9 to 3.10. | Read the new minimum as 3.10. |
| Python 3.9 is no longer supported. | Flag the selected version. A withdrawal alone gives no replacement minimum. |
| This optional feature requires Python 3.11. | Ask you to check whether you use the feature. |
| The CLI requires Python 3.10. The worker requires Python 3.12. | Preserve both requirements for review. Check which component you run. |
| Requires Python 3.10.4. | Ask for a patch-level check, since the saved profile stores only major and minor versions. |
| `Requires-Python: >=3.10, <3.13` | Flag the full range for manual review even when the configured version meets the lower bound. |
| Next release will require Python 3.12. | Keep the plan separate from a current project requirement. |
| Added Python 3.12 support. | Keep quiet unless a watched term or another rule applies. |

The reader handles common English version cues, inline Markdown and some continuation lines. It can miss qualifiers in folded text or confuse unrelated package versions. A file minimum can coexist with a stricter requirement or exclusion in the notes. Inspect both before upgrading.

## Local checks and optional public refresh

Run from the repository root. Python 3.10+ and the standard library suffice.

```sh
python -B -m patchmas.labels --runtime 3.9
python -B -m patchmas.labels --receipt patchmas-receipt.json --runtime 3.10
python -B -m unittest discover -s tests -p test_labels.py -v
```

Only if a fresh public PyPI comparison is intended, run `python -B -m patchmas.labels --live` from an ordinary local source checkout. It requests only the six fixed metadata URLs without credentials, rejects redirects and cannot be combined with a receipt. It compares the normalized fields, never rewrites the snapshot and exits nonzero on differences or errors. This command is independent of the GitHub connector. It cannot establish the state of the upstream notes. No scheduled refresh is installed.

