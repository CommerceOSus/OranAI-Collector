# ORAN AI — Schedule V2: DRAFT / HOLD

**Date:** 2026-11-22. **Repository:** `CommerceOSus/OranAI-Collector` (PRIVATE). **Original main:** `22659f81038752dbb313b74473f8563a60e6f2f6`.

## Goal and constraints

Cut unnecessary GitHub Actions starts and repeated external requests. Preserve `collector_canli.py`, `daily_opening.py`, `daily_results.py`, original CSVs, the main branch, existing output schemas, and rollback. This is an **offline-tested schedule candidate**; actual traffic and optimality are not verified.

## GitHub Free Quota Profile V3 (Europe/Istanbul, UTC+3)

**Single-core runtime:** all three workflows use `runs-on: ubuntu-slim` (1 vCPU, 5 GB RAM). These jobs run in GitHub-hosted unprivileged containers, not full VMs; runner compatibility has not yet been exercised in GitHub Actions.

| Task | Local schedule | UTC cron | Starts/day | Job timeout |
| --- | --- | --- | ---: | ---: |
| Collector | 01:17, 04:17, 07:17, 10:17, 12:17, 14:17, 16:17, 18:17, 20:17, 21:17, 22:17 | `17 1,4,7,9,11,13,15,17-19,22 * * *` | 11 | 4 min |
| Collector final pre-observation | 23:43 | `43 20 * * *` | 1 | 4 min |
| Opening observation | 23:59 | `59 20 * * 0-6` | 1 | 2 min |
| Results | 08:05, 12:05, 18:05 | `5 5 * * 0-6`, `5 9 * * 0-6`, `5 15 * * 0-6` | 3 | 5 min |

Notes: The table uses fixed UTC+3 offset, not an external clock service. Cron trigger timing is best effort: GitHub may delay or skip starts, especially near hour boundaries. The 23:43 collector and 23:59 observation remain separate jobs sharing a concurrency group; **the 16-minute gap does not guarantee that the collector data arrives before 23:59**. The 23:59 record is a *first-observed summary snapshot*, not an independently certified bookmaker opening price.

### Planned limits, not recorded consumption

- Original collector: **288 → 12 starts/day**, **95.83% fewer**. Full three-job system: **292 → 16 starts/day**, **94.52% fewer**.
- Collector nominally performs four GET calls/run (two dates × two checks): at most **48 nominal GET/day** if all 12 jobs reach this logic; may vary due to errors/retries.
- At timeout caps: daily ceiling `12×4 + 1×2 + 3×5 = 65 job-minutes`, 30-day **1,950 billed job-minutes** (rounding each job to whole minutes), hypothetical **USD 3.90** at GitHub `ubuntu-slim` **USD 0.002/min**. This is **a modeled upper bound for scheduled job executions only**, excluding reruns/manual dispatch, overages, other projects, services and future pricing changes.
- The GitHub Free included compute balance is **shared with other private projects**. A $12 aggregate included allowance is not a reservation for this repo. Paid overage rules, disabled spending and account billing must be verified with user account controls.
- A 31-day month projects `65×31×0.002 = USD 4.03` for scheduled maximum runtime, not actual bill.
- Removed unnecessary `pip install --upgrade pip` from collector/results workflows. Existing `requests` and actions setup remain.
- The chosen 12-check daily pattern and 180-minute maximum interval prioritize quota, not millisecond accuracy, full odds-change coverage or empirically measured efficiency.
- Retry result jobs remain three daily invocations; avoid claiming they skip execution upon already-complete results, because `daily_results.py` currently lacks a no-work runtime guard.

### Additional runtime gate

Verify `ubuntu-slim` supports each action and `requests` installation in real Actions, and that repository-size checkout and Python process complete within job timeouts. The Linux offline unittest only checks contract syntax and time math; it does not prove live runner compatibility.

## Data provenance and release HOLD

- `Ilk_*` fields = first **observed**, not certified initial bookmaker odds.
- `Son_PreMatch_*` = last **observed** pre-match, not independently certified official closing odds.
- `Kapanis_*` in `daily_results.py` are sourced from the results response; the field name is not proof of prematch provenance.
- Third-party Maçkolik endpoint is queried by current scripts. Personal use alone does not prove collection rights. Confirm permissions and unresolved security negative tests **before merge or dispatch**.
- Confirm private GitHub Actions budget, rate limits and data licensing. No production or Windows test executed.
- Turkish UTC+3 local time assumptions should be revisited if timezone rules change.

## Test, monitoring and rollback

Offline: `python -m unittest discover -s tests -p 'test_schedule_v2.py' -v`. This checks cron structure, 16 starts/day, 1-core runner labels, timeout caps, fixed UTC+3 conversion, weekly overlap, maximum gap and basic workflow contracts. Not a live GitHub Actions run.

