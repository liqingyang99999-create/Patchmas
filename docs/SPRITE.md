# The private Sprite run

Open **Sprite run** (`/run`) in any Patchmas session. The page reads the bundled [run receipt](../patchmas/static/run.json) and [release catalog](../patchmas/data/labels.json) locally. You can inspect it offline without a Fly.io account or a running Sprite.

## What happened on 28 December 2026

A private Fly.io Sprite used the official GitHub connector for public reads of `pallets/click`, `pallets/flask` and `encode/httpx`. The connection check and the persistence test were separate operations.

| Time (UTC) | Operation | Observed result |
| --- | --- | --- |
| 06:53:13 | Connector check | Six GETs, six HTTP 200 responses, empty OAuth scope headers. |
| 06:55:49 | First scan | Six GETs found six new releases. |
| Between scans | Review | HTTPX 0.29.0 was marked reviewed. A fresh agent reopened the SQLite database in the same process. |
| 06:55:51 | Second scan | Six GETs, six unchanged releases, zero reopened. The decision survived. |
| Afterward | Offline audit | All six saved snapshots passed the local consistency checks. |

**Releases** shows each public tag and note fingerprint. Open a row to inspect the full SHA-256 value and the two file requirements. The page checks the bundled receipt digest and matches the repository, tag, publication time and full-note digest against a catalog entry with two file records. Patchmas normalizes line breaks to LF, trims surrounding whitespace and hashes the UTF-8 release body. The PyPI metadata came from a separate [26 December snapshot](LABELS.md). No PyPI credentials or GitHub write access were needed.

**Two scans** (`/run#history`) shows the saved review. The test covered persistence across agent instances in one process. It did not restart the VM or observe an upstream edit. The simulated edit belongs to the offline inbox. The optional [watch command](WATCH.md) runs separately.

**Download JSON** saves a redacted, project-generated account of that run. The digest check establishes local consistency only. The file carries no provider signature, credentials or connector ID. To compare your own inbox in `/labels`, use **JSON receipt** on the main page.

## What the merged inbox caught

The [second private run](sprite-check.json) at 07:08:50 and 07:08:52 UTC used the updated decision logic on the same three projects. Each scan made six GitHub requests. The file requirements came from the local PyPI archive. The updated agent passed the 133 Python tests included in that temporary run. This number applies to that build only.

| Release | Full GitHub note under the saved rules | Python minimum on both files | Saved Python 3.9 |
| --- | --- | --- | --- |
| Click 8.5.1 | Quiet | 3.10 | Below minimum |
| Click 8.5.0 | Priority | 3.10 | Below minimum |
| HTTPX 0.29.0 | Priority | 3.10 | Below minimum |
| HTTPX 0.28.1 | Quiet | 3.8 | Meets minimum |
| Flask 3.1.3 | Priority | 3.9 | Meets minimum |
| Flask 3.1.2 | Quiet | 3.9 | Meets minimum |

The file check surfaced **Click 8.5.1**. The full note alone triggered no rule. Both the wheel and the source archive exclude Python 3.9. In the 3.10 preview the three file warnings clear, while the saved target remains 3.9. A file minimum tells you nothing about other compatibility or security issues.

For the interactive replay we use shorter excerpts. The HTTPX replay initially withholds an existing line to simulate a subsequent edit. Its initial note status can therefore differ from the recorded full note. Neither live session observed a GitHub edit.

Run `python -B -m unittest discover -s tests -p test_receipts.py -v` to check the saved run records against the catalog and each other offline. These tests cannot certify the source of the receipts.

## Reproduce a private scan

### 1. Check cost and access

Use an authorized test account and a private Sprites 2 instance. Review available credit and [Fly.io billing](https://docs.fly.io/about/free-plan) first. Compute and waiting time can consume credit or incur charges. Patchmas does not provision resources. One manual scan suffices to demonstrate the connector.

- **Limit access.** Disable **Allow all sprites**. The [name rule](https://docs.fly.io/sprites/concepts/connectors) matches prefixes. Narrow the selection with a dedicated label and check that **Authorized Sprites** lists only the intended instance. Recheck after name or label changes.
- **Check scopes.** The recorded run used **Public data only**. Review the [connector authorization settings](https://docs.fly.io/sprites/api/2026-12-01/connectors/authorize-an-oauth-connector) before granting access. If the default asks for broader scopes, stop. Where supported, request an explicitly empty scope list (`scopes=`) and verify the actual consent screen. Both [`public_repo` and `repo`](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps) can grant write access.
- **Restrict routes.** Where supported, restrict the connector to GET requests for the selected public repositories. Patchmas uses `/repos/{owner}/{repo}`, `/repos/{owner}/{repo}/releases?per_page=10` and, for rechecks, `/repos/{owner}/{repo}/releases/{numeric_id}`. Keep any changes in **My stack** within the permitted set.

### 2. Check the connector inside the Sprite

Copy only the reviewed source tree to a clean directory. Exclude saved archives, logs, credentials and profiles. Use Python 3.10+ with SQLite.

```sh
python3 --version
python3 -B -m unittest discover -s tests -v
sprite-env connectors find github
```

Inspect discovery privately. Proceed only if `match` is `connected` and the identity is correct. The expected gateway starts with `http://sprite.internal/v1/gateway/github/` and ends with the private connection ID. Keep the complete URL and discovery output out of recordings and logs.

Set `PATCHMAS_CONNECTOR_ID` to that final ID using the private session's environment controls. Patchmas compares it with a fresh discovery on every scan. The app supplies no GitHub token or authorization header. It rejects redirects and stops if the gateway check fails. There is no anonymous fallback.

### 3. Read and audit

```sh
python3 -B -m patchmas --source sprite --approved-public-read --once
python3 -B -m patchmas --source sprite --audit
```

Check the reported source, tags and fingerprints. The audit reads only the local archive. Public releases may have changed since the recorded run. Unmatched notes require manual verification. For newly published versions of the three supported projects, see the optional [follow-up check](FOLLOWUP.md).

For an interactive test, start the UI inside the Sprite using the same working directory.

```sh
python3 -B -m patchmas --source sprite --approved-public-read --port 8539
```

Use [private SSH forwarding](https://docs.fly.io/sprites/sprites-2/ssh) to forward local port 8539 to the Sprite's loopback port 8539. Keep both ports identical for host validation. Open `http://127.0.0.1:8539/` locally. Mark a note reviewed, restart the app with the same archive and check whether an unchanged release stays reviewed. **Check again** requests another scan. Each check uses live GitHub reads.

### 4. Close the session

Record the time, source mode, request count and observed tags. Keep account names, organization identifiers, terminal history, connector metadata and raw responses private. Review exported text for personal information. Stop the process, close the tunnel, unset the private ID and check usage. These commands leave the Sprite and connector in place.

If discovery or permission settings differ, consult [Find and use connectors on Sprites 2](https://docs.fly.io/sprites/sprites-2/connectors) before changing any host, scope or route checks.

