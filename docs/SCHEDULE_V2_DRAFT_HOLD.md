# ORAN AI — Schedule V2: DRAFT / HOLD

**Date:** 2026-11-22. **Repository:** `CommerceOSus/OranAI-Collector` (PRIVATE). **Original main:** `22659f81038752dbb313b74473f8563a60e6f2f6`.

## Goal and constraints

Cut unnecessary GitHub Actions starts and repeated external requests. Preserve `collector_canli.py`, `daily_opening.py`, `daily_results.py`, original CSVs, the main branch, existing output schemas, and rollback. This is an **offline-tested schedule candidate**; actual traffic and optimality are not verified.

## Schedule (Europe/Istanbul, UTC+3)

| Task | Local time | UTC cron(s) | Starts/day |
| --- | --- | --- | ---: |
| Collector, 20-minute window | 10:13–01:53 | `13,33,53 7-22 * * *` | 48 |
| Collector, off-peak hourly | 02:27–09:27 | `27 23,0-6 * * *` | 8 |
| Opening **observation** | 23:59 | `59 20 * * 0-6` | 1 |
| Results | 08:05 / 12:05 / 18:05 | `5 5 * * 0-6`, `5 9 * * 0-6`, `5 15 * * 0-6` | 3 |

The time windows are engineering assumptions, not measured production workload. Use actual match-start distributions and telemetry to tune later. No overlapping trigger minute between the three workflows.

## Static resource model

- Collector: **288 → 56 starts/day**, 232 fewer (**80.56%**).
- All three scheduled jobs: **292 → 60 starts/day** (**79.45%** fewer total triggers).
- Collector normally requests two dates × two HTTP endpoints = four GET calls/run; theoretical requests change from 1,152/day to 224/day, *if* all jobs reach those calls. Actual network traffic, billing and freshness are NOT_VERIFIED.
- Removes unnecessary unconditional pip self-upgrade on the two Python-request workflows. Reuses existing runner, Python and requests.
- Shared concurrency group, Git permissions, manual `workflow_dispatch`, scripts and write behavior are unchanged.
- GitHub scheduling may be delayed; 23:59 is a trigger target, not proof of an exact snapshot time.

## Data provenance and release HOLD

- `Ilk_*` fields = first **observed**, not certified initial bookmaker odds.
- `Son_PreMatch_*` = last **observed** pre-match, not independently certified official closing odds.
- `Kapanis_*` in `daily_results.py` are sourced from the results response; the field name is not proof of prematch provenance.
- Third-party Maçkolik endpoint is queried by current scripts. Personal use alone does not prove collection rights. Confirm permissions and unresolved security negative tests **before merge or dispatch**.
- Confirm private GitHub Actions budget, rate limits and data licensing. No production or Windows test executed.
- Turkish UTC+3 local time assumptions should be revisited if timezone rules change.

## Test, monitoring and rollback

Offline: `python -m unittest discover -s tests -p 'test_schedule_v2.py' -v`. This only checks cron structure, counts, UTC-to-TRT conversion, overlap, maximum gap and basic workflow contracts.

Once separately authorized and accepted, monitor scheduled versus actual runs, failure and retry counts, runtime minutes, external request totals, new CSV row counts, freshness and budget before further tuning.

**Rollback:** revert only this Draft PR's commits or restore the exact original workflow contents from main pin `22659f81038752dbb313b74473f8563a60e6f2f6`. Never force-push, delete original CSVs or reset unrelated work. The Draft PR does not activate a new production schedule.
