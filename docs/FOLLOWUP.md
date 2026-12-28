# Check a release outside the six saved versions

When a new Click, Flask or HTTPX release appears in the inbox, its file minimum may be unresolved. This optional command checks the exact version against PyPI and prints a separate report. It leaves the six pinned records, database, review decisions and exported receipts unchanged.

## Preview the reads

Run from the project directory on the machine that holds your existing live scan. Choose `--source sprite` for a saved Sprite scan or `--source public` for a saved public scan. Both commands below are offline. Use only the one matching your source.

```sh
python -B -m patchmas.followup --source sprite
python -B -m patchmas.followup --source public
```

The default directory is `.patchmas`. If you selected another local directory for the inbox, add the same `--state-dir` to every command. The preview lists eligible release IDs and exact GitHub and PyPI URLs. Zero eligible releases means no requests are needed. A missing, inconsistent or demo database cannot be used.

## Check the listed files

If you approve public metadata reads, repeat the matching command with the full flag. For example, on the Sprite holding the scan, run the following.

```sh
python -B -m patchmas.followup --source sprite --approved-public-read
```

Each run reads the current database once. Avoid refreshing the inbox between preview and approval if you want the same release list. The source option selects the local database. Both modes send direct HTTPS GET requests to `pypi.org`. These reads are separate from the GitHub connector. PyPI sees the requester’s network address, package and version. The command sends no note text, credentials, preferences or decisions. Running a Sprite can consume credit.

## Read the result

Each report includes the saved GitHub release ID and URL, the PyPI JSON URL and the UTC check time. Resolved results list the distribution filenames and their declared `Requires-Python`.

| Result | Meaning |
| --- | --- |
| BELOW | The saved Python version is lower than the file minimum. Check the project in an isolated test environment before changing runtimes. |
| MEETS | The saved Python version meets this minimum. Platform, dependency and application compatibility remain unchecked. |
| MANUAL REVIEW | Evidence was unavailable, incomplete or inconsistent. When this appears alongside a file result, the detected project description conflicts with the files. Check both upstream sources. |

The comparison requires a wheel and a source distribution, at most 16 files, matching filenames and identical simple `>=3.x` declarations across the release and files. Any yanked file, ambiguous name or complex constraint leaves the minimum unresolved. Description checks recognize only the narrow wording covered by [the file checker](LABELS.md).

## Scope and limits

- Only available releases in the active window qualify, at most two per project. Tags must be three numeric ASCII components with no prefixes, suffixes or leading zeros. Each component has one to four digits.
- The six pinned tags stay excluded even if their text or identity changed. Investigate those changes in the inbox. Other projects and unavailable releases are skipped.
- Local checks cover release identity, normalized note hashes, saved history and scan metadata. A locally consistent archive cannot prove upstream authenticity. Use your own scan.
- The command makes at most six requests, with no redirects, proxies, retries or artifact downloads. Each response has a 2 MB limit and a nine-second socket timeout. It never installs packages or starts a background job.
- Exit code 0 means the preview or file comparison completed. A below-minimum result or description warning can still be present. Exit code 1 means at least one request failed or file comparison was unresolved. Exit code 2 means invalid setup or local state.

The offline checks use simulated responses and temporary databases.

```sh
python -B -m unittest discover -s tests -p test_followup.py
```
