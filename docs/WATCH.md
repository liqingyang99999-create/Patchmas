# Watch for changes on a Sprite

Use this optional foreground command to check the same releases while you work. Staying awake on a Sprite can consume credit and incur charges, including time spent waiting. For the contest demo, use one manual scan as described in [the Sprite guide](SPRITE.md). The archived two-scan test and the offline replay are independent of this command.

## Start a short watch

Run in your private Linux Sprite with the approved public-only GitHub connector. Set `PATCHMAS_CONNECTOR_ID` privately in the process environment. Keep it out of your shell history, source tree, screenshots and exports. Check the allowed repositories and paths before running.

```sh
python3 -B -m patchmas.watch --approved-public-read --checks 3 --interval 60
```

The first scan starts immediately. Each later scan starts 60 seconds after the preceding scan finishes. There is no final wait. Ctrl+C stops the watch. It starts no background service, schedules no future jobs and opens no listening port.

- Choose 1–12 checks and a 30–300 second interval. The default interval is 60 seconds.
- The sum of the waits may not exceed 600 seconds. A separate 15-minute Linux timer covers all scans and waits. A watch can finish with fewer checks than requested.
- The current three-project profile normally uses six GitHub reads per scan. Changed or missing releases can require additional checks by release ID.
- The watch uses the Sprite inbox in `.patchmas/sprite.sqlite3`. If the review UI uses a different directory, supply the same `--state-dir` to both commands. The active profile and decisions carry over between runs. Refresh the inbox to see newly committed results.

## Read an alert

Standard output contains only release changes. A first scan introduces the releases present in its window. If a later scan confirms a revision to a reviewed note, an alert might look like this.

```text
2026-12-28T15:00:00Z | REOPENED | HTTPX 0.29.0 | urgent
```

| Signal | What to check |
| --- | --- |
| NEW | The release entered the watch window with no matching snapshot in the retained archive. |
| CHANGED | The note, publication time or release ID changed before review. |
| REOPENED | The evidence behind a previous review changed. Open the comparison in Patchmas. |
| UNVERIFIED | A previous release could not be verified. Its absence alone does not establish deletion. |
| RETURNED | An unverified release reappeared in the feed. |

The final column uses the inbox priority, including the file requirement check. A persistent warning or previously reported revision stays quiet on unchanged scans. The archive retains up to 36 snapshots. Alerts refer to committed changes and are not a guaranteed delivery queue. Check Activity if the terminal closed mid-run.

Progress goes to standard error. On a connector, archive or storage failure the command stops without retries. A review committed in another session wins over a concurrent scan. Inspect the last saved state before restarting. The offline audit makes no network requests.

```sh
python3 -B -m patchmas --source sprite --audit
```

Exit codes are 0 for a completed run, 1 for a stopped or failed run, 2 for invalid setup or options, and 130 for interruption.