Once separately authorized and accepted, monitor scheduled versus actual runs, failure and retry counts, runtime minutes, external request totals, new CSV row counts, freshness and budget before further tuning.

**Rollback:** revert only this Draft PR's commits or restore the exact original workflow contents from main pin `22659f81038752dbb313b74473f8563a60e6f2f6`. Never force-push, delete original CSVs or reset unrelated work. The Draft PR does not activate a new production schedule.

## Node.js 24 warning mitigation — 2026-11-22

Screenshot of offline run `45012053094` showed SUCCESS but a deprecation warning for `actions/checkout@v4` and `actions/setup-python@v5` targeting Node.js 20.
- Pinned official `actions/checkout` **v7.0.1** at `3d3c42e5aac5ba805825da76410c181273ba90b1` (Node.js 24).
- Pinned official `actions/setup-python` **v7.1.0** at `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` (Node.js 24).
- This applies to all four workflows, including PR-only offline CI. Immutable SHA references avoid unreviewed tag changes.
- GitHub-hosted runner must support Node.js 24 (minimum Actions runner version 2.327.1). CI upgrade validates the runner compatibility, but not live Collector data extraction.
- PR remains DRAFT/HOLD; no promotion to default branch without source rights and security approval.


## Empty or partial feed guard — 2026-11-22 / DRAFT

- A successful HTTP status with zero parsed events is not sufficient evidence to replace historical data. Collector now fails with exit code 2 if both dates are empty or if an empty date already has historical master records.
- The new guard executes before snapshot, prematch, or master mutations. A legitimate no-fixture day without any existing records may remain empty while the other date is valid.
- Daily results returns a failed status before writing raw or final CSV when no events match the target. With a partial valid result feed, previously accepted result rows not present in the response are retained by EventID.
- Four new isolated synthetic tests cover all-empty and partial responses, including preserved bytes and nonzero failure. No provider requests are made by tests. This is scoped protection, not proof of complete source data.
- The code paths remain in the unmerged Draft PR only; restore exact main pin for rollback.

## Snapshot artifact policy — 2026-11-22 / DRAFT / HOLD

- Actual main tree has collector_canli_master.csv 1,203,275 B and collector_canli_prematch.csv 936,289 B. collector_canli_snapshots.csv is produced inside each ephemeral job but not committed.
- The proposed snapshot artifact is **disabled by default**. It is only prepared/uploaded when the authorized repository variable `ORANAI_SNAPSHOT_ARCHIVE=enabled` is explicitly set in a separate configuration action.
- A no-network Python stdlib validator enforces original exact semicolon CSV field order, maximum 10,000 rows, 2 MiB raw source, event+timestamp uniqueness, valid UTF-8, and exclusive output creation. It produces deterministic gzip with SHA-256 evidence.
- Artifact uses official pinned actions/upload-artifact v7.0.2 commit cf430e030ddbb5b0abf93d22962f4752f3646cd9, 1-day private retention, one artifact per enabled run, no snapshot Git commit; source files and job runner stay unchanged.
- The default OFF prevents unnecessary artifact storage consumption across other GitHub Free projects. Model limit at most 12 artifacts/day × 2 MiB ~= 24 MiB of uncompressed source before GitHub artifact overhead. Real source sizes and compression ratios are NOT_VERIFIED. Shared Free quota is 500 MB, not guaranteed available headroom.
- A failed opt-in pack step stops the job before CSV publication. A failed later artifact upload can report failure after a successful CSV commit; inspect logs rather than interpreting the failure as rollback.
- Artifacts expire after 1 day. This is **not permanent historical archival**, an official opening/closing proof, or a complete 30-year event-sourcing store. Master/last-prematch and daily observations remain separate.
- Offline tests in tests/test_snapshot_artifact.py must pass; no workflow_dispatch, merge, provider traffic or runtime upload during Draft PR validation.

## Ephemeral snapshot write suppression — 2026-11-22 / DRAFT

- Source trace: `collector_canli.py` previously called `snapshot_ekle` on every parsed match even though `collector_canli_snapshots.csv` is **not committed** and the new snapshot artifact option is OFF by default.
- In the GitHub collector job, `ORANAI_WRITE_SNAPSHOTS` is `0` unless `ORANAI_SNAPSHOT_ARCHIVE=enabled`. This skips only ephemeral snapshot disk writes; master/prematch generation, collector HTTP request count, Git push and existing time-based schedule remain unchanged.
- The Python CLI defaults to `ORANAI_WRITE_SNAPSHOTS=1` when unset, preserving its historical local behavior. Only explicit `1` enables snapshots, so unexpected values fail closed.
- Three offline synthetic tests cover disabled, enabled and unset behavior. Existing artifact validation is retained. No network requests, live artifact upload, production merge or user repository variable change is performed.
- This does **not** recover past transient snapshot files, create long-term retention, or quantify actual CPU/storage savings. Roll back the single Draft PR commit to restore prior behavior.
