# Sprint 07 — Pre-release testing
**Status:** active (opened 2026-11-30)
**Current ticket:** T-05
**Last completed:** T-04
**Budget:** 17h estimated. Below the band: it is the whole of the owner's testing request.

## Goal
Prove the repo version (two sprints ahead of the 0.2.2 running on the owner's HA) on the
owner's real data, on the production HA version, and under bad data, before the owner releases it.

## Demo
- Suite result on HA 2026.11.3; a contact sheet of every layout rendered from live states.
- Fuzz and upgrade tests in the suite; soak numbers from a staging HA; a release checklist.

## Tickets
| ID | Title | Est h | Deps | From | Status | Notes |
|---|---|---|---|---|---|---|
| T-01 | Suite on the production HA version | 1 | — | B-128 | done | 337/337 on HA 2026.11.3 (scratch venv) and on the pinned 2026.11.0; same 5 warnings |
| T-02 | Live-states render matrix | 3 | — | B-129 | done | 7 layouts x 58 profiles x EN/SV = 812 frames from the owner's live states: 0 exceptions, 0 dropped widgets, p50 141 ms, max 608 ms (budget 2000), largest PNG 9 % of its byte limit. Found: pixel fonts did not scale on big panels (fixed, B-135); text overflows on panels under 800x480 (B-136) |
| T-03 | Degradation fuzz | 3 | — | B-130 | done | `tests/test_fuzz_roles.py`, 149 tests: 20 role entities x 9 ways to go bad x 7 layouts, bad attributes, 11 empty providers, all-missing through the raster at 1 and 2 bit. 0 exceptions, 0 notes, nothing to fix |
| T-04 | Upgrade from 0.2.2 | 2 | — | B-131 | done | `tests/test_upgrade_022.py`: the stored 0.2.2 shape (entry 1.1, 18 roles, `profile: auto`, a user schedule layout) loads with no migration and serves a PNG, with and without the entities present at start |
| T-05 | Staging soak | 4 | T-01 | B-132 | todo | |
| T-06 | Coverage gaps | 3 | — | B-133 | done | 96 % lines+branches (3703 statements, 992 branches). Added: render worker without subprocesses, hung worker killed and replaced, history cache lifecycle. The last found a defect (B-137): a sensor change re-read the recorder before it had committed, so the newest history point was missing until the next 10-min read; fixed by appending from the event |
| T-07 | Release checklist | 1 | all | B-134 | todo | |

## Scope changes
- 2026-11-30: B-137 (found by T-06) fixed inside T-06; the history series is unreleased, so no user saw it.
- 2026-11-30: B-135 (found by T-02, a defect against the documented rule) fixed inside T-02: 1 golden changed (TRMNL X), checked by eye.

## Retro
